"""Job source (Part A of the imports): open items from the tenant's HCM/ERP adapter, a job imported once per ref, the ref on the job."""
# ruff: noqa: F811
from conftest import as_role, hcm, sa  # noqa: F401
from fastapi.testclient import TestClient
from test_jobs import CRIT


def fresh(app, role, ip):
    c = as_role(TestClient(app), role)
    c.headers["cf-connecting-ip"] = ip
    return c


def test_list_and_item_on_both_tenants(hcm, sa):
    for cl, name, prefix, budget in ((hcm, "PeopleCore", "REQ-2026-", True), (sa, "ERP", "DMD-2026-", False)):
        c = fresh(cl.app, "recruiter", "203.0.113.1")
        r = c.get("/api/job-source").json()
        assert r["name"] == name and 6 <= len(r["items"]) <= 8
        it = r["items"][0]
        assert it["ref"].startswith(prefix) and it["title"] and it["unit"] and it["headcount"] >= 1 and it["imported_job_id"] is None
        assert "text" not in it and ((it["budget"] or {}).get("currency") == "VND") == budget
        d = c.get(f"/api/job-source/{it['ref']}").json()
        assert 150 <= len(d["text"].split()) <= 300 and d["title"] == it["title"]
        assert c.get("/api/job-source/REQ-0000-0000").status_code == 404
        assert TestClient(cl.app).get(f"/api/job-source/{it['ref']}").status_code == 403  # viewer: read-only list, no item import


def test_import_once_and_ref_on_the_job(hcm):
    c = fresh(hcm.app, "recruiter", "203.0.113.2")
    ref = c.get("/api/job-source").json()["items"][1]["ref"]
    d = c.get(f"/api/job-source/{ref}").json()
    r = c.post("/api/jobs", json={"title": d["title"], "unit": d["unit"], "criteria": {**CRIT, "title": d["title"]}, "jd_text": d["text"], "source_ref": ref})
    assert r.status_code == 201, r.text
    jid = r.json()["id"]
    assert r.json()["source_ref"] == ref
    again = c.post("/api/jobs", json={"title": d["title"], "criteria": {**CRIT, "title": d["title"]}, "source_ref": ref})
    assert again.status_code == 409 and again.json()["job_id"] == jid and again.json()["detail"] == "already imported"
    assert c.post("/api/jobs", json={"title": "X job", "criteria": CRIT, "source_ref": "REQ-NOPE"}).status_code == 404
    lst = c.get("/api/job-source").json()["items"]
    assert next(i for i in lst if i["ref"] == ref)["imported_job_id"] == jid
    assert c.get(f"/api/jobs/{jid}").json()["source_ref"] == ref
    assert next(j for j in c.get("/api/jobs").json() if j["id"] == jid)["source_ref"] == ref
    ev = fresh(hcm.app, "fde", "203.0.113.3").get("/api/inspector/events").json()
    e = next(e for e in ev if e["name"] == "job.imported")
    assert e["props"]["ref"] == ref and e["props"]["source"] == "PeopleCore"


def test_core_stays_client_neutral():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "ats_core" / "imports.py").read_text(encoding="utf-8").lower()
    assert not any(w in src for w in ("carbon", "silico", "peoplecore"))
