"""The five metrics + cost per run + cached per-eval cost + ROI, computed from the events and ai_calls tables."""
from __future__ import annotations

from ats_core import allowance, degraded
from ats_core.db import setting


def _f(v):
    return None if v is None else round(float(v), 6)


def compute(cur, tenant) -> dict:
    cost = tenant.cost
    # time to shortlist: first job.created, cvs.uploaded or intake.pulled -> first later guest.link_sent, per job; mean over jobs
    cur.execute(
        """SELECT avg(extract(epoch FROM (l.ts - u.ts))) AS s FROM
           (SELECT props->>'job_id' AS j, min(ts) AS ts FROM events WHERE name IN ('job.created', 'cvs.uploaded', 'intake.pulled') GROUP BY 1) u
           JOIN (SELECT props->>'job_id' AS j, min(ts) AS ts FROM events WHERE name='guest.link_sent' GROUP BY 1) l
           ON l.j = u.j AND l.ts >= u.ts""")
    tts = cur.fetchone()["s"]
    # time to decision: the shortlist's first guest.link_sent -> decision.logged (every live reviewer answered), per person; mean
    cur.execute(
        """SELECT avg(extract(epoch FROM (d.ts - l.ts))) AS s FROM events d
           JOIN (SELECT props->>'shortlist_id' AS sl, min(ts) AS ts FROM events WHERE name='guest.link_sent' GROUP BY 1) l
           ON l.sl = d.props->>'shortlist_id' AND d.ts >= l.ts WHERE d.name='decision.logged'""")
    ttd = cur.fetchone()["s"]
    cur.execute("SELECT count(*) FILTER (WHERE cache_hit) AS h, count(*) AS n FROM ai_calls WHERE screened_by='ai'")
    r = cur.fetchone()
    hit = (r["h"] / r["n"]) if r["n"] else None
    cur.execute("SELECT props->>'cost_usd' AS c FROM events WHERE name='run.finished' ORDER BY id DESC LIMIT 1")
    r = cur.fetchone()
    cost_run = float(r["c"]) if r else None
    cur.execute("SELECT COALESCE(sum(cost_usd),0) AS c, count(*) AS n FROM ai_calls WHERE (screened_by='ai' OR cost_usd>0) AND NOT cache_hit"
                " AND screened_by IS DISTINCT FROM 'second_pass' AND screened_by IS DISTINCT FROM 'job_draft'")  # first pass only; the second check has its own tile
    r = cur.fetchone()
    cold_cv = (float(r["c"]) / r["n"]) if r["n"] else None
    cold_n = int(r["n"])
    cur.execute("SELECT count(*) AS n FROM events WHERE name='guest.link_sent'")
    shortlists = int(cur.fetchone()["n"])
    cur.execute("SELECT COALESCE(sum((props->>'n')::numeric),0) AS n FROM events WHERE name='list.filtered'")
    resorts = float(cur.fetchone()["n"])
    cur.execute("SELECT COALESCE(sum(cost_usd),0) AS c, count(*) AS n FROM ai_calls WHERE screened_by IS DISTINCT FROM 'second_pass' AND screened_by IS DISTINCT FROM 'job_draft'")
    r = cur.fetchone()
    evals = float(r["n"]) + resorts
    blended = (float(r["c"]) / evals) if evals else None
    # seeded guardrail cases = file_meta entries flagged guardrail:true in fixtures/seed (injection, PII-heavy, scanned).
    # A catch = that file shown a pii/injection guardrail, or triaged as needs_ocr.
    seeded_files = {f for f, m in (setting(cur, "file_meta", {}) or {}).items() if m.get("guardrail")}
    seeded = len(seeded_files) or (setting(cur, "seeded_guardrail_cases", 0) or 0)
    # events carry no filename (PII): join the event's cv to its document to read the seed flag
    cur.execute("""SELECT DISTINCT d.filename AS f FROM events e JOIN cv_documents d ON d.id = e.cv_id
                   WHERE (e.name='guardrail.shown' AND e.props->>'kind' IN ('pii','injection'))
                      OR (e.name='file.triaged' AND e.props->>'ingest'='needs_ocr')""")
    caught = len([r for r in cur.fetchall() if not seeded_files or r["f"] in seeded_files])
    gcr = (min(1.0, caught / seeded) if seeded else (1.0 if caught else None))
    cur.execute("SELECT count(*) FILTER (WHERE name='band.overridden') AS o, count(*) FILTER (WHERE name='cv.opened') AS c FROM events")
    r = cur.fetchone()
    ovr = (r["o"] / r["c"]) if r["c"] else None
    spent = allowance.month_spent(cur)
    # ROI: manual minutes avoided minus measured minutes, at the tenant cost rate
    cur.execute("SELECT count(*) AS n FROM scores")
    n_cv = cur.fetchone()["n"]
    cur.execute("SELECT count(DISTINCT props->>'ref') AS n FROM events WHERE name='guest.opened'")
    manual = n_cv * cost.get("manual_minutes_per_cv", 5)
    measured = float(tts or 0) / 60.0
    minutes = max(0.0, manual - measured)
    rate = cost.get("recruiter_cost_per_hour_usd", 15)
    return {
        "time_to_shortlist_s": _f(tts),
        "time_to_decision_s": _f(ttd),
        "cache_hit_rate": _f(hit),
        "cost_per_run_usd": _f(cost_run),
        "cost_per_cv_cold_usd": _f(cold_cv),
        "cost_per_eval_blended_usd": _f(blended),
        "cost_per_cv_measured_usd": _f(cost.get("measured_cold_per_cv_usd")),  # reference: measured on live, still true when this deployment only replays the cache
        "cold_calls": cold_n,
        "shortlists_sent": shortlists,
        "guardrail_catch_rate": _f(gcr),
        "guardrail_caught": min(caught, seeded) if seeded else caught,
        "guardrail_seeded": seeded,
        "override_rate": _f(ovr),
        "budget": {"spent_usd": round(spent, 6), "cap_usd": None if allowance.provider_only() else allowance.cap(cur, tenant)},
        "second_pass": second_pass_spend(cur, tenant),
        **real_spend(cur),
        **degraded.shares(cur),
        "roi": {"minutes_saved": round(minutes, 1), "usd_saved": round(minutes / 60 * rate, 2),
                "rate_usd_per_hour": rate, "assumption": bool(cost.get("manual_minutes_assumption") or cost.get("recruiter_cost_assumption")),
                "minutes_assumption": bool(cost.get("manual_minutes_assumption")), "rate_assumption": bool(cost.get("recruiter_cost_assumption")), "build_vs_buy": cost.get("build_vs_buy", {})},
    }


def second_pass_spend(cur, tenant) -> dict:
    """The second check's own cost tile, never mixed into first-pass cost: spend this month (it counts toward the allowance), calls, cache replays."""
    from ats_core.allowance import _MONTH_START, TZ

    cur.execute(f"""SELECT COALESCE(sum(cost_usd),0) AS c, count(*) FILTER (WHERE NOT cache_hit AND cost_usd>0) AS calls,
                    count(*) FILTER (WHERE cache_hit) AS cached, count(*) AS n FROM ai_calls WHERE screened_by='second_pass' AND ts >= {_MONTH_START}""",
                {"tz": TZ})
    r = cur.fetchone()
    sp = tenant.second_pass
    return {"enabled": sp["enabled"], "model": sp["model"], "spent_usd": round(float(r["c"]), 6), "calls": int(r["calls"]), "cached": int(r["cached"]),
            "cvs": int(r["n"]), "est_per_cv_usd": round(tenant.est_second_pass_per_cv(), 6)}


PURPOSES = ("first-pass scoring", "second check", "job draft", "pool ranking", "re-score", "other")


def real_spend(cur) -> dict:
    """What the AI provider actually billed: rows with billed = true (migration 117: provider 'anthropic' (or 'unrecorded', rows from
    before 117), not a cache hit, cost or tokens > 0). Mock calls, cache replays and keyword fallbacks are never in it. All time."""
    cur.execute("""SELECT COALESCE(sum(cost_usd),0) AS c, count(*) AS n, COALESCE(sum(tokens_in),0) AS ti, COALESCE(sum(tokens_out),0) AS tout
                   FROM ai_calls WHERE billed""")
    r = cur.fetchone()
    total, n = float(r["c"]), int(r["n"])
    cur.execute("SELECT COALESCE(purpose,'other') AS p, COALESCE(sum(cost_usd),0) AS c, count(*) AS n FROM ai_calls WHERE billed GROUP BY 1")
    by = {p: {"usd": 0.0, "calls": 0} for p in PURPOSES}
    for row in cur.fetchall():
        b = by.setdefault(row["p"], {"usd": 0.0, "calls": 0})
        b["usd"], b["calls"] = round(float(row["c"]), 6), int(row["n"])
    # rows written before migration 117 (client not stored), backfilled as billed: the part of the total that is not tagged by fact
    cur.execute("SELECT COALESCE(sum(cost_usd),0) AS c FROM ai_calls WHERE billed AND provider = 'unrecorded'")
    unrec = float(cur.fetchone()["c"])
    return {
        "real_cost_usd_total": round(total, 6),
        "billed_calls": n,
        "billed_tokens_in": int(r["ti"]),
        "billed_tokens_out": int(r["tout"]),
        "cost_per_billed_call_usd": _f(total / n) if n else None,
        "cost_by_purpose": by,
        "unrecorded_cost_usd": round(unrec, 6),
    }
