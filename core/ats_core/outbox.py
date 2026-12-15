"""Outbound webhook outbox: HMAC-signed payloads, idempotency keys, retry with backoff, dead letter after max attempts."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os

from ats_core import readcache
from ats_core.db import DB, J
from ats_core.ports import port_by_name
from ats_core.telemetry import emit

MAX_ATTEMPTS = 13  # with delay() below the last try is ~6 h after the first, then the row goes to the dead-letter list
MAX_DELAY_S = 3600


def secret() -> bytes:
    """The webhook HMAC key: derived from APP_SECRET_KEY with its own label (never the cookie key itself). With no APP_SECRET_KEY
    it derives from the per-process random key, so a forged placement can never be signed with a known constant."""
    from ats_core.security import derived_key

    return derived_key("webhook")


def sign(body: bytes) -> str:
    return "sha256=" + hmac.new(secret(), body, hashlib.sha256).hexdigest()


def verify(body: bytes, sig: str | None) -> bool:
    return bool(sig) and hmac.compare_digest(sign(body), sig)


def enqueue(cur, kind: str, port: str, payload: dict, key: str) -> None:
    cur.execute(
        "INSERT INTO outbox(kind, port, payload, idempotency_key) VALUES (%s,%s,%s,%s) ON CONFLICT (idempotency_key) DO NOTHING",
        (kind, port, J({"schema": f"{kind}.v1", "event_id": key, **payload}), key),
    )


def receipt_of(answer) -> str | None:
    """The downstream system's own reference for what it received (a payroll record, an ERP placement id), when it gave one."""
    ref = answer.get("ref") if isinstance(answer, dict) else None
    return str(ref)[:80] if ref else None


def body_of(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()


def delay(attempts: int) -> float:
    """Seconds before the next try after `attempts` failures: 30 s, 1 m, 2 m ... doubling, capped at 1 h (13 tries span about 6 h)."""
    base = float(os.environ.get("OUTBOX_BASE_DELAY_S", "30"))
    return min(base * (2 ** max(attempts - 1, 0)), MAX_DELAY_S)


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
                if it["kind"] == "review_link":
                    from ats_core import flow
                    flow.mark_delivered(cur, it)
                cur.execute("UPDATE outbox SET status='sent', attempts=attempts+1, last_error=NULL, receipt=coalesce(%s, receipt), tried_at=now(), done_at=now()"
                            " WHERE id=%s", (receipt_of(answer), it["id"]))
                emit(cur, "outbox.sent", {"outbox_id": it["id"], "kind": it["kind"], "attempts": it["attempts"] + 1, "duplicate": dup,
                                        "candidate_id": (it["payload"] or {}).get("candidate_id")})
            else:
                n = it["attempts"] + 1
                dead = n >= MAX_ATTEMPTS
                wait = delay(n)
                after = (answer or {}).get("retry_after_s") if isinstance(answer, dict) else None  # the downstream's own closed window, via the adapter
                if isinstance(after, (int, float)) and after > 0:
                    wait = max(wait, float(after))  # never retry inside the window
                cur.execute("UPDATE outbox SET status=%s, attempts=%s, next_at=now() + make_interval(secs => %s), last_error=%s, tried_at=now() WHERE id=%s",
                            ("dead" if dead else "pending", n, wait, err, it["id"]))
                emit(cur, "outbox.retry", {"outbox_id": it["id"], "kind": it["kind"], "attempts": n, "error": err, "dead": dead,
                                        "max": MAX_ATTEMPTS, "next_s": round(wait)})
        readcache.bump()  # after the commit: delivery state (sent, held, failed) shows on the next read

    async def loop(self):
        while True:
            try:
                await self.run_once()
            except Exception:  # noqa: BLE001, S110
                pass
            await asyncio.sleep(1.0)


def dead_letters(cur) -> list[dict]:
    cur.execute("SELECT id, kind, port, attempts, last_error, created_at, next_at, payload->>'candidate_id' AS candidate_id"
                " FROM outbox WHERE status='dead' ORDER BY id DESC LIMIT 200")
    return [{**r, "created_at": r["created_at"].isoformat(), "next_at": r["next_at"].isoformat()} for r in cur.fetchall()]


def retry_dead(cur, outbox_id: int) -> bool:
    """Put a dead letter back in the queue with a fresh attempt count. The idempotency key stays, so the receiver still dedupes."""
    cur.execute("UPDATE outbox SET status='pending', attempts=0, next_at=now(), last_error=NULL WHERE id=%s AND status='dead' RETURNING id", (outbox_id,))
    return cur.fetchone() is not None


def due_now(cur, port: str, kind: str | None = None) -> list[str]:
    """Make this port's waiting rows due now (the downstream system reopened). Returns their keys, for an immediate delivery."""
    cur.execute("UPDATE outbox SET next_at=now() WHERE status='pending' AND port=%s AND (%s::text IS NULL OR kind=%s) RETURNING idempotency_key",
                (port, kind, kind))
    return [r["idempotency_key"] for r in cur.fetchall()]
