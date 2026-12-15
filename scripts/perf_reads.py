#!/usr/bin/env python3
"""Time every read the web calls, on a freshly seeded demo, per tenant. Mock AI ($0), read cache off, one process (TestClient).

    PYTHONUTF8=1 DATABASE_URL=postgresql://postgres:test@localhost:55471/postgres python scripts/perf_reads.py
        [--tenant carbon] [--runs 3] [--snapshot out.json] [--profile '/api/jobs'] [--no-budget]

Each fresh database is created from DATABASE_URL (a server where the login may CREATE DATABASE), reset with the demo seed,
then every route is called once to warm up and `--runs` times more; the table shows the median and the max of those.
Exits 1 when a route is over its budget (docs/perf.md): GET 300 ms, guest page 500 ms, stage move 500 ms, send gates 1 s.
`--snapshot`: also write the JSON of the main reads, with times, tokens and link URLs replaced, to compare two commits.
`--profile PATH`: cProfile one more call of that route (as printed in the table) and print the top 25 by cumulative time.
"""
from __future__ import annotations

import argparse
import contextlib
import cProfile
import json
import os
import pstats
import re
import statistics
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "core"), str(ROOT)]  # this checkout's core, not whatever the venv has installed
os.environ.setdefault("ATS_AI", "mock")
os.environ["ATS_READ_CACHE_S"] = "0"
os.environ["ATS_OUTBOX_LOOP"] = "0"
os.environ["ATS_PROBE_LOOP"] = "0"
os.environ.setdefault("APP_SECRET_KEY", "perf-secret")
os.environ.setdefault("ATS_SECOND_PASS_SYNC", "1")
os.environ.setdefault("AI_BUDGET_USD", "100")

BUDGET_MS = {"get": 300, "guest": 500, "move": 500, "send": 1000}
TS = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")


def normal(v):
    """Values that differ between two seeds of the same data: times, tokens, link URLs."""
    if isinstance(v, dict):
        return {k: ("<tok>" if k in ("token", "url") and isinstance(x, str) else normal(x)) for k, x in v.items()}
    if isinstance(v, list):
        return [normal(x) for x in v]
    if isinstance(v, str) and TS.match(v):
        return "<ts>"
    return v


def fresh_db(base: str) -> tuple[str, str]:
    import psycopg

    name = f"ats_perf_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(base, autocommit=True) as c:
        c.execute(f'CREATE DATABASE "{name}"')
    return base.rsplit("/", 1)[0] + "/" + name, name


def drop_db(base: str, name: str) -> None:
    import psycopg

    with psycopg.connect(base, autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def timed(fn, runs: int) -> tuple[float, float, object]:
    out = fn()  # warm-up
    ts = []
    for _ in range(runs):
        t = time.perf_counter()
        out = fn()
        ts.append((time.perf_counter() - t) * 1000)
    return statistics.median(ts), max(ts), out


def ok(r):
    if r.status_code >= 400:
        raise RuntimeError(f"{r.request.method} {r.request.url.path}: {r.status_code} {r.text[:300]}")
    return r.json()


def measure(tenant_name: str, base: str, runs: int, snap: dict | None, profile: str | None) -> list[dict]:
    from ats_core.app import create_app
    from ats_core.config import load_tenant
    from ats_core.security import sign_role
    from fastapi.testclient import TestClient

    url, name = fresh_db(base)
    rows: list[dict] = []
    try:
        app = create_app(load_tenant(tenant_name), url)
        with TestClient(app) as c:
            c.cookies.set("ats_role", sign_role("fde"))
            t0 = time.perf_counter()
            ok(c.post("/api/admin/reset?wait=1"))
            print(f"[{tenant_name}] seeded in {time.perf_counter() - t0:.1f} s", file=sys.stderr)
            jobs = ok(c.get("/api/jobs"))
            big = max(jobs, key=lambda j: j["cv_count"])
            sls = ok(c.get("/api/shortlists?all=1"))

            def add(route: str, kind: str, fn, key: str | None = None):
                med, mx, out = timed(fn, runs)
                rows.append({"tenant": tenant_name, "route": route, "kind": kind, "median_ms": round(med), "max_ms": round(mx),
                             "budget_ms": BUDGET_MS[kind]})
                if snap is not None and key:
                    snap[f"{tenant_name} {key}"] = normal(out)
                if profile and profile == route:
                    pr = cProfile.Profile()
                    pr.enable()
                    fn()
                    pr.disable()
                    print(f"\n== cProfile {tenant_name} {route}", file=sys.stderr)
                    pstats.Stats(pr, stream=sys.stderr).sort_stats("cumulative").print_stats(25)
                return out

            add("/api/tenant", "get", lambda: ok(c.get("/api/tenant")))
            add("/api/jobs", "get", lambda: ok(c.get("/api/jobs")), "jobs")
            add("/api/jobs/{id}", "get", lambda: ok(c.get(f"/api/jobs/{big['id']}")), "job")
            add("/api/jobs/{id}/ranked", "get", lambda: ok(c.get(f"/api/jobs/{big['id']}/ranked")), "ranked")
            for j in jobs:  # every job's list, for the snapshot only
                if snap is not None:
                    snap[f"{tenant_name} ranked {j['id']}"] = normal(ok(c.get(f"/api/jobs/{j['id']}/ranked?include_bench=1")))
            add("/api/shortlists?all=1", "get", lambda: ok(c.get("/api/shortlists?all=1")), "shortlists")
            worst = None
            for s in sls:  # the slowest detail is the one that counts; each one goes into the snapshot
                med, mx, out = timed(lambda s=s: ok(c.get(f"/api/shortlists/{s['id']}")), runs)
                if snap is not None:
                    snap[f"{tenant_name} shortlist {s['id']}"] = normal(out)
                if worst is None or med > worst[0]:
                    worst = (med, mx, s["id"])
            if worst:
                rows.append({"tenant": tenant_name, "route": "/api/shortlists/{id}", "kind": "get", "median_ms": round(worst[0]),
                             "max_ms": round(worst[1]), "budget_ms": BUDGET_MS["get"], "note": f"slowest of {len(sls)}"})
                if profile == "/api/shortlists/{id}":
                    add("/api/shortlists/{id}", "get", lambda: ok(c.get(f"/api/shortlists/{worst[2]}")))
                    rows.pop()
            add("/api/pool", "get", lambda: ok(c.get("/api/pool")), "pool")
            add("/api/inspector/metrics", "get", lambda: normal(ok(c.get("/api/inspector/metrics"))))
            if snap is not None:
                m = ok(c.get("/api/inspector/metrics"))
                snap[f"{tenant_name} metrics"] = normal({k: v for k, v in m.items() if not k.startswith("time_to")})

            # the send: a new shortlist of the big job's top three, the mail preview the dialog shows, then the send POST
            ranked = ok(c.get(f"/api/jobs/{big['id']}/ranked"))["rows"]
            pick = [r["cv_id"] for r in ranked if not r.get("keyword_only") and not r.get("lock")][:3]
            sids = [ok(c.post("/api/shortlists", json={"job_id": big["id"], "cv_ids": pick}))["id"] for _ in range(runs + 1)]
            body = {"expiry_hours": 72, "blind": True, "confirm_keyword_only": True, "confirm_unchecked": True}
            add("POST /api/shortlists/{id}/mail-preview", "send",
                lambda: ok(c.post(f"/api/shortlists/{sids[0]}/mail-preview", json={"expiry_hours": 72, "blind": True})))
            it = iter(sids)
            link = add("POST /api/shortlists/{id}/links", "send", lambda: ok(c.post(f"/api/shortlists/{next(it)}/links", json=body)))
            token = (link.get("token") or (link.get("url") or "").rsplit("/", 1)[-1])
            add("/api/guest/{token}", "guest", lambda: ok(c.get(f"/api/guest/{token}")), "guest")

            # a stage move: forward and back on one submittal is not allowed, so move a fresh SUBMITTED one each time
            subs = [it_ for s in ok(c.get("/api/shortlists?all=1")) for it_ in ok(c.get(f"/api/shortlists/{s['id']}"))["items"]
                    if it_.get("status") == "SUBMITTED" and it_.get("submittal_id")]
            subs = list({s["submittal_id"]: s for s in subs}.values())
            if len(subs) > runs:
                si = iter(subs)
                add("POST /api/submittals/{id}/status", "move",
                    lambda: c.post(f"/api/submittals/{next(si)['submittal_id']}/status", json={"status": "INTERVIEW_FINAL"}).status_code)

            # rank the pool for a new job (Home > Rank): the run in the background, its progress read the way the list reads it
            crit = ok(c.get(f"/api/jobs/{big['id']}"))["criteria"]
            new = ok(c.post("/api/jobs", json={"title": "Perf check role", "criteria": crit}))["id"]
            t0 = time.perf_counter()
            run = ok(c.post(f"/api/jobs/{new}/score-pool"))
            polls, first_progress, st = [], None, {}
            while run.get("run_id") and time.perf_counter() - t0 < 600:
                t = time.perf_counter()
                st = ok(c.get(f"/api/runs/{run['run_id']}"))
                polls.append((time.perf_counter() - t) * 1000)
                if first_progress is None and st["done"] > 0:
                    first_progress = time.perf_counter() - t0
                if st["status"] in ("done", "partial"):
                    break
                if st["done"] > 0:  # the list page reloads its rows on every round while a run moves (RankedList)
                    ok(c.get(f"/api/jobs/{new}/ranked"))
                time.sleep(1.0)
            total = (time.perf_counter() - t0) * 1000
            rows.append({"tenant": tenant_name, "route": f"rank pool: {run.get('n', 0)} CVs (whole run)", "kind": "run", "median_ms": round(total),
                         "max_ms": round(total), "budget_ms": None,
                         "note": f"first progress {first_progress or 0:.1f} s, GET /api/runs max {max(polls or [0]):.0f} ms"})
    finally:
        drop_db(base, name)
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tenant", action="append", help="carbon, silico (default: both)")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--snapshot")
    ap.add_argument("--profile")
    ap.add_argument("--no-budget", action="store_true")
    a = ap.parse_args(argv)
    base = os.environ.get("DATABASE_URL")
    if not base:
        print("DATABASE_URL is not set (a Postgres server where this login may create databases)", file=sys.stderr)
        return 2
    snap: dict | None = {} if a.snapshot else None
    rows = []
    with open(os.devnull, "w", encoding="utf-8") as quiet, contextlib.redirect_stdout(quiet):  # emit() writes a JSON line per event
        for t in a.tenant or ["carbon", "silico"]:
            rows += measure(t, base, a.runs, snap, a.profile)
    if a.snapshot:
        Path(a.snapshot).write_text(json.dumps(snap, indent=1, sort_keys=True, ensure_ascii=False, default=str), encoding="utf-8")
    over = [r for r in rows if r["budget_ms"] is not None and r["median_ms"] > r["budget_ms"]]
    print(f"{'tenant':8} {'route':42} {'median':>8} {'max':>8} {'budget':>7}")
    for r in rows:
        flag = "  OVER" if r in over else ""
        budget = f"{r['budget_ms']:>5}ms" if r["budget_ms"] is not None else f"{'-':>7}"
        print(f"{r['tenant']:8} {r['route']:42} {r['median_ms']:>6}ms {r['max_ms']:>6}ms {budget}{flag} {r.get('note', '')}")
    if over:
        print(f"{len(over)} route(s) over budget", file=sys.stderr)
    return 1 if over and not a.no_budget else 0


if __name__ == "__main__":
    sys.exit(main())
