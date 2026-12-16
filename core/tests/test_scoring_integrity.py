"""Scoring integrity: one source of truth for list, counts and guest page; overrides need a reason and drive everything."""

from conftest import wait_run


def _batch(c):
    wait_run(c, c.post("/api/jobs/si-java/demo-batch").json()["run_id"])


def _guest(c, job, cv_ids):
    sl = c.post("/api/shortlists", json={"job_id": job, "cv_ids": cv_ids}).json()
    link = c.post(f"/api/shortlists/{sl['id']}/links", json={"expiry_hours": 24, "confirm_keyword_only": True}).json()
    return c.get(f"/api/guest/{link['token']}").json()["profiles"]


def test_guest_and_counts_match_live_list(sa):
    _batch(sa)
    rows = sa.get("/api/jobs/si-java/ranked").json()["rows"]
    failed = [r for r in rows if "assessment_failed" in r["flags"]]
    assert failed
    profs = _guest(sa, "si-java", [failed[0]["cv_id"]])
    assert profs[0]["band"] == failed[0]["band"] == "B"
    assert "assessment_failed" in profs[0]["flags"]
    counts = next(j for j in sa.get("/api/jobs").json() if j["id"] == "si-java")["band_counts"]
    live = {b: sum(1 for r in rows if r["band"] == b) for b in "ABCD"}
    assert counts == live


def test_override_needs_reason_and_drives_everything(sa):
    _batch(sa)
    rows = sa.get("/api/jobs/si-java/ranked").json()["rows"]
    low = rows[-1]
    url = f"/api/cvs/{low['cv_id']}/override"
    assert sa.post(url, json={"job_id": "si-java", "band": "A"}).status_code == 400
    assert sa.post(url, json={"job_id": "si-java", "band": "A", "reason": "too short"}).status_code == 400
    assert sa.post(url, json={"job_id": "si-java", "band": "A", "reason": "   ok   ok   "}).status_code == 400
    assert sa.post(url, json={"job_id": "si-java", "band": "A", "reason": "panel interview was excellent"}).status_code == 200
    after = sa.get("/api/jobs/si-java/ranked").json()["rows"]
    r = next(x for x in after if x["cv_id"] == low["cv_id"])
    assert r["band"] == "A" and r["original_band"] == low["band"] and r["overridden_band"] == "A"
    assert "Band changed by" in r["override"]["note"] and "panel interview" in r["override"]["note"]
    a_rows = sa.get("/api/jobs/si-java/ranked?band=A").json()["rows"]
    assert low["cv_id"] in {x["cv_id"] for x in a_rows}
    assert after.index(r) <= max(i for i, x in enumerate(after) if x["band"] == "A")  # sorted inside the A group
    counts = next(j for j in sa.get("/api/jobs").json() if j["id"] == "si-java")["band_counts"]
    assert counts["A"] == sum(1 for x in after if x["band"] == "A")
    p = _guest(sa, "si-java", [low["cv_id"]])[0]
    assert p["band"] == "A" and p["band_note"].startswith("Band changed by")
    assert "panel interview" not in str(p)


def test_guest_scan_is_unassessed_instead_of_zero(hcm):
    from ats_core.guest import profiles

    job = "cb-ccm"
    scan = next(r for r in hcm.get(f"/api/jobs/{job}/ranked").json()["rows"]
                if r["screened_by"] == "needs_person")
    sid = hcm.post("/api/shortlists", json={"job_id": job, "cv_ids": [scan["cv_id"]]}).json()["id"]
    with hcm.app_.state.db.tx("admin") as cur:
        for blind in (True, False):
            person = profiles(cur, hcm.app_.state.tenant, sid, blind)[0][0]
            assert person["manual_review"] is True
            assert person["score"] is None and person["band"] is None
            assert not person["must_haves"] and not person["facts"]
