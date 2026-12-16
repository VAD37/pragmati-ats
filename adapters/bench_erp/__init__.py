"""Bench-Allocation ERP mock (standalone tenant). Roll-off intake + placement webhook receiver.
Quirks: 409 on a repeated event id (with the first placement's reference: already received = delivered), 423 during the 01:00-01:30 ICT
maintenance lock (or while the demo lock is on: Inspector fault `erp_lock`), HMAC-SHA256 signature.
A received placement fills one seat of its demand (the demand reads `filled` when no seat is left) and takes the engineer off the bench.
`GET /mock/bench-erp/placements`, `/demands/{ref}` and `/engineers/{ref}` show what the ERP holds."""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from typing import ClassVar

import httpx
from ats_core.config import fixtures_dir
from ats_core.outbox import verify
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from adapters.peoplecore_requisitions import FixtureJobSource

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
    locked: bool = False  # demo lock (Inspector fault): behaves like the maintenance window
    filled: ClassVar[dict[str, int]] = {}  # demand ref -> seats filled
    placed: ClassVar[dict[str, dict]] = {}  # engineer ref -> placement


def clear_state() -> None:
    State.seen.clear()
    State.placements.clear()
    State.filled.clear()
    State.placed.clear()
    State.locked = False


def clear() -> None:
    """Demo reset: no clock override, no remembered event ids, placements, filled demands or lock."""
    clear_state()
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
    demands = FixtureJobSource(ctx["tenant"], "ERP")

    def demand(ref: str) -> dict:
        d = demands.get(ref) or {}
        seats = max(int(d.get("headcount") or 1), 1)
        n = State.filled.get(ref, 0)
        return {"ref": ref, "seats": seats, "filled": n, "status": "filled" if n >= seats else "open"}

    @router.get("/rolloffs")
    def rolloffs():
        return [{**b, "status": "placed" if b["external_id"] in State.placed else "bench"} for b in rolloffs_data()]

    @router.get("/placements")
    def list_placements():
        return {"items": list(State.placements)}

    @router.get("/demands/{ref}")
    def get_demand(ref: str):
        return demand(ref)

    @router.get("/engineers/{ref}")
    def get_engineer(ref: str):
        p = State.placed.get(ref)
        if p is None and ref not in {b["external_id"] for b in rolloffs_data()}:
            raise HTTPException(404, "no such engineer")
        return {"ref": ref, "status": "placed" if p else "bench", "placement": p}

    @router.post("/_control")
    async def control(request: Request):
        body = await request.json()
        n = body.get("now")
        State.now_override = datetime.fromisoformat(n) if n else None
        if body.get("reset_seen"):
            State.seen.clear()
        if "locked" in body:
            State.locked = bool(body["locked"])
        return {"ok": True, "locked": State.locked}

    app = ctx["get_app"]()
    pilot = app is not None and bool(app.state.pilot)

    def receive(payload: bytes, headers: httpx.Headers) -> tuple[int, dict]:
        """Same signed simulation for the demo webhook and the private pilot outbox."""
        if State.locked:
            return 423, {"error": "ERP locked", "retry_after_s": 30}
        if in_lock_window(now_ict()):
            return 423, {"error": "maintenance window 01:00-01:30 ICT"}
        if not verify(payload, headers.get("x-signature")):
            return 401, {"error": "bad signature"}
        ev = json.loads(payload)
        eid = ev.get("event_id") or headers.get("idempotency-key")
        if eid in State.seen:
            first = next((p for p in State.placements if p.get("event_id") == eid), None)
            return 409, {"error": "duplicate event id", "event_id": eid, **({"ref": first["ref"]} if first else {})}
        State.seen[eid] = None
        ref = f"ERP-PL-{len(State.placements) + 1:04d}"
        if pilot:
            ref = "SIM-" + ref
        dref = ev.get("requisition_id") or ev.get("job_id")
        if dref:
            State.filled[dref] = State.filled.get(dref, 0) + 1
        rec = {**ev, "ref": ref, "received_at": datetime.now(ICT).isoformat(), "demand": demand(dref) if dref else None}
        if ev.get("engineer_ref"):
            State.placed[ev["engineer_ref"]] = {"ref": ref, "demand": dref, "at": rec["received_at"]}
        State.placements.append(rec)
        while len(State.seen) > KEEP:
            State.seen.pop(next(iter(State.seen)))
        del State.placements[:-KEEP]
        return 200, {"ok": True, "event_id": eid, "ref": ref, "demand": rec["demand"]}

    @router.post("/placements")
    async def placements(request: Request):
        code, answer = receive(await request.body(), httpx.Headers(request.headers))
        return JSONResponse(answer, status_code=code)

    class Hire:
        name = "Bench ERP (simulated)" if pilot and not os.environ.get("BENCH_ERP_URL") else "Bench ERP"
        lock_fault = "erp_lock"  # the Inspector fault that toggles the demo lock
        wants = ("start_", "interview_")  # the ERP books the engineer's start; it never gets pay

        def locked(self) -> bool:
            return State.locked

        def set_lock(self, on: bool) -> None:
            State.locked = bool(on)

        def received(self) -> list[dict]:
            return list(State.placements)

        def clear(self) -> None:
            clear_state()

        async def deliver(self, payload: bytes, headers: dict) -> tuple[int, dict]:
            url = os.environ.get("BENCH_ERP_URL")
            if pilot and not url:
                # The pilot exposes no /mock routes. Keep simulated placements in-process.
                code, ans = receive(payload, httpx.Headers(headers))
            else:
                if url:
                    async with httpx.AsyncClient(timeout=5) as c:
                        r = await c.post(url.rstrip("/") + "/placements", content=payload, headers=headers)
                else:
                    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://erp") as c:
                        r = await c.post("/mock/bench-erp/placements", content=payload, headers=headers)
                code = r.status_code
                try:
                    ans = r.json()
                except Exception:  # noqa: BLE001
                    ans = {}
            if code == 423 and not ans.get("retry_after_s"):
                ans = {**ans, "retry_after_s": seconds_to_window_end(now_ict())}  # core schedules the next try after the lock window
            return code, ans

    class Bench:
        def list_rolloffs(self):
            return rolloffs_data()

    return {"ports": {"HireEventPort": Hire(), "BenchSupplyPort": Bench()}, "router": router}
