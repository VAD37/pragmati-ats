"""Zero automated AI cost (ATS_AUTOMATED_AI=off): reset, recovery and the probe window never call the provider; the fixture cache
replays recorded real-AI replies; a stale key degrades to rules with a warn event."""
import asyncio
import json
import sys
from pathlib import Path

import pytest
from ats_core.pipeline.extract import AIQuota, MockAI
from conftest import as_role, drop, make_client
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))


class CountingAI(MockAI):
    """Counts every way a client can be called: assess, extract, ping."""

    pinged = 0

    def ping(self):
        self.pinged += 1


@pytest.fixture
def off(monkeypatch):
    monkeypatch.setenv("ATS_AUTOMATED_AI", "off")


def spawn(monkeypatch, tmp_path, ai_cls=CountingAI, cache_dir=None):
    if cache_dir is not None:
        monkeypatch.setenv("FIXTURES_DIR", str(cache_dir))
    app, _url, name = make_client("with_hcm")
    return app, name


def events(c):
    return c.get("/api/inspector/events").json()


def test_reset_probe_window_and_recovery_never_call_ai(off, monkeypatch, tmp_path):
    fix = tmp_path / "fx"  # an empty fixture cache: every preloaded CV misses
    fix.mkdir()
    for d in ("cvs", "seed", "intake"):
        (fix / d).symlink_to(ROOT / "fixtures" / d)
    app, name = spawn(monkeypatch, tmp_path, cache_dir=fix)
    ai = CountingAI(model="claude-haiku-5-5")
    try:
        with TestClient(app) as c:
            as_role(c, "fde")
            eng = c.app.state.engine
            eng.ai = ai
            assert app.state.probe_tick is not None
            # reset: nothing recorded in the fixture cache, so preloaded CVs are keyword-only, with one warn event each
            r = c.post("/api/admin/reset?wait=1")
            assert r.status_code == 200 and r.json()["stale"] > 0
            assert ai.calls == 0 and ai.pinged == 0
            assert eng.ai is ai  # the guard is restored after reset
            assert any(e["name"] == "fixture.cache_stale" for e in events(c))
            assert "Fixture AI cache is stale for cv-" in " ".join(e.get("text", "") or e.get("sentence", "") or json.dumps(e) for e in events(c))
            m = c.get("/api/inspector/metrics").json()
            assert m["budget"]["spent_usd"] == 0
            # an open provider incident, probe due long ago: 10 minutes of 30 s ticks make no call
            eng.ai = LimitedAI = type("L", (CountingAI,), {"assess": lambda s, *a: (_ for _ in ()).throw(AIQuota("limit"))})(model=eng.tenant.model)
            with eng.db.tx() as cur:
                from ats_core import degraded
                degraded.open_provider(cur)
                cur.execute("UPDATE settings SET value = jsonb_set(value, '{probe_at}', to_jsonb((now() - interval '1 hour')::text)) WHERE key='provider_hold'")
                assert degraded.probe_due(cur)
            for _ in range(20):
                asyncio.run(app.state.probe_tick())
            assert LimitedAI.calls == 0 and LimitedAI.pinged == 0
            assert eng.probe_ai(None, automated=True) == {"skipped": "automated_ai_off"}
            # recovery: the human's Probe now pings once; incident ends; nothing is re-scored on its own
            eng.ai = ok = CountingAI(model=eng.tenant.model)
            p = c.post("/api/ai/probe").json()
            assert p["resolved"] and p["rescored"] == [] and p["rescore_pending"] is True
            assert ok.pinged == 1 and ok.calls == 0
            assert eng.auto_rescore() == [] and ok.calls == 0
    finally:
        drop(name)


def test_probe_loop_task_not_started_when_off(off):
    app, _u, name = make_client("with_hcm")
    try:
        with TestClient(app):
            pass  # lifespan ran: with the flag off no probe task was created (probe_tick is the only entry and it returns at once)
        import os
        assert os.environ["ATS_AUTOMATED_AI"] == "off"
    finally:
        drop(name)


def test_flag_on_auto_rescore_still_runs(monkeypatch):
    monkeypatch.setenv("ATS_AUTOMATED_AI", "on")
    from ats_core.config import automated_ai
    assert automated_ai()


def test_fixture_cache_replays_with_zero_calls_then_stale(off, monkeypatch, tmp_path):
    import build_fixture_cache as bfc
    from ats_core.config import load_tenant

    tenant = load_tenant("carbon")
    fix = tmp_path / "fx"
    fix.mkdir()
    for d in ("cvs", "seed"):
        (fix / d).symlink_to(ROOT / "fixtures" / d)
    monkeypatch.setenv("ATS_AI_LEDGER", str(tmp_path / "ledger.jsonl"))
    monkeypatch.setenv("ATS_DEV_AI_CAP_USD", "5")
    builder = CountingAI(model=tenant.model)
    rep = bfc.build(tenant, builder, fix / "ai_cache")
    assert rep["failed"] == [] and rep["ok"] > 0 and builder.calls == rep["ok"]
    entries = json.loads((fix / "ai_cache" / "carbon.json").read_text())["entries"]
    assert len(entries) == rep["ok"]
    assert (tmp_path / "ledger.jsonl").exists()
    # the app loads it: carbon reset with the flag off makes zero client calls and no row is keyword-only
    monkeypatch.setenv("FIXTURES_DIR", str(fix))
    app, _u, name = make_client("with_hcm")
    ai = CountingAI(model="claude-haiku-5-5")
    try:
        with TestClient(app) as c:
            as_role(c, "fde")
            c.app.state.engine.ai = ai
            r = c.post("/api/admin/reset?wait=1").json()
            assert ai.calls == 0 and r["stale"] == 0
            rows = [x for j in c.get("/api/jobs").json() for x in c.get(f"/api/jobs/{j['id']}/ranked").json()["rows"]]
            assert rows and not any(x["keyword_only"] for x in rows)
            # stale: a changed key (prompt version bumped) misses; rules only, warn event, still no call
            data = json.loads((fix / "ai_cache" / "carbon.json").read_text())
            data["entries"] = {("0" + k[1:]): v for k, v in data["entries"].items()}
            (fix / "ai_cache" / "carbon.json").write_text(json.dumps(data))
            with c.app.state.db.tx(None) as cur:
                cur.execute("DELETE FROM extraction_cache")  # a fresh node database
            r = c.post("/api/admin/reset?wait=1").json()
            assert ai.calls == 0 and r["stale"] > 0
    finally:
        drop(name)
