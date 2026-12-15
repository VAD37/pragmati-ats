"""Real provider spend: a call counts as billed only by stored facts (provider 'anthropic', not a cache hit, cost or tokens > 0)."""
import pytest
from ats_core import metrics
from ats_core.pipeline.extract import AnthropicAI, MockAI
from conftest import ROOT, as_role, drop, make_client
from fastapi.testclient import TestClient
from test_degraded import job, upload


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


def test_clients_name_their_provider():
    assert MockAI.provider == "mock" and AnthropicAI.provider == "anthropic"


def test_mock_calls_are_priced_but_never_billed(env):
    c = env
    upload(c, job(c), ["rs1", "rs2"])
    with c.app.state.db.tx() as cur:
        cur.execute("SELECT count(*) AS n, COALESCE(sum(cost_usd),0) AS s, count(*) FILTER (WHERE billed) AS b FROM ai_calls"
                    " WHERE provider='mock' AND NOT cache_hit")
        r = cur.fetchone()
    assert r["n"] >= 2 and float(r["s"]) > 0 and r["b"] == 0  # MockAI reports a price; the row is still not billed
    m = c.get("/api/inspector/metrics").json()
    assert m["real_cost_usd_total"] == 0 and m["billed_calls"] == 0
    assert m["cost_per_billed_call_usd"] is None
    assert set(metrics.PURPOSES) <= set(m["cost_by_purpose"])
    for key in ("cache_hit_rate", "cost_per_run_usd", "budget", "time_to_decision_s"):  # existing fields stay
        assert key in m


def test_billed_rows_by_fact_and_purpose(env):
    c = env
    with c.app.state.db.tx() as cur:
        cur.execute("INSERT INTO runs(job_id, status, total, kind) VALUES (%s,'done',1,'pool') RETURNING id", (job(c),))
        pool = cur.fetchone()["id"]
        cur.execute("DELETE FROM ai_calls")
        rows = [  # provider, cache_hit, cost, tokens_in, screened_by, run
            ("anthropic", False, 0.002, 900, "ai", None),        # billed, other (no run)
            ("anthropic", False, 0.004, 1200, "second_pass", None),  # billed, second check
            ("anthropic", False, 0.001, 300, "job_draft", None),  # billed, job draft
            ("anthropic", False, 0.003, 800, "ai", pool),        # billed, pool ranking
            ("anthropic", True, 0, 0, "ai", None),               # cache hit: not billed
            ("anthropic", False, 0, 0, "rules_only", None),      # keyword fallback, no tokens: not billed
            ("mock", False, 0.05, 900, "ai", None),              # mock: not billed
            (None, False, 0.0, 0, "ai", None),                   # no client (AI off): not billed
            ("unrecorded", False, 0.07, 900, "ai", None),        # backfilled pre-117 row: billed, shown apart
        ]
        for p, hit, cost, tin, sb, rid in rows:
            cur.execute("INSERT INTO ai_calls(provider, cache_hit, cost_usd, tokens_in, tokens_out, screened_by, run_id) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                        (p, hit, cost, tin, 10 if tin else 0, sb, rid))
        cur.execute("SELECT purpose, billed FROM ai_calls ORDER BY id")
        got = cur.fetchall()
        m = metrics.real_spend(cur)
    assert [g["billed"] for g in got] == [True, True, True, True, False, False, False, False, True]
    assert [g["purpose"] for g in got[:4]] == ["other", "second check", "job draft", "pool ranking"]
    assert m["real_cost_usd_total"] == pytest.approx(0.080)
    assert m["billed_calls"] == 5 and m["billed_tokens_in"] == 4100 and m["billed_tokens_out"] == 50
    assert m["cost_per_billed_call_usd"] == pytest.approx(0.016)
    assert m["cost_by_purpose"]["second check"] == {"usd": 0.004, "calls": 1}
    assert m["cost_by_purpose"]["first-pass scoring"]["calls"] == 0
    assert m["unrecorded_cost_usd"] == pytest.approx(0.07)


def test_migration_backfills_old_priced_rows_as_unrecorded():
    sql = (ROOT / "db/migrations/117_ai_call_billed.sql").read_text(encoding="utf-8")
    assert "SET provider = 'unrecorded' WHERE provider IS NULL AND NOT cache_hit AND cost_usd > 0" in sql
    assert "ADD COLUMN IF NOT EXISTS billed" in sql and "ADD COLUMN IF NOT EXISTS provider" in sql


def test_export_carries_billed_and_purpose(env):
    c = env
    upload(c, job(c), ["rs3"])
    rows = c.get("/api/telemetry/export?what=ai_calls&format=json").json()
    assert rows and {"provider", "billed", "purpose"} <= set(rows[0])
    assert all(r["billed"] is False for r in rows)
