"""One disposable local database per invocation. See docs/perf.md for GET budget.

PILOT_DB=postgresql://ats:PASSWORD@127.0.0.1:55493/ats_pilot_capacity \
  .venv/bin/python scripts/pilot_capacity.py silico

Use an empty database on a disposable test cluster. Leaves the database for inspection.
"""

import argparse
import contextlib
import io
import json
import math
import os
import re
import signal
import statistics
import sys
import time
import zipfile
from pathlib import Path

COUNT = 150
ROUTES = ["/api/jobs", "/api/shortlists?all=1"]
ROOT = Path(__file__).resolve().parents[1]


def setup():
    import psycopg

    url = os.environ.get("PILOT_DB", "")
    if not re.fullmatch(r"postgresql://\w+(?::[\w.-]+)?@127\.0\.0\.1:\d{4,5}/ats_pilot_\w+", url):
        raise SystemExit("Set PILOT_DB to an empty loopback ats_pilot_* database")
    for key in list(os.environ):
        if key.startswith(("PG", "ATS_", "ANTHROPIC_")) or key in ("FIXTURES_DIR", "MIGRATIONS_DIR"):
            del os.environ[key]
    os.environ.update(
        ATS_AI="mock",
        ATS_READ_CACHE_S="0",
        ATS_OUTBOX_LOOP="0",
        ATS_PROBE_LOOP="0",
        ATS_SECOND_PASS_SYNC="1",
        AI_BUDGET_USD="100",
        DATABASE_URL=url,
        PGOPTIONS="-c statement_timeout=10000",
    )
    sys.path[:0] = [str(ROOT / "core"), str(ROOT)]
    with psycopg.connect(url, connect_timeout=3) as db:
        if db.execute("SELECT 1 FROM pg_class WHERE relnamespace='public'::regnamespace LIMIT 1").fetchone():
            raise SystemExit("Refusing to use a nonempty database")
    return url


def batch():
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as z:
        for i in range(COUNT):
            language = ["Java", "Python", "Go"][i % 3]
            area = ["inventory", "reporting", "billing", "orders", "shipping"][i % 5]
            z.writestr(
                f"pilot-{i}.txt",
                f"Example Applicant {i}\napplicant{i}@example.invalid\nBackend Engineer\n"
                f"Experience\nSoftware Engineer, Example Systems, {2015 + i % 6} - 2025\n"
                f"Built {area} services in {language} supporting {200 + i} stores.\n"
                f"Migrated {12 + i} tables to PostgreSQL and maintained deployments with Docker.\n"
                f"Skills: {language}, SQL, Docker, Kafka\n",
            )
    return data.getvalue()


def read(c):
    result = {}
    for path in ROUTES:
        start = time.perf_counter()
        response = c.get(path).raise_for_status()
        ms = 1000 * (time.perf_counter() - start)
        rows = response.json()
        if not isinstance(rows, list) or not rows or ms > 5000:
            raise RuntimeError(f"Empty or slow read {path} ({ms:.1f} ms)")
        result[path] = (ms, len(rows))
    return result


def summary(samples):
    if len(samples) < 3:
        raise RuntimeError("Fewer than three complete read pairs")
    result = {}
    for path in ROUTES:
        times = sorted(s[path][0] for s in samples)
        result[path] = {
            "n": len(times),
            "rows": samples[-1][path][1],
            "median_ms": round(statistics.median(times), 2),
            "p95_ms": round(times[math.ceil(0.95 * len(times)) - 1], 2),
            "max_ms": round(times[-1], 2),
        }
    return result


def measure(c):
    c.post("/api/admin/reset?wait=1").raise_for_status()
    jobs = c.get("/api/jobs").raise_for_status().json()
    job = max(jobs, key=lambda j: j["cv_count"])["id"]
    payload = batch()
    read(c)
    baseline = summary([read(c) for _ in range(10)])
    start = time.perf_counter()
    sent = c.post(f"/api/jobs/{job}/cvs", files={"files[]": ("batch.zip", payload, "application/zip")})
    sent.raise_for_status()
    if sent.status_code != 202 or sent.json().get("skipped"):
        raise RuntimeError("Incomplete upload")
    run = sent.json()["run_id"]
    accepted = time.perf_counter() - start
    samples = []
    pair = None
    for _ in range(600):
        state = c.get(f"/api/runs/{run}").raise_for_status().json()
        if state["total"] != COUNT or any(i["stage"] == "failed" for i in state["items"]):
            raise RuntimeError("Missing or failed run items")
        if state["status"] == "done":
            break
        if state["status"] not in ("queued", "running"):
            raise RuntimeError(state["status"])
        # Both polls must bracket the reads within active work.
        if pair and state["done"] < COUNT:
            samples.append(pair)
        pair = read(c) if 0 < state["done"] < COUNT else None
        time.sleep(0.1)
    else:
        raise RuntimeError("Poll limit reached")
    elapsed = time.perf_counter() - start
    ids = {i["cv_id"] for i in state["items"] if i["stage"] == "scored" and i["ingest"] == "complete"}
    if None in ids or len(ids) != COUNT or state["done"] != COUNT or state["fresh"] != COUNT:
        raise RuntimeError(f"Complete unique ids {len(ids)}, done {state['done']}, fresh {state['fresh']}")
    ranked = c.get(f"/api/jobs/{job}/ranked").raise_for_status().json()["rows"]
    if not ids.issubset({r["cv_id"] for r in ranked}):
        raise RuntimeError("Scored CV missing from ranked list")
    return dict(
        job=job,
        run=run,
        baseline=baseline,
        during=summary(samples),
        upload_ack_s=round(accepted, 3),
        observed_s=round(elapsed, 3),
        cvs_per_s=round(COUNT / elapsed, 2),
        unique_ranked=len(ids),
        **{k: state[k] for k in ("done", "fresh", "cached", "fallbacks", "flagged")},
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tenant", choices=["carbon", "silico"])
    tenant = parser.parse_args().tenant
    signal.alarm(180)
    url = setup()
    from ats_core.app import create_app
    from ats_core.config import load_tenant
    from ats_core.security import sign_role
    from fastapi.testclient import TestClient

    with (
        open(os.devnull, "w") as quiet,
        contextlib.redirect_stdout(quiet),
        TestClient(create_app(load_tenant(tenant), url)) as c,
    ):
        c.cookies.set("ats_role", sign_role("fde"))
        report = measure(c)
    print(json.dumps(dict(tenant=tenant, ai="mock", **report), indent=2))
    return int(any(r["median_ms"] > 300 for phase in ("baseline", "during") for r in report[phase].values()))


if __name__ == "__main__":
    sys.exit(main())
