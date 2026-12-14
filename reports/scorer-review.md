# Scorer review (cold check, test split)

Reviewer run, 14 Dec 2026. Aggregates and ids only; CV text and reasons stay in `.agents/local/silver/`.

## Run status (read first)
- The Anthropic key hit its account usage limit during this review. No new AI call succeeded after that.
- E0, E1, E2 numbers below come from the builders' cached model replies (0 fresh calls, $0 spent by the reviewer; rerun reproduced the builders' numbers exactly).
- `--engine core` on test: **not measured**. 0 of 810 pairs came from a model reply (all 810 fell back to rules, `ai_error`); that result is saved as `core_test.FALLBACK_ONLY.json` and excluded. Core on dev (builder run) had 1,433 real and 247 fallback pairs out of 1,680, so it is mixed and not used.
- Cheaper-model runs: **none possible and none run.** claude-haiku-5-5 ($0.10 in / $0.50 out per M) is already the cheapest Claude model offered by the API. Older/other available models cost more: haiku-4-5 $1/$5 (10x), sonnet-5-5 $2/$10 (20x). claude-fable-5-2 excluded (made the labels). Reference only, from the builders' dev60 run: E3 sonnet-5-5 Spearman 0.832, band 0.915, wp recall 0.911 against E2 haiku 0.804, 0.88, 0.94, at 17.5x the cost per pair ($0.0091 vs $0.00052). No quality reason to pay for sonnet.

Real model replies per engine (test, 810 pairs): E0 0 (no AI by design, 81 CVs rules-only); E1 75 of 81 CVs real, 6 CVs `low_confidence` fallback to rules; E2 810 of 810 real, 0 fallback; core 0 of 810 (excluded).

## 1. Dataset checks (`uv run python bench/verify_silver.py`): all PASS
| Check | Result |
|---|---|
| 249 CVs, 2,490 pairs, 10 JDs per CV, no duplicate (cv, jd) | PASS |
| every label cv_id in pool.jsonl (pool holds 250; pub-1163 failed labelling, left out) | PASS |
| one rubric `prompt_sha` (531de5265295) on all 249 CVs / 2,490 pairs | PASS |
| bucket counts: best_fit 1, good 36, bad_fit 756, junior 426, wrong_placement 1,271 = silver/report.md | PASS |
| every score inside its bucket anchor range (0 out of range) | PASS |
| retest: 24 CVs / 240 pairs, same bucket 93.8%, Spearman 0.961, mean abs diff 1.55 | PASS |
| masking: no email, URL, phone or 9+ digit run in pool text (vn-021 holds two bare `https://` stubs with no address) | PASS |
| split.json: 168 dev + 81 test = 249, disjoint, test 32.5%; each source and role family 26-36% test; 16 of 51 VI CVs in test | PASS |

Silver limits that matter: 1 best_fit pair (band A untestable); only 12 test pairs score 55 or more, so the "score >= 55" class is tiny; scores pile at 30-32 inside bad_fit/junior.

## 2-5. Requirements, test split (81 CVs, 810 pairs; VI = 16 CVs)
| Requirement | E0 rules | E1 haiku facts+keywords | E2 haiku JD-aware |
|---|---|---|---|
| Spearman pooled >= 0.7 | 0.512 FAIL | 0.608 FAIL | 0.762 PASS |
| Spearman per JD >= 0.7, failing JDs | all 10 FAIL (min 0.24) | all 10 FAIL (min 0.319) | FAIL: jd-03 0.675, jd-04 0.553, jd-06 0.452 (7 of 10 pass) |
| Band agreement >= 80% | 0.630 FAIL | 0.694 FAIL | 0.833 PASS |
| wrong_placement recall >= 95% | 0.452 FAIL | 0.536 FAIL | 0.798 FAIL |
| Top-5 overlap, mean of 10 JDs (random 0.31) | 1.7 | 2.0 | 2.6 (2-3 per JD) |
| Top-10 overlap, mean (random 1.23) | 3.7 | 4.6 | 4.9 (2-7 per JD) |
| VI-only within 0.05 of all (Spearman / band / wp) | 0.569 / 0.506 / 0.345: FAIL (band -0.124) | 0.668 / 0.619 / 0.529: FAIL (band -0.075) | 0.773 / 0.787 / 0.828: PASS (+0.011 / -0.046 / +0.030) |
| Cost per CV per job, cold | $0 | $0.00068 per CV, reused by every job | $0.00052 |
| Cached eval <= $0.08 | $0 PASS | $0 PASS | $0 PASS |
| One run, 150 CVs, one job <= $0.12 | $0 PASS | $0.10 PASS | $0.078 PASS |
| Cold batch, 120 CVs, one job <= $0.35-0.40 | $0 PASS | $0.082 PASS | $0.062 PASS |
| Latency per CV | 2 ms | 3.7 s cold, 23 ms cached | 2.5 s per (CV, job) cold (25 s for all 10 jobs one after another), 30 ms cached |

Per-JD Spearman E2: 01=0.819 02=0.756 03=0.675 04=0.553 05=0.788 06=0.452 07=0.716 08=0.793 09=0.826 10=0.738.
Class precision / recall (all CVs; silver n): wrong_placement E0 0.84/0.45, E1 0.91/0.54, E2 0.92/0.80 (n 425); junior E2 0.43/0.85 (157); bad_fit E2 0.75/0.39 (216); score>=55 E2 0.28/0.42 (12). Per-JD top-k and VI classes: `results/review_<engine>_test.json` (local).
Costs exclude the other ladder lines (parse, embedding, rerank); only the model call is measured. Silver judged 10 JDs for $0.0143 per pair, the scorer for $0.0005.

## 6. Verdict
Ship: **E2 JD-aware on claude-haiku-5-5**. It is the only engine near the bar, passes pooled Spearman, band agreement, VI parity and every cost line with 10x or more margin, and no cheaper Claude model exists. Do not ship E0 or E1 as the main scorer (E0 stays the fallback). No model change is recommended, so no DECISIONS.md line was added.
Not verified: the port in core (3c90049). Rerun `--engine core --split test` once the key works; it must match E2 within about 0.02 before sign-off.

Still failing, and why:
- **wrong_placement recall 0.80 (needs 0.95).** 86 of 425 silver wrong_placement pairs are missed; 83 of them score exactly 30 (the anchor floor) and land in bucket junior, so rank is nearly right and the miss is bucket-only.
  - Looks like silver ambiguity (19 pairs: backend CVs against the data JD jd-07; silver/report.md spot-check names "data to backend-python" as ambiguous, and bench treats backend/data as adjacent): pub-1065xjd-07, pub-1233xjd-07, pub-1278xjd-07, pub-149xjd-07, pub-1516xjd-07.
  - Looks like real scorer errors (35 pairs, non_swe 16, qa 8, mobile 11, role family not flagged): pub-1038xjd-04, pub-1139xjd-06, vn-012xjd-01, vn-012xjd-02, pub-1844xjd-01.
- **Per-JD Spearman: jd-03, jd-04, jd-06 below 0.7.** jd-06 (Android) has the weakest result; family separation there depends on the bench-only mobile family. Real errors, silver >= 55 but product < 45: pub-1116xjd-10, pub-1233xjd-02, pub-1853xjd-10, pub-2590xjd-02, vn-044xjd-03.
- **Product over silver (strictness).** Product scores 55 or more where silver gives 30 to 42 on years-unstated or thin profiles (silver/report.md: weak fits pile at 30-32; unstated years become junior): pub-726xjd-03, vn-013xjd-10, vn-031xjd-09, vn-031xjd-07, pub-758xjd-09.
- **Bucket classes are weak** (junior precision 0.43, score>=55 precision 0.28, n=12). Use rank measures, as silver/report.md advises.

## Rerun
```
uv run python bench/verify_silver.py
uv run python bench/run.py --engine e0|e1|e2 --split test      # cached, $0 (use the commit that built the caches, 7de849a)
uv run python bench/run.py --engine core --split test           # needs a working key
uv run python bench/review.py e0 e1 e2 core --split test        # top-k, class precision/recall, per-JD, VI
```
Run from a clean worktree at the commit under test: the shared tree carried other builders' uncommitted mask/rules changes that moved E0 from 0.512 to 0.633.

Test CV ids: bench/split.json (`test`).
Spend by reviewer: $0.00 (log: `.agents/local/silver/spend.jsonl`, total $6.74 of the builders' runs).
