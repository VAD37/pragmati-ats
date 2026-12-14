"""The five metrics + cost per run + cached per-eval cost + ROI, computed from the events and ai_calls tables."""
from __future__ import annotations

from ats_core.db import setting


def _f(v):
    return None if v is None else round(float(v), 6)


def compute(cur, tenant) -> dict:
    # time to shortlist: first cvs.uploaded -> first later guest.link_sent, per job; mean over jobs
    cur.execute(
        """SELECT avg(extract(epoch FROM (l.ts - u.ts))) AS s FROM
           (SELECT props->>'job_id' AS j, min(ts) AS ts FROM events WHERE name='cvs.uploaded' GROUP BY 1) u
           JOIN (SELECT props->>'job_id' AS j, min(ts) AS ts FROM events WHERE name='guest.link_sent' GROUP BY 1) l
           ON l.j = u.j AND l.ts >= u.ts""")
    tts = cur.fetchone()["s"]
    cur.execute("SELECT count(*) FILTER (WHERE cache_hit) AS h, count(*) AS n FROM ai_calls WHERE screened_by='ai'")
    r = cur.fetchone()
    hit = (r["h"] / r["n"]) if r["n"] else None
    cur.execute("SELECT props->>'cost_usd' AS c FROM events WHERE name='run.finished' ORDER BY id DESC LIMIT 1")
    r = cur.fetchone()
    cost_run = float(r["c"]) if r else None
    cur.execute("SELECT COALESCE(sum(cost_usd),0) AS c, count(*) AS n FROM ai_calls WHERE screened_by='ai' AND NOT cache_hit")
    r = cur.fetchone()
    cold_cv = (float(r["c"]) / r["n"]) if r["n"] else None
    cur.execute("SELECT COALESCE(sum((props->>'n')::numeric),0) AS n FROM events WHERE name='list.filtered'")
    resorts = float(cur.fetchone()["n"])
    cur.execute("SELECT COALESCE(sum(cost_usd),0) AS c, count(*) AS n FROM ai_calls")
    r = cur.fetchone()
    evals = float(r["n"]) + resorts
    blended = (float(r["c"]) / evals) if evals else None
    cur.execute("SELECT count(DISTINCT props->>'cv_id') AS n FROM events WHERE name='guardrail.shown' AND props->>'kind' IN ('pii','injection')")
    caught = cur.fetchone()["n"]
    seeded = setting(cur, "seeded_guardrail_cases", 0) or 0
    gcr = (min(1.0, caught / seeded) if seeded else (1.0 if caught else None))
    cur.execute("SELECT count(*) FILTER (WHERE name='band.overridden') AS o, count(*) FILTER (WHERE name='cv.opened') AS c FROM events")
    r = cur.fetchone()
    ovr = (r["o"] / r["c"]) if r["c"] else None
    cur.execute("SELECT COALESCE(sum(cost_usd),0) AS s FROM ai_calls")
    spent = float(cur.fetchone()["s"])
    # ROI: manual minutes avoided minus measured minutes, at the tenant cost rate
    cur.execute("SELECT count(*) AS n FROM scores")
    n_cv = cur.fetchone()["n"]
    cur.execute("SELECT count(DISTINCT props->>'ref') AS n FROM events WHERE name='guest.opened'")
    cost = tenant.cost
    manual = n_cv * cost.get("manual_minutes_per_cv", 5)
    measured = (tts or 0) / 60.0
    minutes = max(0.0, manual - measured)
    rate = cost.get("recruiter_cost_per_hour_usd", 15)
    return {
        "time_to_shortlist_s": _f(tts),
        "cache_hit_rate": _f(hit),
        "cost_per_run_usd": _f(cost_run),
        "cost_per_cv_cold_usd": _f(cold_cv),
        "cost_per_eval_blended_usd": _f(blended),
        "guardrail_catch_rate": _f(gcr),
        "override_rate": _f(ovr),
        "budget": {"spent_usd": round(spent, 6), "cap_usd": tenant.budget_usd},
        "roi": {"minutes_saved": round(minutes, 1), "usd_saved": round(minutes / 60 * rate, 2),
                "rate_usd_per_hour": rate, "assumption": bool(cost.get("manual_minutes_assumption") or cost.get("recruiter_cost_assumption")),
                "minutes_assumption": bool(cost.get("manual_minutes_assumption")), "rate_assumption": bool(cost.get("recruiter_cost_assumption")), "build_vs_buy": cost.get("build_vs_buy", {})},
    }
