"""A Carbon reset leaves a working desk: one shortlist fully answered by both reviewers (one item moved on), one waiting on a reviewer."""
# ruff: noqa: F811
from conftest import as_role, hcm, sa  # noqa: F401
from fastapi.testclient import TestClient


def desk(c):
    sls = {s["job_id"]: s for s in c.get("/api/shortlists").json()}
    return sls, {j["id"]: j for j in c.get("/api/jobs").json()}


def test_reset_leaves_a_working_desk(hcm):
    c = as_role(TestClient(hcm.app), "recruiter")
    for _ in range(2):  # idempotent: a second reset leaves the same desk
        sls, jobs = desk(c)
        assert set(sls) == {"cb-ccm", "cb-teller"}
        ccm, teller = sls["cb-ccm"], sls["cb-teller"]
        assert ccm["n_items"] == 3 and ccm["answered"] == 3 and ccm["decided"] == 3
        assert teller["n_items"] == 2 and teller["decided"] == 0 and teller["answered"] == 2
        assert sorted(r["audience"] for r in ccm["reviewers"]) == ["Branch Manager", "Risk Committee"]
        view = c.get(f"/api/shortlists/{ccm['id']}").json()
        acts = [sorted(d["action"] for d in it["decisions"]) for it in view["items"]]
        assert acts == [["Approve Candidate"] * 2, ["Approve Candidate"] * 2, ["Decline"] * 2]
        assert [it["status"] for it in view["items"]] == ["INTERVIEW_FINAL", "SUBMITTED", "SUBMITTED"]
        assert all(d["reason"] for d in view["items"][2]["decisions"])  # the decline carries its one-line reason
        tv = c.get(f"/api/shortlists/{teller['id']}").json()
        assert all(sorted(bool(d["action"]) for d in it["decisions"]) == [False, True] for it in tv["items"])  # Risk Committee still to answer
        assert jobs["cb-ccm"]["sent"] >= 1 and jobs["cb-ccm"]["answered"] >= 1
        m = as_role(TestClient(hcm.app), "fde").get("/api/inspector/metrics").json()
        assert m.get("time_to_decision_s") is None and m.get("time_to_shortlist_s") is None  # the seed is not a timed send
        assert as_role(TestClient(hcm.app), "fde").post("/api/admin/reset?wait=1").status_code == 200


def test_blind_tenant_rows_carry_an_alias_named_tenant_rows_do_not(hcm, sa):
    c = as_role(TestClient(sa.app), "recruiter")
    jid = c.get("/api/jobs").json()[0]["id"]
    rows = c.get(f"/api/jobs/{jid}/ranked?include_bench=1").json()["rows"]
    assert rows and all(r["alias"] and r["alias"].startswith("Engineer #") for r in rows)
    assert len({r["alias"] for r in rows}) == len(rows)
    again = {r["cv_id"]: r["alias"] for r in c.get(f"/api/jobs/{jid}/ranked?include_bench=1&w_must=0.9").json()["rows"]}
    assert again == {r["cv_id"]: r["alias"] for r in rows}  # stable per job, whatever the sort
    ev = c.get(f"/api/cvs/{rows[0]['cv_id']}").json()
    assert ev["alias"] == rows[0]["alias"] and ev["display_name"]  # the name stays for the evidence header
    h = as_role(TestClient(hcm.app), "recruiter")
    assert all(r["alias"] is None for r in h.get("/api/jobs/cb-ccm/ranked").json()["rows"])


def test_awaiting_counts_people_and_shortlists_still_waiting(hcm):
    jobs = {j["id"]: j for j in as_role(TestClient(hcm.app), "recruiter").get("/api/jobs").json()}
    assert (jobs["cb-teller"]["awaiting"], jobs["cb-teller"]["waiting_shortlists"]) == (2, 1)  # Risk Committee still to answer both
    assert (jobs["cb-ccm"]["awaiting"], jobs["cb-ccm"]["waiting_shortlists"]) == (0, 0)


def test_one_number_per_person_per_job_everywhere(hcm, sa):
    c = as_role(TestClient(hcm.app), "recruiter")
    sl = {s["job_id"]: s for s in c.get("/api/shortlists").json()}["cb-ccm"]
    from ats_core.guest import job_refs
    with hcm.app_.state.db.tx(None) as cur:
        refs = job_refs(cur, hcm.app_.state.tenant, "cb-ccm")
    items = c.get(f"/api/shortlists/{sl['id']}").json()["items"]
    assert [it["ref"] for it in items] == [refs[it["cv_id"]] for it in items]
    # blind tenant: the ranked alias, the shortlist ref and the guest page's ref are one number, whatever the shortlist position
    s = as_role(TestClient(sa.app), "recruiter")
    s.headers["cf-connecting-ip"] = "198.51.100.77"
    rows = s.get("/api/jobs/si-java/ranked").json()["rows"]
    pick = [r for r in rows if not r["flags"] and not r.get("keyword_only")][1:3]
    made = s.post("/api/shortlists", json={"job_id": "si-java", "cv_ids": [r["cv_id"] for r in pick]}).json()
    got = {it["cv_id"]: it["ref"] for it in s.get(f"/api/shortlists/{made['id']}").json()["items"]}
    assert got == {r["cv_id"]: r["alias"] for r in pick}
    out = s.post(f"/api/shortlists/{made['id']}/links", json={"expiry_hours": 72, "blind": True, "confirm_keyword_only": True,
                                                              "confirm_unchecked": True}).json()
    tok = (out.get("links") or [out])[0]["token"]
    g = TestClient(sa.app).get(f"/api/guest/{tok}").json()
    assert sorted(p["ref"] for p in g["profiles"]) == sorted(r["alias"] for r in pick)
