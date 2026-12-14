# Resilience review: FinOps and budget overflow

Reviewed 14 Dec 2026 against `main` at d14e64f and both live URLs (6 read-only GETs, User-Agent `finops-review-readonly/1.0`, no AI calls, no writes). Local spend files were read for totals only. This page covers money. `ai-cost.md` covers provider errors and fallbacks (AI-01..AI-15). Where a scenario touches one of those, this page links the id and adds the dollar side. Ids are FIN-01..FIN-16 for the resilience index.

## 0. The untraced $18: found

- `pragmati-ats-prototype/.agents/local/silver/exp/cost.jsonl` holds 69 Fable 5.2 calls ($16.48) and 40 Sonnet 5.5 calls ($2.00), plus `silver/test/cost.jsonl` with one call ($0.11), for **$18.59** in total. This is the prototype repo's "Silver experiment" (a32224b, run 12:05–13:26 ICT, 14 Dec). The provider limit hit at about 13:34 ICT, 8 minutes after it ended.
- The prototype's `silver/score.py` never imports `ai_ledger` (0 matches) and reads the same `ANTHROPIC_API_KEY` from env or `.env` (`score.py:146-152`). The new repo's ledger (`.agents/local/ai-ledger.jsonl`) has the 8 bench rows ($6.74) and 1 historical row ($39.03, Fable silver labels). It cannot see the prototype run.
- Known spend on the key that day: $39.03 labels + $6.74 bench + $18.59 experiment + $0.04 live app (Carbon $0.0198, Silico $0.0232, `/api/inspector/metrics`) = **$64.40**. The demo itself used **0.07%** of the key's spend and was starved by the rest.
- What would have caught it: (1) a separate key or Console workspace per environment, each with its own spend limit; (2) one ledger path for every repo (`ATS_AI_LEDGER`), not one per checkout; (3) a daily reconciliation of the provider's cost report (Admin API, Usage and Cost) by key against the sum of all ledgers. Any one of the three would have flagged $18.59 before the limit hit.

## 1. Money anchors (measured, model calls only)

| Quantity | Value | Source |
|---|---|---|
| Cost per cold (CV, job), Haiku 5.5 | $0.000494 Carbon (40 calls), $0.000553 Silico (42 calls), $0.00052 bench E2 (810 pairs) | live `/api/inspector/metrics`, `ai-calls`; `reports/scorer-review.md:37` |
| Tokens per cold call (live) | ~1,660 in, ~650 out | live `ai-calls` sums |
| Cached re-sort, re-weight | $0 (`list.filtered` cost 0) | `metrics.py:29-33`; live blended $0.000067 / $0.000074 per eval |
| Cache hit rate live | 58% Carbon, 73% Silico | live metrics |
| 120-CV cold batch | 120 × $0.00055 = **$0.066** vs ceiling $0.35–0.40 | computed |
| 150-CV cold run | **$0.078–0.083** vs Deal Desk gate $0.12 (pass) and $0.074 target (at it, not under) | computed |
| Sonnet 5.5 per pair (E3) | $0.0091 (17.5× Haiku) | `scorer-review.md:9` |
| Unit used below | **$0.00055** per cold (CV, job) | rounded up from live |

Data room volumes (641labs `unit-economics.md` §1, DR5.3): Silico 1,420 runs/month, Carbon 950. A run holds 45 CVs (logged) or 150 (finance report). New CVs: Silico 6,000/month, Carbon 2,000 (assumptions there). Revenue a month: Silico $11,250, Carbon $23,750. Cloud + AM: Silico $3,218 today and $1,370 at target, Carbon $6,325 today and $2,870 at target. The data room's per-tenant AI cap is 4% of MRR: Silico $450, Carbon $950.

## 2. Summary

| Id | Scenario | Likely | $ impact (computed) | Grade (main) | Fix | Before freeze |
|---|---|---|---|---|---|---|
| FIN-01 | Provider account limit, shared key across projects and envs | happened | demo outage; $285K Carbon renewal at stake | PARTIAL (NONE on live) | S | yes |
| FIN-02 | Spend outside every ledger (the $18) | happened | $18.59 of $64.40 untraced (29%) | NONE | S | yes |
| FIN-03 | Tenant allowance reached mid-batch | medium | overshoot ≤ $0.002; the rest of the batch is keyword-scored | HANDLED | S | no |
| FIN-04 | One tenant's runaway (loop, unique re-uploads) | low-med | bounded by cap: $10 demo, $450 Silico prod (4% of MRR) | PARTIAL | M | no |
| FIN-05 | Auto re-score after recovery, 18 tenants at once | medium | ~$3 credited (5,400 rows); 72 parallel calls → 429s | PARTIAL | S | no |
| FIN-06 | Price change or model swap breaks the cost model | low-med | Silico up to $3,515/mo real vs $117 logged; GM 40% | PARTIAL | S | yes |
| FIN-07 | Tokens billed but logged at $0 | certain | ~$0.0005 per hidden call; breaks reconciliation | NONE | S | yes |
| FIN-08 | Estimate vs actual drift (yaml prices) | certain | screen shows 6.3–7.1× real; 120 CVs shown $0.42 (over the $0.40 ceiling), real $0.066 | NONE | S | yes |
| FIN-09 | Cache hit collapse after a mask, prompt or JD change | medium | $33 per 60k-CV re-score (Sonnet: $546) | HANDLED | S | no |
| FIN-10 | Retries multiplying cost | low | ≤ 2× per CV in app; ≤ 4× in silver scripts | HANDLED (app) | S | no |
| FIN-11 | Bench and dev spend on the production key | happened | $64.36 of $64.40 that day was not the demo | PARTIAL | S | yes |
| FIN-12 | Month boundary and timezone | certain monthly | approved raise can lapse after ~6 h; 7 h window of wrong "this month" | PARTIAL | S | no |
| FIN-13 | Who approves an allowance raise, how it is billed | medium | +$1,000 per click by anyone with the cookie; no invoice line | PARTIAL | S/L | S yes |
| FIN-14 | Margin per tenant vs 65% floor at measured $/CV | — | AI ≤ 1% of revenue; floor depends on cloud + AM | HANDLED | — | — |
| FIN-15 | "50× cheaper" claim vs measured | certain (Q&A) | 53× only for a cold 150-CV run, model cost only | PARTIAL | S (words) | yes |
| FIN-16 | Sum of tenant caps above the provider account limit | high at 18 tenants | one tenant's legit spend starves 17 | NONE | S | no (prod) |

Counts: HANDLED 4, PARTIAL 8, NONE 4.

## 3. Scenarios

**FIN-01 Provider account limit (shared key).** Control: degraded mode on main (b3a3625) keeps a provider hold, opens an incident and a ticket, probes every 5 min, and re-scores once the AI is back (AI-01). Live is still 3c90049 and has none of it. Both tenant containers share one key (`deploy/compose.node.yml:33-36`, `x-api-env`). The demo key separation decided in DECISIONS (dc4b6aa line) is not verified as done. Gap: the account limit sits outside the app, so the app learns about it only when the first call fails. Fix (S, before freeze): one key per environment, each in its own Console workspace with a workspace spend limit (demo: ≥ Σ tenant caps × 1.2 = $25 at two $10 caps), and dev/bench in another workspace. Metric: provider spend per key; alert at 50% and 80% of the workspace limit; `degraded_minutes`.

**FIN-02 Spend outside every ledger.** Control: `scripts/ai_ledger.py` with a $5 cap, but the ledger lives under each checkout (`ai_ledger.py:28,47`, `ROOT/.agents/local`). The `pragmati-ats-sec` worktree has no `.agents/local` at all, so a bench run there starts a fresh ledger with a fresh $5 cap. The prototype repo has no ledger. Rows marked `historical` never count. Fix (S): export `ATS_AI_LEDGER=~/.config/pragmati/ai-ledger.jsonl` in the shell profile; make `reserve()` refuse when that variable is unset; a nightly script compares the provider cost report by key with Σ ledgers + Σ `ai_calls.cost_usd`. Metric: `ledger_drift_usd`, alert > $1 or > 5% a day.

**FIN-03 Allowance reached mid-batch.** Control: each CV builds its own context (`engine.py:226`). `make_ctx` compares `month_spent` with `cap` (`engine.py:125-142`, `allowance.py:11-18`). Past the cap, the rest of the batch goes to keyword rules with reason `budget`, and `budget.held` fires once. Overshoot ≤ CONCURRENCY 4 (`engine.py:34`) × $0.00055 = $0.002. Gap: `AI_BUDGET_WARN_USD` is set in compose (`compose.node.yml:37`) but no code reads it, so there is no early warning. `/estimate` does not say "only N of M will be AI-scored". Fix (S): read the warn threshold and emit `budget.warn` at 80%; return `ai_n` from `/estimate`. Metric: `budget.held`, `allowance_left_ratio`.

**FIN-04 One tenant's runaway.** A re-upload of the same file is a cache hit, $0 (the key is the masked text, `assess.py:74-77`). Unique files are paid. Upload has no file-count or size limit (`app.py:229`, AI-15). Bound: the tenant cap. That is 18,000 CV evals at the $10 demo cap, or 818,000 (= $450) for Silico at 4% of MRR, which costs 4 GM points if fully burnt. Gap: no burn-rate alert, so a loop is found at the cap, not at the start. Fix (M, after freeze): alert when hourly spend exceeds 10× the 7-day hourly median; cap one run at 150 files. Metric: `spend_per_hour_usd` per tenant.

**FIN-05 Auto re-score after recovery, 18 tenants.** Control: `auto_rescore` runs on probe success. It is credited (`ignore_budget`, `engine.py:427`), runs only `ai_quota` rows, and is capped by allowance left ÷ estimate (`engine.py:177-178`). Credited rows are excluded from `month_spent` (`allowance.py:11-13`), so no tenant cap sees them. Only the provider limit does. Money: 18 tenants × 300 rows (a 2 h Friday incident) = 5,400 × $0.00055 = $2.97 absorbed by Pragmati ($49 on Sonnet). The real risk is the burst: every tenant probes on its own 5 min clock, so recovery lines up, and 18 × 4 = 72 parallel calls can produce 429s that turn rows into `ai_error`. Fix (S): add jitter of 0–5 min per tenant to the probe; re-score concurrency 2; a platform-wide credited budget per incident ($20). Metric: `credited_usd` per incident, 429 count in `kind='rescore'` runs.

**FIN-06 Price change or model swap.** `PRICES` (`extract.py:29-35`) prices an unknown model as Haiku 5.5 (`extract.py:113-115`). The tenant `ai.model` is free text, and only Fable is forbidden (`extract.py:22`). On Silico's sourced volume with no cache (213,000 evals a month): Haiku $117; Sonnet 5.5 $1,938 (GM 54.2% at today's cloud and AM, FAIL); Sonnet 4.6 (not in the table, really $3/$15, about 30×) is logged as $117 while the real bill is $3,515 (GM 40.2%), and a $450 cap would let $13,500 through. A Haiku price rise to the Haiku 4.5 level ($1/$5, 10×) → $1,172 (GM 61.0%, FAIL). Haiku 5.5's >100K-token price step (5×) is avoided by the 60,000-char input cap (AI-12). Fix (S, before freeze): refuse to start on a model missing from `PRICES`; a CI check that every tenant yaml model is priced; store the price-card version on `ai_calls`. Metric: `cost_per_cv_cold_usd` moving > 2× week on week; distinct `model` in `ai_calls`.

**FIN-07 Billed but logged at $0 (verified).** `_rules_only` builds the result with no usage (`assess.py:153-154`). It is reached after a reply that was paid: a garbled or low-confidence reply (`assess.py:204-206`), a refusal (`extract.py` raises `AIError`, `assess.py:202-203`), and a timeout the provider completed (`assess.py:198-199`). `engine.py:301-305` writes `ex.cost_usd`, which is 0 for these. Money at Haiku is tiny (5% low-confidence on Silico's 6,000 = $0.17/mo), but it breaks FIN-02 reconciliation and grows 17–30× on a bigger model. AI-14 has the fix. Detector to add now: `ai_calls WHERE screened_by='rules_only' AND fallback_reason IN ('low_confidence','ai_error','ai_timeout') AND latency_ms > 1000` = paid shadow calls. Metric: `shadow_calls` count per day.

**FIN-08 Estimate vs actual drift (verified ~7×).** `est_cost_per_cv` (`config.py:90-95`) uses the yaml `price_in/out_per_mtok_usd: 1.0/5.0` and 1,500/400 tokens (`carbon.yaml:69-76`, `silico.yaml:77-84`), which gives $0.0035 against a live $0.000494–0.000553: **6.3–7.1× high**. The token guess is low (real ~1,660/650), and the price is 10× high (Haiku 5.5 is $0.10/$0.50). Effects: (a) the Carbon cold-batch modal (`app.py:208`) shows $0.42 for 120 CVs, over the $0.40 cold ceiling, while the real cost is $0.066, so the CFO sees a fail that is not real; (b) `auto_rescore` re-scores about 1/7 of the rows the allowance could pay for; (c) `/rescore-ai` quotes 7×. The bench ledger's `PRICES` (`ai_ledger.py:33`) also says Haiku is $1/$5 and claims "same numbers as extract.py". That is false, but it errs safe. Fix (S, before freeze): estimate = `PRICES[model]` × the average tokens of the last 50 cold calls (yaml tokens only before any exist); delete the yaml prices. Metric: `est/actual` per run (add `est_cost_usd` to `run.finished`); alert outside 0.5–2.

**FIN-09 Cache hit collapse.** The key includes the masked text, criteria hash, `PROMPT_VERSION` and model (`assess.py:74-77`). A mask change (875e502, 72b8084 on 14 Dec) or a must-have edit makes every affected CV miss the next time it is assessed. Stored scores are not recomputed on deploy, so money is spent only on re-upload, re-score or reset. Demo reset after a mask change: about 250 preloaded CVs × $0.00055 = $0.14. Production: a 60k-CV library re-scored = $33 (Sonnet $546), still under the tenant cap. Gap: nothing alerts when it happens. Fix (S): store mask version and prompt sha per cache row; the deploy check prints the number of keys that will re-pay. Metric: daily `cache_hit_rate` (`metrics.py:20-22`); alert if it falls below 50% of the 7-day median after a deploy.

**FIN-10 Retries multiplying cost.** The SDK runs with `max_retries=0` (`extract.py:210`). `_create` retries once on a timeout, 429 or 5xx (`extract.py:213-238`). Only a timeout the provider finished is billed twice, so the worst case is 2× per CV, and the first call is logged $0 (FIN-07): Silico's worst month goes from $117 to $234. Scripts are looser: `silver/exp/listwise.py:43` (prototype) uses `max_retries=3, timeout=900` on a Fable call of $0.60 or more, so up to 4×. Fix (S): record `attempts` on `ai_calls`; set `max_retries=1` in scripts. Metric: `attempts > 1` share.

**FIN-11 Bench and dev on the production key.** One `ANTHROPIC_API_KEY` serves both tenants (`compose.node.yml:35`), and dev scripts read the same variable. On 14 Dec, $64.36 of the $64.40 on the key was not the demo. Dev cap: $5 per checkout (FIN-02). Fix: as FIN-01 (separate keys and workspaces). Until then, cap dev at the workspace level, not in code. Metric: spend by key.

**FIN-12 Month boundary and timezone.** `date_trunc('month', now())` (`allowance.py:12,17`) runs in the DB session timezone. Compose sets no TZ, so it is UTC, and the month turns at **07:00 ICT on the 1st**, while Grafana shows ICT (`deploy/telemetry/build_dashboard.py`). A raise approved at 01:00 ICT on the 1st falls in the old UTC month and **lapses about 6 h later**. `budget_held` clears itself when the month turns (`engine.py:136-137`), which is correct. Fix (S): add `tz: Asia/Ho_Chi_Minh` to the tenant yaml and use `date_trunc('month', now() AT TIME ZONE tz)`; make an approved raise valid for the tenant's calendar month or 30 days, whichever ends later. Metric: `allowance.approved` raises that lapse within 24 h.

**FIN-13 Approval and billing.** The admin requests (`app.py:519`) and the FDE approves (`app.py:554,558`). Role is whatever the `ats_role` cookie says (`app.py:98-100`), so anyone can approve their own raise, up to $1,000 a request with no limit on the number of requests (`app.py:527`). On approval only `allowance.approved` is emitted. No billing port, no invoice line, and the overage is silently absorbed. This is acceptable as a "mock Pragmati" demo if said aloud, but it is not a control. Fix: (S, before freeze) refuse a raise above 2× the base cap a month without a second approver, and emit `billing.overage` to a mock BillingPort; (L, after freeze) real sign-in (SEC findings). Metric: Σ approved raises per tenant per month vs base cap.

**FIN-14 Margin per tenant (computed; AI cost measured, cloud + AM from DR5.3).**

| Tenant | Cloud + AM | (a) new CVs × $0.00055 | (b) sourced runs × 150 CVs, no cache | (c) = (b) on Sonnet 5.5 | Data room today |
|---|---|---|---|---|---|
| Silico | today | $3.30 → **71.4%** | $117 → 70.4% | $1,938 → 54.2% FAIL | 19.4% |
| Silico | target | 87.8% | 86.8% | 70.6% | — |
| Carbon | today | $1.10 → **73.4%** | $78 → 73.0% | $1,297 → 67.9% | 56.9% |
| Carbon | target | 87.9% | 87.6% | 82.5% | — |

On Haiku the AI is under 1% of revenue in every case. The floor is decided by cloud and AM hours, which the prototype does not change. It is also decided by Carbon's ATS share of the $285K (HCM + ATS): it needs ≥ 76% at today's costs (`unit-economics.md` §2). Across 18 tenants: $38,400/mo today vs **$231–769/mo** measured worst case (9,320 runs × 45–150 CVs, no cache), a saving of ≥ $37,600 a month (≥ 98%). Grade HANDLED for AI cost. The only AI-driven floor breach is a model swap (FIN-06).

**FIN-15 "50× cheaper".** $4.12 ÷ $0.078–0.083 (cold 150-CV run, model calls only) = **50–53×**. Measured against the $2.78 LLM line alone, it is 33–36×. A 45-CV run is about 166×. A cached re-sort is $0. Hosting and parse are not in our number. The data room's $1.29 extract, embed and rerank lines are $0 by design (local parse, no embedding), but the Pi's power and hosting are not counted. Safe wording: "A cold 150-CV screening run costs $0.08 in model calls, against $4.12 today: about 50× less. Re-sorting and re-weighting cost $0." Never say "50× cheaper per CV" or quote it without the unit.

**FIN-16 Σ tenant caps vs account limit.** Each tenant enforces only its own cap (separate DBs). Nothing compares the sum of caps plus a credited reserve with the provider limit. At 18 tenants on 4% of MRR, one tenant's legitimate month-end spend can hit the account limit and put all 18 into degraded mode. That is the 14 Dec failure, at production scale. Fix (S, production): a platform budget sheet with Σ caps; alert when the account limit is under 1.2 × (Σ caps + credited reserve); one workspace per tier. Metric: `account_headroom_usd`.

## 4. Cost controls to demo (B3 telemetry, B4 guardrails)

1. Inspector tiles: `cost_per_cv_cold_usd` ($0.00049 / $0.00055), `cost_per_eval_blended_usd`, `cache_hit_rate`, `budget` spent of cap (B3; live today).
2. Move a weight slider: `list.filtered` event with cost 0, and the list re-sorts with no AI call (B3, the "$0 tweaks" line from DR5.3).
3. Carbon cold-batch modal vs Silico silence. **Fix FIN-08 first**, or the modal overstates the cost 7× (B4).
4. Kill switch: Silico off leaves Carbon on. New rows say `ai_off`, $0 (B4).
5. Inject `provider_limit`: one incident, one ticket, keyword rows, then probe → `incident.resolved` → `ai.rescored` with credited cost (B4, main only until deployed).
6. Allowance: admin requests with a reason, the FDE (as mock Pragmati) approves, `allowance.approved {old_cap, new_cap}`, banner clears. Add a `budget` fault (FAULT_REASON already maps it, `extract.py:56`; the endpoint rejects it, `app.py:633`) so the hold can be shown without spending.
7. Grafana cost panel in ICT: $ per run, cache hits, live calls (B3).
Say aloud: "the demo uses its own key with its own limit". Do this only once FIN-01 is done.

## 5. Runbook: raising a tenant's AI allowance professionally

- **Trigger.** `budget.warn` at 80% (after FIN-03) or `budget.held`. The admin sees `Monthly AI allowance used: $X of $Y` and a `Request more allowance` button. Silico recruiters see no $ at all, only "AI scoring paused, keyword triage active" (degraded.md B-BUDGET).
- **Who.** The tenant admin requests, with a reason of 20+ characters. Pragmati's account manager (or FDE on the pilot) approves raises up to 2× the base cap a month. Above that, or past the 4% of MRR line, Deal Desk / Finance signs (SH-3 AM head + CFO office), because it touches the 65% floor.
- **How fast.** P3 target 4 business hours (a placeholder, not an SLA, DECISIONS 14 Dec). Same day if `budget.held` blocks a live shortlist.
- **Checks before approving (5 min).** (1) Is the burn real? Look at spend by job and run in the Inspector, unique files vs re-uploads, and FIN-04 burn rate. (2) Is there headroom on the account (FIN-16)? (3) Does the model match the price card (FIN-06)?
- **What the client sees.** The request turns into a ticket (`allowance-{id}`), and the approval note is visible to the admin. The banner clears on the next CV. `B-BACK` offers `Re-score with AI · est. $…` for the keyword rows, which are counted, not credited.
- **Billing (proposal, owner to confirm).** Usage up to 4% of MRR is included (Silico $450, Carbon $950). Overage is billed on the next invoice at $5 per 1,000 extra CV evaluations (cost about $0.55, 89% GM, above the 65% floor). Re-scores after a Pragmati-side incident are credited and never billed. Every approval emits `billing.overage` so finance sees it before the invoice, not after.
- **Never.** Raise a cap to get past a provider incident (that is FIN-01, not an allowance). Approve without looking at the burn. Tell a Silico recruiter about cost.

## 6. Before the 15 Dec 20:00 freeze, in order

1. FIN-01/11: a separate demo key in its own workspace with a $25 limit; dev keys elsewhere. Then deploy main to live.
2. FIN-08: estimate from `PRICES` and measured tokens (the modal now shows a false fail of the ceiling).
3. FIN-02: one shared `ATS_AI_LEDGER` path; book the $18.59 prototype run as a historical row.
4. FIN-06: refuse unpriced models. FIN-07: book usage on fallbacks (AI-14).
5. FIN-13: second approver above 2× base; mock `billing.overage`.
6. FIN-15: fix the slide wording.
