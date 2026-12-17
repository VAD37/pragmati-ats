# Status

17 Dec 2026 release candidate. The last verified live baseline is `7a2c183`. The new Silico package includes 120 synthetic PDFs with recorded Haiku assessments. Manual second checks are available from the ranked list within the tenant cap. Keep the separate 120-profile pilot local. See [deployment and replay](README.md) for operational details.

## Historical snapshot from 14 Dec 2026

| Deployment | URL | Commit | State |
|---|---|---|---|
| Carbon Bank | https://ats-carbon.vad37.com | e5d4a86 | live, demo data reset 17:20, real Haiku results replayed from the fixture cache ($0) |
| Silico | https://ats-silico.vad37.com | e5d4a86 | live, demo data reset 17:20, same |
| Judges and ops | https://ats.vad37.com | e5d4a86 | landing page, `/mcp` (read-only MCP), `/telemetry/` (Grafana); export at `/api/telemetry/export` on each tenant |

**Checks at e5d4a86:**
- Local CI gate (`scripts/ci-local.sh --promote`): pytest 360 passed, web 15 tests passed, guard eval 410/410 (benign 54/54), shared-core range pass.
- Reset cost $0.00 on both tenants. The seed check found every preloaded CV.
- Live smoke, GET only: both tenants green. The MCP handshake works.

## Historical demo spending rules
- **The live deployment calls the AI only when a person acts.** This is `ATS_AUTOMATED_AI=off`: no probe loop, no automatic re-score, and a reset never calls the AI.
- **Demo data:** Haiku results recorded once, locally, for $0.02 (`fixtures/ai_cache/`), and replayed on every reset.
- **Remaining live spend:**
  - a person dropping the demo batch costs about $0.002
  - "Re-score with AI" also spends
  - each tenant is capped at AI_BUDGET_USD $1.00
- **AI spend so far on the node:** Carbon $0.020, Silico $0.023.
- **Benchmarks and other paid tests run locally only,** through the dev ledger (`scripts/ai_ledger.py`, which has a cap and needs `--confirm-spend` above $1).

## Scoring (evidence: `reports/scoring-brief.md`)
- **Shipped scorer:** claude-haiku-5-5, one call per CV per job. The model marks criteria met, partial or not found, with line ids. Code computes the score. No verdicts.
- **Silver test results (81 held-out CVs x 10 jobs):**
  - Spearman 0.762 (pass)
  - band agreement 0.833 (pass)
  - wrong-role recall 0.791 (fail, target 0.95)
  - Vietnamese CVs 0.775 / 0.812 / 0.839
- **Cost:** $0.00051 per CV per job.
- **Keyword rules fallback (no AI):** Spearman 0.51 and band agreement 0.63. Each fallback row is labelled "keyword match only", and sending one needs a confirm.
- **Holistic fit score:** built behind a flag, not the default. Three iterations, $1.57 in total. It ranks better (0.81 vs 0.79) but band agreement stays at 0.73 against the 0.80 bar.
- **Sonnet 5.5:** +0.03 for 17.5 times the cost, so not used.

## Pilot cost brief
**Per unit:**

| Item | Cost |
|---|---|
| One CV x one job, cold (Haiku 5.5, measured on live) | $0.00049 Carbon, $0.00055 Silico |
| Re-sort, re-weight, filter, reset, re-open | $0 (cached) |
| Cold 150-CV screening run | $0.08 (today's process: $4.12, model calls only, about 50x less) |

**A month at data room volumes:**

| Tenant | New CVs a month | AI cost, normal (1 job each) | Worst case, no cache (runs x 150 CVs) | Revenue | Gross margin at today's cloud + AM |
|---|---|---|---|---|---|
| Silico | 6,000 | $3.30 | $117 | $11,250 | 71.4% |
| Carbon | 2,000 | $1.10 | $78 | $23,750 | 73.4% |

- **AI share of revenue:** under 1% in every case.
- **What decides the 65% margin floor:** cloud and account-manager hours, not AI.
- **The only AI-driven floor breach** is a switch to Sonnet with no cache (Silico 54%). That switch is locked out by the price table and the tenant cap.

**Spend on this build:**
- **$5 raise for testing and building:** $2.04 used, about $2.96 left.

  | Item | Spend |
  |---|---|
  | Core engine benchmark | $0.43 |
  | Holistic fit, three iterations | $1.57 |
  | Red-team probes | $0.02 |
  | Demo fixture cache | $0.02 |

- **Before the raise:**
  - $39.03 for silver labels (Fable, one time)
  - $6.74 for the first engine benchmarks
  - $18.59 for the other session's experiments
  - The account hit its $66 limit on 14 Dec at 13:19. Every dev run now goes through the ledger.

## Shared core
- **66.7% core** of 102 capability units (data room v2.0 method), 12.7% adapter, 20.6% config (`shared-core.report.json`, from `scripts/shared_core.py`).
- **Per axis:** modules 60.9, workflows 48.0, backend/AI 80.0, API 80.0, UI 73.7. Workflows is under 60% (half of it is tenant config); modules is 0.9 points above it. The gate is on the total, not on each axis.
- **Lines of code:** 96.2% core (19,464 lines).
- **Gate:** 60-75% on the total capability share, hard fail.

## Known gaps (honest list)
- **One Carbon demo CV shows "Keyword match only".** The model gave a low-confidence reply for the treasury dealer CV (cb-ccm) in both cache builds, so the fallback rules scored it. Since 15 Dec the fixture cache records that outcome (`unassessed`), so a reset replays it as "the AI could not assess this CV": score capped at 54, flagged for review, and no longer reported as a stale cache. It is expected to be weak anyway (bad_fit).
- **Wrong-role recall is 0.79 against 0.95.** Three jobs rank below 0.7: jd-03, jd-04 and jd-06 (Android).
- **Resilience matrix:** 65 scenarios. On main: 15 handled, 34 partial, 16 none. See `docs/resilience/README.md`.
- **Not real yet:** OCR (a scanned CV goes to Manual Review), sign-in (open role switching, no login by design), billing port.
- **Pi platform:** no autoheal, no scheduled DB backup.

## For the owner
- **The deck quotes stale numbers:** 63.4% shared core, and 49 CVs in 87 s. Use 66.7% (capabilities) and the scorer and cost figures above.
- **Freeze plan, 15 Dec:**
  - final resilience synthesis
  - the architect's cold recount of shared core
  - a held-out guard round
  - full local walks on both tenants
  - README review
  - one last `ci-local.sh --promote` before 20:00

Decisions: see DECISIONS.md.
