"""Deterministic demo reset: truncate demo tables (keep extraction_cache, ai_calls), load seed, score preloaded files."""
from __future__ import annotations

import json
import logging
import os

from ats_core import criteria_lint
from ats_core.config import Tenant, automated_ai, fixtures_dir, load_tenant
from ats_core.db import DB, J, set_setting
from ats_core.engine import Engine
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


def cv_bytes(tenant: Tenant, name: str) -> bytes:
    return (fixtures_dir() / "cvs" / tenant.name / name).read_bytes()


def cold_demo_batches(db: DB, engine: Engine, tenant: Tenant, seed: dict) -> int:
    """Make each job's demo batch cold again: drop its extraction-cache entries. Preloaded files stay cached, so reset costs ~$0."""
    keep, drop = set(), set()
    for j in seed.get("jobs", []):
        for names, bucket in ((j.get("preloaded", []), keep), (j.get("demo_batch", []), drop)):
            for f in names:
                try:
                    bucket.add(engine.extraction_key(f, cv_bytes(tenant, f), j["criteria"]))
                except FileNotFoundError:
                    log.warning("demo file missing: %s", f)
    return engine.cache.delete(sorted(drop - keep))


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
        engine.cache.put(k, v)
    for k, reason in (data.get("unassessed") or {}).items():  # the model read the CV and could not assess it: replay that, not a stale miss
        if k not in entries:
            engine.cache.put(k, {"unassessed": reason})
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
    """With ATS_AUTOMATED_AI=off the engine's AI client is swapped for one that refuses, so a reset can never spend: cache hit or rules only."""
    saved = engine.ai
    if not automated_ai():
        engine.ai = NoAutomatedAI()
    try:
        out = _reset(db, engine, tenant, ports)
        if not automated_ai():
            out["stale"] = emit_stale(db)
        return out
    finally:
        engine.ai = saved


def _reset(db: DB, engine: Engine, tenant: Tenant, ports=None) -> dict:
    seed = read_seed(tenant)
    mail = getattr(ports, "mail", None)
    if mail is not None and hasattr(mail, "clear"):  # the mock mailbox is demo state too
        mail.clear()
    meta = {c["file"]: {k: v for k, v in c.items() if k != "file"} for c in seed.get("candidates", [])}
    with db.tx(None) as cur:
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
    cold_demo_batches(db, engine, tenant, seed)
    with db.tx() as cur:
        cur.execute("SELECT * FROM jobs ORDER BY id")
        jobs = cur.fetchall()
    rolloffs = ports.bench.list_rolloffs() if ports is not None and ports.bench is not None else []
    rolloff_files = {b["file"] for b in rolloffs}
    for job in jobs:
        # a bench roll-off file listed in a standard job's preloads is ingested once, by the roll-off feed below (it carries the bench metadata)
        skip = rolloff_files if job["confidentiality"] == "standard" else set()
        files = [(f, cv_bytes(tenant, f), meta.get(f)) for f in job["preloaded"] if f not in skip]
        if files:
            rid = engine.create_run(job["id"], [f[0] for f in files], emit_upload=False)
            engine.run_sync(rid, job, files)
        if job["confidentiality"] == "standard":
            for b in rolloffs:
                m = {**{k: v for k, v in meta.get(b["file"], {}).items() if k == "display_name"}, "source_type": "internal_bench", "engineer_ref": b["external_id"], "rolloff_date": b["rolloff_date"],
                     "bench_rolloff_date": b["rolloff_date"], "skills": b.get("skills", [])}
                engine.ingest_cv(job, b["file"], cv_bytes(tenant, b["file"]), None, m)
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
        seed_desk(cur, tenant, seed)
        emit(cur, "demo.reset", {"jobs": len(jobs)})
    return {"ok": True, "jobs": len(jobs)}


def seed_desk(cur, tenant: Tenant, seed: dict) -> int:
    """The working desk a reset leaves (seed `desk`): per entry, the job's top `n` clean rows go on a shortlist, one link per tenant reviewer
    (marked delivered, no mail queued), answers recorded through the guest code path by `answered_by` (default: every reviewer), and the
    first decided item optionally moved one step. No guest.link_sent event, so time-to-shortlist and time-to-decision ignore it;
    the events it does emit carry props.seed=true."""
    from ats_core import flow, views
    from ats_core import guest as guestmod
    from ats_core import submittals as subs

    desk = seed.get("desk") or []
    reviewers = tenant.guest.get("reviewers") or [{"audience": None, "email": None}]
    hours, blind = int(tenant.guest.get("default_hours", 72)), bool(tenant.guest.get("always_blind"))
    cur.execute("SELECT coalesce(max(id), 0) AS n FROM events")
    first_event = cur.fetchone()["n"]
    for d in desk:
        job = views.get_job(cur, d["job_id"])
        if not job:
            log.warning("desk job not seeded: %s", d["job_id"])
            continue
        rows = views.ranked(cur, tenant, job, emit_event=False, include_bench=True)["rows"]
        ids = [r["cv_id"] for r in rows if not r.get("keyword_only") and not r.get("flags") and r.get("band") in ("A", "B", "C")][: d["n"]]
        cur.execute("INSERT INTO shortlists(job_id) VALUES (%s) RETURNING id", (job["id"],))
        sid = cur.fetchone()["id"]
        for pos, cid in enumerate(ids, 1):
            cur.execute("INSERT INTO shortlist_items VALUES (%s,%s,%s)", (sid, cid, pos))
        links = [guestmod.new_link(cur, sid, hours, blind, [], rc.get("audience"), rc.get("email")) for rc in reviewers]
        cur.execute("UPDATE guest_links SET delivered_at=now() WHERE shortlist_id=%s", (sid,))
        made = flow.submit_shortlist(cur, sid, job)
        refs = guestmod.cv_refs(cur, tenant, sid)
        by = d.get("answered_by")
        for link in links:
            if by is not None and link["audience"] not in by:
                continue
            for n, action in enumerate(d["answers"][: len(ids)], 1):
                ref = refs[ids[n - 1]]
                guestmod.record_answer(cur, tenant, link, {"ref": ref, "action": action, "reason": d.get("reason", "") if n == len(ids) else ""})
                flow.after_answer(cur, tenant, link, ref)
        to = d.get("move_first_to")
        if to and made and subs.verdict(made[0]["status"], to) == "ok":
            cur.execute("UPDATE submittals SET status=%s WHERE id=%s", (to, made[0]["submittal_id"]))
            emit(cur, "submittal.moved", {"submittal_id": made[0]["submittal_id"], "candidate_id": made[0]["candidate_id"], "job_id": job["id"],
                                          "from": made[0]["status"], "to": to})
    cur.execute("UPDATE events SET props = props || '{\"seed\": true}'::jsonb WHERE id > %s", (first_event,))
    return len(desk)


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
