from conftest import as_role
from test_degraded import job


def test_staff_shortlist_exception_is_item_specific(sa):
    j = job(sa)
    cv = sa.get(f"/api/jobs/{j}/ranked").json()["rows"][0]["cv_id"]
    why = "The panel verified the missing skill in a work sample."
    assert sa.post(f"/api/cvs/{cv}/override", json={"job_id": j, "band": "C", "reason": "The CV lacks one required skill."}).is_success
    payload = {"job_id": j, "cv_ids": [cv]}
    for notes in ({}, {str(cv): "   too short   "}, {"0": why}):
        assert sa.post("/api/shortlists", json={**payload, "rationales": notes}).status_code == 422
    old = sa.post("/api/shortlists", json=payload).json()["id"]
    sid = sa.post("/api/shortlists", json={**payload, "rationales": {str(cv): why}}).json()["id"]
    assert sa.get(f"/api/shortlists/{sid}").json()["items"][0]["rationale"] == why
    assert why not in sa.get(f"/api/shortlists/{old}").text
    assert why not in sa.get("/api/inspector/events").text
    as_role(sa, "viewer")
    res = sa.get(f"/api/shortlists/{sid}")
    assert res.is_success and why not in res.text
