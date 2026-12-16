"""Erasure: the person goes (text, name, file, contact hash, cache), scores and events stay on a tombstone, a receipt proves it."""
import pytest
from conftest import as_role, drop, make_client
from fastapi.testclient import TestClient
from test_degraded import job


@pytest.fixture
def env():
    app, _url, name = make_client("standalone")
    try:
        with TestClient(app) as c:
            as_role(c, "fde")
            c.post("/api/admin/reset?wait=1")
            yield c
    finally:
        drop(name)


def first_row(c, jid):
    return c.get(f"/api/jobs/{jid}/ranked").json()["rows"][0]


def test_erase_deletes_person_keeps_score_and_receipts(env):
    c = env
    jid = job(c)
    row = first_row(c, jid)
    cid, cv, name, score, band = row["candidate_id"], row["cv_id"], row["display_name"], row["score"], row["band"]
    note = "Personal referral from branch manager"
    payload = {"job_id": jid, "cv_ids": [cv], "rationales": {str(cv): note}}
    sl = c.post("/api/shortlists", json=payload).json()["id"]
    assert c.get(f"/api/shortlists/{sl}").json()["items"][0]["rationale"] == note
    link = c.post(f"/api/shortlists/{sl}/links", json={"expiry_hours": 24}).json()
    before = c.get(f"/api/guest/{link['token']}").json()
    assert note not in str(before)
    assert not before["profiles"][0].get("held")
    with c.app.state.db.tx() as cur:
        cur.execute("SELECT count(*) AS n FROM cv_lines WHERE cv_id=%s", (cv,))
        assert cur.fetchone()["n"] > 0

    assert c.post(f"/api/candidates/{cid}/erase", json={"confirm_name": "not the name"}).status_code == 400
    r = c.post(f"/api/candidates/{cid}/erase", json={})
    assert r.status_code == 200
    assert note not in c.get(f"/api/shortlists/{sl}").text
    rc = r.json()
    assert rc["receipt"].startswith("ER-") and rc["candidate_ref"] == f"cand-{cid}" and rc["erased_by"] == "fde" and len(rc["record_sha256"]) == 64
    assert c.post(f"/api/candidates/{cid}/erase", json={}).status_code == 409  # once

    with c.app.state.db.tx() as cur:
        cur.execute("SELECT count(*) AS n FROM cv_lines WHERE cv_id=%s", (cv,))
        assert cur.fetchone()["n"] == 0
        cur.execute("SELECT display_name, dedupe_hash, erased_at FROM candidates WHERE id=%s", (cid,))
        cand = cur.fetchone()
        assert cand["erased_at"] and name not in cand["display_name"] and cand["dedupe_hash"].startswith("erased:")
        cur.execute("SELECT display_name, filename, raw_sha256, extraction, parsed_meta FROM cv_documents WHERE id=%s", (cv,))
        d = cur.fetchone()
        assert d["filename"] == "erased" and d["raw_sha256"] == "erased" and name not in d["display_name"] and d["parsed_meta"].get("erased")
        cur.execute("SELECT score, band, reason, detail FROM scores WHERE cv_id=%s", (cv,))
        s = cur.fetchone()
        assert s["score"] == score and s["band"] == band and "request" in s["reason"]
        assert all(e["quote"] == "[erased]" for p in s["detail"]["parts"] for e in p["evidence"])
        cur.execute("SELECT * FROM events WHERE name='candidate.erased'")
        ev = cur.fetchone()
        assert ev["actor"] == "fde" and ev["props"]["receipt"] == rc["receipt"] and name not in ev["summary"]
        cur.execute("SELECT record_sha256 FROM erasure_receipts WHERE receipt=%s", (rc["receipt"],))
        assert cur.fetchone()["record_sha256"] == rc["record_sha256"]

    again = next(x for x in c.get(f"/api/jobs/{jid}/ranked").json()["rows"] if x["cv_id"] == cv)  # same score and band, tombstone name
    assert again["score"] == score and again["band"] == band and "Erased" in again["display_name"]
    g = c.get(f"/api/guest/{link['token']}").json()["profiles"][0]
    assert g["held"] and g["held_text"] == "Removed at the candidate's request"
    assert any(x["receipt"] == rc["receipt"] for x in c.get("/api/erasure-receipts").json())


def test_erase_needs_ops_role(env):
    c = env
    jid = job(c)
    cid = first_row(c, jid)["candidate_id"]
    as_role(c, "recruiter")
    assert c.post(f"/api/candidates/{cid}/erase", json={}).status_code == 403
    assert c.post("/api/candidates/999999/erase", json={}).status_code == 403
    as_role(c, "fde")
    assert c.post("/api/candidates/999999/erase", json={}).status_code == 404
