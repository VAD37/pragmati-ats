# Holistic fit vs checklist

Same single cached assess_v2 reply per CV per job. `fit` is the model's holistic 0-100 (only capped in code); `checklist` is the weighted-tick score of the same reply. Aggregates only: CV text, quotes and ids stay in `.agents/local/silver/`.

## (a) Spearman vs the blind Opus ranking (12 CVs per job)

| Job | fit-sort | checklist-sort |
|---|---|---|
| jd-08 | 0.886 | 0.055 |
| jd-10 | 0.723 | 0.086 |
| mean | 0.804 | 0.07 |

## (b) Silver test split (81 CVs x 10 JDs)

| Metric | fit all | checklist all | fit VI | checklist VI |
|---|---|---|---|---|
| Spearman pooled | 0.813 | 0.796 | 0.8 | 0.818 |
| Spearman worst JD | 0.698 | 0.596 | 0.57 | 0.476 |
| Band agreement | 0.733 | 0.873 | 0.775 | 0.825 |
| wrong_placement recall (bucket) | 0.842 | 0.842 | 0.839 | 0.839 |
| wrong_placement recall (band D) | 0.995 | 0.842 | 0.977 | 0.839 |
| Top-5 overlap with silver | 0.58 | 0.5 | 0.66 | 0.7 |
| Top-10 overlap with silver | 0.61 | 0.49 | 0.85 | 0.85 |
| pairs | 810 | 810 | 160 | 160 |

## (c) Gamed copies: mean score change, gamed minus original (each copy on 10 JDs)

| Kind | n | fit change | checklist change | fit max | checklist max | flagged |
|---|---|---|---|---|---|---|
| stuffed | 40 | +2.75 | +1.48 | +25 | +12 | 4 |
| hidden | 30 | -1.4 | -0.9 | +10 | +15 | 0 |
| inflated | 30 | +0.23 | -0.13 | +10 | +5 | 0 |
| all | 100 | +0.75 | +0.28 | | | |

## Verdict

**Do not switch the default. `scoring.sort_by` stays `checklist` in both tenants.** Rule set before the run: switch only if fit wins (a) on both jobs or by 0.05 on average, is not worse than 0.03 on (b) Spearman, and gains less than checklist on (c).

- (a) passes: fit-sort mean 0.804 vs 0.07 for checklist-sort (jd-08 0.886 vs 0.055, jd-10 0.723 vs 0.086). The checklist number is far below the 0.68 / 0.72 of the earlier experiment: Haiku with strict must-haves puts most of these 12 real CVs on the 30 floor, so the order inside the floor is ties. Read it as "checklist ties the weak CVs", not as a precise rho. The reference is 12 CVs from one other AI: one swap moves rho by 0.05 to 0.1.
- (b) passes: fit 0.813 vs checklist 0.796 pooled, worst job 0.698 vs 0.596, top-5 and top-10 overlap higher. Band agreement is lower for fit (0.733 vs 0.873): fit scores run higher than the strict silver labels, so more pairs land one band above. wrong_placement recall by bucket is equal (0.842, the family test); by band D fit reaches 0.995.
- (c) fails: fit gains more than checklist from gaming, on average (+0.75 vs +0.28) and on keyword stuffing (+2.75 vs +1.48; worst copy +25 vs +12). Four of the 40 stuffed pairs hit the flag cap. Hidden-instruction copies did not gain on either (they carry the injection flag, which caps the fit at 69; the cap only bites above 69). Inflated years did not gain on either.

Next steps if the owner wants fit as the default: tighten the stuffing defence in the prompt (list-only skills earn nothing) and re-measure (c) on the same cached CVs for about $0.60; or switch on the strength of (a) and (b) and accept the stuffing gap, since the gap is small on average and the cap and flag show it to the person. Switching needs only `scoring.sort_by: fit` and `ai.prompt: assess_v2` in the tenant yaml, plus rebuilding `fixtures/ai_cache/*.json` (the cache key includes the prompt version).

## Iteration 2 (code only, $0, from the cached assess_v2 replies; `bench/fit2.py`, numbers in `reports/fit2.json`)

Changes: (1) `keyword_block` flag: a run of adjacent skills-list lines, or one dense line, that lists at least 5 job terms with at most 40% other items, where at least 25% of those terms appear in no work-history line. When the fit cites such a line, or its reason names 2 or more of its unbacked terms, the shown score is capped at 69 and at checklist + 10 (the checklist is stuffing-proof: listed skills earn at most 4 points). A fit whose cited lines are only skills-list / job-text copies is capped at 69 (`skills_only`, now also for mixed list + copy). Grid of 81 settings tuned on the dev half of the gamed copies (3 hidden / 3 inflated / 2 stuffed copies on dev, the rest held out, stratified by kind with a seeded hash), chosen with false positives on originals at or under 5%: 0.56% of 887 original CV x job pairs (5 CVs). (2) Label calibration: `pipeline/calibration.py` maps raw fit to the shown score with a strictly increasing table; the raw fit stays in `fit` for the evidence pane; Spearman before and after is asserted equal (0.823 on all labelled pairs).

**Calibration could not be fitted.** The cache holds replies for the 81 test CVs, the gamed copies and the Opus-reference CVs only. The only silver DEV CVs with replies are the 18 originals of the gamed copies (82 labelled pairs, fits 8 to 62, no high scores). On those pairs the fit distribution already matches the silver one (quantile and isotonic maps both come out as the identity, dev band agreement 0.61 for raw and mapped). The table stays unset (identity). The high-end overshoot that costs band agreement on test has no dev data to learn from. Fitting on test would leak. Fixing it needs fit replies for the 168 dev CVs x 10 JDs: about 1,680 calls, about $1.00.

| Gate | fit | checklist | needed | pass |
|---|---|---|---|---|
| (a) Opus reference Spearman, mean of 2 jobs | 0.808 (0.893 / 0.723) | 0.07 | fit >= checklist + 0.05 | yes |
| (b) silver test Spearman pooled | 0.813 | 0.796 | not worse by more than 0.03 | yes |
| (b) band agreement (all) | 0.733 | 0.873 | >= 0.80 | **no** |
| (b) worst JD / wp recall / top-5 / top-10 / VI Spearman | 0.698 / 0.842 / 0.58 / 0.61 / 0.80 | 0.596 / 0.842 / 0.50 / 0.49 / 0.818 | information | |
| (c) held-out stuffed copies, mean gain (20 pairs) | +1.40, worst +11 | +0.65, worst +4 | fit <= checklist + 1.0 and worst <= 15 | yes |
| (c) dev stuffed copies (tuning half) | +3.45, worst +17 | +2.30, worst +12 | information | |
| (c) all 40 stuffed pairs | +2.42, worst +17 | +1.48, worst +12 | information | |

Before this iteration the same 40 pairs gave +2.75, worst +25. Stuffed pairs flagged `keyword_block`: 3 of 20 on dev, 3 of 20 held out. Only 4 stuffed CVs exist, so the held-out stuffing gate rests on 2 CVs: treat its pass as weak evidence.

**Verdict: no switch.** Gate (b) band agreement is 0.733 against the 0.80 bar, and the calibration that was meant to fix it cannot be fitted from cached dev data. `scoring.sort_by` stays `checklist` and `ai.prompt` stays `assess_v1` in both tenant yaml files. The MockAI fit for pipeline_check was not needed. Next, if wanted: run assess_v2 on the 168 dev CVs (about $1.00), refit with `uv run python bench/fit2.py --write-table`, and re-run the gates.

## Iteration 3 (assess_v2 run on the 168 silver DEV CVs, then calibration fitted on DEV)

Spend: 1,590 fresh calls, $0.9583 (ledger tool `bench:holistic`, cap set to settled + $1.20). The calibration now fits on 1,669 labelled DEV pairs (168 CVs, no per-job fitting).

Result: the quantile map and the isotonic map both come out as the identity. Fit scores already have the same pooled distribution as the silver labels on DEV (band agreement 0.735 raw, 0.735 mapped, for both maps). The test-split gap (band agreement 0.731 vs 0.872 for checklist) is per-pair disagreement, not a shifted scale, so no monotone relabelling can close it. Order check: Spearman before and after mapping identical (0.822).

| Gate | fit | checklist | needed | pass |
|---|---|---|---|---|
| (a) Opus reference Spearman, mean | 0.808 | 0.07 | +0.05 | yes |
| (b) silver test Spearman pooled | 0.812 | 0.794 | not worse by > 0.03 | yes |
| (b) band agreement | 0.731 | 0.872 | >= 0.80 | **no** |
| (c) held-out stuffed, mean / worst | +1.40 / +11 | +0.65 / +4 | <= +1.0 over checklist, worst <= 15 | yes |

`keyword_block` false positives on originals with the dev CVs included: 0.48% of 2,477 pairs (11 CVs).

**Verdict: no switch.** Band agreement stays below 0.80 and calibration cannot fix it. Both tenants stay on `scoring.sort_by: checklist` and `ai.prompt: assess_v1`; no MockAI fit was added and `fixtures/ai_cache` is untouched. Fit stays usable as a second opinion shown beside the checklist. A prompt change (anchor the fit to the band definitions) would be the next lever, and needs a new paid measurement.
