"""No API calls. Real run rows and the Anthropic adapter with a local messages double."""
import asyncio
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import anthropic
import httpx
import pytest
from ats_core import run_budget, views
from ats_core.pipeline.extract import AnthropicAI
from ats_core.prices import DEFAULT_MODEL
from conftest import cv_text


@pytest.fixture
def job_engine(sa):
    engine = sa.app.state.engine
    with engine.db.tx() as cur:
        cur.execute("SELECT id FROM jobs WHERE confidentiality='standard' LIMIT 1")
        job = views.get_job(cur, cur.fetchone()["id"])
    return job, engine


def spent(engine, rid):
    with engine.db.tx() as cur:
        cur.execute("SELECT committed_microusd FROM runs WHERE id=%s", (rid,))
        return cur.fetchone()["committed_microusd"]


def prefill(engine, rid, remaining):
    with engine.db.tx() as cur:
        cur.execute("UPDATE runs SET committed_microusd=%s WHERE id=%s", (run_budget.LIMIT_MICROUSD - remaining, rid))


def test_parallel_holds_and_scope_cleanup(job_engine):
    job, engine = job_engine
    rid = engine.create_run(job["id"], [])
    engine.start_run(rid)
    request = {"model": DEFAULT_MODEL, "max_tokens": 3000, "messages": []}
    with run_budget.screening_run(engine.db, rid):
        hold = run_budget.reserve(request)
        run_budget.settle(hold, DEFAULT_MODEL, SimpleNamespace(input_tokens=1, output_tokens=1))
        assert spent(engine, rid) == 1  # rounds up to a microdollar
        with pytest.raises(run_budget.RunLimit):
            run_budget.reserve({**request, "system": "界" * 40_000})
    assert run_budget.reserve(request) == 0
    prefill(engine, rid, 3 * hold)

    def attempt(_):
        with run_budget.screening_run(engine.db, rid):
            try:
                return run_budget.reserve(request)
            except run_budget.RunLimit:
                return 0

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(attempt, range(16))) == 3 * hold
    assert spent(engine, rid) == 99_000


class Messages:
    def __init__(self, timeout=False, valid=False):
        self.messages = self
        self.calls = 0
        self.timeout = timeout
        self.valid = valid

    def create(self, **kwargs):
        self.calls += 1
        if self.timeout:
            raise anthropic.APITimeoutError(request=httpx.Request("POST", "https://example.invalid"))
        # A malformed reply is still billed.
        content = [SimpleNamespace(type="text", text=json.dumps({"items": [], "confidence": 0.9}))] if self.valid else []
        return SimpleNamespace(usage=SimpleNamespace(input_tokens=1000, output_tokens=400), stop_reason="end_turn", content=content)


def test_retry_needs_fresh_hold(job_engine, monkeypatch):
    job, engine = job_engine
    rid = engine.create_run(job["id"], [])
    engine.start_run(rid)
    fake = Messages(timeout=True)
    ai = AnthropicAI(client=fake)
    monkeypatch.setattr(sys.modules["ats_core.pipeline.extract"], "RETRY_BACKOFF_S", 0)
    prefill(engine, rid, 2000)
    with run_budget.screening_run(engine.db, rid), pytest.raises(run_budget.RunLimit):
        ai._create(model=DEFAULT_MODEL, max_tokens=3000, messages=[])
    assert fake.calls == 1
    assert 98_500 < spent(engine, rid) <= 99_000


def test_cache_then_cold_fallback_and_rescore(job_engine, monkeypatch):
    job, engine = job_engine
    warm = ("warm.txt", cv_text("warmcache"), None)
    cold = ("cold.txt", cv_text("coldtest") + b"Performed integration tests on the order database.\n", None)
    seed = engine.create_run(job["id"], [warm[0]])
    provider = Messages(valid=True)
    monkeypatch.setattr(engine, "ai", AnthropicAI(client=provider))
    engine.run_sync(seed, job, [warm])
    assert provider.calls == 1
    fake = Messages()
    monkeypatch.setattr(engine, "ai", AnthropicAI(client=fake))
    rid = engine.create_run(job["id"], [warm[0], cold[0]])
    prefill(engine, rid, 0)
    engine.run_sync(rid, job, [warm, cold])
    assert fake.calls == 0
    with engine.db.tx() as cur:
        cur.execute("SELECT cache_hit, fallback_reason, cv_id FROM ai_calls WHERE run_id=%s ORDER BY id", (rid,))
        hit, blocked = cur.fetchall()
    assert hit["cache_hit"] and blocked["fallback_reason"] == "budget"
    cv = blocked["cv_id"]
    for remaining, expected in [(0, 0), (99_000, 1)]:
        retry = engine.create_run(job["id"], [f"cv-{cv}"], emit_upload=False)
        prefill(engine, retry, remaining)
        result = engine.rescore_run(retry, job, [{"id": cv, "reason": "ai_quota"}])
        assert fake.calls == expected
        assert spent(engine, retry) == 99_000 - remaining + 300 * expected
        assert result["cost_usd"] == pytest.approx(0.0003 * expected)

def test_concurrent_settlement_cannot_clear_stop(job_engine):
    job, engine = job_engine
    rid = engine.create_run(job["id"], [])
    engine.start_run(rid)
    request = {"model": DEFAULT_MODEL, "max_tokens": 3000, "messages": []}
    with run_budget.screening_run(engine.db, rid):
        first = run_budget.reserve(request)
        second = run_budget.reserve(request)
        run_budget.settle(first, DEFAULT_MODEL, SimpleNamespace(input_tokens=100000, output_tokens=3000))
        run_budget.settle(second, DEFAULT_MODEL, SimpleNamespace(input_tokens=10, output_tokens=0))
        with pytest.raises(run_budget.RunLimit):
            run_budget.reserve(request)


def test_async_upload_exhausted(job_engine, monkeypatch):
    job, engine = job_engine
    fake = Messages()
    monkeypatch.setattr(engine, "ai", AnthropicAI(client=fake))
    files = [(f"doc{i}.txt", cv_text(f"async{i}") + f"Deployed service in region {i} on demand.".encode(), None) for i in range(5)]
    rid = engine.create_run(job["id"], [f[0] for f in files])
    prefill(engine, rid, 0)
    asyncio.run(engine.run_async(rid, job, files))
    assert fake.calls == 0
    with engine.db.tx() as cur:
        cur.execute("SELECT count(*) AS n FROM ai_calls WHERE run_id=%s AND fallback_reason='budget'", (rid,))
        assert cur.fetchone()["n"] == len(files)


def test_unscoped_engine_ingest_only_uses_cache(job_engine, monkeypatch):
    job, engine = job_engine
    doc = cv_text("cachedseed") + b"Conducted quarterly database security audits.\n"
    seed = engine.create_run(job["id"], ["cachedseed.txt"])
    provider = Messages(valid=True)
    monkeypatch.setattr(engine, "ai", AnthropicAI(client=provider))
    engine.run_sync(seed, job, [("cachedseed.txt", doc, None)])
    assert provider.calls == 1
    fake = Messages()
    monkeypatch.setattr(engine, "ai", AnthropicAI(client=fake))
    hit = engine.ingest_cv(job, "cachedseed.txt", doc)
    miss = engine.ingest_cv(job, "newseed.txt", cv_text("newseed") + b"Produced release documentation.\n")
    assert fake.calls == 0
    with engine.db.tx() as cur:
        cur.execute("SELECT cache_hit, fallback_reason FROM ai_calls WHERE cv_id IN (%s, %s) ORDER BY id", (hit, miss))
        cached, denied = cur.fetchall()
    assert cached["cache_hit"] and denied["fallback_reason"] == "budget"


def test_reference_workload_then_exhaustion(job_engine):
    """150 cold assessments at the historical mean fit. Extra work must stop below ten cents."""
    job, engine = job_engine
    rid = engine.create_run(job["id"], [])
    engine.start_run(rid)
    request = {"model": DEFAULT_MODEL, "system": "a" * 8000, "max_tokens": 3000, "messages": []}
    usage = SimpleNamespace(input_tokens=3100, output_tokens=400)
    with run_budget.screening_run(engine.db, rid):
        for _ in range(150):
            run_budget.settle(run_budget.reserve(request), DEFAULT_MODEL, usage)
        assert spent(engine, rid) == 76_500
        with pytest.raises(run_budget.RunLimit):
            for _ in range(100):
                run_budget.settle(run_budget.reserve(request), DEFAULT_MODEL, usage)
        assert 76_500 < spent(engine, rid) <= 99_000


def test_provider_only_preserves_run_state_and_spend_tracking(job_engine, monkeypatch):
    job, engine = job_engine
    rid = engine.create_run(job["id"], [])
    engine.start_run(rid)
    prefill(engine, rid, 0)
    monkeypatch.setenv("AI_BUDGET_USD", "0")
    monkeypatch.setenv("ATS_AI_PROVIDER_ONLY", "on")
    request = {"model": DEFAULT_MODEL, "max_tokens": 3000, "messages": []}
    with run_budget.screening_run(engine.db, rid, tenant=engine.tenant):
        hold = run_budget.reserve(request)
        assert hold.amount > 0
        run_budget.settle(hold, DEFAULT_MODEL, SimpleNamespace(input_tokens=100, output_tokens=20))
        assert spent(engine, rid) == run_budget.LIMIT_MICROUSD
        with engine.db.tx() as cur:
            cur.execute("UPDATE runs SET screening_blocked=true WHERE id=%s", (rid,))
        with pytest.raises(run_budget.RunLimit):
            run_budget.reserve(request)
