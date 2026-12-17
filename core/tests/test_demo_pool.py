"""The private demo importer replays synthetic PDFs with no provider access."""
from base64 import b64encode

import psycopg
import pymupdf
import pytest
from ats_core import demo_pool
from ats_core.reset import read_seed
from conftest import as_role, drop, make_client
from fastapi.testclient import TestClient


def sample_pdf(tag):
    with pymupdf.open() as doc:
        page = doc.new_page()
        detail = "Led risk reviews and credit assessments" if tag == "Alpha" else "Managed cash flows and reconciled accounts"
        page.insert_text((72, 110), f"Sample {tag}\nCredit Risk Analyst\n{detail}")
        return doc.tobytes()


@pytest.mark.parametrize("mode", ["standalone", "with_hcm"])
def test_package_survives_reset_and_respects_rls(monkeypatch, mode):
    monkeypatch.setenv("ATS_AUTH_MODE", "demo")
    monkeypatch.setenv("ATS_FIXTURE_PROFILE", "showcase")
    monkeypatch.setenv("ATS_AUTOMATED_AI", "off")
    app, _, name = make_client(mode)
    try:
        with TestClient(app) as client:
            as_role(client, "fde")
            assert client.post("/api/admin/reset?wait=1").status_code == 200
            engine = app.state.engine
            tenant = engine.tenant
            seed = read_seed(tenant)
            if mode == "standalone":
                title = "Backend Engineer · Recorded pilot"
                job = {"id": "backend-private-pilot", "title": title, "unit": "Private pilot",
                       "criteria": {**seed["jobs"][0]["criteria"], "title": title}}
                jobs = [job]
            else:
                job = next(j for j in seed["jobs"] if j["confidentiality"] == "exec_band_L9")
                jobs = []
            people = []
            for tag, paid in (("Alpha", True), ("Beta", False)):
                filename = f"sample-{tag}.pdf"
                data = sample_pdf(tag)
                key = engine.extraction_key(filename, data, job["criteria"])
                result = {"items": [], "confidence": 0.9, "cv_role_family": "credit", "relevant_years": 0,
                          "years_line_ids": [], "model": tenant.model, "tokens_out": 20} if paid else None
                people.append({"job_id": job["id"], "filename": filename, "display_name": f"Demo alias {tag}",
                               "pdf": b64encode(data).decode(), "key": key, "result": result})
            package = {"version": 1, "tenant": tenant.name, "jobs": jobs, "candidates": people}
            with pytest.raises(ValueError, match="assessment key"):
                demo_pool.install(engine, {**package, "candidates": [{**people[0], "key": "wrong"}]})
            assert demo_pool.saved(engine) is None
            first = demo_pool.install(engine, package)
            assert first == {"ok": True, "added": 2, "jobs": {job["id"]: {
                "expected": 2, "present": 2, "recorded": 1, "replayed": 1, "free": 2}}}
            assert demo_pool.install(engine, package) == {**first, "added": 0}
            with pytest.raises(psycopg.errors.InsufficientPrivilege), engine.db.tx("fde") as cur:
                cur.execute("SELECT package FROM ats_private.demo_pool")
            with engine.db.tx() as cur:
                cur.execute("SELECT id FROM cv_documents WHERE parsed_meta->>'source'=%s AND job_id=%s ORDER BY id",
                            (demo_pool.SOURCE, job["id"]))
                cv_id = cur.fetchone()["id"]
            if mode == "with_hcm":
                as_role(client, "recruiter")
                assert client.get(f"/api/cvs/{cv_id}/file").status_code == 404
                as_role(client, "fde")
            assert client.get(f"/api/cvs/{cv_id}/file").content.startswith(b"%PDF")
            if mode == "standalone":
                as_role(client, "recruiter")
            assert client.get(f"/api/jobs/{job['id']}").json()["criteria"] == job["criteria"]
            as_role(client, "fde")
            assert client.post("/api/admin/reset?wait=1").json()["demo_pool"] == first
            assert engine.ai.calls == 0
            monkeypatch.setenv("ATS_AUTH_MODE", "pilot")
            with pytest.raises(ValueError):
                demo_pool.install(engine, package)
            monkeypatch.setenv("ATS_AUTH_MODE", "demo")
            monkeypatch.setenv("ATS_FIXTURE_PROFILE", "clean")
            with pytest.raises(ValueError):
                demo_pool.install(engine, package)
    finally:
        drop(name)
