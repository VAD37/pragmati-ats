from __future__ import annotations

from ats_core.db import DB, J


class DbCache:
    """ExtractionCache backed by extraction_cache. Own short transactions, usable from worker threads."""

    def __init__(self, db: DB):
        self.db = db

    def get(self, key):
        with self.db.tx() as cur:
            cur.execute("SELECT facts FROM extraction_cache WHERE key=%s", (key,))
            r = cur.fetchone()
            return r["facts"] if r else None

    def delete(self, keys: list[str]) -> int:
        if not keys:
            return 0
        with self.db.tx() as cur:
            cur.execute("DELETE FROM extraction_cache WHERE key = ANY(%s)", (keys,))
            return cur.rowcount

    def put(self, key, value: dict):
        with self.db.tx() as cur:
            cur.execute(
                "INSERT INTO extraction_cache(key, facts, model, cost_usd) VALUES (%s,%s,%s,%s) ON CONFLICT (key) DO NOTHING",
                (key, J(value), value.get("model") if isinstance(value, dict) else None,
                 (value.get("cost_usd") or 0) if isinstance(value, dict) else 0),
            )
