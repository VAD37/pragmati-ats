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
