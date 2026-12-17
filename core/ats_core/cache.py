from __future__ import annotations

from contextlib import contextmanager

import psycopg

from ats_core.db import DB, J


class DbCache:
    """ExtractionCache backed by extraction_cache. Own short transactions, usable from worker threads."""

    def __init__(self, db: DB, tenant: str = ""):
        self.db = db
        self.tenant = tenant

    def fixture_key(self, key: str) -> str:
        return f"fixture:{self.tenant}:{key}"

    def put_fixture(self, key: str, value: dict) -> None:
        self.put(self.fixture_key(key), value)

    def get_many(self, keys: list[str], cur) -> dict[str, dict]:
        cur.execute("SELECT key, facts FROM extraction_cache WHERE key = ANY(%s)", (keys,))
        return {row["key"]: row["facts"] for row in cur.fetchall()}

    @contextmanager
    def claim(self, key: str):
        # Do not hold a pooled connection while waiting for another provider call.
        # The leader needs the regular pool to record the result and settle its budget.
        with psycopg.connect(self.db.url, autocommit=True) as conn, conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (key,))
            yield

    def get(self, key):
        with self.db.tx() as cur:
            cur.execute("SELECT facts FROM extraction_cache WHERE key=%s", (key,))
            r = cur.fetchone()
            return r["facts"] if r else None

    @staticmethod
    def link(cur, cv_id: int, key: str | None) -> None:
        if key:
            cur.execute("INSERT INTO cv_assessment_cache(cv_id, cache_key) VALUES (%s,%s) ON CONFLICT DO NOTHING", (cv_id, key))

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
