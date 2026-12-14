"""Degraded mode (docs/ux/degraded.md): windows are the persistent state; settings hold the provider hold and the kill switch.
Cause priority: kill_switch > provider_limit > tenant_budget > slow_ai."""
from __future__ import annotations

from ats_core import support
from ats_core.db import set_setting, setting
from ats_core.telemetry import emit

PRIORITY = ["kill_switch", "provider_limit", "tenant_budget", "slow_ai"]
REASONS = {"kill_switch": ("ai_off",), "provider_limit": ("ai_quota",), "tenant_budget": ("budget",), "slow_ai": ("ai_timeout", "ai_error")}
SLOW_N, SLOW_WINDOW_S = 3, 120
PROBE_EVERY_S = 300
LOCK_KEY = 7461002


def _lock(cur):
    cur.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))


def open_window(cur, cause: str, actor: str | None = None, reason: str | None = None, ticket_ref: str | None = None) -> tuple[int, bool]:
    cur.execute("SELECT id FROM degraded_windows WHERE cause=%s AND ended_at IS NULL", (cause,))
    r = cur.fetchone()
    if r:
        return r["id"], False
    cur.execute("INSERT INTO degraded_windows(cause, actor, reason, ticket_ref) VALUES (%s,%s,%s,%s) RETURNING id", (cause, actor, reason, ticket_ref))
    return cur.fetchone()["id"], True


def _affected(cur, cause: str, window_id: int) -> int:
    """Keyword-scored CVs since the previous window of this cause ended (a CV in flight when the window opened still counts)."""
    cur.execute("SELECT count(*) AS n FROM ai_calls WHERE screened_by='rules_only' AND fallback_reason = ANY(%s)"
                " AND ts >= COALESCE((SELECT max(ended_at) FROM degraded_windows WHERE cause=%s AND id<%s AND ended_at IS NOT NULL), 'epoch'::timestamptz)",
                (list(REASONS[cause]), cause, window_id))
    return cur.fetchone()["n"]


def close_window(cur, cause: str) -> dict | None:
    cur.execute("SELECT id, started_at, ticket_ref FROM degraded_windows WHERE cause=%s AND ended_at IS NULL", (cause,))
    w = cur.fetchone()
    if not w:
        return None
    n = _affected(cur, cause, w["id"])
    cur.execute("UPDATE degraded_windows SET ended_at=now(), cvs_affected=%s WHERE id=%s RETURNING extract(epoch FROM (ended_at-started_at)) AS s", (n, w["id"]))
    return {"id": w["id"], "cvs": n, "seconds": float(cur.fetchone()["s"]), "ticket_ref": w["ticket_ref"]}


def open_provider(cur, actor: str | None = None, reason: str = "provider_limit") -> bool:
    """First provider-limit error (or injected fault): hold, one incident, one ticket. Safe to call from every thread; True only for the first."""
    _lock(cur)
    if setting(cur, "provider_hold"):
        return False
    wid, _ = open_window(cur, "provider_limit", actor, reason, ticket_ref="incident-pending")
    ref = f"incident-{wid}"
    cur.execute("UPDATE degraded_windows SET ticket_ref=%s WHERE id=%s", (ref, wid))
    set_setting(cur, "provider_hold", {"since": _now(cur), "window_id": wid, "ref": ref, "probe_at": None})
    emit(cur, "ai.quota", {"cost_usd": 0})
    emit(cur, "incident.opened", {"window_id": wid}, actor=actor)
    support.open_ticket(cur, ref, "provider_limit", "AI provider usage limit reached", wid)
    return True


def resolve_provider(cur, actor: str | None = None) -> dict | None:
    _lock(cur)
    hold = setting(cur, "provider_hold")
    if not hold:
        return None
    w = close_window(cur, "provider_limit")
    set_setting(cur, "provider_hold", None)
    if w:
        emit(cur, "incident.resolved", {"window_id": w["id"], "duration_s": w["seconds"], "n": w["cvs"]}, actor=actor)
        support.close_ticket(cur, w["ticket_ref"], "AI answering again")
    return w


def probe_due(cur) -> bool:
    hold = setting(cur, "provider_hold")
    if not hold or not setting(cur, "ai_on", True):
        return False
    cur.execute("SELECT %s::text IS NULL OR now() - %s::timestamptz >= make_interval(secs => %s) AS due", (hold.get("probe_at"), hold.get("probe_at"), PROBE_EVERY_S))
    return bool(cur.fetchone()["due"])


def mark_probe(cur) -> None:
    hold = setting(cur, "provider_hold")
    if hold:
        set_setting(cur, "provider_hold", {**hold, "probe_at": _now(cur)})


def _now(cur) -> str:
    cur.execute("SELECT now()::text AS t")
    return cur.fetchone()["t"]


def sync(cur, tenant_cap_hit: bool | None = None) -> dict | None:
    """Make windows match the holds, then return current(). Cheap; called by health, make_ctx, controls."""
    kill = not setting(cur, "ai_on", True)
    if kill:
        open_window(cur, "kill_switch", None, setting(cur, "kill_reason"))
    else:
        close_window(cur, "kill_switch")
    if setting(cur, "budget_held", False):
        open_window(cur, "tenant_budget")
    else:
        close_window(cur, "tenant_budget")
    cur.execute("SELECT count(*) AS n FROM ai_calls WHERE ts > now() - make_interval(secs => %s) AND fallback_reason = ANY(%s)", (SLOW_WINDOW_S, list(REASONS["slow_ai"])))
    if cur.fetchone()["n"] >= SLOW_N:
        open_window(cur, "slow_ai")
    else:
        close_window(cur, "slow_ai")
    cur_state = current(cur)
    set_setting(cur, "degraded", cur_state)
    return cur_state


def current(cur) -> dict | None:
    cur.execute("SELECT cause, started_at, ticket_ref FROM degraded_windows WHERE ended_at IS NULL")
    open_ = {r["cause"]: r for r in cur.fetchall()}
    for cause in PRIORITY:
        w = open_.get(cause)
        if w:
            ref = w["ticket_ref"]
            if cause == "tenant_budget":
                cur.execute("SELECT ticket_ref FROM allowance_requests WHERE status='pending' ORDER BY id DESC LIMIT 1")
                r = cur.fetchone()
                ref = r["ticket_ref"] if r else None
            return {"cause": cause, "since": w["started_at"].isoformat(), "ticket": support.view(cur, ref), "message_key": f"degraded.{cause}"}
    return None


def windows(cur) -> list[dict]:
    cur.execute("SELECT id, cause, started_at, ended_at, ticket_ref, cvs_affected, actor, reason,"
                " extract(epoch FROM (COALESCE(ended_at, now()) - started_at)) AS s FROM degraded_windows ORDER BY id DESC LIMIT 100")
    out = []
    for w in cur.fetchall():
        n = w["cvs_affected"]
        if w["ended_at"] is None:
            n = _affected(cur, w["cause"], w["id"])
        out.append({"id": w["id"], "cause": w["cause"], "started_at": w["started_at"].isoformat(), "ended_at": w["ended_at"].isoformat() if w["ended_at"] else None,
                    "ticket": support.view(cur, w["ticket_ref"]), "cvs_affected": n, "actor": w["actor"], "reason": w["reason"], "minutes": round(float(w["s"]) / 60, 1)})
    return out


def shares(cur) -> dict:
    cur.execute("SELECT COALESCE(sum(extract(epoch FROM (COALESCE(ended_at, now()) - started_at))),0) AS s FROM degraded_windows")
    mins = float(cur.fetchone()["s"]) / 60
    cur.execute("SELECT count(*) FILTER (WHERE screened_by='rules_only') AS k, count(*) FILTER (WHERE screened_by IN ('ai','rules_only')) AS n FROM ai_calls")
    r = cur.fetchone()
    fb = (r["k"] / r["n"]) if r["n"] else None
    cur.execute("SELECT COALESCE(sum((props->>'keyword_only_count')::numeric),0) AS k, COALESCE(sum((props->>'n_items')::numeric),0) AS n FROM events WHERE name='guest.link_sent'")
    r = cur.fetchone()
    ks = float(r["k"]) / float(r["n"]) if r["n"] else None
    return {"degraded_minutes": round(mins, 1), "fallback_share": None if fb is None else round(fb, 4), "keyword_sent_share": None if ks is None else round(ks, 4)}


def incidents(cur) -> list[dict]:
    cur.execute("SELECT ref FROM support_tickets ORDER BY created_at DESC LIMIT 50")
    out = []
    for r in cur.fetchall():
        cur.execute("SELECT * FROM support_tickets WHERE ref=%s", (r["ref"],))
        t = cur.fetchone()
        out.append({"ref": t["ref"], "kind": t["kind"], "id": t["ticket_id"], "status": t["status"], "opened_at": t["created_at"].isoformat(),
                    "received_at": t["received_at"].isoformat() if t["received_at"] else None, "target_minutes": t["target_minutes"], "notes": t["notes"]})
    return out
