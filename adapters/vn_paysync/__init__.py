"""VN-PaySync mock: the pre-payroll hand-off. Receives each signed hire event once and keeps a payroll record for it.

48 h payroll lock (toggle: `POST /mock/vn-paysync/lock` or the Inspector fault `payroll_lock`): while locked, hire events get 423 with
`retry_after_s` = the time left in the 48 h window, so the outbox holds them instead of burning retries; unlocking lets the next try through.
A repeated event id answers 409 with the first record's reference (already received = delivered).
`GET /mock/vn-paysync/hires` lists what payroll received (no names: the event carries none)."""
from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import ClassVar

from ats_core.outbox import verify
from fastapi import APIRouter

WINDOW_H = 48
STATE: dict = {"locked": False, "since": None}


class Records:
    by_event: ClassVar[dict[str, dict]] = {}


def set_locked(on: bool) -> None:
    STATE["locked"] = bool(on)
    STATE["since"] = datetime.now(UTC) if on else None


def left_s() -> int:
    """Seconds left in the 48 h lock window (at least 30)."""
    since = STATE["since"] or datetime.now(UTC)
    return max(int((since + timedelta(hours=WINDOW_H) - datetime.now(UTC)).total_seconds()), 30)


def clear() -> None:
    """Demo reset: the payroll lock is off again for everyone."""
    STATE["locked"] = False


def build(ctx: dict) -> dict:
    router = APIRouter(prefix="/mock/vn-paysync")

    @router.get("/lock")
    def get_lock():
        return {"locked": STATE["locked"], "window_hours": WINDOW_H, "since": STATE["since"].isoformat() if STATE["since"] else None}

    @router.post("/lock")
    def set_lock(body: dict):
        set_locked(bool(body.get("locked")))
        return {"locked": STATE["locked"]}

    @router.get("/hires")
    def hires():
        return {"items": list(Records.by_event.values())}

    class Hire:
        name = "VN-PaySync"
        lock_fault = "payroll_lock"  # the Inspector fault that toggles this lock
        wants = ("start_", "offer_")  # payroll needs the start date and the agreed pay; nothing else from the hire

        def held(self):
            return {"window_hours": WINDOW_H} if STATE["locked"] else None

        def locked(self) -> bool:
            return bool(STATE["locked"])

        def set_lock(self, on: bool) -> None:
            set_locked(on)

        def received(self) -> list[dict]:
            return list(Records.by_event.values())

        def clear(self) -> None:
            Records.by_event.clear()
            set_locked(False)

        async def deliver(self, payload: bytes, headers: dict) -> tuple[int, dict]:
            if STATE["locked"]:
                return 423, {"error": f"payroll lock active ({WINDOW_H}h)", "retry_after_s": left_s()}
            if not verify(payload, headers.get("X-Signature")):
                return 401, {"error": "bad signature"}
            ev = json.loads(payload)
            eid = ev.get("event_id") or headers.get("Idempotency-Key")
            if eid in Records.by_event:
                return 409, {"error": "duplicate event id", "event_id": eid, "ref": Records.by_event[eid]["ref"]}
            ref = f"PS-{len(Records.by_event) + 1:04d}"
            Records.by_event[eid] = {"ref": ref, "event_id": eid, "received_at": datetime.now(UTC).isoformat(),
                                     **{k: ev.get(k) for k in ("person_ref", "position_id", "requisition_id", "job_id", "unit", "placed_at")},
                                     **{k: v for k, v in ev.items() if k.startswith(("start_", "offer_"))}}
            return 200, {"ok": True, "ref": ref}

    return {"ports": {"HireEventPort": Hire()}, "router": router}
