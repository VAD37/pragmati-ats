"""Add the synthetic engineering pool to a demo without resetting jobs or making model calls.

Run inside a configured demo API container with python -m ats_core.showcase.
"""
from __future__ import annotations

import hashlib
import json
import os

from ats_core import files
from ats_core.config import fixtures_dir, load_tenant
from ats_core.db import DB
from ats_core.engine import Engine
from ats_core.fixture_profiles import demo_pdfs
from ats_core.pipeline.extract import NoAutomatedAI
from ats_core.reset import expanded_pool, load_fixture_cache


def add_pool(engine: Engine) -> dict:
    tenant = engine.tenant
    if not expanded_pool(tenant):
        raise RuntimeError("The expanded synthetic pool requires a configured showcase demo")
    root = fixtures_dir() / tenant["showcase_pool"]
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    people = manifest["candidates"]
    if manifest["version"] != 1 or len({p["id"] for p in people}) != len(people):
        raise ValueError("Invalid showcase manifest")
    replay = NoAutomatedAI()
    added = 0
    with engine.db.tx() as cur:
        # Serialize competing seed commands. Each ingestion commits separately so interrupted work can resume.
        cur.execute("SELECT pg_advisory_xact_lock(hashtext('ats-showcase-pool'))")
        cur.execute("SELECT * FROM jobs WHERE confidentiality='standard'")
        jobs = {r["id"]: r for r in cur.fetchall()}
        cur.execute("SELECT job_id, raw_sha256 FROM cv_documents")
        seen = {(r["job_id"], r["raw_sha256"]) for r in cur.fetchall()}
        for person in people:
            job = jobs[person["job_id"]]
            path = (root / person["file"]).resolve()
            if not path.is_relative_to(root.resolve()) or path.suffix.lower() != ".pdf":
                raise ValueError("Unexpected synthetic file")
            data = path.read_bytes()
            key = (job["id"], hashlib.sha256(data).hexdigest())
            if key in seen:
                continue
            engine.ingest_cv(job, path.name, data, meta={"display_name": person["display_name"],
                             "source": "showcase", "source_label": "Sample CVs"}, ai=replay)
            added += 1
            seen.add(key)
        cur.execute("SELECT count(*) AS people FROM candidates")
        return {"added": added, "skipped": len(people) - added, "people": cur.fetchone()["people"]}


def upgrade_originals(db: DB, tenant) -> int:
    """Upgrade existing built-in samples on a running demo. Leave staff uploads and IDs alone."""
    count = 0
    with db.tx() as cur:
        for name, old_sha, path in demo_pdfs(tenant):
            data = path.read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            cur.execute("UPDATE cv_documents SET raw_sha256=%s, filename=%s "
                        "WHERE filename=%s AND raw_sha256=%s AND job_id IN "
                        "(SELECT id FROM jobs WHERE preloaded ? %s OR demo_batch ? %s)",
                        (sha, path.name, name, old_sha, name, name))
            if cur.rowcount:
                count += cur.rowcount
                if not files.store(cur, sha, path.name, data):
                    raise ValueError("Sample exceeds the file storage limit")
                cur.execute("DELETE FROM cv_files WHERE raw_sha256=%s AND NOT EXISTS "
                            "(SELECT 1 FROM cv_documents WHERE raw_sha256=%s)", (old_sha, old_sha))
    return count


def main():
    tenant = load_tenant()
    if os.environ.get("ATS_AUTH_MODE", "demo") != "demo":
        raise SystemExit("Refusing to seed outside the showcase")
    db = DB()
    try:
        engine = Engine(tenant, db, NoAutomatedAI(), os.environ.get("ATS_AI", "mock"))
        load_fixture_cache(engine, tenant)
        result = {"upgraded": upgrade_originals(db, tenant)}
        if expanded_pool(tenant):
            result.update(add_pool(engine))
        print(json.dumps(result))
    finally:
        db.close()


if __name__ == "__main__":
    main()
