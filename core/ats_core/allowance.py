"""Tenant AI allowance: spend per calendar month (credited re-scores excluded), approved requests raise this month's cap."""
from __future__ import annotations

from ats_core import support
from ats_core.db import set_setting, setting
from ats_core.telemetry import emit

MIN_REASON = 20


def month_spent(cur) -> float:
    cur.execute("SELECT COALESCE(SUM(cost_usd),0) AS s FROM ai_calls WHERE ts >= date_trunc('month', now()) AND NOT credited")
    return float(cur.fetchone()["s"])


def cap(cur, tenant) -> float:
    cur.execute("SELECT COALESCE(SUM(amount_usd),0) AS a FROM allowance_requests WHERE status='approved' AND decided_at >= date_trunc('month', now())")
    return round(tenant.budget_usd + float(cur.fetchone()["a"]), 2)


def month(cur) -> str:
    cur.execute("SELECT to_char(now(), 'YYYY-MM') AS m")
    return cur.fetchone()["m"]


def row_view(cur, r: dict) -> dict:
    return {"id": r["id"], "amount_usd": float(r["amount_usd"]), "reason": r["reason"], "status": r["status"], "note": r["note"],
            "requested_by": r["requested_by"], "requested_at": r["created_at"].isoformat(),
            "decided_at": r["decided_at"].isoformat() if r["decided_at"] else None, "ticket": support.view(cur, r["ticket_ref"])}


def overview(cur, tenant) -> dict:
    cur.execute("SELECT * FROM allowance_requests ORDER BY id DESC LIMIT 50")
    reqs = [row_view(cur, r) for r in cur.fetchall()]
    return {"month": month(cur), "spent_usd": round(month_spent(cur), 6), "cap_usd": cap(cur, tenant), "requests": reqs}


def request(cur, amount: float, reason: str, role: str) -> dict:
    cur.execute("INSERT INTO allowance_requests(amount_usd, reason, requested_by) VALUES (%s,%s,%s) RETURNING id", (amount, reason, role))
    rid = cur.fetchone()["id"]
    ref = f"allowance-{rid}"
    cur.execute("UPDATE allowance_requests SET ticket_ref=%s WHERE id=%s", (ref, rid))
    support.open_ticket(cur, ref, "allowance", f"Allowance request {amount:.2f} USD")
    emit(cur, "allowance.requested", {"amount_usd": amount, "reason": reason[:30], "request_id": rid}, actor=role)
    return {"id": rid}


def decide(cur, tenant, rid: int, approve: bool, note: str | None, role: str) -> dict | None:
    cur.execute("SELECT * FROM allowance_requests WHERE id=%s FOR UPDATE", (rid,))
    r = cur.fetchone()
    if not r or r["status"] != "pending":
        return None
    old = cap(cur, tenant)
    cur.execute("UPDATE allowance_requests SET status=%s, note=%s, decided_at=now() WHERE id=%s", ("approved" if approve else "declined", note, rid))
    amount = float(r["amount_usd"])
    if approve:
        new = cap(cur, tenant)
        emit(cur, "allowance.approved", {"amount_usd": amount, "old_cap": old, "new_cap": new}, actor=role)
        if setting(cur, "budget_held", False) and month_spent(cur) < new:
            set_setting(cur, "budget_held", False)
    else:
        emit(cur, "allowance.declined", {"amount_usd": amount, "note": (note or "")[:30]}, actor=role)
    support.close_ticket(cur, r["ticket_ref"], "approved" if approve else f"declined: {note or ''}")
    return {"id": rid}
