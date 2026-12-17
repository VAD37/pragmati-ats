"""Drive real HTTP requests against an isolated mock ATS. See stress_container.sh."""

import argparse
import contextlib
import json
import math
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import httpx
from stress_documents import workload

URL = "http://127.0.0.1:8000"
TERMINAL = {"done", "partial", "failed"}
BUDGET_MS = 300


def client(timeout=30, cookies=None):
    return httpx.Client(base_url=URL, timeout=timeout, trust_env=False, cookies=cookies)


def response(r, expected=200):
    if r.status_code != expected:
        raise RuntimeError(f"{r.request.method} {r.request.url.path}: HTTP {r.status_code}: {r.text[:700]}")
    return r.json()


def log(kind, **data):
    print(json.dumps({"event": kind, **data}, separators=(",", ":")), flush=True)


def distribution(values):
    if not values:
        return {"n": 0}
    values = sorted(values)
    return {
        "n": len(values),
        "median_ms": round(statistics.median(values), 2),
        "p95_ms": round(values[math.ceil(len(values) * 0.95) - 1], 2),
        "max_ms": round(values[-1], 2),
    }


@dataclass(frozen=True)
class ReadSample:
    route: str
    start: float
    received: float
    end: float
    cache_hit: bool
    response_bytes: int


class Readers:
    def __init__(self, routes, cookies):
        self.routes = routes
        self.cookies = cookies
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.samples = []
        self.errors = []

    def take(self, c, key):
        start = time.monotonic()
        try:
            r = c.get(self.routes[key])
            received = time.monotonic()
            value = response(r)
            if (
                key in ("jobs", "shortlists")
                and not isinstance(value, list)
                or key in ("ranked", "detail", "metrics", "health")
                and not isinstance(value, dict)
            ):
                raise RuntimeError(f"Unexpected {key} response type")
            if key == "health" and value.get("ai_mode") != "mock":
                raise RuntimeError("API was not in mock mode")
            end = time.monotonic()
            with self.lock:
                self.samples.append(
                    ReadSample(
                        key, start, received, end, r.headers.get("X-Read-Cache") == "hit", len(r.content)
                    )
                )
            return value
        except (httpx.HTTPError, RuntimeError, ValueError) as exc:
            with self.lock:
                self.errors.append((key, start, str(exc)))
                if len(self.errors) > 8:
                    self.stop.set()

    def continuously(self, worker):
        with client(cookies=self.cookies) as c:
            if self.stop.wait(0.13 * worker):
                return
            while not self.stop.is_set():
                for key in ("jobs", "shortlists", "ranked"):
                    if self.stop.is_set():
                        return
                    self.take(c, key)
                self.stop.wait(0.7 + 0.08 * worker)

    def demo(self, worker):
        # Staff shell health and metrics every 10s. Open Shortlists polls at 15s.
        # A person's navigation loads Jobs and a ranked list every 30s.
        periodic = [
            (10, ("health", "metrics")),
            (15, ("shortlists", "detail")),
            (30, ("jobs", "ranked")),
        ]
        start = time.monotonic() + 1.2 * worker
        schedule = [start, start + 0.5, start + 1.0]
        with client(cookies=self.cookies) as c:
            while not self.stop.is_set():
                i = min(range(len(schedule)), key=schedule.__getitem__)
                if self.stop.wait(max(0, schedule[i] - time.monotonic())):
                    return
                period, keys = periodic[i]
                for key in keys:
                    if key in self.routes:
                        self.take(c, key)
                schedule[i] = time.monotonic() + period

    def stats(self, start, end, in_flight=False):
        with self.lock:
            samples = tuple(self.samples)
            errors = tuple(self.errors)
        result = {}
        for key in self.routes:
            if key == "job":
                continue
            bucket = [
                sample
                for sample in samples
                if sample.route == key and start <= sample.start <= end and (in_flight or sample.end <= end)
            ]
            cache_hits = [(s.end - s.start) * 1000 for s in bucket if s.cache_hit]
            uncached = [(s.end - s.start) * 1000 for s in bucket if not s.cache_hit]
            result[key] = distribution(cache_hits + uncached) | {
                "cache_hits": len(cache_hits),
                "cache_hit_timing": distribution(cache_hits),
                "no_cache_hit_timing": distribution(uncached),
                "http_timing": distribution([(s.received - s.start) * 1000 for s in bucket]),
                "json_decode_timing": distribution([(s.end - s.received) * 1000 for s in bucket]),
                "max_response_bytes": max((s.response_bytes for s in bucket), default=0),
                "errors": sum(k == key and start <= a <= end for k, a, _ in errors),
            }
        return result


def poll_run(c, run_id, count):
    last_progress = None
    last_progress_at = time.monotonic()
    deadline = last_progress_at + 480
    while time.monotonic() < deadline:
        data = response(c.get(f"/api/runs/{run_id}"))
        if data["total"] != count or len(data["items"]) != count:
            raise RuntimeError(f"Run {run_id} returned an incomplete item list")
        if data["status"] in TERMINAL:
            return data
        progress = data["done"]
        now = time.monotonic()
        if progress != last_progress:
            last_progress, last_progress_at = progress, now
        if now - last_progress_at > 90:
            raise RuntimeError(f"Run {run_id} stopped progressing at {progress}/{count}")
        time.sleep(0.50)
    raise RuntimeError(f"Run {run_id} exceeded 480 seconds")


def upload(c, job, first, count, verified, prepared=None):
    files, workload_stats = prepared if prepared is not None else workload(first, count)
    start = time.monotonic()
    r = response(c.post(f"/api/jobs/{job}/cvs", files=files), 202)
    accepted = time.monotonic()
    if r.get("skipped"):
        raise RuntimeError(f"Run {r['run_id']} skipped {r['skipped'][:10]}")
    run = poll_run(c, r["run_id"], count)
    completed = time.monotonic()
    ids = {
        item["cv_id"] for item in run["items"] if item["stage"] == "scored" and item["ingest"] == "complete"
    }
    common = ids & verified
    extra = {
        key: run[key] for key in ("status", "done", "fresh", "cached", "fallbacks", "flagged", "cost_usd")
    }
    if (
        run["status"] != "done"
        or run["done"] != count
        or len(ids) != count
        or None in ids
        or common
        or run["fresh"] != count
        or run["fallbacks"]
    ):
        missing = [item for item in run["items"] if item["stage"] != "scored" or item["ingest"] != "complete"]
        raise RuntimeError(
            f"Run {run['id']} did not score {count} fresh complete CVs: {extra}, "
            f"unique={len(ids)}, repeated={len(common)}, incomplete={missing[:4]}"
        )
    verified.update(ids)
    result = {
        "first_document": first,
        "requested": count,
        "run": run["id"],
        "upload_ack_s": round(accepted - start, 3),
        "observed_s": round(completed - start, 3),
        "cvs_per_s": round(count / (completed - start), 2),
        "cumulative_unique": len(verified),
        **workload_stats,
        **extra,
    }
    return start, completed, result


def verify_ranked(c, path, verified):
    start = time.monotonic()
    ranked = response(c.get(path))["rows"]
    candidates = {row["cv_id"]: row["candidate_id"] for row in ranked if row["cv_id"] in verified}
    missing = verified - candidates.keys()
    if missing:
        raise RuntimeError(
            f"{len(missing)} uploaded CVs missing from the ranked view; e.g. {sorted(missing)[:10]}"
        )
    distinct_people = set(candidates.values())
    if None in distinct_people or len(distinct_people) != len(verified):
        raise RuntimeError(f"{len(verified)} uploaded CVs share {len(distinct_people)} candidate IDs")
    return {
        "verified_ranked": len(verified),
        "distinct_candidates": len(distinct_people),
        "ranked_rows": len(ranked),
        "verification_ms": round((time.monotonic() - start) * 1000, 2),
    }


@contextlib.contextmanager
def reading(readers, users, action):
    with ThreadPoolExecutor(max_workers=users) as pool:
        futures = [pool.submit(action, worker) for worker in range(users)]
        try:
            yield
        finally:
            readers.stop.set()
            for f in futures:
                f.result()


def wave(c, routes, users, count, verified, cookies):
    readers = Readers(routes, cookies)
    prepared = workload(len(verified), count)
    with client(cookies=cookies) as baseline:
        for _ in range(5):
            for key in ("jobs", "shortlists", "ranked"):
                readers.take(baseline, key)
    idle_end = time.monotonic()
    with reading(readers, users, readers.continuously):
        start, end, result = upload(c, routes["job"], len(verified), count, verified, prepared)
    ranked = verify_ranked(c, routes["ranked"], verified)
    idle = readers.stats(0, idle_end)
    active = readers.stats(start, end, in_flight=True)
    relevant = {key: active[key] for key in ("jobs", "shortlists", "ranked")}
    passed = all(row["n"] >= 3 and row["median_ms"] <= BUDGET_MS for row in relevant.values())
    log(
        "wave",
        users=users,
        budget_ms=BUDGET_MS,
        median_gate_pass=passed,
        baseline=idle,
        started_while_importing=active,
        **result,
        **ranked,
    )
    if readers.errors:
        raise RuntimeError(f"Read errors: {readers.errors[:5]}")
    return passed


def demo(c, routes, users, seconds, cookies):
    readers = Readers(routes, cookies)
    verified = set()
    with reading(readers, users, readers.demo):
        start = time.monotonic()
        end = start + seconds
        wave_at = start + min(30, seconds / 4)
        progress_at = start + 60
        while time.monotonic() < end:
            now = time.monotonic()
            if readers.stop.is_set():
                raise RuntimeError(f"Read errors: {readers.errors[:5]}")
            if now >= wave_at:
                _, completed, result = upload(c, routes["job"], len(verified), 25, verified)
                log("demo_import", relative_s=round(completed - start, 2), **result)
                wave_at += 300
            if now >= progress_at:
                log(
                    "demo_progress",
                    elapsed_s=round(now - start, 2),
                    unique=len(verified),
                    reads=readers.stats(start, now),
                )
                progress_at += 60
            time.sleep(min(0.5, max(0, end - time.monotonic())))
    stats = readers.stats(start, end, in_flight=True)
    ranked = verify_ranked(c, routes["ranked"], verified)
    passed = all(
        stats[key]["n"] >= 3 and stats[key]["median_ms"] <= BUDGET_MS
        for key in ("jobs", "shortlists", "ranked")
    )
    log(
        "demo",
        elapsed_s=round(time.monotonic() - start, 2),
        target_s=seconds,
        users=users,
        reads=stats,
        errors=readers.errors[:5],
        budget_ms=BUDGET_MS,
        median_gate_pass=passed,
        **ranked,
    )
    if readers.errors:
        raise RuntimeError(f"Read errors: {readers.errors[:5]}")
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["smoke", "matrix", "endurance", "demo"])
    parser.add_argument("--demo-seconds", type=int, default=1800)
    parser.add_argument("--demo-users", type=int, choices=range(1, 6), default=5)
    parser.add_argument("--read-role", choices=("recruiter", "viewer"), default="recruiter")
    args = parser.parse_args()
    if args.mode == "demo" and not 15 <= args.demo_seconds <= 3600:
        parser.error("--demo-seconds must be 15-3600")
    with client(180) as c:
        health = response(c.get("/api/health"))
        if health.get("ai_mode") != "mock":
            raise RuntimeError("Refusing to drive a non-mock API")
        response(c.post("/api/session", json={"role": "fde"}))
        response(c.post("/api/admin/reset?wait=1"))
        with client(180) as reader:
            if args.read_role == "recruiter":
                session = response(reader.get("/api/session"))
                if session["role"] != args.read_role or "ats_role" not in reader.cookies:
                    raise RuntimeError(f"Expected a recruiter demo session, got {session['role']}")
            jobs = response(reader.get("/api/jobs"))
            sl = response(reader.get("/api/shortlists?all=1"))
            cookies = dict(reader.cookies)
        if not jobs or not sl:
            raise RuntimeError("Reset did not create the expected demo seed")
        job = max(jobs, key=lambda j: j["cv_count"])["id"]
        routes = {
            "job": job,
            "jobs": "/api/jobs",
            "shortlists": "/api/shortlists?all=1",
            "ranked": f"/api/jobs/{job}/ranked?include_bench=1",
        }
        log(
            "start",
            mode=args.mode,
            job_id=job,
            seeded_candidates=max(j["cv_count"] for j in jobs),
            seed_shortlists=len(sl),
            health=health,
            n_importers=1,
            read_role=args.read_role,
        )
        if args.mode == "demo":
            routes.update(
                detail=f"/api/shortlists/{sl[0]['id']}",
                metrics="/api/inspector/metrics",
                health="/api/health",
            )
            return 0 if demo(c, routes, args.demo_users, args.demo_seconds, cookies) else 3
        batches = {
            "smoke": [(8, 1)],
            "matrix": [(25, 1), (150, 3), (200, 5)],
            "endurance": [(25, 1), (150, 3)] + [(200, 5)] * 5,
        }
        verified = set()
        gates = [wave(c, routes, users, count, verified, cookies) for count, users in batches[args.mode]]
        log(
            "complete",
            mode=args.mode,
            all_correctness_checks_pass=True,
            all_median_gates_pass=all(gates),
            **verify_ranked(c, routes["ranked"], verified),
        )
        return 0 if all(gates) or args.mode == "smoke" else 3


if __name__ == "__main__":
    raise SystemExit(main())
