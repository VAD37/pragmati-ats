"""PeopleCore position-budget mock: one budgeted headcount slot per requisition; blocks offers 15% above band."""
from __future__ import annotations

from fastapi import APIRouter

BUDGET = {"default": {"band_max_usd": 1800.0, "slots": 1, "filled": 0}}


def build(ctx: dict) -> dict:
    router = APIRouter(prefix="/mock/peoplecore")

    class Budget:
        def check(self, requisition_id: str, amount: float | None = None) -> dict:
            b = BUDGET.get(requisition_id, BUDGET["default"])
            over = amount is not None and amount > b["band_max_usd"] * 1.15
            return {"requisition_id": requisition_id, "band_max_usd": b["band_max_usd"], "slots": b["slots"],
                    "slots_free": b["slots"] - b["filled"], "blocked": bool(over), "reason": "offer 15% above budget" if over else None}

    @router.get("/budget/{requisition_id}")
    def get_budget(requisition_id: str, amount: float | None = None):
        return Budget().check(requisition_id, amount)

    return {"ports": {"PositionBudgetPort": Budget()}, "router": router}
