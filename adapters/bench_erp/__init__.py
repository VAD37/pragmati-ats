"""Bench-Allocation ERP mock (standalone tenant). Roll-off intake + placement webhook receiver.
Quirks: 409 on a repeated event id, 423 during the 01:00-01:30 ICT maintenance lock, HMAC-SHA256 signature."""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from typing import ClassVar

import httpx
from ats_core.config import fixtures_dir
from ats_core.outbox import verify
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

ICT = timezone(timedelta(hours=7))


def rolloffs_data() -> list[dict]:
    """The mock ERP's roll-off list: bench engineers rolling off in the next weeks, each with the CV file the demo ships."""
    p = fixtures_dir() / "seed" / "silico.json"
    seed = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return [{"external_id": b["engineer_ref"], "rolloff_date": b["rolloff_date"], "skills": b.get("skills", []), "file": b["file"],
             **({"jobs": b["jobs"]} if b.get("jobs") else {})}  # optional: the demands this roll-off is shown in (default: every demand)
            for b in seed.get("bench_rolloffs", [])]


KEEP = 1000  # placements and idempotency keys the mock remembers (newest)


class State:
    seen: ClassVar[dict[str, None]] = {}  # insertion-ordered set: the oldest key goes first past KEEP
    now_override: datetime | None = None
    placements: ClassVar[list[dict]] = []


def clear() -> None:
    """Demo reset: no clock override, no remembered event ids or placements."""
    State.seen.clear()
    State.placements.clear()
    State.now_override = None


def now_ict() -> datetime:
    return State.now_override or datetime.now(ICT)


def in_lock_window(t: datetime) -> bool:
    t = t.astimezone(ICT)
    return (t.hour, t.minute) >= (1, 0) and (t.hour, t.minute) < (1, 30)


def seconds_to_window_end(t: datetime) -> int:
    t = t.astimezone(ICT)
    end = t.replace(hour=1, minute=30, second=0, microsecond=0)
    return max(int((end - t).total_seconds()), 0) + 60  # one minute past 01:30 ICT


def build(ctx: dict) -> dict:
    router = APIRouter(prefix="/mock/bench-erp")

    @router.get("/rolloffs")
    def rolloffs():
        return rolloffs_data()

    @router.post("/_control")
    async def control(request: Request):
        body = await request.json()
        n = body.get("now")
        State.now_override = datetime.fromisoformat(n) if n else None
        if body.get("reset_seen"):
            State.seen.clear()
        return {"ok": True}

    @router.post("/placements")
    async def placements(request: Request):
        if in_lock_window(now_ict()):
            return JSONResponse({"error": "maintenance window 01:00-01:30 ICT"}, status_code=423)
        raw = await request.body()
        if not verify(raw, request.headers.get("x-signature")):
            return JSONResponse({"error": "bad signature"}, status_code=401)
        ev = json.loads(raw)
        eid = ev.get("event_id") or request.headers.get("idempotency-key")
        if eid in State.seen:
            return JSONResponse({"error": "duplicate event id", "event_id": eid}, status_code=409)
        State.seen[eid] = None
        State.placements.append(ev)
        while len(State.seen) > KEEP:
            State.seen.pop(next(iter(State.seen)))
        del State.placements[:-KEEP]
        return {"ok": True, "event_id": eid}

    class Hire:
        async def deliver(self, payload: bytes, headers: dict) -> tuple[int, dict]:
            url = os.environ.get("BENCH_ERP_URL")
            if url:
                async with httpx.AsyncClient(timeout=5) as c:
                    r = await c.post(url.rstrip("/") + "/placements", content=payload, headers=headers)
            else:
                app = ctx["get_app"]()
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://erp") as c:
                    r = await c.post("/mock/bench-erp/placements", content=payload, headers=headers)
            try:
                ans = r.json()
            except Exception:  # noqa: BLE001
                ans = {}
            if r.status_code == 423 and not ans.get("retry_after_s"):
                ans = {**ans, "retry_after_s": seconds_to_window_end(now_ict())}  # core schedules the next try after the lock window
            return r.status_code, ans

    class Bench:
        def list_rolloffs(self):
            return rolloffs_data()

    return {"ports": {"HireEventPort": Hire(), "BenchSupplyPort": Bench()}, "router": router}
