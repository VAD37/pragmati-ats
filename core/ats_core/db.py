"""Postgres access. Every request runs inside one transaction with SET LOCAL ROLE ats_app (so RLS applies,
even when the pooled connection logs in as the owner) and SET LOCAL app.role (the app-level role)."""
from __future__ import annotations

import json
import os
from contextlib import contextmanager
from contextvars import ContextVar

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from ats_core.config import migrations_dir

SYSTEM_ROLE = "admin"
NO_POD = "__none__"  # a pod-scoped role with no pod sees nothing
CURRENT_POD: ContextVar[str | None] = ContextVar("ats_pod", default=None)  # set per request by the app; read by tx()


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return url


class DB:
    def __init__(self, url: str | None = None, max_size: int = 12):
        self.url = url or database_url()
        self.pod_roles: frozenset[str] = frozenset()  # roles whose reads and writes are limited to one pod (tenant config)
        self.pool = ConnectionPool(self.url, min_size=1, max_size=max_size, kwargs={"row_factory": dict_row}, open=True)

    def close(self):
        self.pool.close()

    @contextmanager
    def tx(self, role: str | None = SYSTEM_ROLE):
        """Transaction as the app role. role=None: owner connection, no RLS (migrations, reset only)."""
        with self.pool.connection() as conn, conn.transaction():
            cur = conn.cursor()
            if role is not None:
                cur.execute("SET LOCAL ROLE ats_app")
                cur.execute("SELECT set_config('app.role', %s, true)", (role,))
                pod = (CURRENT_POD.get() or NO_POD) if role in self.pod_roles else ""
                cur.execute("SELECT set_config('app.pod', %s, true)", (pod,))
            yield cur

    def migrate(self):
        d = migrations_dir()
        with self.pool.connection() as conn:
            conn.autocommit = True
            conn.execute("SELECT pg_advisory_lock(7461001)")
            try:
                conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY, applied_at timestamptz DEFAULT now())")
                done = {r["name"] for r in conn.execute("SELECT name FROM schema_migrations").fetchall()}
                for f in sorted(d.glob("*.sql")):
                    if f.name in done:
                        continue
                    with conn.transaction():
                        conn.execute(f.read_text(encoding="utf-8"))
                        conn.execute("INSERT INTO schema_migrations(name) VALUES (%s)", (f.name,))
                conn.execute("GRANT ALL ON ALL TABLES IN SCHEMA public TO ats_app")
                conn.execute("GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO ats_app")
                conn.execute("REVOKE ALL ON schema_migrations FROM ats_app")
                try:
                    conn.execute("GRANT ats_app TO CURRENT_USER")
                except psycopg.Error:
                    pass
            finally:
                conn.execute("SELECT pg_advisory_unlock(7461001)")


def J(v):
    return Jsonb(v)


def setting(cur, key, default=None):
    cur.execute("SELECT value FROM settings WHERE key=%s", (key,))
    r = cur.fetchone()
    return r["value"] if r else default


def set_setting(cur, key, value):
    cur.execute("INSERT INTO settings(key,value) VALUES (%s,%s) ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value", (key, Jsonb(value)))


def jdump(v):
    return json.loads(json.dumps(v, default=str))
