"""Deterministic demo reset: truncate demo tables (keep extraction_cache, ai_calls), load seed, score preloaded files."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
from contextlib import nullcontext

from ats_core import criteria_lint, demo_pool, flow, handoff
from ats_core import guest as guestmod
from ats_core.config import Tenant, automated_ai, fixtures_dir, load_tenant
from ats_core.db import DB, J, set_setting
from ats_core.engine import Engine, provider_of
from ats_core.fixture_profiles import selected_profile
from ats_core.locks import recompute
from ats_core.pipeline.extract import NoAutomatedAI
from ats_core.telemetry import emit

log = logging.getLogger("ats.reset")
TRUNC = ("pods, jobs, candidates, runs, cv_documents, cv_lines, run_items, scores, submittals, shortlists, shortlist_items, "
         "guest_links, guest_answers, overrides, events, outbox, degraded_windows, support_tickets, allowance_requests, intake_items, integrity_reviews, second_pass, cv_files")  # the feed is fresh after a reset


def sync_rls_tiers(db: DB, tenant: Tenant):
    readers = tenant.rls.get("restricted_readers", ["fde", "admin"])
    with db.tx(None) as cur:
        cur.execute("DELETE FROM rls_tier_roles")
        for tier in tenant.rls.get("restricted_tiers", []):
            for r in readers:
                cur.execute("INSERT INTO rls_tier_roles VALUES (%s,%s) ON CONFLICT DO NOTHING", (tier, r))


def read_seed(tenant: Tenant) -> dict:
    p = fixtures_dir() / "seed" / f"{tenant.name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"pods": [], "jobs": []}


def profile_seed(seed: dict, profile: dict) -> dict:
    preloaded = profile["preloaded"]
    jobs_by_id = {job["id"]: job for job in seed["jobs"]}
    jobs = [{**jobs_by_id[job_id], "preloaded": files, "demo_batch": []} for job_id, files in preloaded.items()]
    pods = {job.get("pod_id") for job in jobs}
    files = {name for batch in preloaded.values() for name in batch}
    return {
        "jobs": jobs,
        "pods": [p for p in seed.get("pods", []) if p["id"] in pods],
        "candidates": [c for c in seed.get("candidates", []) if c["file"] in files],
    }


def cv_bytes(tenant: Tenant, name: str) -> bytes:
    return (fixtures_dir() / "cvs" / tenant.name / name).read_bytes()


def _purge_uploaded_assessments(cur, tenant: Tenant):
    """Destructive demo reset removes CV links. Retain replies only for known synthetic file bytes."""
    root = fixtures_dir()
    folders = [root / "cvs" / tenant.name, root / "legacy_pdf" / tenant.name]
    if tenant.get("showcase_pool"):
        folders.append(root / tenant["showcase_pool"] / "cvs")
    keep = [hashlib.sha256(p.read_bytes()).hexdigest() for folder in folders for p in folder.rglob("*")
            if p.is_file() and p.suffix.lower() in (".txt", ".docx", ".pdf")]
    cur.execute("DELETE FROM extraction_cache WHERE key NOT LIKE 'fixture:%%' AND key IN "
                "(SELECT a.cache_key FROM cv_assessment_cache a JOIN cv_documents d ON d.id=a.cv_id "
                "WHERE NOT (d.raw_sha256 = ANY(%s)))", (keep,))


def cache_path(tenant: Tenant):
    return fixtures_dir() / "ai_cache" / f"{tenant.name}.json"


def load_fixture_cache(engine: Engine, tenant: Tenant) -> int:
    """Put the recorded real-AI assess replies (scripts/build_fixture_cache.py) into the extraction cache. A key that no longer matches is just never read."""
    p = cache_path(tenant)
    if not p.exists():
        return 0
    data = json.loads(p.read_text(encoding="utf-8"))
    entries = data.get("entries", {})
    for k, v in entries.items():
        engine.cache.put_fixture(k, v)
    for k, reason in (data.get("unassessed") or {}).items():  # the model read the CV and could not assess it: replay that, not a stale miss
        if k not in entries:
            engine.cache.put_fixture(k, {"unassessed": reason})
    return len(entries)


def emit_stale(db: DB) -> int:
    """Preloaded rows that fell to rules because the fixture cache missed and automated AI is off. One warn event each."""
    with db.tx(None) as cur:
        cur.execute("SELECT DISTINCT d.id FROM cv_documents d WHERE d.extraction->>'screened_by'='rules_only' AND d.extraction->>'fallback_reason'='ai_off' ORDER BY d.id")
        ids = [r["id"] for r in cur.fetchall()]
        for i in ids:
            emit(cur, "fixture.cache_stale", {"cv_id": i})
    for i in ids:
        log.warning("Fixture AI cache is stale for cv-%s: rebuild it locally with scripts/build_fixture_cache.py", i)
    return len(ids)


def reset(db: DB, engine: Engine, tenant: Tenant, ports=None) -> dict:
    """Real providers never run on reset. A local mock may still simulate a fresh assessment."""
    enabled = demo_pool.enabled(tenant)
    with demo_pool.lock(db) if enabled else nullcontext():
        replay = not automated_ai() or engine.ai_mode != "mock" or provider_of(engine.ai) == "anthropic"
        out = _reset(db, engine, tenant, ports, NoAutomatedAI() if replay else None)
        if replay:
            out["stale"] = emit_stale(db)
        from ats_core.showcase import add_pool, upgrade_originals
        upgrade_originals(db, tenant)
        if expanded_pool(tenant):
            out["pool"] = add_pool(engine)
        if enabled and (package := demo_pool.saved(engine)) is not None:
            out["demo_pool"] = demo_pool.apply(engine, package)
        return out


def expanded_pool(tenant: Tenant) -> bool:
    return (os.environ.get("ATS_SHOWCASE_POOL") == "on"
            and os.environ.get("ATS_AUTH_MODE", "demo") == "demo"
            and selected_profile(tenant) is None
            and bool(tenant.get("showcase_pool")))


def _reset(db: DB, engine: Engine, tenant: Tenant, ports=None, ai=None) -> dict:
    seed = read_seed(tenant)
    profile = selected_profile(tenant)
    if profile is not None:
        seed = profile_seed(seed, profile)
    mail = getattr(ports, "mail", None)
    if mail is not None and hasattr(mail, "clear"):  # the mock mailbox is demo state too
        mail.clear()
    handoff.clear(ports)  # and what the mock payroll, ERP and HCM received from earlier hand-offs, locks off
    for n in getattr(ports, "loaded", None) or []:  # every mock's in-memory state (locks, clocks, approvals): a module-level clear()
        clear = getattr(sys.modules.get(f"adapters.{n}"), "clear", None)
        if callable(clear):
            clear()
    meta = {c["file"]: {k: v for k, v in c.items() if k != "file"} for c in seed.get("candidates", [])}
    for job in seed["jobs"]:
        for name in job.get("demo_batch", []):
            if name.endswith(".txt"):
                meta.setdefault(name, {})["demo_original"] = True
    with db.tx(None) as cur:
        _purge_uploaded_assessments(cur, tenant)
        cur.execute(f"TRUNCATE {TRUNC} RESTART IDENTITY CASCADE")
        cur.execute("UPDATE ai_calls SET run_id=NULL, cv_id=NULL")
        for k, v in (("ai_on", True), ("fault", None), ("kill_reason", None), ("budget_held", False), ("provider_hold", None), ("test_cap_usd", None), ("degraded", None), ("file_meta", meta),
                     ("seeded_guardrail_cases", sum(1 for c in seed.get("candidates", []) if c.get("guardrail")))):
            set_setting(cur, k, v)
        for p in seed.get("pods", []):
            cur.execute("INSERT INTO pods VALUES (%s,%s,%s)", (p["id"], p["name"], p["client_name"]))
        for j in seed.get("jobs", []):
            criteria_lint.assert_criteria(j["criteria"], j["id"])  # protected-attribute criteria never get seeded
            cur.execute(
                "INSERT INTO jobs(id,title,unit,pod_id,confidentiality,criteria,preloaded,demo_batch) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (j["id"], j["title"], j.get("unit"), j.get("pod_id"), j.get("confidentiality", "standard"), J(j["criteria"]),
                 J(j.get("preloaded", [])), J(j.get("demo_batch", []))))
    sync_rls_tiers(db, tenant)
    load_fixture_cache(engine, tenant)
    with db.tx() as cur:
        cur.execute("SELECT * FROM jobs ORDER BY id")
        jobs = cur.fetchall()
    rolloffs = ports.bench.list_rolloffs() if profile is None and ports is not None and ports.bench is not None else []
    rolloff_jobs = {b["file"]: b.get("jobs") for b in rolloffs}  # a roll-off may name the demands it shows in; none named = every standard demand

    def feeds(b: dict, job: dict) -> bool:
        return job["confidentiality"] == "standard" and (not b.get("jobs") or job["id"] in b["jobs"])

    for job in jobs:
        # a bench roll-off file listed in a standard job's preloads is ingested once, by the roll-off feed below (it carries the bench metadata)
        skip = {f for f, js in rolloff_jobs.items() if feeds({"jobs": js}, job)}
        files = [(f, cv_bytes(tenant, f), meta.get(f)) for f in job["preloaded"] if f not in skip]
        if files:
            rid = engine.create_run(job["id"], [f[0] for f in files], emit_upload=False)
            engine.run_sync(rid, job, files, ai=ai)
        if job["confidentiality"] == "standard":
            for b in (b for b in rolloffs if feeds(b, job)):
                m = {**{k: v for k, v in meta.get(b["file"], {}).items() if k == "display_name"}, "source_type": "internal_bench", "engineer_ref": b["external_id"], "rolloff_date": b["rolloff_date"],
                     "bench_rolloff_date": b["rolloff_date"], "skills": b.get("skills", [])}
                engine.ingest_cv(job, b["file"], cv_bytes(tenant, b["file"]), None, m, ai=ai)
    with db.tx(None) as cur:
        for s in seed.get("submittals", []):
            cur.execute("SELECT candidate_id FROM cv_documents WHERE filename=%s AND job_id=%s LIMIT 1", (s["file"], s["job_id"]))
            r = cur.fetchone()
            if not r:
                cur.execute("SELECT candidate_id FROM cv_documents WHERE filename=%s LIMIT 1", (s["file"],))
                r = cur.fetchone()
            if not r:
                log.warning("submittal file not ingested: %s", s["file"])
                continue
            cur.execute("INSERT INTO submittals(candidate_id, job_id, pod_id, status) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                        (r["candidate_id"], s["job_id"], s["pod_id"], s["status"]))
            recompute(cur, r["candidate_id"])
        apply_agency_ownership(cur, seed)
        n_desk = seed_desk(cur, tenant, seed)
        emit(cur, "demo.reset", {"jobs": len(jobs), "shortlists": n_desk})
    return {"ok": True, "jobs": len(jobs)}


def apply_agency_ownership(cur, seed: dict) -> None:
    """A seeded agency candidate may carry `agency_ownership_days`: days of agency ownership left at reset (ingest sets the tenant's full term)."""
    for c in seed.get("candidates", []):
        if c.get("agency_ownership_days") is not None:
            cur.execute("UPDATE candidates SET agency_ownership_expires_at = now() + make_interval(days => %s)"
                        " WHERE id IN (SELECT candidate_id FROM cv_documents WHERE filename=%s) AND source_type='external_agency'",
                        (int(c["agency_ownership_days"]), c["file"]))


def _desk_entries(cur, tenant: Tenant, seed: dict):
    """Both seed shapes as one list of (job, cv_ids, links, entry). `desk`: the job's top `n` clean rows, one link per tenant reviewer,
    answers by position for every reviewer in `answered_by` (default all). `shortlists`: the files named, in order, and explicit
    links [{audience, email, answers: [{pos, action, reason}]}]. Links are dicts {audience, email, answers: [(pos, action, reason)]}."""
    from ats_core import views

    reviewers = tenant.guest.get("reviewers") or [{"audience": None, "email": None}]
    for d in seed.get("desk") or []:
        job = views.get_job(cur, d["job_id"])
        if not job:
            log.warning("desk job not seeded: %s", d["job_id"])
            continue
        rows = views.ranked(cur, tenant, job, emit_event=False, include_bench=True)["rows"]
        ids = [r["cv_id"] for r in rows if not r.get("keyword_only") and not r.get("flags") and r.get("band") in ("A", "B", "C")][: d["n"]]
        by = d.get("answered_by")
        answers = [(n, a, d.get("reason", "") if n == len(ids) else "") for n, a in enumerate(d["answers"][: len(ids)], 1)]
        links = [{"audience": rc.get("audience"), "email": rc.get("email"), "answers": answers if by is None or rc.get("audience") in by else []}
                 for rc in reviewers]
        yield job, ids, links, d
    for sl in seed.get("shortlists") or []:
        job = views.get_job(cur, sl["job_id"])
        if not job:
            log.warning("seeded shortlist: unknown job %s", sl["job_id"])
            continue
        ids = []
        for f in sl["files"]:
            cur.execute("SELECT id FROM cv_documents WHERE job_id=%s AND filename=%s ORDER BY id LIMIT 1", (job["id"], f))
            r = cur.fetchone()
            if r:
                ids.append(r["id"])
            else:
                log.warning("seeded shortlist: %s not ranked in %s", f, job["id"])
        links = [{"audience": lk.get("audience"), "email": lk.get("email"),
                  "answers": [(a["pos"], a["action"], a.get("reason", "")) for a in lk.get("answers", [])]} for lk in sl.get("links", [])]
        yield job, ids, links, sl


def seed_desk(cur, tenant: Tenant, seed: dict) -> int:
    """The working desk a reset leaves, from seed `desk` (top rows) and/or seed `shortlists` (named files): one mechanism for both.
    Per entry: the people go on a shortlist, one link per reviewer (marked delivered, no mail queued), the submittals a send makes,
    answers recorded through the guest code path, and the first decided item optionally moved one step (`move_first_to`).
    No guest.link_sent event, so time-to-shortlist and time-to-decision ignore it; the events it does emit carry props.seed=true."""
    from ats_core import submittals as subs

    hours, blind = int(tenant.guest.get("default_hours", 72)), bool(tenant.guest.get("always_blind"))
    cur.execute("SELECT coalesce(max(id), 0) AS n FROM events")
    first_event = cur.fetchone()["n"]
    n = 0
    for job, ids, links_spec, d in list(_desk_entries(cur, tenant, seed)):
        if not ids:
            continue
        cur.execute("INSERT INTO shortlists(job_id) VALUES (%s) RETURNING id", (job["id"],))
        sid = cur.fetchone()["id"]
        for pos, cid in enumerate(ids, 1):
            cur.execute("INSERT INTO shortlist_items VALUES (%s,%s,%s)", (sid, cid, pos))
        links = [guestmod.new_link(cur, sid, hours, blind, [], lk["audience"], lk["email"]) for lk in links_spec]
        cur.execute("UPDATE guest_links SET delivered_at=now() WHERE shortlist_id=%s", (sid,))
        made = flow.submit_shortlist(cur, sid, job)
        refs = guestmod.cv_refs(cur, tenant, sid)
        for link, lk in zip(links, links_spec):
            for pos, action, reason in lk["answers"]:
                if not 1 <= pos <= len(ids):
                    continue
                ref = refs[ids[pos - 1]]
                guestmod.record_answer(cur, tenant, link, {"ref": ref, "action": action, "reason": reason})
                flow.after_answer(cur, tenant, link, ref)
        to = d.get("move_first_to")
        if to and made and subs.verdict(made[0]["status"], to) == "ok":
            cur.execute("UPDATE submittals SET status=%s WHERE id=%s", (to, made[0]["submittal_id"]))
            emit(cur, "submittal.moved", {"submittal_id": made[0]["submittal_id"], "candidate_id": made[0]["candidate_id"], "job_id": job["id"],
                                          "from": made[0]["status"], "to": to})
        n += 1
    cur.execute("UPDATE events SET props = props || '{\"seed\": true}'::jsonb WHERE id > %s", (first_event,))
    return n


def spent_usd(db: DB, tenant: Tenant) -> float:
    """Same number as /api/inspector/metrics budget.spent_usd (scripts/demo-reset.sh compares it before and after a reset)."""
    from ats_core import metrics

    with db.tx(None) as cur:
        return float(metrics.compute(cur, tenant)["budget"]["spent_usd"])


def main():
    import sys

    from ats_core.app import make_ai  # local import: app imports this module

    tenant = load_tenant()
    db = DB()
    db.migrate()
    if "--spend" in sys.argv:
        print(json.dumps({"spent_usd": spent_usd(db, tenant)}))
        return
    from ats_core.telemetry import events
    events.TENANT["name"] = tenant.name
    eng = Engine(tenant, db, make_ai(tenant), os.environ.get("ATS_AI", "mock"))
    from ats_core.ports import load_adapters
    print(json.dumps(reset(db, eng, tenant, load_adapters(tenant.adapters, {"tenant": tenant, "get_app": lambda: None}))))


if __name__ == "__main__":
    main()
