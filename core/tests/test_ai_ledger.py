"""Dev/bench spend guard: ledger, hard cap, confirm threshold, bench cache stability. Fake clients only, no API calls."""
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import ai_ledger as ledger
from ats_core.pipeline.extract import AnthropicAI

from bench.engines.common import KeyedCache, LedgerMixin


@pytest.fixture(autouse=True)
def led(tmp_path, monkeypatch):
    monkeypatch.setenv("ATS_AI_LEDGER", str(tmp_path / "ledger.jsonl"))
    monkeypatch.setenv("ATS_DEV_AI_CAP_USD", "1.00")
    monkeypatch.setenv("ATS_DEV_AI_START", "2020-01-01")
    return tmp_path / "ledger.jsonl"


def test_reserve_commit_totals():
    r = ledger.reserve(0.10, "t", "claude-haiku-5-5")
    r.commit(100, 50, 0.02)
    assert ledger.total_usd() == 0.02


def test_cap_blocks_before_request_and_writes_nothing(led):
    ledger.reserve(0.90, "t").commit(1, 1, 0.90)
    before = led.read_text()
    with pytest.raises(ledger.CapExceeded, match="cap"):
        ledger.reserve(0.20, "t")
    assert led.read_text() == before


def test_release_frees_budget_but_never_undoes_a_paid_call():
    r = ledger.reserve(0.60, "t")
    r.release()
    assert ledger.total_usd() == 0
    p = ledger.reserve(0.60, "t")
    p.commit(1, 1, 0.55)
    p.release()
    assert ledger.total_usd() == 0.55


def test_open_reserve_counts_at_estimate():
    ledger.reserve(0.70, "t")
    with pytest.raises(ledger.CapExceeded):
        ledger.reserve(0.40, "t")


def test_cap_env_and_start_date(monkeypatch):
    ledger.reserve(0.5, "t").commit(0, 0, 0.5)
    monkeypatch.setenv("ATS_DEV_AI_START", "2999-01-01")
    assert ledger.total_usd() == 0
    monkeypatch.setenv("ATS_DEV_AI_START", "2020-01-01")
    monkeypatch.setenv("ATS_DEV_AI_CAP_USD", "0.4")
    with pytest.raises(ledger.CapExceeded):
        ledger.reserve(0.01, "t")


def test_historical_rows_do_not_count(led):
    led.write_text(json.dumps({"kind": "call", "ts": int(time.time()), "tool": "silver-label", "usd": 39.03, "historical": True}) + "\n")
    assert ledger.total_usd() == 0
    ledger.reserve(0.5, "t")
    assert "historical (not counted): $39.03" in ledger.report()


def test_backfill_is_idempotent(tmp_path):
    d = tmp_path / "silver"
    d.mkdir()
    (d / "spend.jsonl").write_text(json.dumps({"ts": int(time.time()), "engine": "e2", "model": "claude-haiku-5-5", "usd": 0.4, "calls": 9}) + "\n")
    (d / "cost.jsonl").write_text(json.dumps({"input_tokens": 1, "output_tokens": 2, "usd": 3.0}) + "\n")
    assert ledger.backfill(d) == 2
    assert ledger.backfill(d) == 0
    assert ledger.total_usd() == 0.4


def test_confirm_over_one_dollar():
    ledger.require_confirm(1.0, False)
    with pytest.raises(ledger.NeedsConfirm):
        ledger.require_confirm(1.01, False)
    ledger.require_confirm(50, True)


class FakeClient:
    def __init__(self):
        self.calls = 0
        self.messages = self

    def create(self, **kw):
        self.calls += 1
        return SimpleNamespace(usage=SimpleNamespace(input_tokens=1000, output_tokens=100), stop_reason="end_turn", content=[])


class BenchAI(LedgerMixin, AnthropicAI):
    tool = "bench:test"


def test_bench_client_reserves_and_is_stopped_at_cap():
    fake = FakeClient()
    ai = BenchAI(client=fake)
    ai._create(model="claude-haiku-5-5", max_tokens=100, system="s", messages=[{"role": "user", "content": "x"}])
    assert fake.calls == 1 and ledger.total_usd() > 0
    with pytest.raises(ledger.CapExceeded):  # BaseException: an `except Exception` fallback cannot hide the stop
        ai._create(model="claude-haiku-5-5", max_tokens=20_000_000, system="s", messages=[{"role": "user", "content": "x"}])
    assert fake.calls == 1


def test_cache_mask_change_reports_and_only_refresh_recalls(tmp_path):
    c = KeyedCache(tmp_path / "c")
    c.set_ctx("cv1", "raw text", "-", "v1", "m")
    c.put("old-masked-key", {"x": 1})
    assert c.get("whatever")["x"] == 1 and not c.stale
    f = tmp_path / "c" / f"{c.tl.key}.json"
    f.write_text(json.dumps({"x": 1, "mask_version": "OLD"}))
    assert c.get("k2") == {"x": 1, "mask_version": "OLD"} and c.stale  # reused, reported
    assert c.status(c.tl.key) == "stale"
    r = KeyedCache(tmp_path / "c", refresh=True)
    r.set_ctx("cv1", "raw text", "-", "v1", "m")
    assert r.get("k2") is None  # --refresh-masked: now a miss
    other = KeyedCache(tmp_path / "c")
    other.set_ctx("cv1", "raw text", "-", "v2", "m")  # prompt version change is a different key
    assert other.get("k2") is None


def test_cache_promotes_legacy_masked_key(tmp_path):
    c = KeyedCache(tmp_path / "c")
    (tmp_path / "c" / "legacykey.json").write_text(json.dumps({"x": 2}))
    c.set_ctx("cv1", "raw", "h", "v1", "m")
    assert c.status(c.tl.key, "legacykey") == "hit"
    assert c.get("legacykey")["x"] == 2
    assert json.loads((tmp_path / "c" / f"{c.tl.key}.json").read_text())["mask_version"] == c.mask
