"""PeopleCore position-budget mock: budgeted headcount slots per position; blocks offers 15% above band; binds each hire to its position.

A position is the requisition's PeopleCore id (REQ-...) when the job was imported, else the ATS job id. Its slots are the requisition's
headcount when the requisition list knows it, else 1. A placed hire is bound once per event id and takes one slot, so `slots_free` falls
to 0 after the last hire. `GET /mock/peoplecore/positions/{id}` and `GET /mock/peoplecore/hires` show what PeopleCore holds."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import ClassVar

from fastapi import APIRouter, HTTPException

from adapters.peoplecore_requisitions import FixtureJobSource

BUDGET = {"default": {"band_max_usd": 1800.0, "slots": 1, "filled": 0}}


class Held:
    """Hires bound per position: {position id: [hire]}. Demo state, emptied by a demo reset."""

    binds: ClassVar[dict[str, list[dict]]] = {}


def build(ctx: dict) -> dict:
    router = APIRouter(prefix="/mock/peoplecore")
    reqs = FixtureJobSource(ctx["tenant"], "PeopleCore")

    def slots_of(position_id: str) -> int:
        if position_id in BUDGET:
            return int(BUDGET[position_id]["slots"])
        r = reqs.get(position_id)
        return max(int((r or {}).get("headcount") or 1), 1)

    class Budget:
        name = "PeopleCore"

        def check(self, requisition_id: str, amount: float | None = None) -> dict:
            b = BUDGET.get(requisition_id, BUDGET["default"])
            slots = slots_of(requisition_id)
            filled = int(b.get("filled") or 0) + len(Held.binds.get(requisition_id, []))
            over = amount is not None and amount > b["band_max_usd"] * 1.15
            return {"requisition_id": requisition_id, "band_max_usd": b["band_max_usd"], "slots": slots,
                    "slots_free": max(slots - filled, 0), "blocked": bool(over), "reason": "offer 15% above budget" if over else None}

        def bind(self, position_id: str, hire: dict) -> dict:
            """Bind a placed hire to its position. Idempotent on the hire's event id; a full position still records the hire."""
            got = Held.binds.setdefault(position_id, [])
            eid = hire.get("event_id")
            old = next((h for h in got if h.get("event_id") == eid), None)
            if old is None:
                old = {**hire, "position_id": position_id, "bound_at": datetime.now(UTC).isoformat()}
                got.append(old)
            return {"position_id": position_id, "bound": True, "slots_free": self.check(position_id)["slots_free"], "bound_at": old["bound_at"]}

        def hires(self, position_id: str | None = None) -> list[dict]:
            if position_id is not None:
                return list(Held.binds.get(position_id, []))
            return [h for hs in Held.binds.values() for h in hs]

        def clear(self) -> None:
            Held.binds.clear()

    budget = Budget()

    @router.get("/budget/{requisition_id}")
    def get_budget(requisition_id: str, amount: float | None = None):
        return budget.check(requisition_id, amount)

    @router.get("/positions/{position_id}")
    def get_position(position_id: str):
        b = budget.check(position_id)
        return {"position_id": position_id, "slots": b["slots"], "slots_free": b["slots_free"], "hires": budget.hires(position_id)}

    @router.get("/hires")
    def get_hires():
        return {"items": budget.hires()}

    @router.get("/hires/{event_id}")
    def get_hire(event_id: str):
        h = next((h for h in budget.hires() if h.get("event_id") == event_id), None)
        if h is None:
            raise HTTPException(404, "no such hire")
        return h

    return {"ports": {"PositionBudgetPort": budget}, "router": router}
