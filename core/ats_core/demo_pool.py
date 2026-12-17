"""Install an approved anonymized demo package from stdin, or verify with --verify."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import sys
from contextlib import contextmanager

import psycopg

from ats_core import criteria_lint, files
from ats_core.config import load_tenant
from ats_core.db import DB, J
from ats_core.engine import Engine, criteria_of
from ats_core.fixture_profiles import selected_profile
from ats_core.pipeline.assess import MIN_CONFIDENCE, UNASSESSED, _validate, assess_key, assessment_keys
from ats_core.pipeline.extract import NoAutomatedAI, prompt_doc
from ats_core.pipeline.parse import MAX_BYTES

SOURCE = "djinni_demo"
MAX_PACKAGE = 96 * 1024 * 1024


def enabled(tenant) -> bool:
    return os.environ.get("ATS_AUTH_MODE", "demo") == "demo" and selected_profile(tenant) is None


@contextmanager
def lock(db: DB):
    # Session lock on a separate connection. Every ingestion commits independently.
    with psycopg.connect(db.url, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(hashtext('ats-private-demo-pool'))")
        yield


def saved(engine: Engine) -> dict | None:
    with engine.db.tx(None) as cur:
        cur.execute("SELECT package FROM ats_private.demo_pool WHERE tenant=%s", (engine.tenant.name,))
        row = cur.fetchone()
    return row["package"] if row else None


def approved_jobs(engine: Engine, package: dict) -> dict:
    from ats_core.reset import read_seed

    jobs = {j["id"]: j for j in read_seed(engine.tenant)["jobs"]}
    default_pod = next((j["pod_id"] for j in jobs.values() if j.get("pod_id")), None)
    for job in package["jobs"]:
        job_id = job["id"]
        crit = criteria_of(job["criteria"])
        if (job_id in jobs or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}", job_id)
                or not job["title"].strip() or not job["unit"].strip()
                or not isinstance(crit.title, str) or not crit.title.strip()
                or not isinstance(crit.role_family, str) or not crit.role_family.strip()
                or not isinstance(crit.required_years, (int, float)) or not 0 <= crit.required_years <= 80
                or not isinstance(crit.must_haves, list) or not isinstance(crit.nice_to_haves, list)
                or not isinstance(crit.skills, list) or not all(isinstance(s, str) for s in crit.skills)
                or not all(isinstance(item, dict) and isinstance(item.get("text"), str)
                           and isinstance(item.get("keywords"), list)
                           and all(isinstance(k, str) for k in item["keywords"])
                           for item in [*crit.must_haves, *crit.nice_to_haves])):
            raise ValueError("Invalid package job")
        criteria_lint.assert_criteria(job["criteria"], job_id)
        jobs[job_id] = {**job, "pod_id": default_pod}
    return jobs


def pdf_bytes(person: dict) -> bytes:
    return base64.b64decode(person["pdf"], validate=True)


def validate(engine: Engine, package: dict) -> dict:
    """Validate before persisting. Preserve the exact criteria and canonical cache replies."""
    if (not isinstance(package, dict) or type(package.get("version")) is not int or package["version"] != 1
            or package.get("tenant") != engine.tenant.name or not isinstance(package.get("jobs"), list)
            or not isinstance(package.get("candidates"), list) or not package["candidates"]):
        raise ValueError("Invalid package version, deployment or empty candidates")
    jobs = approved_jobs(engine, package)
    seen, replies, candidates = set(), {}, []
    context = engine.cache_context(ai=NoAutomatedAI())
    for person in package["candidates"]:
        job_id, name, alias = person["job_id"], person["filename"], person["display_name"]
        data = pdf_bytes(person)
        if (not re.fullmatch(r"[^/\\\x00-\x1f\x7f]{1,200}\.pdf", name, re.IGNORECASE)
                or not isinstance(alias, str) or not re.fullmatch(r"[^\x00-\x1f\x7f]{1,120}", alias)
                or not alias.strip() or not 0 < len(data) <= MAX_BYTES or files.sniff_mime(name, data) != "application/pdf"):
            raise ValueError("Invalid package PDF or alias")
        pair = (job_id, hashlib.sha256(data).hexdigest())
        if pair in seen:
            raise ValueError("Repeated PDF for a package job")
        seen.add(pair)
        crit = criteria_of(jobs[job_id]["criteria"])
        masked = engine._preview_doc(name, data)
        key = assess_key(masked, crit, engine.tenant.model, engine.tenant.prompt)
        result = person["result"]
        if key != person["key"] and (person["key"] is not None or result is not None):
            raise ValueError("Package assessment key does not match the PDF and job")
        if result is not None:
            sent = prompt_doc(masked)
            fixture_key = engine.cache.fixture_key(key)
            if masked.needs_ocr or fixture_key not in assessment_keys(masked, sent, crit, context):
                raise ValueError("Package assessment cannot replay under the current configuration")
            result = validated_result(result, {line.id for line in sent.lines}, crit, context)
            if replies.setdefault(key, result) != result:
                raise ValueError("Conflicting cached replies in the package")
        candidates.append({"job_id": job_id, "filename": name, "display_name": alias, "pdf": person["pdf"],
                           "raw_sha256": pair[1], "key": key, "result": result})
    return {"version": 1, "tenant": package["tenant"],
            "jobs": [{k: job[k] for k in ("id", "title", "unit", "criteria")} for job in package["jobs"]],
            "candidates": candidates}


def validated_result(value: dict, ids: set[str], crit, context) -> dict:
    if isinstance(value, dict) and set(value) == {"unassessed"} and value["unassessed"] in UNASSESSED and context.max_tokens == 3000:
        return value
    clean = _validate(value, ids, crit)
    if (clean is None or clean["confidence"] < MIN_CONFIDENCE or value.get("model") != context.model
            or type(value.get("tokens_out")) is not int or not 0 < value["tokens_out"] <= context.max_tokens):
        raise ValueError("Invalid cached assessment")
    return {**clean, "model": context.model, "tokens_out": value["tokens_out"]}


def target_jobs(engine: Engine, package: dict, targets: set[str]) -> dict:
    expected = approved_jobs(engine, package)
    new_ids = {j["id"] for j in package["jobs"]}
    targets |= new_ids
    with engine.db.tx(None) as cur:
        for jid in new_ids:
            job = expected[jid]
            cur.execute("INSERT INTO jobs(id,title,unit,pod_id,criteria) VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                        (jid, job["title"], job["unit"], job["pod_id"], J(job["criteria"])))
        cur.execute("SELECT * FROM jobs WHERE id = ANY(%s)", (list(targets),))
        jobs = {r["id"]: r for r in cur.fetchall()}
        for jid in targets:
            spec = expected[jid]
            fields = {"criteria": spec["criteria"], "confidentiality": spec.get("confidentiality", "standard"),
                      "created_by": None}
            if jid in new_ids:
                fields.update(title=spec["title"], unit=spec["unit"], pod_id=spec["pod_id"])
            if jid not in jobs or any(jobs[jid][k] != value for k, value in fields.items()):
                raise ValueError("Package job differs from the seeded role")
    return jobs


def people(engine: Engine, *, pdf: bool = False):
    # Keyset pagination keeps PDF reads bounded even while the API serves a reset.
    pos = -1
    columns = ",pdf" if pdf else ""
    while True:
        with engine.db.tx(None) as cur:
            cur.execute(f"SELECT pos,job_id,filename,alias,raw_sha256,key,result{columns} FROM ats_private.demo_person "
                        "WHERE tenant=%s AND pos>%s ORDER BY pos LIMIT 4", (engine.tenant.name, pos))
            page = cur.fetchall()
        if not page:
            return
        yield from page
        pos = page[-1]["pos"]


def seen_documents(engine: Engine, jobs: set[str]) -> dict:
    with engine.db.tx() as cur:
        cur.execute("SELECT d.job_id,d.raw_sha256,d.parsed_meta->>'source' AS source,"
                    "d.extraction->>'cache_hit'='true' AS replayed,"
                    "coalesce((d.extraction->>'cost_usd')::numeric, 0)=0 AS free,"
                    "f.raw_sha256 IS NOT NULL AS has_file FROM cv_documents d "
                    "LEFT JOIN cv_files f USING (raw_sha256) WHERE d.job_id = ANY(%s) "
                    "ORDER BY (d.parsed_meta->>'source'=%s) DESC NULLS LAST,d.id", (list(jobs), SOURCE))
        return {(r["job_id"], r["raw_sha256"]): r for r in reversed(cur.fetchall())}


def apply(engine: Engine, package: dict) -> dict:
    # The caller owns the session lock. Each candidate is committed independently.
    with engine.db.tx(None) as cur:
        cur.execute("SELECT DISTINCT job_id FROM ats_private.demo_person WHERE tenant=%s", (engine.tenant.name,))
        targets = {r["job_id"] for r in cur.fetchall()}
    jobs = target_jobs(engine, package, targets)
    seen = seen_documents(engine, set(jobs))
    replay = NoAutomatedAI()
    count = 0
    for person in people(engine, pdf=True):
        job_id = person["job_id"]
        if person["result"] is not None:
            engine.cache.put_fixture(person["key"], person["result"])
        if (job_id, person["raw_sha256"]) in seen:
            continue
        engine.ingest_cv(jobs[job_id], person["filename"], bytes(person["pdf"]),
                         meta={"display_name": person["alias"], "source": SOURCE}, ai=replay)
        count += 1
    return {"added": count, **verify(engine)}


def verify(engine: Engine) -> dict:
    candidates = list(people(engine))
    found = seen_documents(engine, {p["job_id"] for p in candidates})
    counts = {}
    ok = bool(candidates)
    for person in candidates:
        job_id = person["job_id"]
        n = counts.setdefault(job_id, {"expected": 0, "present": 0, "recorded": 0, "replayed": 0, "free": 0})
        n["expected"] += 1
        n["recorded"] += person["result"] is not None
        doc = found.get((job_id, person["raw_sha256"]))
        if doc and doc["source"] == SOURCE and doc["has_file"]:
            n["present"] += 1
            n["replayed"] += bool(doc["replayed"])
            n["free"] += bool(doc["free"])
            ok = ok and bool(doc["free"]) and (person["result"] is None or bool(doc["replayed"]))
        else:
            ok = False
    return {"jobs": counts, "ok": ok}


def install(engine: Engine, package: dict) -> dict:
    if not enabled(engine.tenant):
        raise ValueError("Installation requires a demo outside a named fixture profile")
    package = validate(engine, package)
    candidates = package.pop("candidates")
    with lock(engine.db):
        target_jobs(engine, package, {p["job_id"] for p in candidates})
        tenant = engine.tenant.name
        with engine.db.tx(None) as cur:
            cur.execute("INSERT INTO ats_private.demo_pool(tenant,package) VALUES (%s,%s) "
                        "ON CONFLICT (tenant) DO UPDATE SET package=EXCLUDED.package", (tenant, J(package)))
            cur.execute("DELETE FROM ats_private.demo_person WHERE tenant=%s", (tenant,))
            for pos, person in enumerate(candidates):
                cur.execute("INSERT INTO ats_private.demo_person(tenant,pos,job_id,filename,alias,raw_sha256,pdf,key,result) "
                            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                            (tenant, pos, person["job_id"], person["filename"], person["display_name"],
                             person["raw_sha256"], pdf_bytes(person), person["key"],
                             J(person["result"]) if person["result"] is not None else None))
        return apply(engine, package)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Check the enrolled package without reading stdin")
    args = parser.parse_args()
    tenant = load_tenant()
    if not enabled(tenant):
        parser.exit(2, "This command requires demo authentication and the default fixture profile.\n")
    db = DB()
    try:
        db.migrate()
        replay = NoAutomatedAI()
        engine = Engine(tenant, db, replay, os.environ.get("ATS_AI", "mock"))
        from ats_core.telemetry import events
        events.TENANT["name"] = tenant.name
        if args.verify:
            with lock(db):
                result = verify(engine)
        else:
            raw = sys.stdin.buffer.read(MAX_PACKAGE + 1)
            if len(raw) > MAX_PACKAGE:
                raise ValueError("Package too large")
            package = json.loads(raw)
            del raw
            result = install(engine, package)
    except (ValueError, KeyError, TypeError, psycopg.Error):
        # Package fields and PostgreSQL diagnostics can contain document data.
        parser.exit(2, "Demo pool package or database operation failed.\n")
    finally:
        db.close()
    print(json.dumps(result))
    if not result["ok"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
