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
