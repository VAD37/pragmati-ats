"""Shared helpers for the benchmark engines."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import ai_ledger as ledger

LOCAL = ROOT / ".agents/local/silver"
OLD_ENV = Path("/Users/vad/projects/pragmati-ats-prototype/.env")


def api_key() -> str | None:
    if os.environ.get("ANTHROPIC_API_KEY"):
        return os.environ["ANTHROPIC_API_KEY"]
    if OLD_ENV.exists():
        for ln in OLD_ENV.read_text().splitlines():
            if ln.startswith("ANTHROPIC_API_KEY="):
                return ln.split("=", 1)[1].strip().strip("\"'")
    return None


def sha(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def mask_version() -> str:
    """Changes whenever the masker's source changes. Stored beside every cached reply; never part of the key."""
    return hashlib.sha256((ROOT / "core/ats_core/pipeline/mask.py").read_bytes()).hexdigest()[:8]


class DiskCache:
    """JSON files on disk. Stores cold latency beside the payload so cached reruns can still report it."""

    def __init__(self, d: Path):
        d.mkdir(parents=True, exist_ok=True)
        self.d = d
        self.tl = threading.local()

    def get(self, key):
        p = self.d / f"{key}.json"
        return json.loads(p.read_text()) if p.exists() else None

    def put(self, key, value):
        (self.d / f"{key}.json").write_text(json.dumps({**value, "cold_latency_ms": getattr(self.tl, "lat", 0)}))


class KeyedCache(DiskCache):
    """Bench cache keyed by (cv_id, raw-text sha, criteria hash, prompt version, model). The mask version is stored in the
    entry. A masking change never re-pays by itself: the stored reply is reused and counted in `stale`; with refresh=True
    (--refresh-masked) a stale entry is a miss and gets re-called. Entries written under the old masked-text keys are
    promoted on first read when that old key still matches (same masked text, so same prompt)."""

    def __init__(self, d: Path, refresh: bool = False):
        super().__init__(d)
        self.refresh, self.mask = refresh, mask_version()
        self.stale: set[str] = set()

    def set_ctx(self, cv_id: str, raw_text: str, crit: str, prompt_version: str, model: str) -> str:
        self.tl.key = sha(cv_id, sha(raw_text), crit, prompt_version, model)
        return self.tl.key

    def _read(self, p: Path):
        return json.loads(p.read_text()) if p.exists() else None

    def status(self, new: str, legacy: str | None = None) -> str:
        v = self._read(self.d / f"{new}.json")
        if v is None and legacy and (self.d / f"{legacy}.json").exists():
            return "hit"  # promotable, same masked text
        if v is None:
            return "miss"
        return "stale" if v.get("mask_version", self.mask) != self.mask else "hit"

    def get(self, key):
        new = getattr(self.tl, "key", None)
        if not new:
            return super().get(key)
        v = self._read(self.d / f"{new}.json")
        if v is None:
            v = self._read(self.d / f"{key}.json")
            if v is None:
                return None
            v["mask_version"] = self.mask  # old key matched the current masked text: same prompt
            (self.d / f"{new}.json").write_text(json.dumps(v))
            return v
        if v.get("mask_version", self.mask) != self.mask:
            self.stale.add(new)
            if self.refresh:
                return None
        return v

    def put(self, key, value):
        new = getattr(self.tl, "key", None) or key
        self.stale.discard(new)
        (self.d / f"{new}.json").write_text(json.dumps({**value, "cold_latency_ms": getattr(self.tl, "lat", 0), "mask_version": self.mask}))

    def avg_cost(self, default: float) -> float:
        c = []
        for p in list(self.d.glob("*.json"))[:300]:
            try:
                v = json.loads(p.read_text())
            except ValueError:
                continue
            x = v.get("cost", v.get("cost_usd"))
            if isinstance(x, (int, float)) and x > 0:
                c.append(x)
        return sum(c) / len(c) if c else default


class LedgerMixin:
    """Put before AnthropicAI in the bases: every real messages.create reserves against the ledger first."""

    tool = "bench"

    def _create(self, **kw):
        chars = len(str(kw.get("system", ""))) + len(str(kw.get("messages", "")))
        r = ledger.reserve(ledger.estimate_usd(kw.get("model", ""), chars, kw.get("max_tokens", 4096)), self.tool, kw.get("model", ""), "bench call")
        try:
            resp = super()._create(**kw)
        except BaseException:
            r.release()
            raise
        u = resp.usage
        from ats_core.pipeline.extract import cost_usd
        r.commit(u.input_tokens, u.output_tokens, cost_usd(kw.get("model", ""), u.input_tokens, u.output_tokens))
        return resp


SPEND = LOCAL / "spend.jsonl"


def log_spend(engine: str, model: str, usd: float, n: int) -> None:
    with open(SPEND, "a") as f:
        f.write(json.dumps({"ts": int(time.time()), "engine": engine, "model": model, "usd": round(usd, 4), "calls": n}) + "\n")
