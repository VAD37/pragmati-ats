import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace

import pytest
from ats_core import run_budget
from ats_core.config import load_tenant
from ats_core.db import DB, J
from ats_core.pipeline.extract import AnthropicAI
from ats_core.prices import DEFAULT_MODEL
from conftest import drop, make_client, tenant_by_mode

REQUEST = {"model": DEFAULT_MODEL, "max_tokens": 10, "messages": []}
HOLD = run_budget._microusd(DEFAULT_MODEL, len(json.dumps(REQUEST).encode()) + 2048, REQUEST["max_tokens"])


@pytest.fixture
def monthly_db():
    _app, url, name = make_client("standalone")
    db = DB(url)
    try:
        db.migrate()
        with db.tx() as cur:
            cur.execute("INSERT INTO jobs(id,title,criteria) VALUES ('budget', 'Budget', %s)", (J({}),))
        yield db, load_tenant(tenant_by_mode("standalone"))
    finally:
        db.close()
        drop(name)


def running(db):
    with db.tx() as cur:
        cur.execute("INSERT INTO runs(job_id, status) VALUES ('budget', 'running') RETURNING id")
        return cur.fetchone()["id"]


def ledger(db, amount, *, credited=False, screened_by="ai"):
    with db.tx() as cur:
        cur.execute("INSERT INTO ai_calls(cost_usd, credited, provider, screened_by) VALUES (%s,%s,'anthropic',%s)",
                    (f"{amount / 1_000_000:.6f}", credited, screened_by))


def set_limit(monkeypatch, amount):
    limit = f"{amount / 1_000_000:.6f}"
    monkeypatch.setenv("AI_BUDGET_USD", limit)
    monkeypatch.setenv("AI_HARD_CAP_USD", limit)


def test_distinct_runs_share_one_monthly_cap(monthly_db, monkeypatch):
    db, tenant = monthly_db
    ledger(db, 100)
    set_limit(monkeypatch, 100 + 2 * HOLD)
    runs = [running(db) for _ in range(6)]
    ready = Barrier(len(runs))

    def start(rid):
        ready.wait(timeout=15)
        with run_budget.screening_run(db, rid, tenant=tenant):
            try:
                return run_budget.reserve(REQUEST).amount
            except run_budget.RunLimit:
                return 0

    with ThreadPoolExecutor(len(runs)) as pool:
        assert sorted(pool.map(start, runs)) == [0, 0, 0, 0, HOLD, HOLD]

    # A fresh pool still sees the committed holds, including attempts with unknown outcomes.
    reopened = DB(db.url)
    try:
        rid = running(reopened)
        with run_budget.screening_run(reopened, rid, tenant=tenant), pytest.raises(run_budget.RunLimit):
            run_budget.reserve(REQUEST)
    finally:
        reopened.close()


def test_settlement_counts_usage_once_and_includes_drafts(monthly_db, monkeypatch):
    db, tenant = monthly_db
    ledger(db, 50)
    set_limit(monkeypatch, 50 + 10 + 20 + HOLD)
    provider = SimpleNamespace(calls=0)

    def reply(**_request):
        provider.calls += 1
        return SimpleNamespace(usage=SimpleNamespace(input_tokens=100, output_tokens=0))

    provider.messages = SimpleNamespace(create=reply)
    ai = AnthropicAI(client=provider)
    with run_budget.screening_run(db, running(db), tenant=tenant):
        ai._create(**REQUEST)
    # The adapter settled 10 microdollars before its caller wrote the same billed usage.
    ledger(db, 10)
    ledger(db, 20, screened_by="job_draft")
    spent_run = running(db)
    with db.tx() as cur:
        cur.execute("UPDATE runs SET committed_microusd=%s WHERE id=%s", (run_budget.LIMIT_MICROUSD, spent_run))
    with run_budget.screening_run(db, spent_run, tenant=tenant), pytest.raises(run_budget.RunLimit):
        run_budget.reserve(REQUEST)
    # The rejected run left no monthly hold behind.
    with run_budget.screening_run(db, running(db), tenant=tenant):
        run_budget.reserve(REQUEST)
    with run_budget.screening_run(db, running(db), tenant=tenant), pytest.raises(run_budget.RunLimit):
        ai._create(**REQUEST)
    assert provider.calls == 1


def test_credit_stays_separate_and_monthly(monthly_db, monkeypatch):
    db, tenant = monthly_db
    tenant.raw["allowance"] = {"credited_month_usd": (HOLD + 10) / 1_000_000}
    set_limit(monkeypatch, 0)
    ledger(db, 10, credited=True)
    with run_budget.screening_run(db, running(db), tenant=tenant), pytest.raises(run_budget.RunLimit):
        run_budget.reserve(REQUEST)
    with run_budget.screening_run(db, running(db), tenant=tenant, credited=True):
        run_budget.reserve(REQUEST)
    with run_budget.screening_run(db, running(db), tenant=tenant, credited=True), pytest.raises(run_budget.RunLimit):
        run_budget.reserve(REQUEST)
