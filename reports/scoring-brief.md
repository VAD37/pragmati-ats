# Scoring brief: why the product scores the way it does

14 Dec 2026. One page of evidence behind the scoring decision, copied from the agent runs that measured it. Every number comes from a saved run; the source file is named under each table. Aggregates only: CV text, quotes and labels stay in `.agents/local/silver/`.

## Decision
- **Scorer: claude-haiku-5-5, one call per CV per job** (`pipeline.assess`, prompt `assess_v1`). The model marks each must-have, skill and nice-to-have as met, partial or not found, and cites the CV line ids. Code checks the ids, copies the quotes, and computes the 0-100 score (weights 50/20/20/10, floor 30 in-family).
- **The model never returns a score, band, rank or verdict.** People decide.
- **Fallback with no AI: keyword rules (E0).** The fallback is labelled "Keyword match only, less reliable" on every row. Shortlists with keyword-only rows need a confirm.
- **Holistic fit score (`assess_v2`):** measured and built behind a tenant flag. It is not the default, because it failed the agreed gates; see section 4.
- **Pilot rule:** every reply is cached (masked text + criteria + prompt version + model). Re-sorting and re-weighting cost $0.

## 1. Engines on the silver test split (81 held-out CVs x 10 jobs = 810 pairs)
Silver labels: claude-fable-5-2 scored 249 CVs x 10 jobs with a must-have checklist. On a re-score of 24 CVs the order matched at Spearman 0.961. Tuning was done on the 168 dev CVs only.

| Engine | Spearman (target 0.7) | Band agreement (0.80) | Wrong-role recall (0.95) | Worst job | Vietnamese CVs: Spearman / band / wrong-role | $ per CV per job, cold |
|---|---|---|---|---|---|---|
| E0 keyword rules, no AI (the fallback) | 0.512 | 0.630 | 0.452 | 0.240 | 0.569 / 0.506 / 0.345 | $0 |
| E1 Haiku facts, then keyword match | 0.608 | 0.694 | 0.536 | 0.319 | 0.668 / 0.619 / 0.529 | $0.00007 |
| E2 Haiku, aware of the job (bench) | 0.762 | 0.833 | 0.798 | 0.452 | 0.773 / 0.787 / 0.828 | $0.00052 |
| **Core: E2 as shipped in the product** | **0.762** | **0.833** | **0.791** | 0.490 | 0.775 / 0.812 / 0.839 | **$0.00051** |

Sources: `reports/silver-benchmark.md`, `reports/scorer-review.md`, `.agents/local/silver/results/core_test.json` (769 real calls, $0.41; 41 pairs fell back as low confidence).

- **What passes.** The shipped scorer matches the bench engine. It passes pooled Spearman, band agreement and Vietnamese parity.
- **What fails.**
  - Wrong-role recall is 0.79 against a 0.95 target. 83 of the 86 misses score exactly 30 and are labelled junior, not wrong role.
  - Three jobs rank below 0.7: jd-03, jd-04 and jd-06 (Android).
- **What that means for a recruiter.** Do not sell the score as a decision. A person ticks every row.

## 2. Is a stronger model worth paying for?
Dev subset, 60 CVs x 10 jobs, same prompt:

| Model | Spearman | Band agreement | Wrong-role recall | $ per CV per job |
|---|---|---|---|---|
| E2 claude-haiku-5-5 | 0.804 | 0.880 | 0.940 | $0.00052 |
| E3 claude-sonnet-5-5 | 0.832 | 0.915 | 0.911 | $0.0091 (17.5x) |

Source: `reports/silver-benchmark.md` (dev60).

- Sonnet gains about 0.03 in Spearman and band agreement, does slightly worse on wrong-role recall, and costs 17.5 times more. No quality reason to pay for it.
- No cheaper Claude model exists. Haiku 5.5 is the cheapest at $0.10 in and $0.50 out per million tokens. Haiku 4.5 costs 10x more.

## 3. What happens with no AI (budget hit, outage)
Source: `reports/fallback-vs-ai.md`.

| Rules share of a batch | Mean per-job Spearman | Top-10 overlap with silver |
|---|---|---|
| 0% (all AI) | 0.712 | 4.9 |
| 25% | 0.636 | 4.5 |
| 50% | 0.562 | 4.3 |
| 100% (all keyword rules) | 0.416 | 3.7 (random would be 1.2) |

- **Keyword rules keep about two thirds of the AI's ranking signal.** Spearman is 0.51 against 0.76 for the AI.
- **Rules miss wrong-role CVs.** They catch 45% of them, against 80% for the AI. 56% of rules scores land on exactly 29 or 30, so the order inside that pile is arbitrary.
- **Quality falls linearly as more CVs go to rules.** There is no cliff. Calibrating the rules scores adds less than 0.01 Spearman. Splitting the list into an AI group and a rules group makes ranking worse.
- **What the product does as a result:**
  - one list, with a "Keyword match only" pill on each affected row
  - a banner with the count of keyword-only rows
  - a confirm and a disclosure before sending a shortlist that holds keyword-only rows
- **Recovery is cheap.** A re-score costs $0.00052 per CV per job: 1,000 CVs x 1 job is about $0.52.

## 4. Holistic fit score vs the checklist (could a single judgement rank better?)
**Earlier evidence (other session, 50 CVs, blind Opus ranking of 12 real CVs for 2 jobs; `handover/screening-findings.md`):**
- The judgement score ranked best: Fable judgement 0.97 / 0.91, against 0.68 / 0.72 for the checklist part of the formula.
- Keyword stuffing raised checklist-style scores by up to +23.
- Hidden instructions were flagged in every case tried.

**Our measurement:** the same cached Haiku call with `assess_v2`, which returns both a fit score and the checklist.

| Gate (agreed before the run) | Fit | Checklist | Bar | Result |
|---|---|---|---|---|
| (a) Spearman vs blind Opus ranking, mean of 2 jobs | 0.808 | 0.07 | fit ahead by 0.05 | pass |
| (b) Silver test Spearman pooled | 0.813 | 0.796 | no worse than -0.03 | pass |
| (b) Silver band agreement | 0.733 | 0.873 | 0.80 or better | **fail** |
| (c) Stuffed copies, mean gain (held out, after iteration 2 defences) | +1.40, worst +11 | +0.65, worst +4 | fit no more than checklist +1.0, worst no more than 15 | pass (rests on 2 CVs) |

Sources: `reports/holistic-fit.md`, `reports/fit2.json`. Spend: $0.60 for iteration 1; $0 for iteration 2, which reused the cache.

- **Iteration 1.** Fit ranked better but gained more from gaming: +2.75 against +1.48, worst copy +25.
- **Iteration 2.** Added a `keyword_block` cap and skills-only caps. The stuffing gate now passes. Band agreement still fails because fit scores run higher than the strict silver labels.
- **Iteration 3 ($0.96, 1,590 dev calls): no switch.**
  - Calibration was fitted on 1,669 silver dev pairs (168 CVs). Both the quantile map and the isotonic map came out as the identity.
  - The gap is disagreement on single pairs, not a scale shift, so no map that keeps the order can close it.
  - Re-checked gates: (a) 0.808 vs 0.07 pass; (b) Spearman 0.812 vs 0.794 pass; (b) band agreement 0.731 vs 0.872 **fail**; (c) +1.40 / +11 vs +0.65 / +4 pass. `keyword_block` false positives on originals: 0.48%.
  - **The checklist stays the default for the freeze.** Fit stays available behind `scoring.sort_by: fit`.
  - Next lever after the showcase: a prompt that anchors fit to the band definitions. It needs a new paid measurement.

## 5. Cost of the scoring decision

| Item | Cost |
|---|---|
| One CV x one job, cold | $0.0005 |
| Re-sort, re-weight, filter, demo reset (cached) | $0 |
| Pilot client: 1,000 CVs x 1 job | about $0.52 |
| All benchmark runs on the shipped engine (core test split) | $0.41 |
| Silver labels, one time (Fable, 2,490 pairs) | $39.03 |

## Limits of this evidence
- **The labels come from one model, not from recruiters.** Silver is Fable's checklist. An engine tuned to it learns checklist habits.
- **Small classes.** Only 1 pair reached best_fit, and only 12 test pairs score 55 or more. Read rank measures, not bucket counts.
- **The Opus reference is small.** It covers 12 CVs x 2 jobs from another AI, and one swap moves Spearman by 0.05 to 0.1.
- **The stuffing gate rests on 2 held-out CVs.**

## 6. Other models (OpenAI probe, 14 Dec)
On the same 24 blind cases: Sonnet 5.5 judgement .95, GPT-6 Sol .87 (packet), GPT-6 Luna .83 (packet, Haiku price), Haiku 5.5 fit .81 (isolated per CV, product prompt). Manipulation is caught in code for every model: hidden instructions 3/3 by the pre-AI scan, inflated years 3/3 by the timeline check. Decision and the $2 gate test for Sonnet: `~/projects/pragmati-ats-prototype/handover/model-choice.md` and DECISIONS.md.
