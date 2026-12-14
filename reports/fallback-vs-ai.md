# Fallback (rules-only) vs AI scoring, against silver

Measured 14 Dec 2026. No model calls (key at its limit): AI = E2 (haiku-5-5, JD-aware) cached replies; rules-only = E0 (no AI, same 0-100 rule, same path as the product fallback `Keyword Match`). Aggregates and ids only. Numbers come from commit 7de849a, the one whose caches built E2 (HEAD rules have since moved, see Caveats).

Rerun (clean worktree at 7de849a, caches in `.agents/local/silver/`):
```
uv run python bench/run.py --engine e0 --split test; uv run python bench/run.py --engine e0 --split dev   # $0
uv run python bench/run.py --engine e2 --split test      # cached replies, $0 (all 810 pairs real)
uv run python bench/fallback_vs_ai.py --reps 20 --seed 7 --write-json
```
Test = 81 CVs / 810 pairs (VI 16 CVs). Dev confirmation = 140 CVs whose 10 jobs are all real E2 replies (28 dev CVs had E2 pairs that fell back at the quota limit and are excluded).

## 1. Rules-only vs AI (pooled)
| Metric | test E0 rules | test E2 AI | dev E0 rules | dev E2 AI |
|---|---|---|---|---|
| Spearman pooled | 0.512 | 0.762 | 0.528 | 0.741 |
| Worst job Spearman | 0.240 (jd-06) | 0.452 (jd-06) | 0.229 | 0.324 |
| Band agreement | 0.630 | 0.833 | 0.663 | 0.841 |
| wrong_placement recall | 0.452 | 0.798 | 0.489 | 0.813 |
| Top-5 overlap (mean of 10 jobs, random 0.31) | 1.7 | 2.6 | 0.8 | 1.8 |
| Top-10 overlap (random 1.23) | 3.7 | 4.9 | 3.2 | 4.3 |
| VI-only: Spearman / band / wp | 0.569 / 0.506 / 0.345 | 0.773 / 0.787 / 0.828 | 0.539 / 0.605 / 0.465 | 0.785 / 0.874 / 0.842 |
| Pairs ordered wrongly (silver gap >= 15) | 15.6% | 4.9% | 11.9% | 5.5% |

Confirms scorer-review.md exactly (0.512 / 0.630 / 0.452 and 0.762 / 0.833 / 0.798). Rules-only fails every target (Spearman 0.7, band 0.80, wp 0.95); it sits at about two thirds of the AI rank signal (0.51 vs 0.76) and keeps a real, non-random ranking (top-10 overlap 3.7 vs random 1.2).

## 2. Where rules-only fails
Spearman per job, test (rules / AI): jd-01 0.551/0.819, jd-02 0.436/0.756, jd-03 0.373/0.675, jd-04 0.458/0.553, jd-05 0.486/0.788, jd-06 0.240/0.452, jd-07 0.347/0.716, jd-08 0.477/0.793, jd-09 0.356/0.826, jd-10 0.439/0.738. No job reaches 0.7 on rules.

By job family (test, pairs n; rho / band / wp recall, rules then AI):
| Family (jobs) | n | rules | AI |
|---|---|---|---|
| backend (01 02 08 09) | 324 | 0.457 / 0.608 / 0.267 | 0.791 / 0.880 / 0.824 |
| fullstack (03 05 10) | 243 | 0.429 / 0.646 / 0.290 | 0.744 / 0.835 / 0.820 |
| data (07) | 81 | 0.347 / 0.383 / 0.197 | 0.716 / 0.605 / 0.508 |
| frontend (04) | 81 | 0.458 / 0.753 / 0.867 | 0.553 / 0.840 / 0.900 |
| mobile (06) | 81 | 0.240 / 0.790 / 0.877 | 0.452 / 0.864 / 0.877 |
Dev shows the same pattern (backend wp 0.243 vs 0.785, fullstack 0.384 vs 0.860, data 0.178 vs 0.564, mobile worst rho in both).

By CV source (test): public 63 CVs rho 0.485 / band 0.652 / wp 0.460 (AI 0.754 / 0.844 / 0.782); VI 15 CVs 0.596 / 0.540 / 0.390 (AI 0.739 / 0.773 / 0.805); fixture 3 CVs (too few to read). Rules do not rank VI worse than public on rho, but VI band agreement and wp recall are the lowest (0.54, 0.39). Across all test VI (16 CVs incl. one non-prefixed): band 0.506, wp 0.345.

Top error patterns (abstract):
- **Family blindness in code families.** Of 425 test pairs silver calls wrong_placement, rules label 192 wrong_placement, 199 junior, 31 bad_fit, 3 good. 85% of the misses (199 of 233) are labelled `junior` at or near the score floor (29-30): the rank is nearly right, the label and the "wrong role" warning are lost. Recall is worst where the CV is a different engineering family from the job (backend 0.27, fullstack 0.29, data 0.20), fine where the CV is non-engineering or the family is distinct (frontend, mobile 0.87).
- **Flat scores.** 55.8% of rules pairs score exactly 29 or 30, so inside the pile the order is arbitrary. This is why top-5 overlap is 1.7.
- **Rules over-score fits.** Mean rules minus silver by job family: data +15.6, backend +8.6, fullstack +7.7, mobile +1.8, frontend +0.1. 31 pairs score >= 55 on rules vs 12 on silver and 18 on AI. Keyword hits count where the AI says "partial".
- **Misses on true good fits are shared.** Of 12 silver >= 55 pairs, rules score 4 below 45 and AI score 5 below 45; the real gap is ranking in the middle, not the top.
- Rules put 2.4% of silver wrong_placement pairs at >= 45 (AI 0.2%): rare false strong fits.

## 3. Mixed batches (outage shape)
Setup: test split, per share of CVs scored by rules (the same CVs for all 10 jobs, as in an outage), random seeded subset, 20 repeats, the rest AI. Rho = mean per-job Spearman (AI-only baseline 0.712 by this mean; 0.762 pooled). Cross wrong = among a rules-scored and an AI-scored CV with silver gap >= 15, share ordered the wrong way.

| Rules share | raw rho | raw top5 / top10 | cross wrong | rules CVs in top-10 (silver) | calibrated rho | cal top5 / top10 | cal cross wrong | split rho | split top5 / top10 |
|---|---|---|---|---|---|---|---|---|---|
| 0% | 0.712 | 2.60 / 4.90 | - | 0 | 0.712 | 2.60 / 4.90 | - | 0.712 | 2.60 / 4.90 |
| 10% | 0.674 | 2.47 / 4.68 | 11.3% | 13.7% (9.6%) | 0.676 | 2.44 / 4.76 | 10.2% | 0.577 | 2.35 / 4.88 |
| 25% | 0.636 | 2.35 / 4.50 | 11.3% | 26.7% (23.2%) | 0.640 | 2.32 / 4.59 | 10.2% | 0.425 | 2.05 / 4.62 |
| 50% | 0.562 | 2.13 / 4.30 | 11.0% | 54.5% (49.2%) | 0.566 | 2.14 / 4.35 | 10.1% | 0.287 | 1.65 / 3.55 |
| 75% | 0.478 | 1.94 / 3.88 | 11.5% | 78.5% (76.4%) | 0.486 | 2.01 / 4.02 | 10.4% | 0.259 | 0.88 / 2.12 |
| 100% | 0.416 | 1.70 / 3.70 | - | 100% | 0.423 | 1.80 / 3.90 | - | 0.416 | 1.70 / 3.70 |
(split = AI-scored CVs ranked first, rules-scored CVs in a separate group below.)

Findings:
- Quality falls roughly linearly with the rules share, from the AI level to the rules level; there is no cliff and no extra penalty from mixing. Each 10% of CVs on rules costs about 0.04 rho and 0.2 top-10 hits.
- **Scale mismatch is small.** Cross-engine wrong ordering is 11% at every share, below the rules engine's own 15.6% pair error and above AI's 4.9%: mixing is no worse than its weaker half. Rules CVs are over-represented in the top-10 by 1.1-1.4x (13.7% vs silver 9.6% at 10% share), because rules over-score.
- **Calibration** (per-job quantile map of rules scores onto the AI score distribution, fitted on dev only, 1,400 real AI pairs): cross wrong 11.3% -> 10.2%, rho +0.002 to +0.008, top-10 +0.04 to +0.15, rules over-representation at 10% 13.7% -> 12.9%. Real but too small to matter; it cannot add information the rules score lacks.
- **Splitting the list** hurts: rho drops to 0.58 / 0.43 / 0.29 at 10 / 25 / 50% because good rules-scored CVs are buried. Top-10 is slightly better only at 10% (4.88 vs 4.68) and worse above 25%. Do not hide rules-scored CVs below the AI group.

## 4. Recommendation
1. **Wording of the warning: "lower confidence".** Measured agreement is about two thirds of the AI's rank signal (rho 0.51 vs 0.76), band agreement 63% vs 83%, wrong-role detection 45% vs 80%. It is a coarse screen, not a score. Say: "Keyword match only. Less reliable than the AI score: it misses wrong-role CVs about half the time and its order is rough." Do not present the number without the pill. Never say "approximate AI score".
2. **Mixed lists: keep one list, mark each row.** Sort on the score as is (optionally calibrate; gain is under 0.01 rho, so skip it unless it is free). Keep the per-row `Keyword Match` pill, and show a banner with the count ("12 of 40 scored without AI") when the share is above 0. Do not split the list.
3. **Shortlists from rules-only scores need a confirm.** At 100% rules, top-10 overlap with silver is 3.7 of 10 and 45% of wrong-role CVs are not caught. Sending a shortlist to a client when any selected CV is rules-scored should show a one-line disclosure ("N of M selected were keyword-screened") and a confirm; under 10% rules share in the shortlist, disclosure alone is enough. Block auto-send.
4. **Recovery cost.** Re-scoring with AI costs $0.00052 per CV per job (E2 haiku-5-5, measured; $0.0052 for all 10 jobs). 100 CVs x 1 job $0.05; 1,000 x 1 $0.52; 1,000 x 10 jobs $5.19; 10,000 x 1 $5.19. A cached-extraction re-score of a CV already scored is $0. Cheap enough to re-score automatically when the AI returns (circuit breaker closes), oldest shortlist-bound CVs first.

## Caveats
- Silver is one model's judgement (see silver/report.md); `score >= 55` has only 12 test pairs. Test has 3 fixture CVs, 15 Vietnamese by prefix.
- Core path (`--engine core`) was not measured (all 810 fell back at the limit); E2 is the proxy for core AI, as in scorer-review.md. Rules-only here is E0 at 7de849a.
- At HEAD 2327dfa the rules moved: E0 test is now rho 0.633, band 0.726, wp 0.628 (vs 0.512 / 0.630 / 0.452). The E2 caches no longer match there (150 of 810 pairs fell back, E2 rho 0.717 mixed), so the AI gap at HEAD is not measurable until the key works; the gap above is therefore an upper bound on the current gap. Rerun section 3 once E2 is recached.
- Simulation assumes fallback is independent of the CV; a quota outage hits whole batches (the 100% row), the random shares are the partial-outage case.
- Script: `bench/fallback_vs_ai.py` (reads saved pairs, detects fallback pairs inside E2 by reason text, no model calls).
