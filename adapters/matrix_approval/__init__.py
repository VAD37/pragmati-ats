"""Matrix approval mock: parallel Branch Manager + Risk Committee approvals; a salary edit after sign-off re-locks the offer.

Reference only since 15 Dec: core owns this rule now (core/ats_core/steps.py, `hire_steps.offer.relock` in tenants/carbon.yaml). The
approvals are the reviewers' answers on their review links, and an offer amount changed after Risk approved reopens Risk's answer
for that person. This router stays for curl demos of the old shape; no core code calls it."""
from __future__ import annotations

from fastapi import APIRouter

REQS: dict[str, dict] = {}


def _req(rid: str) -> dict:
    return REQS.setdefault(rid, {"branch_manager": None, "risk_committee": None, "salary": None, "frozen": False})


def build(ctx: dict) -> dict:
    router = APIRouter(prefix="/mock/matrix-approval")

    @router.get("/{rid}")
    def get(rid: str):
        r = _req(rid)
        return {**r, "approved": r["branch_manager"] == "approved" and r["risk_committee"] == "approved" and not r["frozen"]}

    @router.post("/{rid}/approve")
    def approve(rid: str, body: dict):
        r = _req(rid)
        r[body["approver"]] = "approved"
        if body["approver"] == "risk_committee":
            r["frozen"] = False
        return get(rid)

    @router.post("/{rid}/salary")
    def salary(rid: str, body: dict):
        r = _req(rid)
        if r["risk_committee"] == "approved" and r["salary"] is not None and body["salary"] != r["salary"]:
            r["frozen"] = True
            r["risk_committee"] = None
        r["salary"] = body["salary"]
        return get(rid)

    return {"ports": {}, "router": router}
