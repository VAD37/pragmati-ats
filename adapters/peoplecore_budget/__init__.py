"""PeopleCore position-budget mock: one budgeted headcount slot per requisition; blocks offers 15% above band.
The band is a monthly amount in VND: the requisition's own budget when the ref is one of PeopleCore's open requisitions
(fixtures/job_source/carbon.json), else the default band."""
from __future__ import annotations

import json

from ats_core.config import fixtures_dir
from fastapi import APIRouter

BUDGET = {"default": {"band_max": 40_000_000, "currency": "VND", "slots": 1, "filled": 0}}


def band_of(requisition_id: str) -> tuple[int, str]:
    """(monthly band, currency) for an offer on this requisition."""
    b = BUDGET.get(requisition_id, BUDGET["default"])
    p = fixtures_dir() / "job_source" / "carbon.json"
    if requisition_id not in BUDGET and p.exists():
        item = next((i for i in json.loads(p.read_text(encoding="utf-8")).get("items", []) if i.get("ref") == requisition_id), None)
        got = (item or {}).get("budget") or {}
        if got.get("amount"):
            return int(got["amount"]), got.get("currency") or b["currency"]
    return b["band_max"], b["currency"]


def build(ctx: dict) -> dict:
    router = APIRouter(prefix="/mock/peoplecore")

    class Budget:
        def check(self, requisition_id: str, amount: float | None = None) -> dict:
            b = BUDGET.get(requisition_id, BUDGET["default"])
            band, cur = band_of(requisition_id) if amount is not None else (b["band_max"], b["currency"])
            over = amount is not None and amount > band * 1.15
            return {"requisition_id": requisition_id, "band_max": band, "currency": cur, "slots": b["slots"],
                    "slots_free": b["slots"] - b["filled"], "blocked": bool(over), "reason": "offer 15% above budget" if over else None}

    @router.get("/budget/{requisition_id}")
    def get_budget(requisition_id: str, amount: float | None = None):
        return Budget().check(requisition_id, amount)

    return {"ports": {"PositionBudgetPort": Budget()}, "router": router}
