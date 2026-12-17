"""Checks the actual public sample documents. No real model adapter or pilot data."""
import json
from collections import Counter

import pytest
from ats_core.config import fixtures_dir
from ats_core.fixture_profiles import demo_pdfs, sample_original
from ats_core.reset import expanded_pool
from ats_core.showcase import add_pool, upgrade_originals
from conftest import as_role, drop, make_client
from fastapi.testclient import TestClient


def test_showcase_samples_persist_without_provider_calls(monkeypatch):
    monkeypatch.setenv("ATS_SHOWCASE_POOL", "on")
    monkeypatch.setenv("ATS_AUTOMATED_AI", "off")
    app, _, name = make_client("standalone")
    try:
        with TestClient(app) as c:
            as_role(c, "fde")
            engine = app.state.engine
            tenant = engine.tenant
            manifest = json.loads((fixtures_dir() / tenant["showcase_pool"] / "manifest.json").read_text())
            people = manifest["candidates"]
            assert len(people) == len({p["email"].lower() for p in people}) == 120
            assert len({p["template"] for p in people}) >= 8
            assert min(Counter(p["job_id"] for p in people).values()) >= 10
            result = c.post("/api/admin/reset?wait=1").json()
            assert result["pool"]["added"] == 120 and result["pool"]["people"] >= 150
            assert add_pool(engine) == {"added": 0, "skipped": 120, "people": result["pool"]["people"]}
            assert upgrade_originals(engine.db, tenant) == 0
            assert engine.ai.calls == 0
            with engine.db.tx() as cur:
                cur.execute("SELECT count(*) AS n FROM cv_documents WHERE filename LIKE '%.txt'")
                assert cur.fetchone()["n"] == 0
                cur.execute("SELECT d.id,d.candidate_id,d.job_id,d.extraction,f.mime FROM cv_documents d "
                            "JOIN cv_files f USING (raw_sha256) WHERE d.parsed_meta->>'source'='showcase'")
                docs = cur.fetchall()
            assert len(docs) == len({d["candidate_id"] for d in docs}) == 120
            assert all(d["mime"] == "application/pdf" for d in docs)
            assert all(d["extraction"]["cache_hit"] for d in docs)
            assert all(d["extraction"]["cost_usd"] == 0 for d in docs)
            for job_id in {d["job_id"] for d in docs}:
                rows = c.get(f"/api/jobs/{job_id}/ranked").json()["rows"]
                assert {d["id"] for d in docs if d["job_id"] == job_id} <= {r["cv_id"] for r in rows}
            for filename, _, _ in demo_pdfs(tenant):
                assert sample_original(tenant, filename, b"unrelated") == (filename, b"unrelated")
            monkeypatch.setenv("ATS_AUTH_MODE", "pilot")
            assert not expanded_pool(tenant)
            with pytest.raises(RuntimeError):
                add_pool(engine)
    finally:
        drop(name)
