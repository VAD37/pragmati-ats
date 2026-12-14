"""Cost truth: one price table, fail-closed on unknown models, billed-but-unlogged replies, warn once, ICT month, approval controls."""
import pytest
from ats_core.pipeline.extract import AIRefusal, AnthropicAI, MockAI
from ats_core.prices import PRICES, UnknownModel, cost_usd
from conftest import as_role, drop, make_client
from fastapi.testclient import TestClient
from test_degraded import job, upload

MEASURED_PER_CV = 0.00055  # Inspector, live, 14 Dec 2026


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


def test_one_price_table_haiku_55():
    assert PRICES["claude-haiku-5-5"][:2] == (0.10, 0.50)
    assert cost_usd("claude-haiku-5-5", 1_000_000, 1_000_000) == pytest.approx(0.60)
    import sys
    sys.path.insert(0, "scripts")
    import ai_ledger
    assert ai_ledger.PRICES == PRICES  # the bench ledger loads the same file


def test_unknown_model_fails_closed():
    with pytest.raises(UnknownModel):
        cost_usd("claude-nope-9", 1, 1)
    with pytest.raises(ValueError):
        AnthropicAI(model="claude-nope-9")
    import sys
    sys.path.insert(0, "scripts")
    import ai_ledger
    with pytest.raises(ValueError, match="no price"):  # a second copy of the class (loaded by path), same base
        ai_ledger.estimate_usd("claude-nope-9", 1000, 100)


def test_tenant_yaml_has_no_price_numbers():
    from conftest import ROOT
    for p in (ROOT / "tenants").glob("*.yaml"):
        assert "price_in" not in p.read_text() and "price_out" not in p.read_text(), p


def test_estimate_matches_measured_within_20pct(env):
    c = env
    t = c.app.state.tenant
    assert t.est_cost_per_cv() == pytest.approx(MEASURED_PER_CV, rel=0.20)
    jid = job(c)
    e = c.post(f"/api/jobs/{jid}/estimate", json={"n_files": 120}).json()
    assert e["est_cost_usd"] == pytest.approx(120 * MEASURED_PER_CV, rel=0.20)
    assert e["est_cost_usd"] < 0.40  # the data-room ceiling per 120 CVs
    e = c.post(f"/api/jobs/{jid}/estimate", json={"demo_batch": True}).json()
    n = max(e["cold_files"], 1)
    assert e["est_cost_usd"] == pytest.approx(n * MEASURED_PER_CV, rel=0.20)


class BilledAI(MockAI):
    """Reply is paid for but unusable: partial JSON, low confidence, or a refusal."""

    mode = "partial"

    def assess(self, masked, crit, prompt_version):
        self.calls += 1
        usage = {"tokens_in": 1000, "tokens_out": 500, "cost_usd": cost_usd(self.model, 1000, 500)}
        if self.mode == "refusal":
            e = AIRefusal("refusal")
            e.usage = usage
            raise e
        if self.mode == "low":
            return {**super().assess(masked, crit, prompt_version), "confidence": 0.1, "usage": usage}
        return {"_partial": True, "usage": usage}


@pytest.mark.parametrize("mode,reason", [("partial", "low_confidence"), ("low", "low_confidence"), ("refusal", "refusal")])
def test_billed_but_unusable_reply_is_logged_and_counts(env, mode, reason):
    c = env
    eng = c.app.state.engine
    eng.ai = ai = BilledAI(model=eng.tenant.model)
    ai.mode = mode
    before = c.get("/api/allowance").json()["spent_usd"]
    upload(c, job(c), [f"bill-{mode}"])
    with eng.db.tx() as cur:
        cur.execute("SELECT * FROM ai_calls WHERE fallback_reason=%s AND screened_by='rules_only' AND cost_usd>0", (reason,))
        r = cur.fetchone()
    assert r and r["tokens_in"] == 1000 and r["tokens_out"] == 500 and r["model"] == eng.tenant.model
    assert float(r["cost_usd"]) == pytest.approx(cost_usd(eng.tenant.model, 1000, 500))
    assert c.get("/api/allowance").json()["spent_usd"] == pytest.approx(before + float(r["cost_usd"]), abs=1e-6)


def test_warn_fires_once_per_month_and_overview_shows_it(env, monkeypatch):
    c = env
    eng = c.app.state.engine
    monkeypatch.setenv("AI_BUDGET_WARN_USD", "2")
    with eng.db.tx() as cur:
        cur.execute("INSERT INTO ai_calls(cost_usd, screened_by) VALUES (2.5, 'ai')")
    assert c.get("/api/allowance").json()["warned"] is False
    eng.make_ctx()
    eng.make_ctx()
    ev = [e for e in c.get("/api/inspector/events").json() if e["name"] == "budget.warned"]
    assert len(ev) == 1
    al = c.get("/api/allowance").json()
    assert al["warned"] is True and al["warn_usd"] == 2.0


def test_allowance_month_is_ict(env):
    c = env
    eng = c.app.state.engine
    start = "(date_trunc('month', now() AT TIME ZONE 'Asia/Ho_Chi_Minh') AT TIME ZONE 'Asia/Ho_Chi_Minh')"
    base = c.get("/api/allowance").json()["spent_usd"]
    with eng.db.tx() as cur:
        cur.execute(f"INSERT INTO ai_calls(cost_usd, ts, screened_by) VALUES (7, {start} - interval '1 hour', 'ai')")  # last ICT month
        cur.execute(f"INSERT INTO ai_calls(cost_usd, ts, screened_by) VALUES (1, {start} + interval '1 minute', 'ai')")  # this ICT month
    assert c.get("/api/allowance").json()["spent_usd"] == pytest.approx(base + 1.0)
    with eng.db.tx() as cur:
        cur.execute("SELECT to_char(now() AT TIME ZONE 'Asia/Ho_Chi_Minh','YYYY-MM') AS m")
        assert c.get("/api/allowance").json()["month"] == cur.fetchone()["m"]


def ask(c, amount, reason="Need more allowance for the hiring push"):
    return c.post("/api/allowance/requests", json={"amount_usd": amount, "reason": reason})


def test_approval_limits_self_approval_audit_and_billing_line(env):
    c = env
    t = c.app.state.tenant
    t.raw["allowance"] = {"max_request_usd": 25, "max_month_usd": 40, "billing_name": "Test Tenant"}
    as_role(c, "admin")
    assert ask(c, 25.01).status_code == 400  # one request is capped
    r = ask(c, 25)
    assert r.status_code == 201
    rid = r.json()["id"]
    as_role(c, "fde")
    from ats_core import allowance
    with c.app.state.db.tx() as cur:  # the same role asks and approves (a config that lets one role do both): refused
        own = allowance.request(cur, 5, "Need more allowance for the hiring push", "fde", t)["id"]
        with pytest.raises(allowance.AllowanceError) as ei:
            allowance.decide(cur, t, own, True, None, "fde")
        assert ei.value.status == 403
        allowance.decide(cur, t, own, False, "declined", "admin")
    a = c.post(f"/api/allowance/requests/{rid}/approve", json={"note": "burn checked, unique files"})
    assert a.status_code == 200 and a.json()["billing_line"] == "Billed to Test Tenant on the next invoice"
    as_role(c, "admin")
    big = ask(c, 20).json()["id"]
    as_role(c, "fde")
    assert c.post(f"/api/allowance/requests/{big}/approve").status_code == 409  # 25 + 20 > 40 a month
    ev = next(e for e in c.get("/api/inspector/events").json() if e["name"] == "allowance.approved")
    assert ev["actor"] and ev["props"]["approved_by"] == "fde" and ev["props"]["requested_by"] == "admin"
    assert ev["props"]["reason"].startswith("Need more") and ev["props"]["note"] == "burn checked, unique files"


def test_credited_ledger_has_own_cap_and_stops(env):
    from ats_core import allowance
    c = env
    eng = c.app.state.engine
    t = eng.tenant
    t.raw["allowance"] = {**(t.raw.get("allowance") or {}), "credited_month_usd": 2}
    base_spent = c.get("/api/allowance").json()["spent_usd"]
    with eng.db.tx() as cur:
        cur.execute("INSERT INTO ai_calls(cost_usd, screened_by, credited) VALUES (1.5, 'ai', true)")
        assert allowance.credited_left(cur, t) == pytest.approx(0.5)
    al = c.get("/api/allowance").json()
    assert al["spent_usd"] == pytest.approx(base_spent) and al["credited_usd"] == pytest.approx(1.5) and al["credited_cap_usd"] == 2
    assert eng.make_ctx(ignore_budget=True).fault is None
    with eng.db.tx() as cur:
        cur.execute("INSERT INTO ai_calls(cost_usd, screened_by, credited) VALUES (0.6, 'ai', true)")
    assert eng.make_ctx(ignore_budget=True).fault == "budget"  # credited cap reached: the re-score stops
    assert eng.make_ctx().fault is None  # normal scoring is a different ledger


def test_manual_rescore_refused_when_estimate_exceeds_allowance(env):
    c = env
    eng = c.app.state.engine
    jid = job(c)
    upload(c, jid, ["m1", "m2"])
    with eng.db.tx() as cur:  # two rows kept by rules because the AI was off: reason ai_off is not credited
        cur.execute("UPDATE cv_documents SET extraction = extraction || '{\"screened_by\":\"rules_only\",\"fallback_reason\":\"ai_off\"}'::jsonb WHERE job_id=%s", (jid,))
        cur.execute("SELECT count(*) AS n FROM cv_documents WHERE job_id=%s", (jid,))
        n = cur.fetchone()["n"]
    assert n >= 2
    with eng.db.tx() as cur:
        cur.execute("INSERT INTO settings VALUES ('test_cap_usd', '0') ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value")
    r = c.post(f"/api/jobs/{jid}/rescore-ai", json={"scope": "fallback"})
    assert r.status_code == 409 and "allowance_left_usd" in r.json() and r.json()["est_cost_usd"] > 0


def test_ledger_stale_reservation_expires_and_reconciles(tmp_path, monkeypatch):
    import sys
    import time
    sys.path.insert(0, "scripts")
    import ai_ledger as L
    monkeypatch.setenv("ATS_AI_LEDGER", str(tmp_path / "l.jsonl"))
    monkeypatch.setenv("ATS_DEV_AI_START", "2020-01-01")
    L._append({"kind": "reserve", "id": "old", "ts": int(time.time()) - 16 * 60, "tool": "t", "model": "claude-haiku-5-5", "est_usd": 3.0})
    r = L.reserve(1.0, tool="t", model="claude-haiku-5-5")
    assert L.total_usd() == pytest.approx(1.0)  # the crashed 16-minute-old reservation no longer over-counts, the fresh one does
    st = L.reconcile()
    assert [x["id"] for x in st] == ["old"] and L.reconcile() == []
    r.release()
    assert L.total_usd() == 0
