"""Degraded mode: persistent provider hold, one ticket, probe, keyword confirm, guest disclosure, credited re-score, monthly allowance."""
import asyncio
import re
from pathlib import Path

import pytest
from ats_core.pipeline.extract import AIError, AIQuota, MockAI
from conftest import as_role, cv_text, drop, make_client, wait_run
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
UNASSESSED = ("low_confidence", "refusal")  # a seeded CV the fixture cache records as "the AI could not assess it" (carbon treasury dealer)


class LimitAI(MockAI):
    """Fake provider: limit reached until `.up` is set."""

    up = False

    def assess(self, masked, crit, prompt_version):
        if not self.up:
            self.calls += 1
            raise AIQuota("400 usage limit")
        return super().assess(masked, crit, prompt_version)

    def ping(self):
        self.calls += 1
        if not self.up:
            raise AIQuota("still limited")


@pytest.fixture
def env():
    app, _url, name = make_client("with_hcm")
    try:
        with TestClient(app) as c:
            as_role(c, "fde")
            c.post("/api/admin/reset?wait=1")
            yield c
    finally:
        drop(name)


def job(c):
    return next(j for j in c.get("/api/jobs").json() if j["confidentiality"] == "standard")["id"]


def upload(c, jid, tags):
    r = c.post(f"/api/jobs/{jid}/cvs", files=[("files[]", (f"{t}.txt", cv_text(t), "text/plain")) for t in tags])
    assert r.status_code == 202
    return wait_run(c, r.json()["run_id"])


def flush(c):
    asyncio.run(c.app.state.outbox.run_once())


def rows(c, jid):
    return c.get(f"/api/jobs/{jid}/ranked").json()["rows"]


def test_provider_limit_one_ticket_restart_probe_credited_rescore(env):
    c = env
    eng = c.app.state.engine
    eng.ai = ai = LimitAI(model=eng.tenant.model)
    jid = job(c)
    upload(c, jid, [f"a{i}" for i in range(20)])
    assert ai.calls <= 4 + 0  # concurrency: only the first in-flight calls reach the provider
    flush(c)
    evs = c.get("/api/inspector/events").json()
    assert len([e for e in evs if e["name"] == "incident.opened"]) == 1
    assert len([e for e in evs if e["name"] == "support.ticket_opened"]) == 1
    assert any(e["name"] == "run.degraded" for e in evs)
    h = c.get("/api/health").json()
    assert h["degraded"]["cause"] == "provider_limit" and h["degraded"]["ticket"]["id"].startswith("SUP-")
    assert h["degraded"]["ticket"]["target_minutes"] == 15 and h["degraded"]["message_key"]
    assert sum(r["keyword_only"] and r["fallback_reason"] not in UNASSESSED for r in rows(c, jid)) == 20
    # restart keeps the hold: a fresh Engine with a healthy AI still does not call it
    from ats_core.engine import Engine
    eng2 = Engine(eng.tenant, eng.db, MockAI(model=eng.tenant.model))
    assert eng2.make_ctx().fault == "provider_limit"
    assert c.get("/api/inspector/health").json()["current"]["cause"] == "provider_limit"
    # still limited: probe fails, hold stays; re-score is refused
    assert c.post("/api/ai/probe").json()["resolved"] is False
    assert c.post(f"/api/jobs/{jid}/rescore-ai", json={"scope": "fallback"}).status_code == 409
    est = c.post(f"/api/jobs/{jid}/estimate", json={"n_files": 2}).json()
    assert est["degraded"] is True and est["modal"] is False and est["modal_kind"] == "degraded_notice"
    # probe resolves and auto re-scores credited
    ai.up = True
    r = c.post("/api/ai/probe").json()
    assert r["resolved"] and r["rescored"] and r["rescored"][0]["n"] == 20
    flush(c)
    assert c.get("/api/health").json()["degraded"] is None
    assert not any(x["keyword_only"] and x["fallback_reason"] not in UNASSESSED for x in rows(c, jid))
    ev = c.get("/api/inspector/events").json()
    assert any(e["name"] == "incident.resolved" for e in ev) and any(e["name"] == "ai.rescored" for e in ev)
    with c.app.state.db.tx() as cur:
        cur.execute("SELECT count(*) AS n FROM ai_calls WHERE credited")
        assert cur.fetchone()["n"] == 20
        cur.execute("SELECT status FROM support_tickets")
        assert [t["status"] for t in cur.fetchall()] == ["closed"]
    ih = c.get("/api/inspector/health").json()
    assert ih["windows"][0]["cvs_affected"] >= 20 and ih["fallback_share"] > 0 and "keyword_sent_share" in ih and ih["degraded_minutes"] >= 0
    assert c.get("/api/allowance").json()["spent_usd"] < 1  # credited rows are not counted


def test_no_probe_while_kill_switch(env):
    c = env
    c.app.state.engine.ai = ai = LimitAI(model="m")
    jid = job(c)
    upload(c, jid, ["k1"])
    c.post("/api/inspector/kill", json={"ai_on": False, "reason": "test"})
    n = ai.calls
    assert c.post("/api/ai/probe").json() == {"skipped": "kill_switch"}
    assert ai.calls == n
    assert c.get("/api/health").json()["degraded"]["cause"] == "kill_switch"


def test_confirm_keyword_only_guest_disclosure_and_rescore_note(env):
    c = env
    jid = job(c)
    c.post("/api/inspector/kill", json={"ai_on": False, "reason": "demo kill"})
    upload(c, jid, ["g1", "g2"])
    ids = [r["cv_id"] for r in rows(c, jid) if r["keyword_only"] and r["fallback_reason"] not in UNASSESSED]
    assert len(ids) == 2
    notes = {str(i): "Manually reviewed Java development experience" for i in ids}
    sid = c.post("/api/shortlists", json={"job_id": jid, "cv_ids": ids, "rationales": notes}).json()["id"]
    r = c.post(f"/api/shortlists/{sid}/links", json={"expiry_hours": 24, "blind": True})  # AI paused: the second check could not run either
    assert r.status_code == 409 and r.json()["needs_confirm_unchecked"] is True and r.json()["n"] == 2
    r = c.post(f"/api/shortlists/{sid}/links", json={"expiry_hours": 24, "blind": True, "confirm_unchecked": True})
    assert r.status_code == 409 and r.json() == {"needs_confirm": True, "keyword_only_count": 2}
    r = c.post(f"/api/shortlists/{sid}/links", json={"expiry_hours": 24, "blind": True, "confirm_keyword_only": True, "confirm_unchecked": True})
    assert r.status_code == 200 and r.json()["keyword_only_count"] == 2
    g = c.get(r.json()["url"].replace("/g/", "/api/guest/")).json()
    assert g["disclosure"] == {"keyword_only_count": 2, "text_key": "keyword_screened"}
    assert all(p["keyword_only"] and p["score"] is None for p in g["profiles"])
    # AI back: manual re-score, sender is noted, guest link untouched
    c.post("/api/inspector/kill", json={"ai_on": True})
    r = c.post(f"/api/jobs/{jid}/rescore-ai", json={"scope": "fallback"})
    assert r.status_code == 202 and r.json()["n"] == 2 and r.json()["est_cost_usd"] > 0
    wait_run(c, r.json()["run_id"])
    ev = c.get("/api/inspector/events").json()
    assert any(e["name"] == "link.rescored_note" for e in ev)
    assert c.get(f"/api/shortlists/{sid}").json()["links"][0]["rescored_note"]["k"] == 2
    with c.app.state.db.tx() as cur:  # not a provider incident: counted against the allowance
        cur.execute("SELECT count(*) AS n FROM ai_calls WHERE credited")
        assert cur.fetchone()["n"] == 0
    assert c.post(f"/api/jobs/{jid}/rescore-ai", json={"scope": "fallback"}).status_code == 409  # nothing left
    clean = c.post(f"/api/shortlists/{sid}/links", json={"expiry_hours": 24, "confirm_unchecked": True})
    assert clean.status_code == 200 and clean.json()["keyword_only_count"] == 0


def test_monthly_allowance_request_flow(env):
    c = env
    eng = c.app.state.engine
    eng.tenant.raw.setdefault("ai", {})["default_budget_usd"] = 0.0
    import os
    os.environ["AI_BUDGET_USD"] = "0"
    try:
        jid = job(c)
        upload(c, jid, ["b1"])
        assert c.get("/api/health").json()["degraded"]["cause"] == "tenant_budget"
        assert c.get("/api/allowance").json()["cap_usd"] == 0
        assert c.post("/api/allowance/requests", json={"amount_usd": 5, "reason": "too short"}).status_code in (403, 422)
        c.post("/api/session", json={"role": "admin", })
        assert c.post("/api/allowance/requests", json={"amount_usd": 5, "reason": "too short"}).status_code == 422
        r = c.post("/api/allowance/requests", json={"amount_usd": 5, "reason": "Need more allowance for the hiring push"})
        assert r.status_code == 201 and r.json()["ticket"]["id"].startswith("SUP-") and r.json()["ticket"]["target_minutes"] == 240
        rid = r.json()["id"]
        assert c.post(f"/api/allowance/requests/{rid}/approve").status_code == 403  # admin is not the approver
        c.post("/api/session", json={"role": "fde", })
        a = c.post(f"/api/allowance/requests/{rid}/approve").json()
        assert a["status"] == "approved"
        assert c.get("/api/allowance").json()["cap_usd"] == 0  # open role switching: an approval never lifts spend above AI_BUDGET_USD
        os.environ["AI_HARD_CAP_USD"] = "100"  # an operator-set ceiling lets approvals count again
        al = c.get("/api/allowance").json()
        assert al["cap_usd"] == 5.0 and al["requests"][0]["status"] == "approved"
        assert c.post(f"/api/allowance/requests/{rid}/approve").status_code == 409
        upload(c, jid, ["b2"])
        assert c.get("/api/health").json()["degraded"] is None
        r2 = c.post("/api/allowance/requests", json={"amount_usd": 5, "reason": "Another request long enough"})
        c.post("/api/session", json={"role": "admin", })
        r2 = c.post("/api/allowance/requests", json={"amount_usd": 5, "reason": "Another request long enough"}).json()
        c.post("/api/session", json={"role": "fde", })
        assert c.post(f"/api/allowance/requests/{r2['id']}/decline", json={"note": "later"}).json()["status"] == "declined"
        names = [e["name"] for e in c.get("/api/inspector/events").json()]
        assert {"allowance.requested", "allowance.approved", "allowance.declined"} <= set(names)
    finally:
        os.environ["AI_BUDGET_USD"] = "100"
        os.environ.pop("AI_HARD_CAP_USD", None)


def test_month_spend_excludes_old_months(env):
    c = env
    base = c.get("/api/allowance").json()["spent_usd"]
    with c.app.state.db.tx() as cur:
        cur.execute("INSERT INTO ai_calls(cost_usd, ts, screened_by) VALUES (3, now() - interval '40 days', 'ai')")
        cur.execute("INSERT INTO ai_calls(cost_usd, screened_by, credited) VALUES (2, 'ai', true)")
        cur.execute("INSERT INTO ai_calls(cost_usd, screened_by) VALUES (1, 'ai')")
    assert c.get("/api/allowance").json()["spent_usd"] == pytest.approx(base + 1.0)


def test_core_has_no_client_names():
    bad = re.compile(r"carbon|silico|peoplecore|paysync|bench.?erp", re.IGNORECASE)
    for f in [*(ROOT / "core/ats_core").rglob("*.py"), ROOT / "db/migrations/102_degraded_mode.sql"]:
        assert not bad.search(f.read_text()), f
    assert AIError  # imported for fakes


def test_allowance_cap_hook_absent_without_env(env, monkeypatch):
    monkeypatch.delenv("ATS_TEST_HOOKS", raising=False)
    env.post("/api/session", json={"role": "fde", })
    assert env.post("/api/admin/test/allowance-cap", json={"cap_usd": 0}).status_code == 404


def test_allowance_cap_hook_with_env():
    import os

    os.environ["ATS_TEST_HOOKS"] = "1"
    try:
        app, _url, name = make_client("with_hcm")
        with TestClient(app) as c:
            c.post("/api/session", json={"role": "fde", })
            c.post("/api/admin/reset?wait=1")
            assert c.post("/api/admin/test/allowance-cap", json={"cap_usd": 0.0001}).status_code == 200
            assert c.get("/api/allowance").json()["cap_usd"] == 0.0001
            c.post("/api/session", json={"role": "admin", })
            assert c.post("/api/admin/test/allowance-cap", json={"cap_usd": 5}).status_code == 403  # fde only
            c.post("/api/session", json={"role": "fde", })
            c.post("/api/admin/test/allowance-cap", json={"cap_usd": None})
            assert c.get("/api/allowance").json()["cap_usd"] > 0.0001
        drop(name)
    finally:
        os.environ.pop("ATS_TEST_HOOKS", None)
