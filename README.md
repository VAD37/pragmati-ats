# Pragmati ATS prototype

An AI applicant tracking system with one shared core and two client deployments: Carbon Bank (with the HCM module) and Silico (standalone). A recruiter drops CVs on a job. Each CV is masked, checked for injected instructions, read once by a model, then scored 0 to 100 by a fixed rule with quoted evidence. A shortlist goes to the client as a guest link with no login.

Everything a client is lives in `tenants/<name>.yaml`, a theme, and the adapters that file lists. The model never outputs a score.

| Deployment | URL |
|---|---|
| Carbon Bank | https://ats-carbon.vad37.com |
| Silico | https://ats-silico.vad37.com |
| Judges and ops | https://ats.vad37.com (landing page, `/mcp`, `/telemetry/`) |

Live state, commits served and measured numbers: `STATUS.md`. One line per decision with its undo: `DECISIONS.md`.

## 1. Demo path (6 steps)

Both tenants follow the same six guide steps (the Guide card in the top bar lists them; `web/src/core/strings/guide.ts`). The app opens on Home.

| # | Step | Screen |
|---|---|---|
| 1 | Open a job (Carbon) or a demand (Silico) | Ranked list: name, one score chip, at most three tags |
| 2 | Read one person's evidence: quotes tied to CV lines, and the masked text the AI saw | Evidence pane |
| 3 | Tick people and send: Send to Risk (Carbon) or Send blind shortlist (Silico). The step opens the send dialog; sending is the user's click | Send dialog |
| 4 | Answer as the reviewer on the guest link, no login | Guest page |
| 5 | Create a job from pasted text | New job |
| 6 | See guardrails and cost, as the FDE | Inspector |

The Inspector drawer (events, metrics, kill switch, fault injection, shared-core panel) is open to the `fde` role. A fresh browser signs in as `recruiter`; the role menu switches to `fde`.

## 2. Architecture

```
          tenants/<name>.yaml  (identity, flags, terminology, rules, adapters list)
                    |
 web/src/tenant/ -->|  composition root (main.tsx / create_app)
                    v
 +----------------------------------------------------------------+
 | CORE  core/ats_core + web/src/core                             |
 |  pipeline: parse > mask > guard > extract > score > redact     |
 |  candidate master, submittals, locks, guest links, outbox      |
 |  ranking + tenant rules, telemetry, Inspector, RLS, API, UI    |
 +--+----------+------------+-------------+-------------+---------+
    | AIPort   | Identity   | PositionBud | HireEvent   | BenchSupply   ports (Protocols in core)
 +--v---+  +---v--+   +-----v-----+  +----v-----+  +----v-----+
 |Claude|  | mock |   |peoplecore |  |vn_paysync|  |bench_erp |       adapters, loaded by name
 | Mock |  | role |   |  _budget  |  |bench_erp |  |  (null   |
 +------+  +------+   +-----------+  +----------+  | for Carbon)
 Postgres per deployment: FORCE RLS, SET LOCAL ROLE ats_app + app.role per transaction
```

Core calls ports and never imports `adapters/`. A port no tenant fills gets a null adapter, not an `if` in core. Core never imports `web/src/tenant/`. Core reads flags from tenant config, never the tenant id. Detail: `docs/architecture.md`.

### Shared-core split

Method: data room v2.0 counts capability units on five axes, "not raw LOC". The gate is 60 to 75% core, a hard fail outside it. Output of `uv run python scripts/shared_core.py`, 102 capability units:

| Axis | Units | Core % | Adapter % | Config % |
|---|---|---|---|---|
| Functional modules | 23 | 60.9 | 39.1 | 0.0 |
| Core workflows | 25 | 48.0 | 0.0 | 52.0 |
| Backend and AI services | 15 | 80.0 | 0.0 | 20.0 |
| API contracts | 20 | 80.0 | 20.0 | 0.0 |
| Base UI components | 19 | 73.7 | 0.0 | 26.3 |
| Total | 102 | 66.7 | 12.7 | 20.6 |

The gate applies to the total (66.7%, inside 60 to 75). By axis, core workflows is under 60% (48.0%): 52.0% of its units are tenant config. Functional modules sits just above (60.9%) because the client systems are adapters. We report both as they are and have not moved units to lift them.

By client, 15.7% of units are Carbon-only and 14.7% Silico-only. The classification lives in `shared-core.json`; the tables in `docs/architecture.md` §8 say what counts as core, adapter and config.

Secondary view, lines of code: 19,464 lines, 96.2% core, 1.7% adapter, 2.2% config. Core is large because it is built once and the adapters are thin mocks, so this view says little about reuse and is not the gate.

CI job `shared-core` runs the script on every push and pull request. It also fails on a client name in core and on a branch on the tenant id in a core file. The UI shows the same numbers in the Inspector (`GET /api/core/manifest`).

## 3. API contract

JSON over HTTP, cookie session `ats_role`. Full shapes in `docs/contract.md`; the table lists the main routes.

| Route | Does |
|---|---|
| `GET /api/health`, `GET /api/tenant` | commit, AI mode; public tenant config (terminology, flags, roles, cost rules) |
| `GET/POST /api/session` | read or set the role |
| `GET /api/jobs`, `/api/jobs/{id}`, `/api/jobs/{id}/ranked` | jobs (RLS filtered), criteria, ranked rows; weights `w_must`, `w_years`, `w_skills`, `w_nice` re-sort at `cost_usd: 0` |
| `POST /api/jobs/{id}/estimate`, `/cvs`, `/demo-batch` | cost estimate, upload (202 with `run_id`), server-side demo batch |
| `GET /api/runs/{id}` | run status, cost, per-file stage |
| `GET /api/cvs/{id}`, `POST /api/cvs/{id}/override` | evidence (quotes, masked lines); band override with a reason |
| `POST /api/shortlists`, `POST /api/shortlists/{id}/links`, `POST /api/links/{id}/revoke` | shortlist, review link (24/48/72 h, blind or not), revoke |
| `GET /api/guest/{token}`, `POST /api/guest/{token}/answer` | guest page data (410 when expired or revoked), guest answer |
| `GET /api/candidates/{id}/locks`, `POST /api/submittals/{id}/status` | blind lock state; status change that drives locks and the outbox |
| `GET /api/inspector/{events,runs,ai-calls,metrics}`, `POST /api/inspector/{kill,fault}` | live telemetry, kill switch, fault injection |
| `GET /api/telemetry/export`, `/api/telemetry/registry` | PII-free export, event registry |
| `GET /api/core/manifest`, `POST /api/admin/reset` | shared-core panel data; reset demo data |

Assumptions:

- **Auth.** There is no login. Mock sign-in picks a role only; a fresh browser is `recruiter`; `fde` adds the Inspector. Role names are data in the tenant config; core asks `can(role, capability)`.
- **Tenant.** Chosen at boot by `ATS_TENANT`. Sign-in never picks a client. The browser gets only the public part of the config from `/api/tenant`.
- **Guest tokens.** Only the SHA-256 of the token is stored. The URL (`/g/<token>`) is shown once at creation. Expiry 24, 48 or 72 h; revoke returns 410 to the guest. Silico links are always blind.
- **Costs.** Re-sorts cost $0 because scores are recomputed from stored facts. Cold reads cost the model price from the tenant file (Haiku: $1 in and $5 out per million tokens). Carbon shows a blocking cost modal before every cold batch with the $0.25 ceiling beside it; Silico never does.
- **Outbound messages.** Every one goes through the outbox: unique idempotency key, `schema: <kind>.v1`, HMAC-SHA256 `X-Signature`, exponential backoff, `dead` after the maximum attempts. Core sees `ok | duplicate | retry | dead`, never a vendor code.
- **Extra routes** beyond the original contract (submittal status, inspector runs and AI calls) are logged in `DECISIONS.md`.

## 4. Mocks

Each outside system is a simulator under `/mock/*` beside its adapter. They are not product code. Try them against a local stack (section 5; the API is on `localhost:8000`). The mock routes mount only for the tenant that lists the adapter.

| System | Tenant | Lives in | What it does |
|---|---|---|---|
| PeopleCore (position budget) | Carbon | `adapters/peoplecore_budget` | One budgeted headcount slot per requisition; blocks an offer 15% above budget |
| VN-PaySync (payroll) | Carbon | `adapters/vn_paysync` | A toggleable 48 h lock. While locked, hire events get 423 and the outbox retries; the link dialog shows a notice |
| Matrix approval | Carbon | `adapters/matrix_approval` | Branch Manager and Risk Committee approve in parallel; a salary edit after sign-off freezes the offer and clears the Risk approval |
| Bench ERP | Silico | `adapters/bench_erp` | Serves the roll-off list; receives placement events. 409 on a repeated event id, 423 inside the 01:00 to 01:30 ICT maintenance window, 401 on a bad signature |
| Sign-in | both | `core/ats_core/app.py` | Role cookie, no password |
| AI | both | `core/ats_core/pipeline/` | `ATS_AI=mock` runs a deterministic extractor; `ATS_AI=anthropic` calls the model (needs `ANTHROPIC_API_KEY`) |

```
# Carbon stack: PeopleCore budget, PaySync lock, matrix approval
curl localhost:8000/mock/peoplecore/budget/<requisition_id>?amount=120000000
curl -X POST localhost:8000/mock/vn-paysync/lock -H 'content-type: application/json' -d '{"locked":true}'
curl localhost:8000/mock/vn-paysync/lock
curl -X POST localhost:8000/mock/matrix-approval/REQ-1/approve -H 'content-type: application/json' -d '{"approver":"risk_committee"}'
curl -X POST localhost:8000/mock/matrix-approval/REQ-1/salary -H 'content-type: application/json' -d '{"salary":90000000}'

# Silico stack: Bench ERP
curl localhost:8000/mock/bench-erp/rolloffs
curl -X POST localhost:8000/mock/bench-erp/_control -H 'content-type: application/json' -d '{"now":"2026-12-14T01:10:00+07:00"}'   # inside the lock: placements return 423
curl -X POST localhost:8000/mock/bench-erp/_control -H 'content-type: application/json' -d '{"now":null,"reset_seen":true}'      # back to real time
```

A 409 on `/mock/bench-erp/placements` needs a signed body sent twice with the same `event_id`. The easiest path is the app: set a submittal to `PLACED` with `POST /api/submittals/{id}/status` and watch `outbox.sent` and `outbox.retry` in the Inspector. `core/tests/test_outbox.py` covers the retry and duplicate paths.

## 5. Run it locally

Needs docker. One command per tenant, mock AI, no key:

```
ATS_TENANT=carbon docker compose up --build     # http://localhost:8000/api/health
ATS_TENANT=silico docker compose up --build
```

`compose.yml` starts Postgres 16 and one API for the chosen tenant (project `ats-dev`). Reset the demo data:

```
curl -X POST localhost:8000/api/admin/reset                  # local, default role fde
scripts/demo-reset.sh carbon|silico|all                      # on the node, over ssh
docker compose exec api python -m ats_core.reset             # same, from inside the container
```

Tests and checks:

| What | Command |
|---|---|
| Core and API (pytest, needs Postgres, `ATS_AI=mock`) | `uv sync --frozen && uv run pytest -q` |
| Web (types, vitest, build) | `cd web && npm ci && npx tsc --noEmit && npx vitest run && npm run build` |
| UI gate: every screen state on both tenants, in the mock UI | `uv run --no-project --with playwright python -I tests/ux/metrics.py --strict` (see `tests/ux/README.md`) |
| Live smoke (GETs only, no AI) | `scripts/e2e.sh live all` |

The Playwright walks were deleted: they asserted the pre-v2 UI (`tests/e2e/README.md` says what replaced them).
| Shared-core check | `uv run python scripts/shared_core.py` |
| Fixtures check (33 CVs, page counts, injection and scan present) | `uv run python fixtures/check.py` |
| Fixtures through the pipeline against expected bands | `uv run python fixtures/pipeline_check.py` |
| Lint | `uv run ruff check core adapters scripts` |

Critical-path tests: `core/tests/test_rls.py` (a restricted role cannot list or read a restricted job), `test_outbox.py`, `test_api.py` (22 tests over the routes), `core/tests/pipeline/` (27 pipeline tests plus mask checks on fixtures), `test_export.py` (PII-free export), `mcp/tests/test_server.py`. The e2e walks measure the demo path per tenant: step ids C-01 to C-22 and S-01 to S-18, each with a screenshot and a pass or fail in `tests/e2e/out/<tenant>/results.json`. Details in `tests/e2e/README.md`.

## 6. AI and evals

The model reads masked CV lines once and returns facts (roles, skills, certs, languages, education, assessments), each with the line ids it came from. Default model `claude-haiku-5-5`, set in the tenant file.

It never sees names, emails, phones or IDs (masked first), outputs a score or band, or writes a quote. Code scores from the facts with fixed weights (must-haves 50, years 20, skills 20, nice-to-haves 10), copies quotes from the CV by line id, and gives a part with no quote zero points.

- **Cache.** Key is sha256 of masked text, prompt version and model. A cache hit costs $0 and runs no call. Reset clears the cache for each job's demo batch files only, so the cold path and its cost are real on every rehearsal.
- **Fallback.** On timeout, error, low confidence or the kill switch, the CV is scored by rules only and the row says so (`fallback_reason`). A CV with no text is Band D, "Manual Review Required", never a zero card. OCR is not implemented.
- **Measured cost on live** (STATUS.md): about $0.0004 per cold CV with Haiku (about 1,600 tokens in, 500 out); re-sorts $0.00. In the silver benchmark below, E1 cost $0.00068 per cold CV.

### Cost on live

The public demo uses `ATS_AUTOMATED_AI=off` and `ATS_MANUAL_SECOND_AI=on`. Background scoring, showcase loads and resets replay recorded results at zero provider cost. A person can run a second check directly on the shortlist. First-pass results are packaged for all 120 additional PDFs. A first manual Sonnet check or demo batch can spend from the tenant budget. Identical later requests reuse the result. A keyword score describes the scoring method, even when the provider is available.

PostgreSQL keeps masked assessment and job draft responses across API restarts. A destructive demo reset retains built-in synthetic assessments and drops linked assessments of other uploads before clearing their CVs. It returns 409 during active scoring. Retry erasure after a running check finishes. Tenant, model, provider, request settings, prompt, schema, criteria and masked content determine reuse. A simultaneous identical request waits for the first response. Removing a CV through erasure also removes linked runtime assessments. Preserve the DB volume across deploys. An interrupted call with no durable result may be billed again.

For a new public Silico demo set `ATS_SHOWCASE_POOL=on`. Run `python -m ats_core.showcase` inside each demo API to upgrade the original samples and add configured PDFs without resetting existing work. Repeating the command skips loaded files. To audit the synthetic package locally run `ATS_DEV_AI_CAP_USD=0.50 uv run python scripts/build_fixture_cache.py silico --showcase-pool`. Estimate mode exits 2 without making calls. Only use `--confirm-spend` for an approved manual refresh of misses. Keep private profiles out of the package. See [the separate local pilot](silver/private_pilot.md) and [synthetic CV generator](fixtures/synthetic_pool/README.md).


### Silver benchmark

A set of 249 CVs against 10 job descriptions, labelled by claude-fable-5-2. Four engines feed the same deterministic rule. `bench/run.py` scores them on a held-out split; the report keeps ids and aggregates only. CV text and labels stay in `.agents/local/silver/` and never in git. Spend so far: $6.74 of a $15 cap.

Test split, 81 CVs and 810 pairs (`reports/silver-benchmark.md`):

| Metric (target) | E0 rules only | E1 Haiku facts + keywords (shipped pipeline) | E2 Haiku JD-aware |
|---|---|---|---|
| Spearman pooled (>= 0.7) | 0.512 | 0.608 | 0.762 |
| Band agreement (>= 0.8) | 0.63 | 0.694 | 0.833 |
| wrong_placement recall (>= 0.95) | 0.452 | 0.536 | 0.798 |
| Spearman, worst JD (>= 0.7) | 0.24 | 0.319 | 0.452 |
| $ per CV cold | 0 | 0.00068 | 0.00519 |

The shipped pipeline (E1) misses the pooled targets. E2 passes pooled Spearman and band agreement and still misses the worst-JD and wrong_placement targets. E3 (Sonnet) ran on a 60-CV dev subset only: 0.832 pooled, 0.915 band agreement. Limits: one model's labels, spot-checked by another and not human ground truth; the Vietnamese slice is small and band A is rare; E2/E3 criteria were tuned on dev only, and the test split ran once per engine.

Rerun: `uv run python bench/run.py --engine e0|e1|e2 --split test --report` (E3: `--engine e3 --split dev60`). Replies are cached on disk, so reruns and re-weighting cost $0. A new run needs `ANTHROPIC_API_KEY` in the environment. See `bench/README.md`.

## 7. Telemetry

Every event goes through `emit()` once: a row in `events` (one Postgres per tenant) and one JSON line on stdout. Each carries a plain sentence, a level (info, warn, guard), cost, actor, run and a `metric` tag. `emit()` rejects names not in `core/ats_core/telemetry/registry.py`. Every AI call also lands in `ai_calls`, and each run in `runs`.

| Metric | Source |
|---|---|
| `time_to_shortlist` | first `cvs.uploaded` to first `guest.link_sent` per job |
| `cache_hit_rate` | `ai_calls.cache_hit` |
| `cost_per_run` | `runs.cost_usd` |
| `guardrail_catch_rate` | seeded risky files shown a guardrail, over the seeded count |
| `override_rate` | `band.overridden` / `cv.opened` |
| cost per CV cold, blended cost per evaluation | `ai_calls` |

- **Inspector.** A drawer in the app, reading `/api/inspector/*` live.
- **Grafana.** `https://ats.vad37.com/telemetry/`, anonymous viewer, tenant picker top left. It reads both tenant databases through the read-only role `grafana_ro`. Times are ICT.
- **Export.** `GET /api/telemetry/export?what=events|runs|ai_calls|metrics|all&format=jsonl|csv|json` on either client host. No names, emails, phones or file names; events carry refs such as `cv-12`.
- **MCP for judges.** `claude mcp add --transport http ats https://ats.vad37.com/mcp`. Read-only, no login, 60 requests a minute per IP. Tools: `list_deployments`, `get_metrics`, `list_events`, `list_runs`, `get_run`, `get_event_registry`, `get_shared_core`, `compare_deployments`. Details: `docs/telemetry.md` and `docs/telemetry-judges.md`.

## 8. Guardrails

| Guardrail | How it works |
|---|---|
| PII masking before AI | Names, emails, phones, IDs, URLs, addresses, salaries and past employers become placeholders before any call. The "What the AI saw" pane shows the masked text. |
| Injection catch | `guard.py` scans lines and hidden PDF spans. A flagged CV is still scored, the instruction never reaches the prompt as an instruction, and the row carries a `prompt_injection` flag. |
| Fallback | See section 6. The row shows when a CV was not read by the model. |
| Kill switch | `POST /api/inspector/kill {"ai_on": false}` turns AI off; scoring continues with rules only and a banner says so. |
| Fault injection | `POST /api/inspector/fault {"fault": "ai_timeout" or "low_confidence"}` forces the fallback path on the next upload; used by the backend tests. |
| Row-level security | Every request runs as `SET LOCAL ROLE ats_app` with `app.role` set; `FORCE ROW LEVEL SECURITY` on jobs and job-linked tables. On Carbon, `cb-cro` (tier `exec_band_L9`) is invisible to a branch manager: not listed, 403 or 404 on its routes. |
| Budget cap | AI spend is summed against `AI_BUDGET_USD`; at the cap the run is held (`budget.held`) and falls back to rules. |
| Residual-PII check | Every blind profile carries `residual_pii_scan` PASS or FAIL after two redaction passes. The Silico walk checks the guest page and payload for names, emails, phones, `github.com`, `linkedin.com` and the other pod's client name. |

## 9. Deploy

`git push` to `main` runs CI (`.github/workflows/ci.yml`): `python` (ruff, pytest with a Postgres service), `web`, `shared-core` and `guard-eval`. When all four pass, `promote` fast-forwards branch `live` to the tested commit. On the node (rpi5), a systemd user timer runs `deploy/deployer.sh` every 60 s: if `live` moved, it resets to it and runs `docker compose -p ats ... up -d --build`. `deploy-check` then polls `/deploy-version` and `/api/health` on both hosts until they show the commit. A red commit never deploys.

Traffic path: Cloudflare tunnel, Caddy (`proxy`), then `api-carbon` or `api-silico` by host. One image pair serves both tenants.

- **Rollback.** `git push -f origin <good-sha>:refs/heads/live`; the node follows within 60 s. Stop the timer with `systemctl --user stop ats-deployer.timer` to freeze. Fix `main` first or CI moves `live` forward again.
- **Secrets.** None in git. The node holds `.env` (mode 600; keys listed in `.env.example`) and a read-only deploy key. Local runs use the mock AI and need no key. Never run `docker * prune` on the node; it hosts other stacks.
- Details: `deploy/README.md`.

## 10. Mocked, not done, known gaps

- Outside systems are mocks: PeopleCore, VN-PaySync, Bench ERP, matrix approval. There is no real HCM or ERP integration and no real sign-in, SSO or MFA.
- OCR is not implemented. A scanned CV is Band D, "Manual Review Required".
- `scripts/guard_eval.py` does not exist yet. The CI `guard-eval` job runs it only when present and otherwise prints "no guard_eval.py yet". What exists instead: `fixtures/pipeline_check.py`, `fixtures/check.py` and `core/tests/pipeline/`, which run the injection, scan and PII fixtures against expected outcomes. They check seeded cases only, so there is no measured catch rate on unseen data.
- The shipped scorer misses the silver targets (section 6). Silver labels come from one model.
- ROI inputs: Silico 35 minutes per CV is sourced from the data room; Carbon's 20 minutes and both hourly rates are assumptions, flagged `assumption` in `/api/inspector/metrics`.
- No Redis queue; an in-process worker runs each deployment's scoring runs.
- `STATUS.md` lists known gaps, among them tenant-id branching still left in a few core files, which the shared-core check warns about.
- Data is synthetic (fake names, `example.com` emails, fake phones); see `fixtures/README.md`.
