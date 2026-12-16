# Read speed (15 Dec 2026, branch ux4-speed)

Why: the live node (Raspberry Pi 5, one uvicorn worker per tenant) hung when the Shortlists page polled every shortlist; each
read re-ranked a whole job. `readcache.py` and `web/src/core/poll.ts` were the stopgap. This removes the recomputation.

## How to measure

```
docker run -d --name ats-pg-speed -e POSTGRES_PASSWORD=test -p 55471:5432 postgres:16
PYTHONUTF8=1 DATABASE_URL=postgresql://postgres:test@localhost:55471/postgres python scripts/perf_reads.py [--tenant silico] [--snapshot out.json]
```

A fresh database per tenant, the demo seed, mock AI ($0), read cache off (`ATS_READ_CACHE_S=0`), in one process. Each route is
called once to warm up, then 3 times: the table is the median. Exit 1 above budget: GET 300 ms, guest page 500 ms, stage move
500 ms, send gates (mail preview, send) 1 s. `--snapshot` writes the JSON of 34 main reads (every job's list, every shortlist,
jobs, pool, guest page, metrics) with times and tokens blanked, to compare two commits.

## Before and after (this PC, warm, median ms)

| Route | Carbon before | Carbon after | Silico before | Silico after | Budget |
|---|---|---|---|---|---|
| `/api/tenant` | 10 | 9 | 10 | 10 | 300 |
| `/api/jobs` | 338 | 97 | 1728 | 187 | 300 |
| `/api/jobs/{id}` | 16 | 16 | 14 | 15 | 300 |
| `/api/jobs/{id}/ranked` (largest job) | 177 | 42 | 281 | 56 | 300 |
| `/api/shortlists?all=1` | 49 | 52 | 77 | 88 | 300 |
| `/api/shortlists/{id}` (slowest) | 571 | 80 | 793 | 82 | 300 |
| `/api/pool` | 285 | 50 | 1674 | 157 | 300 |
| `/api/inspector/metrics` | 42 | 44 | 46 | 55 | 300 |
| `POST …/mail-preview` (send dialog) | 406 | 61 | 529 | 66 | 1000 |
| `POST …/links` (send) | 605 | 112 | 817 | 96 | 1000 |
| `/api/guest/{token}` | 423 | 75 | 501 | 83 | 500 |
| `POST /api/submittals/{id}/status` | 29 | 27 | 26 | 30 | 500 |
| Rank the pool, whole run | 2.4 s (14 CVs) | 2.4 s | 9.7 s (52 CVs) | 8.2 s | – |

Before = 04a98d6 (already with the `guard._hit` fix). Snapshot of the 34 reads before vs after: equal. `core/tests/test_read_memo.py`
checks the same thing on every run: each main read the old way (nothing memoised, one job at a time, whole job for a shortlist or
guest page) and the new way, back to back, must give the same JSON; a change to criteria or CV lines must show at once.

The walk's numbers (2.5–6.8 s jobs, 15–18 s Shortlists) were on the Docker demo under load: many tabs polling the same slow reads
on one worker, so each waited for the others. With one compute per read now 5–10x smaller, the queue does not form.

## Where the time went

1. **Every read re-scored every CV** (`views.ranked`: `score()` + `integrity.report()` per row, about 35 ms per CV, mostly regex in
   `rules.extract_rules`, `score.echo_ids`, `mask.fold`). Fix: `views._scored` keeps the result in `memo.Memo`, keyed by a digest of every
   input (stored extraction, job criteria, the CV's lines, weights, sort, flags, stored integrity scan, today's date). Nothing to
   invalidate: a changed input is a new key.
2. **Shortlists and the guest page ranked the whole job, twice, and rebuilt every blind profile** (`app.shortlist_view` called
   `views.ranked` and `guest.profiles`, which called `views.ranked` again; `blind_profile` + residual-PII scans about 100 ms per person,
   one `cv_lines` query per person). Fix: `views.ranked(cv_ids=…)` ranks only the shortlist's rows (no row depends on another, only the
   order does); `profiles(live=…)` reuses them; blind profiles are memoised by content (`guest._blind_one`); lines in one query.
   The send route and `second_pass.shortlist_check` use the same subset.
3. **Lists of jobs ran every query once per job** (`/api/jobs`, `/api/pool`: 12 x about 15 queries, plus per-row lock-warning reads and
   per-person lock reads in the pool). Fix: `views.ranked_many` reads each kind of fact for all jobs in one query (documents, lines,
   overrides, duplicates, reviews, ingest facts, people, locks, aliases, second checks, lock warnings); jobs counts are grouped
   queries; `flow.job_counts` runs only for jobs that sent a shortlist; pool locks in two queries. Migration 127 indexes
   `events(name, id)`: every list read adds an event, and lock warnings, withdrawn checks and metrics look events up by name.

Web: Shortlists reads the open shortlist's detail every round and another one only when its row changed (was: up to 12 details
every round); the Guide keeps the first job id per role so its step links have their target from the first paint.

## Still slow or not measured

- First read after a restart or a reset computes each CV once (about 3 s of CPU for Silico's 80 rows on this PC). After that, only
  new or changed CVs cost anything. The memo is per process and bounded (4096 rows, 2048 blind profiles).
- Ranking the pool is scoring work, not reads: about 0.16 s per CV here (`assess` + `score` + `integrity`, three `extract_rules`
  passes over the same lines per CV, and about 13 short transactions per CV). Progress shows after about 1.3 s and the run endpoint
  answers in under 60 ms while it runs. Not changed: the pipeline is shared with ingest.
- `/api/shortlists?all=1` (`flow.list_shortlists`) and `locks.withdrawn_on` still query per shortlist and per person; both are under
  100 ms on the seed.

## On the Pi

Expect the CPU-bound parts 3–5x slower than this PC (Cortex-A76 at 2.4 GHz against a desktop x86) and each Postgres round trip
faster (local socket, no Docker Desktop VM in between). Warm reads here are mostly round trips (about 1.4 ms each), so on the Pi:
warm GETs about 100–400 ms (Silico `/api/jobs` the slowest, near the budget), the guest page and send about 0.2–0.5 s. The first read
after a restart or reset costs about 10–20 s of CPU for Silico while the memo fills (once per CV); the read cache keeps concurrent
identical reads from multiplying it. Pool ranking about 0.5–1 s per CV. Not run against the live hosts.

## Synthetic import under the API and database memory limits

`scripts/pilot_container_check.sh IMAGE [carbon|silico|both]` uses a locally built Dockerfile.api image and a local postgres:16 image. It runs fresh test containers with networking disabled outside their shared loopback. The API gets 300 MiB and the database gets 200 MiB. The harness imports 150 synthetic text files inside a ZIP, with mock AI, uncached GETs and one concurrent reader. Two simultaneous invocations with different tenants exercise independent databases. The script reports peak cgroup usage where supported and returns failure for a GET median above 300 ms, any failed upload, missing result or insufficient samples.

This check exercises application memory limits on the machine running Docker. It does not reproduce the Pi processor, USB storage, thermal conditions, OCR, paid model latency or public traffic.
