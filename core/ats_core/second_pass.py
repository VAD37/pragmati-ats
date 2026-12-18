"""Second check: a stronger model (tenant `second_pass`, Sonnet 5.5 at effort low, prompt assess_v2) re-reads chosen CVs.

Its score is its own: stored in `second_pass`, shown next to the first pass, never averaged with it, never used to rank.
It runs on every shortlisted CV (when `on_shortlist`) and on any CV a person asks for. On a node with ATS_AUTOMATED_AI=off it
replays saved replies on shortlist creation. A deployment can explicitly allow manual requests to fill a cache miss.
A refusal or an unsure reply goes through the existing capped keyword path (`ai_unassessed`); there is no fallback to another model.

The shortlist check joins both passes: a CV with a possible-manipulation finding that no person has cleared fails the shortlist.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from datetime import UTC, datetime

from ats_core import allowance, degraded, integrity
from ats_core.config import automated_ai
from ats_core.db import J, setting
from ats_core.engine import criteria_of
from ats_core.pipeline import MaskedDoc, assess, score
from ats_core.pipeline.assess import UNASSESSED, assessment_keys, cached_assessment
from ats_core.pipeline.extract import NoAutomatedAI, prompt_doc
from ats_core.run_budget import LIMIT_MICROUSD, screening_run
from ats_core.telemetry import emit

log = logging.getLogger("ats.second_pass")
STALE_PENDING_S = 900  # a pending row older than this belongs to a run that died: shown as unavailable, a new request may run it again
DISAGREE_POINTS = 15
UNAVAILABLE_LABEL = {
    "ai_off": "No saved second check was available.",
    "budget": "The AI spending limit was reached, so the second check did not run.",
    "ai_quota": "The AI provider's usage limit is reached, so the second check did not run.",
    "ai_error": "The AI provider returned an error, so the second check did not run.",
    "ai_timeout": "The AI provider did not answer in time, so the second check did not run.",
    "no_text": "No readable text, so there was nothing for the second check to read. A person reads this CV.",
}
NOT_RUN_LABEL = "The second check has not run on this CV."
KIND_SHORT = {  # the shortlist.check_failed sentence: "cv-24 shows possible manipulation (hidden instruction)"
    "prompt_injection": "hidden instruction", "hidden_text": "hidden text", "forged_reply": "forged screening answer", "keyword_block": "keyword block",
    "skills_only": "skills list only", "jd_echo": "job text copied", "years_inconsistent": "inflated years", "ai_unassessed": "AI could not assess it",
    "truncated": "only partly read",
}


def model_name(model: str | None) -> str:
    """'claude-sonnet-5-5' -> 'Sonnet' (the chip says "Sonnet 78 · B")."""
    m = str(model or "")
    for fam in ("fable", "opus", "sonnet", "haiku"):
        if fam in m:
            return fam.capitalize()
    return m or "AI"


def latest(cur, job_id: str) -> dict[int, dict]:
    """The newest second_pass row per CV of the job (RLS: only jobs the caller sees)."""
    return latest_many(cur, [job_id]).get(job_id, {})


def latest_many(cur, job_ids: list[str]) -> dict[str, dict[int, dict]]:
    """{job_id: latest(job_id)} in one query."""
    cur.execute("SELECT DISTINCT ON (job_id, cv_id) * FROM second_pass WHERE job_id = ANY(%s) ORDER BY job_id, cv_id, id DESC", (job_ids,))
    out: dict[str, dict[int, dict]] = {}
    for r in cur.fetchall():
        out.setdefault(r["job_id"], {})[r["cv_id"]] = r
    return out


def _stale(row: dict) -> bool:
    at = row.get("created_at")
    return bool(at) and (datetime.now(UTC) - at).total_seconds() > STALE_PENDING_S


def status_of(row: dict | None) -> str:
    if not row:
        return "none"
    if row["status"] == "pending" and _stale(row):
        return "unavailable"
    return row["status"]


def is_current(row: dict | None, sp: dict) -> bool:
    """A result (or a live run) from the configured model and prompt: a new request skips it."""
    return bool(row) and status_of(row) in ("done", "pending") and row["model"] == sp["model"] and row["prompt_version"] == sp["prompt"] and row["effort"] == sp["effort"]


def shape(row: dict | None, tenant, first_score, first_band, reviewed: dict | None = None) -> dict:
    """SecondPass: {status, model, label, score, band, delta, disagrees, reasons, integrity, cost_usd, cached, at, unavailable_reason?}.
    reasons = [{text, line_ids: ["p1.L4"]}]; integrity.reviewed is the CV's one review (it covers both passes)."""
    sp = tenant.second_pass
    st = status_of(row)
    out = {"status": st, "model": (row or {}).get("model") or sp["model"], "label": sp["label"], "score": None, "band": None, "delta": None,
           "disagrees": False, "reasons": [], "integrity": {"status": "clear", "findings": [], "reviewed": reviewed}, "cost_usd": 0.0, "cached": False,
           "at": None}
    out["model_name"] = model_name(out["model"])
    if row is None:
        return out
    out.update(cost_usd=float(row["cost_usd"] or 0), cached=bool(row["cached"]), at=row["created_at"].isoformat())
    if st == "unavailable":
        why = row["fallback_reason"] or "ai_error"
        out.update(unavailable_reason=why, unavailable_label=UNAVAILABLE_LABEL.get(why, UNAVAILABLE_LABEL["ai_error"]))
    elif st == "done":
        findings = list(row["findings"] or [])
        out.update(score=row["score"], band=row["band"], reasons=list(row["reasons"] or []),
                   integrity={"status": "flagged" if findings else "clear", "findings": findings, "reviewed": reviewed})
        if isinstance(first_score, (int, float)) and row["score"] is not None:
            out["delta"] = int(row["score"]) - int(first_score)
            out["disagrees"] = row["band"] != first_band or abs(out["delta"]) >= DISAGREE_POINTS
        if row["fallback_reason"]:
            out["fallback_reason"] = row["fallback_reason"]
    return out


def attach(cur, tenant, job_id: str, rows: list[dict], got: dict[int, dict] | None = None) -> None:
    """Add `second_pass` to ranked rows. Read only: the rows' scores and order are already final. `got`: latest(job_id), already read."""
    got = latest(cur, job_id) if got is None else got
    for r in rows:
        r["second_pass"] = shape(got.get(r["cv_id"]), tenant, r.get("score"), r.get("original_band") or r.get("band"))
        bind_review(r["integrity"], r["second_pass"], r["integrity"].get("reviewed"))


def _finding_key(finding: dict) -> tuple:
    return finding["kind"], finding["label"], tuple(sorted(finding.get("line_refs") or []))


def finding_keys(report: dict) -> frozenset[tuple]:
    return frozenset(_finding_key(f) for f in report.get("findings") or [])


def review_scope(keys: frozenset[tuple]) -> str | None:
    return hashlib.sha256(json.dumps(sorted(keys), ensure_ascii=False).encode()).hexdigest() if keys else None


def findings(first: dict, second: dict) -> list[tuple[dict, str]]:
    """Both sets of evidence, merging a repeated finding only when its label and citations match."""
    found = {}
    for source, report in (("first_pass", first), ("second_pass", second)):
        for finding in report.get("findings") or []:
            found.setdefault(_finding_key(finding), (finding, source))
    return list(found.values())


def bind_review(first: dict, second: dict, review: dict | None) -> None:
    """Expose the evidence revision and keep a clearance only while it covers that revision."""
    report = second["integrity"]
    scope = review_scope(finding_keys(first) | finding_keys(report))
    if scope:
        first["review_scope"] = scope
    current = None
    if review and (review["decision"] == "confirmed" or (scope and review.get("finding_scope") == scope)):
        current = {k: v for k, v in review.items() if k != "finding_scope"}
    first["reviewed"] = report["reviewed"] = current


# ---- the shortlist check -------------------------------------------------------------------------
def check(items: list[dict], tenant) -> dict:
    """{status: passed|pending|failed|unavailable, reasons: [{cv_id, display_name, kind, label, source, reviewed?}], n}. One reason per CV:
    several findings are joined into one label, `kind` and `source` are the first finding's.
    failed: an integrity finding (either pass) on a CV no person has cleared. pending: second checks still running.
    unavailable: some CVs could not get a second check. A `cleared` review covers the CV; `confirmed` keeps it failing until it is removed."""
    enabled = tenant.second_pass["enabled"]
    failed, pending, unchecked = [], [], []
    for it in items:
        integ = it.get("integrity") or {}
        decision = (integ.get("reviewed") or {}).get("decision")
        sp = it.get("second_pass") or {}
        base = {"cv_id": it["cv_id"], "display_name": it.get("display_name")}
        found = findings(integ, sp.get("integrity") or {})
        if found and decision != "cleared":
            label = "; ".join(dict.fromkeys(f["label"] for f, _ in found))
            failed.append({**base, "kind": found[0][0]["kind"], "label": label, "source": found[0][1], "reviewed": decision,
                           "kinds": list(dict.fromkeys(f["kind"] for f, _ in found))})
        if not enabled:
            continue
        st = sp.get("status", "none")
        if st == "pending":
            pending.append({**base, "kind": "pending", "label": "The second check is still running.", "source": "second_pass"})
        elif st in ("none", "unavailable"):
            unchecked.append({**base, "kind": sp.get("unavailable_reason") or "not_run", "label": sp.get("unavailable_label") or NOT_RUN_LABEL,
                              "source": "second_pass"})
    if failed:
        return {"status": "failed", "reasons": failed, "n": len({r["cv_id"] for r in failed})}
    if pending:
        return {"status": "pending", "reasons": pending, "n": len(pending)}
    if unchecked:
        return {"status": "unavailable", "reasons": unchecked, "n": len(unchecked)}
    return {"status": "passed", "reasons": [], "n": len(items)}


def shortlist_check(cur, tenant, sid: int) -> dict | None:
    from ats_core import views  # views imports this module

    cur.execute("SELECT job_id FROM shortlists WHERE id=%s", (sid,))
    sl = cur.fetchone()
    if not sl:
        return None
    cur.execute("SELECT cv_id FROM shortlist_items WHERE shortlist_id=%s ORDER BY position", (sid,))
    ids = [r["cv_id"] for r in cur.fetchall()]
    by = {r["cv_id"]: r for r in views.ranked(cur, tenant, views.get_job(cur, sl["job_id"]), emit_event=False, include_bench=True, cv_ids=ids)["rows"]}
    return check([by[i] for i in ids if i in by], tenant)


def emit_check(cur, tenant, sid: int, job_id: str, chk: dict, actor: str | None = None, **extra) -> None:
    """shortlist.check_failed (guard: when a shortlist's checks come in failed, and on every blocked send) or shortlist.check_passed (at send).
    Pending and unavailable say nothing here."""
    if chk["status"] == "failed":
        kinds = list(dict.fromkeys(k for r in chk["reasons"] for k in r.get("kinds") or [r["kind"]]))
        cvs = list(dict.fromkeys(r["cv_id"] for r in chk["reasons"]))
        emit(cur, "shortlist.check_failed", {"job_id": job_id, "shortlist_id": sid, "n": len(cvs), "kinds": kinds, "cv_id": cvs[0],
                                             "what": KIND_SHORT.get(kinds[0], "flagged for review"), **extra}, actor=actor)
    elif chk["status"] == "passed":
        emit(cur, "shortlist.check_passed", {"job_id": job_id, "shortlist_id": sid, "n": chk["n"], **extra}, actor=actor)


# ---- planning and estimates ----------------------------------------------------------------------
def plan(cur, engine, job: dict, cv_ids: list[int]) -> tuple[list[int], list[int]]:
    """(to run, already done): a CV with a current result or a live run from the same model and prompt is skipped."""
    got = latest(cur, job["id"])
    sp = engine.tenant.second_pass
    crit = criteria_of(job["criteria"])
    done = []
    for i in cv_ids:
        row = got.get(i)
        if is_current(row, sp):
            key = row.get("request_key")
            if key is None or key in check_keys(engine, _masked(cur, i)[0], crit):
                done.append(i)
    return [i for i in cv_ids if i not in done], done


def _masked(cur, cv_id: int):
    from ats_core import views

    cur.execute("SELECT parsed_meta, pii_counts, flags FROM cv_documents WHERE id=%s", (cv_id,))
    d = cur.fetchone()
    if not d:
        return None, None
    pm = d["parsed_meta"] or {}
    lines = views.lines_for(cur, [cv_id])[cv_id]
    m = MaskedDoc(lines=lines, counts=d["pii_counts"] or {}, needs_ocr=bool(pm.get("needs_ocr")) and not lines, pages=pm.get("pages", 1),
                  names=pm.get("names", []))
    return m, d


def provider_enabled(trigger: str) -> bool:
    return automated_ai() or (trigger == "manual" and os.environ.get("ATS_MANUAL_SECOND_AI", "").lower() == "on")


def check_keys(engine, masked: MaskedDoc, crit) -> tuple[str, ...]:
    if masked is None or masked.needs_ocr or not any(line.text.strip() for line in masked.lines):
        return ()
    return assessment_keys(masked, prompt_doc(masked), crit, engine.cache_context(second=True))


def estimate(cur, engine, job: dict, todo: list[int], trigger: str) -> dict:
    crit = criteria_of(job["criteria"])
    by_cv = {i: check_keys(engine, _masked(cur, i)[0], crit) for i in todo}
    ctx = engine.cache_context(second=True)
    flat = list({key for keys in by_cv.values() for key in keys})
    rows = engine.cache.get_many(flat, cur) if flat else {}
    cached = {i for i, keys in by_cv.items() if any(cached_assessment(rows.get(key), key, ctx) for key in keys)}
    cold = {keys[0] for i, keys in by_cv.items() if keys and i not in cached}
    can_spend = (provider_enabled(trigger) and engine.sp_ai is not None and setting(cur, "ai_on", True)
                 and not setting(cur, "provider_hold") and not setting(cur, "fault")
                 and (allowance.provider_only() or engine.spent(cur) < allowance.cap(cur, engine.tenant)))
    est = min(float("inf") if allowance.provider_only() else LIMIT_MICROUSD / 1_000_000, round(len(cold) * engine.tenant.est_second_pass_per_cv(), 4)) if can_spend else 0.0
    return {"n": len(todo), "cached": len(cached), "cached_cv_ids": [i for i in todo if i in cached],
            "cold": sum(bool(keys) and i not in cached for i, keys in by_cv.items()), "estimate_usd": est,
            "cache_only": not can_spend}


# ---- running ------------------------------------------------------------------------------------
def start(engine, job: dict, todo: list[int], role: str, trigger: str, shortlist_id: int | None, est: dict) -> int:
    """Create the run and its pending rows (so a shortlist shows `pending` at once) and emit second_pass.started."""
    sp = engine.tenant.second_pass
    rid = engine.create_run(job["id"], [f"cv-{i}" for i in todo], role, emit_upload=False)
    crit = criteria_of(job["criteria"])
    with engine.db.tx(role) as cur:
        cur.execute("UPDATE runs SET kind='second_pass' WHERE id=%s", (rid,))
        for i in todo:
            keys = check_keys(engine, _masked(cur, i)[0], crit)
            cur.execute("INSERT INTO second_pass(job_id, cv_id, status, model, prompt_version, effort, run_id, request_key)"
                        " VALUES (%s,%s,'pending',%s,%s,%s,%s,%s)",
                        (job["id"], i, sp["model"], sp["prompt"], sp["effort"], rid, keys[0] if keys else None))
        emit(cur, "second_pass.started", {"job_id": job["id"], "run_id": rid, "n": len(todo), "model": sp["model"], "estimate_usd": est["estimate_usd"],
                                          "cached": est["cached"], "trigger": trigger, **({"shortlist_id": shortlist_id} if shortlist_id else {})}, actor=role)
    return rid


def run(engine, job: dict, todo: list[int], run_id: int, trigger: str, shortlist_id: int | None = None,
        actor: str | None = None, *, replay_only: bool = False) -> dict:
    """Settle each request against the run's budget before reserving the next one."""
    ai = engine.sp_ai if not replay_only and provider_enabled(trigger) and engine.sp_ai is not None else NoAutomatedAI()
    with engine.db.tx() as cur:  # no run.started: that event and run.finished describe first-pass scoring runs
        cur.execute("UPDATE runs SET status='running' WHERE id=%s", (run_id,))
    for i in todo:
        _one_safe(engine, job, i, run_id, ai)
    return finish(engine, job, run_id, trigger, shortlist_id, actor)


def _one_safe(engine, job, cv_id, run_id, ai):
    try:
        with engine.cache.hold_cv(cv_id):
            one(engine, job, cv_id, run_id, ai)
    except Exception:  # one CV never stops the run; it shows as unavailable
        log.exception("second check failed for cv-%s", cv_id)
        sp = engine.tenant.second_pass
        with engine.db.tx() as cur:
            cur.execute("INSERT INTO second_pass(job_id, cv_id, status, model, prompt_version, effort, fallback_reason, run_id)"
                        " VALUES (%s,%s,'unavailable',%s,%s,%s,'ai_error',%s)", (job["id"], cv_id, sp["model"], sp["prompt"], sp["effort"], run_id))
            cur.execute("UPDATE run_items SET stage='failed', ingest='failed' WHERE run_id=%s AND filename=%s", (run_id, f"cv-{cv_id}"))
            cur.execute("UPDATE runs SET done=done+1 WHERE id=%s", (run_id,))


def one(engine, job: dict, cv_id: int, run_id: int, ai) -> dict:
    """Read the stored masked lines, assess with the second model, score with sort_by=fit, run the integrity detectors on its flags.
    The first pass (scores, cv_documents.extraction) is never touched."""
    sp = engine.tenant.second_pass
    crit = criteria_of(job["criteria"])
    with engine.db.tx() as cur:
        masked, d = _masked(cur, cv_id)
    pm = d["parsed_meta"] or {}
    flags = list(d["flags"] or [])
    ctx = engine.make_ctx(ai=ai, second=True)
    t0 = time.monotonic()
    with screening_run(engine.db, run_id, tenant=engine.tenant):
        ex = assess(masked, crit, ctx)
    latency = getattr(ex, "latency_ms", 0) or int((time.monotonic() - t0) * 1000)
    row = {"status": "done", "score": None, "band": None, "reasons": [], "findings": [], "fallback_reason": ex.fallback_reason}
    if ex.screened_by == "needs_person":
        row.update(status="unavailable", fallback_reason="no_text")
    elif ex.screened_by == "rules_only" and ex.fallback_reason not in UNASSESSED:
        row["status"] = "unavailable"  # no AI result (ai_off, budget, ai_quota, ai_timeout, ai_error): nothing to show, never keyword rules
    else:
        doc_flags = [*flags, *(["hidden_text"] if pm.get("hidden_spans") else [])]
        sc = score(ex, crit, masked.lines, sort_by="fit", doc_flags=doc_flags)
        integ = integrity.report(pm.get("integrity_scan"), sc, masked.lines, crit, flags, strict_kb=True)
        row.update(score=sc.score, band=sc.band, findings=integ["findings"], reasons=_reasons(sc))
    cost = 0.0 if ex.cache_hit else float(ex.cost_usd or 0)
    keys = check_keys(engine, masked, crit)
    with engine.db.tx() as cur:
        engine.cache.link(cur, cv_id, ex.cache_key)
        cur.execute("INSERT INTO second_pass(job_id, cv_id, status, model, prompt_version, effort, score, band, reasons, findings, fallback_reason,"
                    " cost_usd, cached, run_id, request_key) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (job["id"], cv_id, row["status"], sp["model"], sp["prompt"], sp["effort"], row["score"], row["band"], J(row["reasons"]),
                     J(row["findings"]), row["fallback_reason"], cost, ex.cache_hit, run_id, keys[0] if keys else None))
        # the allowance counts this spend (ai_calls); screened_by marks it so first-pass metrics leave it out
        cur.execute("INSERT INTO ai_calls(run_id, job_id, cv_id, model, tokens_in, tokens_out, cost_usd, cache_hit, latency_ms, screened_by, fallback_reason,"
                    " provider) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'second_pass',%s,%s)",
                    (run_id, job["id"], cv_id, ex.model or (sp["model"] if ex.cache_hit else None), 0 if ex.cache_hit else ex.tokens_in,
                     0 if ex.cache_hit else ex.tokens_out, cost, ex.cache_hit, latency, ex.fallback_reason, getattr(ai, "provider", None)))
        cur.execute("UPDATE run_items SET cv_id=%s, stage=%s, ingest='complete' WHERE run_id=%s AND filename=%s",
                    (cv_id, "scored" if row["status"] == "done" else "failed", run_id, f"cv-{cv_id}"))
        cur.execute("UPDATE runs SET done=done+1 WHERE id=%s", (run_id,))
        if ex.fallback_reason == "ai_quota":
            degraded.open_provider(cur)
    return row


def _reasons(sc) -> list[dict]:
    """The second model's own words and the evidence behind them, as line chips ("p1 L12")."""
    out = []
    if sc.fit is not None:
        out.append({"kind": "fit", "text": sc.fit_reason or "Fit judged as a whole", "line_ids": [e["line_id"] for e in sc.fit_evidence]})
    for m in sc.must_haves:
        out.append({"kind": "must_have", "text": f"{m.get('text', '')}: {str(m.get('verdict', '')).replace('_', ' ')}",
                    "verdict": m.get("verdict"), "line_ids": list(m.get("line_ids", []))})
    out.append({"kind": "summary", "text": sc.reason, "line_ids": []})
    return out


def finish(engine, job: dict, run_id: int, trigger: str, shortlist_id: int | None, actor: str | None) -> dict:
    from ats_core import views

    tenant = engine.tenant
    with engine.db.tx() as cur:
        cur.execute("SELECT DISTINCT ON (cv_id) cv_id, status, findings, cached, cost_usd FROM second_pass WHERE run_id=%s AND status<>'pending'"
                    " ORDER BY cv_id, id DESC", (run_id,))
        rows = cur.fetchall()
        cost = round(sum(float(r["cost_usd"] or 0) for r in rows), 6)
        ids = {r["cv_id"] for r in rows}
        ranked = [r for r in views.ranked(cur, tenant, job, emit_event=False, include_bench=True, cv_ids=sorted(ids))["rows"] if r["cv_id"] in ids]
        out = {"n": len(rows), "cached": sum(1 for r in rows if r["cached"]), "cost_usd": cost,
               "disagreements": sum(1 for r in ranked if r["second_pass"]["disagrees"]),
               "flagged": sum(1 for r in rows if r["status"] == "done" and r["findings"]),
               "unavailable": sum(1 for r in rows if r["status"] == "unavailable")}
        cur.execute("UPDATE runs SET status='done', cost_usd=%s, finished_at=now() WHERE id=%s", (cost, run_id))
        emit(cur, "second_pass.finished", {"job_id": job["id"], "run_id": run_id, "model": tenant.second_pass["model"], "trigger": trigger, **out,
                                           **({"shortlist_id": shortlist_id} if shortlist_id else {})}, actor=actor)
        if shortlist_id:  # a shortlist that fails once its checks are in says so at once; a pass is recorded when it is sent
            chk = shortlist_check(cur, tenant, shortlist_id)
            if chk and chk["status"] == "failed":
                emit_check(cur, tenant, shortlist_id, job["id"], chk, actor=actor)
    return out
