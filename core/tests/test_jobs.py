"""Jobs restore: sample JD, draft criteria (AI mock, keyword and similar-job fallbacks), create with RLS, rank the existing pool."""
# ruff: noqa: F811
from conftest import as_role, hcm, sa, wait_run  # noqa: F401
from fastapi.testclient import TestClient

CRIT = {"title": "Platform Data Engineer", "role_family": "data", "required_years": 4,
        "must_haves": [{"text": "Python data pipelines", "keywords": ["python"]}, {"text": "Kafka streaming", "keywords": ["kafka"]}],
        "skills": ["python", "kafka", "sql"], "nice_to_haves": [{"text": "Docker", "keywords": ["docker"]}]}


def fresh(app, role, ip):
    c = as_role(TestClient(app), role)
    c.headers["cf-connecting-ip"] = ip
    return c


def test_sample_jd_and_ai_draft(hcm):
    c = fresh(hcm.app, "recruiter", "198.51.100.1")
    s = c.get("/api/jobs/sample-jd").json()
    assert s["title"] and len(s["text"]) > 200
    r = c.post("/api/jobs/draft", json={"text": s["text"]})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["source"] == "ai" and d["fallback_reason"] is None and d["masked"] >= 2
    cr = d["criteria"]
    assert cr["title"] and cr["role_family"] == "credit" and cr["required_years"] == 5
    assert len(cr["must_haves"]) >= 2 and all(m["id"].startswith("m") and m["keywords"] for m in cr["must_haves"])
    again = c.post("/api/jobs/draft", json={"text": s["text"]}).json()  # recorded reply: $0
    assert again["source"] == "ai" and again["cost_usd"] == 0 and again["criteria"] == cr
    ev = fresh(hcm.app, "fde", "198.51.100.2").get("/api/inspector/events").json()
    assert any(e["name"] == "job.drafted" for e in ev)


def test_draft_fallbacks_and_limits(hcm):
    fde = fresh(hcm.app, "fde", "198.51.100.3")
    c = fresh(hcm.app, "recruiter", "198.51.100.4")
    assert TestClient(hcm.app).post("/api/jobs/draft", json={"text": "x" * 50}).status_code == 403  # viewer
    assert c.post("/api/jobs/draft", json={"text": "short"}).status_code == 400
    assert c.post("/api/jobs/draft", json={"text": "a" * 20001}).status_code == 413
    assert fde.post("/api/inspector/kill", json={"ai_on": False, "reason": "test"}).status_code == 200
    try:
        text = "Teller\nRequirements\n- 2+ years cash handling\n- Customer service in retail banking\n- KYC checks\n"
        d = c.post("/api/jobs/draft", json={"text": text}).json()
        assert d["source"] == "keywords" and d["fallback_reason"] == "ai_off" and d["cost_usd"] == 0
        d = c.post("/api/jobs/draft", json={"text": "We are hiring someone great for our credit team in the city."}).json()
        assert d["source"] == "similar" and d["similar_job_id"] and d["criteria"]["must_haves"]
    finally:
        fde.post("/api/inspector/kill", json={"ai_on": True})
    codes = [c.post("/api/jobs/draft", json={"text": "short"}).status_code for _ in range(10)]
    assert 429 in codes


def test_create_job_validates_and_lists(hcm):
    c = fresh(hcm.app, "recruiter", "198.51.100.5")
    bad = c.post("/api/jobs", json={"title": "Teller", "criteria": {**CRIT, "must_haves": [{"text": "Female, under 30", "keywords": ["female"]}]}})
    assert bad.status_code == 422 and bad.json()["reasons"] and "gender" in " ".join(bad.json()["reasons"])
    assert c.post("/api/jobs", json={"title": "", "criteria": {**CRIT, "must_haves": []}}).json()["reasons"]
    assert TestClient(hcm.app).post("/api/jobs", json={"title": "X", "criteria": CRIT}).status_code == 403
    r = c.post("/api/jobs", json={"title": "Platform Data Engineer", "unit": "Data", "criteria": CRIT, "jd_text": "Call 0912 345 678\nPython"})
    assert r.status_code == 201 and r.json()["id"] == "platform-data-engineer"
    r2 = c.post("/api/jobs", json={"title": "Platform Data Engineer", "criteria": CRIT})
    assert r2.status_code == 201 and r2.json()["id"] == "platform-data-engineer-2"
    jobs = {j["id"]: j for j in c.get("/api/jobs").json()}
    j = jobs["platform-data-engineer"]
    assert j["created_by"] == "recruiter" and j["cv_count"] == 0 and j["pool_ranked"] is False and j["created_at"]
    assert {"flagged_open", "sent", "answered"} <= set(j) and list(jobs)[-2:] == ["platform-data-engineer-2", "platform-data-engineer"]  # created jobs last, newest first
    got = c.get("/api/jobs/platform-data-engineer").json()
    assert got["criteria"]["must_haves"][0]["id"] == "m1" and got["criteria"]["title"] == "Platform Data Engineer"
    with hcm.app_.state.db.tx(None) as cur:
        cur.execute("SELECT jd_text FROM jobs WHERE id='platform-data-engineer'")
        assert "0912" not in cur.fetchone()["jd_text"]


def test_score_pool_ranks_existing_cvs_once(hcm):
    c = fresh(hcm.app, "recruiter", "198.51.100.6")
    pool_size = c.post("/api/jobs/draft", json={"text": "Branch credit analyst: credit appraisal, financial statements, SME lending, 3 years."}).json()["pool_size"]
    jid = c.post("/api/jobs", json={"title": "Branch Credit Analyst", "criteria": {**CRIT, "title": "Branch Credit Analyst", "role_family": "credit",
                 "must_haves": [{"text": "Credit appraisal", "keywords": ["credit"]}, {"text": "Financial statements", "keywords": ["financial"]}]}}).json()["id"]
    r = c.post(f"/api/jobs/{jid}/score-pool")
    assert r.status_code == 202, r.text
    b = r.json()
    assert b["n"] > 0 and b["run_id"]
    run = wait_run(c, b["run_id"])
    assert run["done"] == b["n"] and run["status"] == "done"
    rows = c.get(f"/api/jobs/{jid}/ranked?include_bench=1").json()["rows"]
    assert len(rows) == b["n"] and rows[0]["score"] >= rows[-1]["score"]
    assert pool_size == b["n"]  # the draft's `{n} CVs in pool` fact is what score-pool copied
    with hcm.app_.state.db.tx(None) as cur:
        cur.execute("SELECT count(*) AS n FROM cv_documents WHERE job_id=%s", (jid,))
        n = cur.fetchone()["n"]
        cur.execute("SELECT count(*) AS n FROM cv_documents WHERE job_id='cb-cro'")
        cro = cur.fetchone()["n"]
    assert n == b["n"]
    again = c.post(f"/api/jobs/{jid}/score-pool")
    assert again.status_code == 200 and again.json()["n"] == 0 and again.json()["already"] == b["n"]
    with hcm.app_.state.db.tx(None) as cur:
        cur.execute("SELECT count(*) AS n FROM cv_documents WHERE job_id=%s", (jid,))
        assert cur.fetchone()["n"] == n
    if cro:  # the recruiter cannot see the restricted job, so its CVs-only candidates are not copied by this role
        assert b["n"] <= sum(1 for _ in rows)
    lst = {j["id"]: j for j in c.get("/api/jobs").json()}[jid]
    assert lst["pool_ranked"] is True and sum(lst["band_counts"].values()) >= 1
    fde = fresh(hcm.app, "fde", "198.51.100.7")
    assert fde.post("/api/admin/reset?wait=1").status_code == 200  # reset still works with created jobs and copies present
    assert jid not in {j["id"] for j in fde.get("/api/jobs").json()}


def test_created_job_stays_in_its_pod(sa):
    lead = fresh(sa.app, "pod_lead", "198.51.100.8")
    pods = lead.get("/api/session").json()["pods"]
    lead.post("/api/session", json={"role": "pod_lead", "pod": pods[0]["id"]})
    lead.headers["cf-connecting-ip"] = "198.51.100.8"
    r = lead.post("/api/jobs", json={"title": "Pod Data Engineer", "criteria": CRIT})
    assert r.status_code == 201, r.text
    jid = r.json()["id"]
    assert jid in {j["id"] for j in lead.get("/api/jobs").json()}
    other = fresh(sa.app, "pod_lead", "198.51.100.9")
    other.post("/api/session", json={"role": "pod_lead", "pod": pods[1]["id"]})
    assert jid not in {j["id"] for j in other.get("/api/jobs").json()}
    assert other.get(f"/api/jobs/{jid}").status_code == 404 and other.post(f"/api/jobs/{jid}/score-pool").status_code == 404
    assert jid in {j["id"] for j in fresh(sa.app, "recruiter", "198.51.100.10").get("/api/jobs").json()}  # not pod-scoped: sees every pod
    r = lead.post(f"/api/jobs/{jid}/score-pool")
    assert r.status_code == 202
    wait_run(lead, r.json()["run_id"])
    with sa.app_.state.db.tx(None) as cur:  # the pool came only from the lead's own pod's jobs
        cur.execute("SELECT DISTINCT sj.pod_id FROM cv_documents d JOIN cv_documents s ON s.id=(d.parsed_meta->>'pool_from')::bigint"
                    " JOIN jobs sj ON sj.id=s.job_id WHERE d.job_id=%s", (jid,))
        assert {r["pod_id"] for r in cur.fetchall()} <= {pods[0]["id"]}


def test_fifteen_must_haves_create_and_score(hcm):
    c = fresh(hcm.app, "recruiter", "198.51.100.11")
    words = ["credit", "loan", "financial", "risk", "basel", "english", "portfolio", "collateral", "covenant", "ifrs",
             "appraisal", "corporate", "banking", "analysis", "rating"]
    mh = [{"text": f"{w.title()} experience", "keywords": [w]} for w in words]
    r = c.post("/api/jobs", json={"title": "Fifteen Point Credit Role", "criteria": {**CRIT, "role_family": "credit", "must_haves": mh}})
    assert r.status_code == 201, r.text
    jid = r.json()["id"]
    got = c.get(f"/api/jobs/{jid}").json()["criteria"]["must_haves"]
    assert [m["id"] for m in got] == [f"m{i}" for i in range(1, 16)]
    run = wait_run(c, c.post(f"/api/jobs/{jid}/score-pool").json()["run_id"])
    assert run["status"] == "done"
    rows = c.get(f"/api/jobs/{jid}/ranked").json()["rows"]
    assert rows and all(len(x["must_haves"]) == 15 and "/15 must-haves" in x["reason"] for x in rows if x["screened_by"] != "needs_person")
    too_many = [{"text": f"Item {i}", "keywords": [f"item{i}"]} for i in range(31)]
    assert c.post("/api/jobs", json={"title": "Too Many", "criteria": {**CRIT, "must_haves": too_many}}).status_code == 422
    text = "Credit Officer\nRequirements\n" + "\n".join(f"- {w.title()} work in a bank" for w in words) + "\n"
    d = c.post("/api/jobs/draft", json={"text": text}).json()
    assert len(d["criteria"]["must_haves"]) == 15
