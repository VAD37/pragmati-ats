"""Outbound webhook outbox: HMAC-signed payloads, idempotency keys, retry with backoff, dead letter after max attempts."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os

from ats_core.db import DB, J
from ats_core.ports import port_by_name
from ats_core.telemetry import emit

MAX_ATTEMPTS = 6


def secret() -> bytes:
    return (os.environ.get("APP_SECRET_KEY") or "dev-only-secret").encode()


def sign(body: bytes) -> str:
    return "sha256=" + hmac.new(secret(), body, hashlib.sha256).hexdigest()


def verify(body: bytes, sig: str | None) -> bool:
    return bool(sig) and hmac.compare_digest(sign(body), sig)


def enqueue(cur, kind: str, port: str, payload: dict, key: str) -> None:
    cur.execute(
        "INSERT INTO outbox(kind, port, payload, idempotency_key) VALUES (%s,%s,%s,%s) ON CONFLICT (idempotency_key) DO NOTHING",
        (kind, port, J({"schema": f"{kind}.v1", "event_id": key, **payload}), key),
    )


def body_of(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()


def delay(attempts: int) -> float:
    base = float(os.environ.get("OUTBOX_BASE_DELAY_S", "2"))
    return min(base * (2 ** attempts), 300)


class Outbox:
    def __init__(self, db: DB, ports):
        self.db, self.ports = db, ports

    async def run_once(self) -> int:
        with self.db.tx() as cur:
            cur.execute("SELECT * FROM outbox WHERE status='pending' AND next_at <= now() ORDER BY id LIMIT 20 FOR UPDATE SKIP LOCKED")
            items = cur.fetchall()
        for it in items:
            await self._send(it)
        return len(items)

    async def _send(self, it: dict):
        port = port_by_name(self.ports, it["port"])
        body = body_of(it["payload"])
        headers = {"X-Signature": sign(body), "Idempotency-Key": it["idempotency_key"], "Content-Type": "application/json"}
        err, dup, answer = None, False, None
        try:
            if port is None:
                raise RuntimeError(f"no {it['port']} loaded")
            code, answer = await port.deliver(body, headers)
            if code == 409:
                dup = True
            elif code >= 300:
                err = f"http {code}"
        except Exception as e:  # noqa: BLE001
            err = str(e)[:200]
        with self.db.tx() as cur:
            if err is None:
                if it["port"] == "SupportPort" and isinstance(answer, dict):
                    from ats_core import support
                    support.apply_result(cur, it["payload"], answer)
                cur.execute("UPDATE outbox SET status='sent', attempts=attempts+1, last_error=NULL WHERE id=%s", (it["id"],))
                emit(cur, "outbox.sent", {"outbox_id": it["id"], "kind": it["kind"], "attempts": it["attempts"] + 1, "duplicate": dup,
                                        "candidate_id": (it["payload"] or {}).get("candidate_id")})
            else:
                n = it["attempts"] + 1
                dead = n >= MAX_ATTEMPTS
                cur.execute("UPDATE outbox SET status=%s, attempts=%s, next_at=now() + make_interval(secs => %s), last_error=%s WHERE id=%s",
                            ("dead" if dead else "pending", n, delay(n), err, it["id"]))
                emit(cur, "outbox.retry", {"outbox_id": it["id"], "kind": it["kind"], "attempts": n, "error": err, "dead": dead,
                                        "max": MAX_ATTEMPTS, "next_s": round(delay(n))})

    async def loop(self):
        while True:
            try:
                await self.run_once()
            except Exception:  # noqa: BLE001, S110
                pass
            await asyncio.sleep(1.0)
