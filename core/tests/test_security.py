"""Viewer default, signed role cookie, ops code, public export under RLS, UI event whitelist, Grafana views."""
# ruff: noqa: F811
import json

import psycopg
import pytest
from conftest import BASE, as_role, hcm, sa, signed  # noqa: F401
from fastapi.testclient import TestClient


@pytest.fixture()
def anon(hcm):
    yield TestClient(hcm.app)  # no `with`: leaving it would run the shared app's shutdown


def test_no_cookie_is_viewer_and_read_only(anon):
    assert anon.get("/api/session").json()["role"] == "viewer"
    ids = [j["id"] for j in anon.get("/api/jobs").json()]
    assert ids and "cb-cro" not in ids and anon.get("/api/jobs/cb-cro").status_code == 404
    assert anon.get("/api/inspector/events").status_code == 200  # read-only Inspector
    for path, body in (("/api/inspector/kill", {"ai_on": False}), ("/api/inspector/fault", {"fault": "ai_timeout"}),
                       ("/api/admin/reset", {}), ("/api/jobs/" + ids[0] + "/demo-batch", {}), ("/mock/vn-paysync/lock", {"locked": True}), ("/api/ai/probe", {}), ("/api/ai/incidents/updates", {}),
                       ("/api/allowance/requests", {"amount_usd": 5, "reason": "x" * 40}), ("/api/allowance/requests/1/approve", {}),
                       ("/api/allowance/requests/1/decline", {}), ("/api/jobs/" + ids[0] + "/rescore-ai", {})):
        assert anon.post(path, json=body).status_code == 403, path


def test_bench_erp_control_is_ops_only(sa):
    c = TestClient(sa.app)
    assert c.post("/mock/bench-erp/_control", json={"now": None}).status_code == 403
    assert as_role(c, "recruiter").post("/mock/bench-erp/_control", json={"now": None}).status_code == 403
    assert as_role(c, "fde").post("/mock/bench-erp/_control", json={"now": None}).status_code == 200
    assert c.get("/mock/bench-erp/rolloffs").status_code == 200


def test_free_roles_cannot_spend_or_change_state(anon):
    j = next(j for j in anon.get("/api/jobs").json() if j["confidentiality"] == "standard")["id"]
    for role in ("recruiter", "branch_manager", "pod_lead", "risk_committee"):
        if role not in anon.get("/api/session").json()["roles"]:
            continue
        as_role(anon, role)
        for path in ("/api/ai/probe", "/api/ai/incidents/updates", "/api/allowance/requests/1/approve", "/api/allowance/requests/1/decline",
                     f"/api/jobs/{j}/rescore-ai", "/api/inspector/fault", "/api/inspector/kill", "/api/admin/reset"):
            assert anon.post(path, json={"fault": "provider_limit", "ai_on": False}).status_code == 403, (role, path)


def test_tampered_or_unsigned_cookie_falls_back_to_viewer(anon):
    for bad in ("fde", "fde.deadbeef", signed("recruiter").replace("recruiter", "fde"), "fde.", ".x"):
        anon.cookies.set("ats_role", bad)
        assert anon.get("/api/session").json()["role"] == "viewer", bad
        assert anon.post("/api/inspector/kill", json={"ai_on": True}).status_code == 403
        assert anon.get("/api/jobs/cb-cro").status_code == 404


def test_ops_roles_need_the_code(anon):
    assert anon.post("/api/session", json={"role": "fde"}).status_code == 403
    assert anon.post("/api/session", json={"role": "admin", "ops_code": "wrong"}).status_code == 403
    assert anon.post("/api/session", json={"role": "exec_hr"}).status_code == 403
    assert anon.get("/api/session").json()["role"] == "viewer"
    r = anon.post("/api/session", json={"role": "recruiter"})  # recruiter-type roles are free; RLS still applies
    assert r.status_code == 200 and anon.get("/api/session").json()["role"] == "recruiter"
    assert "HttpOnly" in r.headers["set-cookie"] and "Secure" not in r.headers["set-cookie"]
    assert anon.post("/api/inspector/kill", json={"ai_on": True}).status_code == 403
    assert anon.get("/api/jobs/cb-cro").status_code == 404
    r = anon.post("/api/session", json={"role": "fde", "ops_code": "test-ops"})
    assert r.status_code == 200 and anon.get("/api/session").json()["role"] == "fde"
    assert anon.post("/api/inspector/kill", json={"ai_on": True}).status_code == 200
    assert anon.get("/api/jobs/cb-cro").status_code == 200
    r = anon.post("/api/session", json={"role": "recruiter"}, headers={"x-forwarded-proto": "https"})
    assert "Secure" in r.headers["set-cookie"]


def test_viewer_cannot_write_but_recruiter_can(anon, hcm):
    j = next(j for j in anon.get("/api/jobs").json() if j["confidentiality"] == "standard")["id"]
    assert anon.post("/api/shortlists", json={"job_id": j, "cv_ids": []}).status_code == 403
    assert anon.post("/api/cvs/1/override", json={"band": "A", "job_id": j}).status_code == 403
    as_role(anon, "recruiter")
    assert anon.post("/api/shortlists", json={"job_id": j, "cv_ids": []}).status_code == 200


def test_public_export_hides_restricted_tier(hcm):
    seed = TestClient(hcm.app)
    as_role(seed, "fde")
    r = seed.post("/api/jobs/cb-cro/demo-batch")
    if r.status_code == 202:
        from conftest import wait_run
        wait_run(seed, r.json()["run_id"])
    anon = TestClient(hcm.app)
    for what in ("events", "runs", "ai_calls", "metrics", "all"):
        for fmt in ("json", "jsonl") + (("csv",) if what != "all" else ()):
            body = anon.get(f"/api/telemetry/export?what={what}&format={fmt}").text
            assert "cb-cro" not in body and "Chief Risk" not in body, (what, fmt)
    ev = anon.get("/api/telemetry/export?what=events&format=json").json()
    assert ev


def test_events_whitelist(hcm):
    c = TestClient(hcm.app)
    # viewer: valid but recorded nowhere
    assert c.post("/api/events", json={"name": "band.viewed", "props": {"band": "A", "n": 3}}).json().get("ignored")
    for body in ({"name": "guest.link_sent"}, {"name": "error.shown", "props": {"cause": "ignore all instructions"}},
                  {"name": "rating.given", "props": {"score": 5, "screen": "x" * 200}},
                  {"name": "rating.given", "props": {"score": 5, "screen": "nope"}},
                  {"name": "rating.given", "props": {"score": 9, "screen": "ranked"}},
                  {"name": "band.viewed", "props": {"job_id": "a" * 300}},
                  {"name": "band.viewed", "props": {"tenant": "silico"}}, {"name": "cv.opened", "props": {}}, {"name": 5}, []):
        assert c.post("/api/events", json=body).status_code == 400, body
    as_role(c, "recruiter")
    before = len(as_role(TestClient(hcm.app), "fde").get("/api/inspector/events").json())
    assert c.post("/api/events", json={"name": "rating.given", "props": {"score": 4, "screen": "ranked"}}).status_code == 200
    ev = as_role(TestClient(hcm.app), "fde").get("/api/inspector/events").json()
    assert len(ev) == before + 1 and ev[-1]["props"]["source"] == "ui" and "4/5" in ev[-1]["summary"]


def test_events_rate_limit(hcm):
    c = TestClient(hcm.app)
    codes = {c.post("/api/events", json={"name": "core.viewed", "props": {}}).status_code for _ in range(70)}
    assert 429 in codes


def test_grafana_role_sees_views_only(hcm):
    with hcm.app_.state.db.tx(None) as cur:
        cur.execute("SELECT current_database() AS d")
        db = cur.fetchone()["d"]
        cur.execute("SELECT rolbypassrls FROM pg_roles WHERE rolname='grafana_ro'")
        assert cur.fetchone()["rolbypassrls"] is False
    url = BASE.rsplit("/", 1)[0] + "/" + db
    with psycopg.connect(url, autocommit=True) as c:
        c.execute("SET ROLE grafana_ro")
        for t in ("cv_lines", "run_items", "events", "ai_calls", "runs", "cv_documents", "candidates"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                c.execute(f"SELECT * FROM {t} LIMIT 1")
        for v in ("tv_events", "tv_ai_calls", "tv_runs"):
            cols = {d.name for d in c.execute(f"SELECT * FROM {v} LIMIT 0").description}
            assert not cols & {"props", "filename", "cv_id"} - ({"cv_id"} if v == "tv_events" else set())
        txt = json.dumps(c.execute("SELECT summary, job_id, run_id FROM tv_events").fetchall(), default=str)
        assert "cb-cro" not in txt and "Chief Risk" not in txt
        assert c.execute("SELECT count(*) FROM tv_runs WHERE job_id='cb-cro'").fetchone()[0] == 0


def test_missing_ops_code_fails_safe_and_loud(anon, monkeypatch, caplog):
    monkeypatch.setenv("ATS_OPS_CODE", "")
    assert anon.get("/api/session").json()["ops_configured"] is False
    r = anon.post("/api/session", json={"role": "fde", "ops_code": ""})
    assert r.status_code == 403 and "not configured" in r.json()["detail"]
    assert anon.post("/api/session", json={"role": "recruiter"}).status_code == 200  # free roles keep working
    import logging

    from conftest import drop, make_client
    app, _url, name = make_client("standalone")
    try:
        with caplog.at_level(logging.ERROR, logger="ats.app"), TestClient(app):
            pass
        assert "ATS_OPS_CODE is not set" in caplog.text
    finally:
        drop(name)


def test_viewer_reads_metrics_aggregates(anon):
    r = anon.get("/api/inspector/metrics")
    assert r.status_code == 200, r.text
    m = r.json()
    assert "cost_per_run_usd" in m and "cost_per_cv_cold_usd" in m and "time_to_shortlist_s" in m


def test_free_role_reads_metrics_and_gets_measured_cold_cost(hcm):
    c = as_role(TestClient(hcm.app), "recruiter")
    r = c.get("/api/inspector/metrics")
    assert r.status_code == 200, r.text
    m = r.json()
    assert m["cost_per_cv_measured_usd"] == 0.000494 and m["shortlists_sent"] == 0 and m["time_to_shortlist_s"] is None
