"""Shared helpers for the benchmark engines."""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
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


SPEND = LOCAL / "spend.jsonl"


def log_spend(engine: str, model: str, usd: float, n: int) -> None:
    with open(SPEND, "a") as f:
        f.write(json.dumps({"ts": int(time.time()), "engine": engine, "model": model, "usd": round(usd, 4), "calls": n}) + "\n")
