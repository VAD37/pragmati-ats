"""Tenant AI allowance: spend per calendar month (credited re-scores excluded), approved requests raise this month's cap."""
from __future__ import annotations

import os
from decimal import Decimal

from ats_core import support
from ats_core.db import set_setting, setting
from ats_core.telemetry import emit

MIN_REASON = 20
TZ = "Asia/Ho_Chi_Minh"  # the allowance month is the ICT calendar month (Grafana and the invoice agree), not the DB's UTC
MAX_REQUEST_USD, MAX_MONTH_USD, CREDITED_MONTH_USD = 25.0, 100.0, 2.0  # defaults; the tenant yaml `allowance:` block overrides
# first instant of the ICT month, as timestamptz
_MONTH_START = "(date_trunc('month', now() AT TIME ZONE %(tz)s) AT TIME ZONE %(tz)s)"


class AllowanceError(Exception):
    def __init__(self, status: int, msg: str):
        super().__init__(msg)
        self.status, self.msg = status, msg


def provider_only() -> bool:
    """Explicit demo opt-in. Keep provider controls and spend records."""
    return os.environ.get("ATS_AI_PROVIDER_ONLY") == "on"


def limits(tenant) -> tuple[float, float]:
    a = tenant.raw.get("allowance") or {}
    return float(a.get("max_request_usd", MAX_REQUEST_USD)), float(a.get("max_month_usd", MAX_MONTH_USD))


def billing_line(tenant) -> str:
    who = (tenant.raw.get("allowance") or {}).get("billing_name") or tenant.name.capitalize()
    return f"Billed to {who} on the next invoice"


def month_spent(cur) -> float:
    cur.execute(f"SELECT COALESCE(SUM(cost_usd),0) AS s FROM ai_calls WHERE ts >= {_MONTH_START} AND NOT credited", {"tz": TZ})
    return float(cur.fetchone()["s"])


def month_credited(cur) -> float:
    """Credited re-scores (provider-incident recovery) never touch month_spent; they have their own ledger and cap."""
    cur.execute(f"SELECT COALESCE(SUM(cost_usd),0) AS s FROM ai_calls WHERE ts >= {_MONTH_START} AND credited", {"tz": TZ})
    return float(cur.fetchone()["s"])


def credited_cap(tenant) -> float:
    return float((tenant.raw.get("allowance") or {}).get("credited_month_usd", CREDITED_MONTH_USD))


def credited_left(cur, tenant) -> float:
    return max(0.0, credited_cap(tenant) - month_credited(cur))


def cap(cur, tenant) -> float:
    ov = setting(cur, "test_cap_usd", None)  # only ever set by the ATS_TEST_HOOKS route; replaces the tenant base, approvals still add
    base = tenant.budget_usd if ov is None else float(ov)
    # Open role switching (15 Dec): anyone may play the approver, so approvals never lift real spend above AI_BUDGET_USD
    # (or AI_HARD_CAP_USD when set). Undo: return base + approved_this_month(cur).
    hard = os.environ.get("AI_HARD_CAP_USD")
    ceiling = float(hard) if hard not in (None, "") else max(tenant.budget_usd, base)
    return round(min(base + approved_this_month(cur), ceiling), 6)


def reserve_screening(cur, tenant, credited: bool, microusd: int) -> str | None:
    """Reserve room against one durable ICT monthly bucket before sending a real screening attempt."""
    kind = "credited" if credited else "regular"
    key = f"screening_allowance:{month(cur)}:{kind}"
    cur.execute(
        "INSERT INTO settings(key, value)"
        " SELECT %s, jsonb_build_object('last_existing_call', COALESCE(MAX(id), 0), 'committed_microusd', 0) FROM ai_calls"
        " ON CONFLICT DO NOTHING",
        (key,),
    )
    state = _locked_screening_state(cur, key)
    # The reservation record includes actual usage on settlement, and still covers unknown outcomes.
    # Count old calls and drafts from ai_calls; newly reserved CV calls already belong to the bucket.
    cur.execute(
        f"SELECT COALESCE(SUM(cost_usd) FILTER (WHERE id<=%(cutoff)s OR screened_by='job_draft' OR provider IS DISTINCT FROM 'anthropic'), 0) AS untracked,"
        f" COALESCE(SUM(cost_usd), 0) AS reported FROM ai_calls WHERE ts >= {_MONTH_START} AND credited=%(credited)s",
        {"tz": TZ, "cutoff": state["last_existing_call"], "credited": credited},
    )
    ledger = cur.fetchone()
    limit = credited_cap(tenant) if credited else cap(cur, tenant)
    limit_microusd = int(Decimal(str(limit)) * 1_000_000)
    exposure = max(int(ledger["reported"] * 1_000_000),
                   int(ledger["untracked"] * 1_000_000) + state["committed_microusd"])
    if not provider_only() and exposure + microusd > limit_microusd:
        return None
    state["committed_microusd"] += microusd
    set_setting(cur, key, state)
    return key


def _locked_screening_state(cur, key: str) -> dict:
    cur.execute("SELECT value FROM settings WHERE key=%s FOR UPDATE", (key,))
    return cur.fetchone()["value"]


def settle_screening(cur, key: str, held: int, used: int) -> None:
    """Change the reservation to confirmed usage in its original month."""
    state = _locked_screening_state(cur, key)
    state["committed_microusd"] += used - held
    set_setting(cur, key, state)


def approved_this_month(cur) -> float:
    cur.execute(f"SELECT COALESCE(SUM(amount_usd),0) AS a FROM allowance_requests WHERE status='approved' AND decided_at >= {_MONTH_START}", {"tz": TZ})
    return float(cur.fetchone()["a"])


def month(cur) -> str:
    cur.execute("SELECT to_char(now() AT TIME ZONE %s, 'YYYY-MM') AS m", (TZ,))
    return cur.fetchone()["m"]


def row_view(cur, r: dict, tenant=None) -> dict:
    return {**({"billing_line": billing_line(tenant)} if tenant is not None and r["status"] == "approved" else {}),"id": r["id"], "amount_usd": float(r["amount_usd"]), "reason": r["reason"], "status": r["status"], "note": r["note"],
            "requested_by": r["requested_by"], "requested_at": r["created_at"].isoformat(),
            "decided_at": r["decided_at"].isoformat() if r["decided_at"] else None, "ticket": support.view(cur, r["ticket_ref"])}


def overview(cur, tenant) -> dict:
    cur.execute("SELECT * FROM allowance_requests ORDER BY id DESC LIMIT 50")
    reqs = [row_view(cur, r, tenant) for r in cur.fetchall()]
    per, mon = limits(tenant)
    return {"month": month(cur), "spent_usd": round(month_spent(cur), 6), "cap_usd": None if provider_only() else cap(cur, tenant), "requests": reqs,
            "warn_usd": tenant.warn_usd, "warned": warned_month(cur) == month(cur),
            "max_request_usd": per, "max_month_usd": mon, "approved_month_usd": approved_this_month(cur),
            "credited_usd": round(month_credited(cur), 6), "credited_cap_usd": credited_cap(tenant)}


def warned_month(cur) -> str | None:
    return setting(cur, "budget_warned_month", None)


def check_warn(cur, tenant, spent: float, cap_usd: float) -> bool:
    """AI_BUDGET_WARN_USD crossed: emit budget.warned once per ICT month. True when it fired now."""
    w = tenant.warn_usd
    if provider_only() or w is None or spent < w or spent >= cap_usd:  # past the cap budget.held says it
        return False
    m = month(cur)
    if warned_month(cur) == m:
        return False
    set_setting(cur, "budget_warned_month", m)
    emit(cur, "budget.warned", {"spent_usd": round(spent, 6), "cap_usd": cap_usd, "warn_usd": w})
    return True


def request(cur, amount: float, reason: str, role: str, tenant=None) -> dict:
    if tenant is not None and amount > limits(tenant)[0]:
        raise AllowanceError(400, f"one request may not exceed ${limits(tenant)[0]:.2f}")
    cur.execute("INSERT INTO allowance_requests(amount_usd, reason, requested_by) VALUES (%s,%s,%s) RETURNING id", (amount, reason, role))
    rid = cur.fetchone()["id"]
    ref = f"allowance-{rid}"
    cur.execute("UPDATE allowance_requests SET ticket_ref=%s WHERE id=%s", (ref, rid))
    support.open_ticket(cur, ref, "allowance", f"Allowance request {amount:.2f} USD")
    emit(cur, "allowance.requested", {"amount_usd": amount, "reason": reason[:500], "request_id": rid}, actor=role)
    return {"id": rid}


def decide(cur, tenant, rid: int, approve: bool, note: str | None, role: str) -> dict | None:
    cur.execute("SELECT * FROM allowance_requests WHERE id=%s FOR UPDATE", (rid,))
    r = cur.fetchone()
    if not r or r["status"] != "pending":
        return None
    if approve:
        if role == r["requested_by"]:
            raise AllowanceError(403, "the requester cannot approve their own request")
        per, mon = limits(tenant)
        if float(r["amount_usd"]) > per or approved_this_month(cur) + float(r["amount_usd"]) > mon:
            raise AllowanceError(409, f"approvals are limited to ${mon:.2f} a month")
    old = cap(cur, tenant)
    cur.execute("UPDATE allowance_requests SET status=%s, note=%s, decided_at=now() WHERE id=%s", ("approved" if approve else "declined", note, rid))
    amount = float(r["amount_usd"])
    if approve:
        new = cap(cur, tenant)
        emit(cur, "allowance.approved", {"amount_usd": amount, "old_cap": old, "new_cap": new, "approved_by": role,
                                         "requested_by": r["requested_by"], "reason": (r["reason"] or "")[:200], "note": (note or "")[:200],
                                         "billing_line": billing_line(tenant)}, actor=role)
        if setting(cur, "budget_held", False) and month_spent(cur) < new:
            set_setting(cur, "budget_held", False)
    else:
        emit(cur, "allowance.declined", {"amount_usd": amount, "note": (note or "")[:30]}, actor=role)
    support.close_ticket(cur, r["ticket_ref"], "approved" if approve else f"declined: {note or ''}")
    return {"id": rid}
