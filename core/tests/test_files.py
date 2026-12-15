"""Original CV file (ux2-file): bytes kept at ingest, served with sandbox headers, RLS-scoped, erased and reset with the person."""
import hashlib
import json

import pytest
from conftest import as_role, drop, make_client, wait_run
from fastapi.testclient import TestClient

PDF = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
       b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")
TEXT = b"Nguyen Van File\nfile.test@example.test\nCredit analyst, 5 years. Financial statements, SME lending, credit appraisal.\n"


@pytest.fixture(scope="module")
def env():
    app, _url, name = make_client("standalone")
    try:
        with TestClient(app) as c:
            as_role(c, "fde")
            c.post("/api/admin/reset?wait=1")
            yield c
    finally:
        drop(name)


def fresh(app, role, ip):
    c = as_role(TestClient(app), role)
    c.headers["cf-connecting-ip"] = ip
    return c


def std_job(c):
    return next(j for j in c.get("/api/jobs").json() if j["confidentiality"] == "standard")["id"]


def upload(c, jid, name, data, mime):
    r = c.post(f"/api/jobs/{jid}/cvs", files=[("files[]", (name, data, mime))])
    assert r.status_code == 202, r.text
    run = wait_run(c, r.json()["run_id"])
    return run["items"][0]["cv_id"]


def count(c, sql, args=()):
    with c.app.state.db.tx(None) as cur:
        cur.execute(sql, args)
        return cur.fetchone()["n"]


def test_upload_then_fetch_identical_bytes_and_headers(env):
    c = env
    jid = std_job(c)
    cv = upload(c, jid, "file-test-cv.txt", TEXT, "text/plain")
    r = c.get(f"/api/cvs/{cv}/file")
    assert r.status_code == 200 and r.content == TEXT
    assert r.headers["content-type"].startswith("text/plain")
    assert r.headers["content-disposition"].startswith("inline;") and "file-test-cv.txt" in r.headers["content-disposition"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["cache-control"] == "private, no-store"
    assert r.headers["content-security-policy"] == "sandbox"
    ev = c.get(f"/api/cvs/{cv}").json()["file"]
    assert ev == {"available": True, "mime": "text/plain; charset=utf-8", "size": len(TEXT), "name": "file-test-cv.txt"}
    with c.app.state.db.tx(None) as cur:
        cur.execute("SELECT props, summary FROM events WHERE name='cv.file_opened' ORDER BY id DESC LIMIT 1")
        e = cur.fetchone()
    assert e["props"]["cv_id"] == cv and "file-test" not in json.dumps(e["props"]) and "file-test" not in e["summary"]


def test_pdf_upload_is_served_as_pdf(env):
    cv = upload(env, std_job(env), "scan.pdf", PDF, "application/pdf")
    r = env.get(f"/api/cvs/{cv}/file")
    assert r.status_code == 200 and r.content == PDF and r.headers["content-type"] == "application/pdf"


def test_seed_documents_have_their_files(env):
    assert count(env, "SELECT count(*) AS n FROM cv_documents d WHERE NOT EXISTS (SELECT 1 FROM cv_files f WHERE f.raw_sha256=d.raw_sha256)") == 0
    assert count(env, "SELECT count(*) AS n FROM cv_files") > 0


def test_guest_and_viewer_cannot_fetch(env):
    c = env
    jid = std_job(c)
    row = c.get(f"/api/jobs/{jid}/ranked").json()["rows"][0]
    sl = c.post("/api/shortlists", json={"job_id": jid, "cv_ids": [row["cv_id"]]}).json()["id"]
    link = c.post(f"/api/shortlists/{sl}/links", json={"expiry_hours": 24}).json()
    guest = TestClient(c.app)  # a guest has the token only, no role cookie
    body = guest.get(f"/api/guest/{link['token']}").json()
    assert "file" not in json.dumps(body) or '"available": true' not in json.dumps(body)
    assert guest.get(f"/api/cvs/{row['cv_id']}/file").status_code == 403
    assert guest.get(f"/api/cvs/{row['cv_id']}/file", params={"token": link["token"]}).status_code == 403
    assert guest.get(f"/api/cvs/{row['cv_id']}").json()["file"] == {"available": False}  # viewer: no file block either


def test_pod_lead_cannot_fetch_another_pods_file(env):
    c = env
    lead = fresh(c.app, "pod_lead", "198.51.100.40")
    pods = lead.get("/api/session").json()["pods"]
    lead.post("/api/session", json={"role": "pod_lead", "pod": pods[0]["id"]})
    with c.app.state.db.tx(None) as cur:
        cur.execute("SELECT d.id, j.pod_id FROM cv_documents d JOIN jobs j ON j.id=d.job_id WHERE j.pod_id IS NOT NULL ORDER BY d.id")
        docs = cur.fetchall()
    mine = next(d["id"] for d in docs if d["pod_id"] == pods[0]["id"])
    theirs = next(d["id"] for d in docs if d["pod_id"] != pods[0]["id"])
    assert lead.get(f"/api/cvs/{mine}/file").status_code == 200
    assert lead.get(f"/api/cvs/{theirs}/file").status_code == 404
    from ats_core.db import CURRENT_POD

    tok = CURRENT_POD.set(pods[0]["id"])  # straight at the table: RLS, not only the route
    try:
        with c.app.state.db.tx("pod_lead") as cur:
            cur.execute("SELECT raw_sha256 FROM cv_documents WHERE id=%s", (theirs,))
            assert cur.fetchone() is None
            cur.execute("SELECT count(*) AS n FROM cv_files f WHERE f.raw_sha256 IN (SELECT d.raw_sha256 FROM cv_documents d)")
            visible = cur.fetchone()["n"]
            cur.execute("SELECT count(*) AS n FROM cv_files")
            assert cur.fetchone()["n"] == visible
    finally:
        CURRENT_POD.reset(tok)
    assert visible < count(c, "SELECT count(*) AS n FROM cv_files")


def test_pool_copy_shares_the_file(env):
    c = env
    before = count(c, "SELECT count(*) AS n FROM cv_files")
    crit = {"title": "Pool File Analyst", "role_family": "credit", "must_haves": [{"text": "Credit", "keywords": ["credit"]}],
            "nice_to_haves": [], "knockouts": [], "years_min": 0}
    r = c.post("/api/jobs", json={"title": "Pool File Analyst", "criteria": crit})
    assert r.status_code == 201, r.text
    jid = r.json()["id"]
    run = c.post(f"/api/jobs/{jid}/score-pool")
    assert run.status_code == 202, run.text
    wait_run(c, run.json()["run_id"])
    rows = c.get(f"/api/jobs/{jid}/ranked?include_bench=1").json()["rows"]
    assert rows
    assert count(c, "SELECT count(*) AS n FROM cv_files") == before  # no duplicate bytes
    with c.app.state.db.tx(None) as cur:
        cur.execute("SELECT d.raw_sha256 AS a, s.raw_sha256 AS b FROM cv_documents d JOIN cv_documents s ON s.id=(d.parsed_meta->>'pool_from')::bigint"
                    " WHERE d.id=%s", (rows[0]["cv_id"],))
        p = cur.fetchone()
    assert p["a"] == p["b"]
    orig = c.get(f"/api/cvs/{rows[0]['cv_id']}/file")
    assert orig.status_code == 200 and hashlib.sha256(orig.content).hexdigest() == p["a"]


def test_old_rows_without_bytes_say_not_available(env):
    c = env
    cv = upload(c, std_job(c), "gone.txt", TEXT.replace(b"File", b"Gone"), "text/plain")
    with c.app.state.db.tx(None) as cur:
        cur.execute("DELETE FROM cv_files WHERE raw_sha256=(SELECT raw_sha256 FROM cv_documents WHERE id=%s)", (cv,))
    assert c.get(f"/api/cvs/{cv}/file").status_code == 404
    assert c.get(f"/api/cvs/{cv}").json()["file"] == {"available": False}


def test_erase_removes_bytes(env):
    c = env
    cv = upload(c, std_job(c), "erase-me.pdf", PDF.replace(b"200 200", b"300 300"), "application/pdf")
    d = c.get(f"/api/cvs/{cv}").json()
    sha = hashlib.sha256(PDF.replace(b"200 200", b"300 300")).hexdigest()
    assert count(c, "SELECT count(*) AS n FROM cv_files WHERE raw_sha256=%s", (sha,)) == 1
    assert c.post(f"/api/candidates/{d['candidate_id']}/erase", json={}).status_code == 200
    assert count(c, "SELECT count(*) AS n FROM cv_files WHERE raw_sha256=%s", (sha,)) == 0
    assert c.get(f"/api/cvs/{cv}/file").status_code == 404


def test_reset_removes_uploaded_bytes(env):
    c = env
    data = TEXT.replace(b"File", b"Reset")
    upload(c, std_job(c), "reset-me.txt", data, "text/plain")
    sha = hashlib.sha256(data).hexdigest()
    assert count(c, "SELECT count(*) AS n FROM cv_files WHERE raw_sha256=%s", (sha,)) == 1
    assert c.post("/api/admin/reset?wait=1").status_code == 200
    assert count(c, "SELECT count(*) AS n FROM cv_files WHERE raw_sha256=%s", (sha,)) == 0
    assert count(c, "SELECT count(*) AS n FROM cv_documents d WHERE NOT EXISTS (SELECT 1 FROM cv_files f WHERE f.raw_sha256=d.raw_sha256)") == 0
