"""PeopleCore position-budget mock: budgeted headcount slots per position; blocks offers 15% above band; binds each hire to its position.
`check()` says the highest monthly offer it accepts (`max_offer`, band plus the 15% tolerance): the one place that limit lives.
The band is a monthly amount in VND: the requisition's own budget when the ref is one of PeopleCore's open requisitions
(fixtures/job_source/carbon.json), else the default band.

A position is the requisition's PeopleCore id (REQ-...) when the job was imported, else the ATS job id. Its slots are the requisition's
headcount when the requisition list knows it, else 1. A placed hire is bound once per event id and takes one slot, so `slots_free` falls
to 0 after the last hire. `GET /mock/peoplecore/positions/{id}` and `GET /mock/peoplecore/hires` show what PeopleCore holds."""
from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import ClassVar

from ats_core.config import fixtures_dir
from fastapi import APIRouter, HTTPException

from adapters.peoplecore_requisitions import FixtureJobSource

BUDGET = {"default": {"band_max": 40_000_000, "currency": "VND", "slots": 1, "filled": 0}}
TOLERANCE_PCT = 15  # an offer up to this much above the band still passes


def max_offer(band: int) -> int:
    """The highest whole monthly amount accepted on a band."""
    return band * (100 + TOLERANCE_PCT) // 100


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
            band, cur = band_of(requisition_id)
            top = max_offer(band)
            over = amount is not None and amount > top
            return {"requisition_id": requisition_id, "band_max": band, "max_offer": top, "currency": cur, "slots": slots,
                    "slots_free": max(slots - filled, 0), "blocked": bool(over), "reason": f"offer {TOLERANCE_PCT}% above budget" if over else None}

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
