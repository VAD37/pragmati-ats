"""Matrix approval mock: parallel Branch Manager + Risk Committee approvals; a salary edit after sign-off re-locks the offer.

Reference only since 15 Dec: core owns this rule now (core/ats_core/steps.py, `hire_steps.offer.relock` in tenants/carbon.yaml). The
approvals are the reviewers' answers on their review links, and an offer amount changed after Risk approved reopens Risk's answer
for that person. This router stays for curl demos of the old shape; no core code calls it.

State is in memory, bounded (the newest KEEP requests) and cleared by the demo reset (`clear`). A GET of an unknown request
answers the blank state without storing it, so a crawler cannot grow memory."""
from __future__ import annotations

from collections import OrderedDict

from fastapi import APIRouter, HTTPException

KEEP = 500
APPROVERS = ("branch_manager", "risk_committee")
REQS: OrderedDict[str, dict] = OrderedDict()


def _blank() -> dict:
    return {"branch_manager": None, "risk_committee": None, "salary": None, "frozen": False}


def _req(rid: str) -> dict:
    r = REQS.get(rid)
    if r is None:
        r = REQS[rid] = _blank()
        while len(REQS) > KEEP:
            REQS.popitem(last=False)
    REQS.move_to_end(rid)
    return r


def clear() -> None:
    REQS.clear()


def _view(r: dict) -> dict:
    return {**r, "approved": r["branch_manager"] == "approved" and r["risk_committee"] == "approved" and not r["frozen"]}


def build(ctx: dict) -> dict:
    router = APIRouter(prefix="/mock/matrix-approval")

    @router.get("/{rid}")
    def get(rid: str):
        return _view(REQS.get(rid) or _blank())

    @router.post("/{rid}/approve")
    def approve(rid: str, body: dict):
        who = body.get("approver")
        if who not in APPROVERS:
            raise HTTPException(400, f"approver must be one of {', '.join(APPROVERS)}")
        r = _req(rid)
        r[who] = "approved"
        if who == "risk_committee":
            r["frozen"] = False
        return _view(r)

    @router.post("/{rid}/salary")
    def salary(rid: str, body: dict):
        if "salary" not in body:
            raise HTTPException(400, "salary is required")
        r = _req(rid)
        if r["risk_committee"] == "approved" and r["salary"] is not None and body["salary"] != r["salary"]:
            r["frozen"] = True
            r["risk_committee"] = None
        r["salary"] = body["salary"]
        return _view(r)

    return {"ports": {}, "router": router}
