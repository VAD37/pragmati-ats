# Silver benchmark

Scoring engines against the silver labels (claude-fable-5-2) on held-out CVs. All engines feed the same deterministic 0-100 rule (weights 50/20/20/10, caps, bucket order, plus the scoring.md anchor floor: in-family scores are at least 30, only wrong_placement may score lower); no model outputs a score. Only aggregates and CV ids are here; CV text, reasons and worst cases stay in `.agents/local/silver/`.

Engines: E0 rules-only. E1 haiku-5-5 JD-independent facts then keyword match (current pipeline). E2 haiku-5-5 per (CV, JD) verdicts with line ids, code computes the score. E3 as E2 with sonnet-5-5, on a 60-CV dev subset only.

Rerun: `uv run python bench/run.py --engine e0|e1|e2 --split test --report`; E3: `--engine e3 --split dev60`. Tune on dev only; see `bench/README.md`.

AI spend logged so far: $6.74 of $15.

## Test split

| Metric (target) | E0 rules-only all | E1 haiku-5-5 facts + keywords all | E2 haiku-5-5 JD-aware all | E0 rules-only VI | E1 haiku-5-5 facts + keywords VI | E2 haiku-5-5 JD-aware VI |
|---|---|---|---|---|---|---|
| Spearman pooled (>= 0.7) | 0.512 FAIL | 0.608 FAIL | 0.762 PASS | 0.569 FAIL | 0.668 FAIL | 0.773 PASS |
| Spearman worst JD (>= 0.7) | 0.24 FAIL | 0.319 FAIL | 0.452 FAIL | 0.176 FAIL | 0.4 FAIL | 0.375 FAIL |
| Band agreement (>= 0.8) | 0.63 FAIL | 0.694 FAIL | 0.833 PASS | 0.506 FAIL | 0.619 FAIL | 0.787 FAIL |
| wrong_placement recall (>= 0.95) | 0.452 FAIL | 0.536 FAIL | 0.798 FAIL | 0.345 FAIL | 0.529 FAIL | 0.828 FAIL |
| Spearman pooled, core rule without the 30 floor | 0.534 | 0.549 | 0.596 | | |
| Band agreement, core rule without the 30 floor | 0.567 | 0.589 | 0.647 | | |
| CVs / pairs | 81 / 810 | 81 / 810 | 81 / 810 | 16 CVs | 16 CVs | 16 CVs |
| wrong_placement pairs (all / VI) | 425 | 425 | 425 | 87 | 87 | 87 |

Cost and latency (extraction cold; cached reruns cost $0):

| Engine | $ per CV cold | $ per (CV, JD) cold | ms per CV cold (median) | ms per call cold (median) | ms per CV cached | AI calls / calls | fallbacks |
|---|---|---|---|---|---|---|---|
| E0 rules-only | 0.0 | 0.0 | 3 | 0 | 3 | 0 / 81 | {'ai_off': 81} |
| E1 haiku-5-5 facts + keywords | 0.00068 | 6.8e-05 | 3653 | 3944 | 23 | 73 / 81 | {'low_confidence': 8} |
| E2 haiku-5-5 JD-aware | 0.00519 | 0.000519 | 25498 | 2450 | 32 | 810 / 810 | none |

Spearman per JD, E0 rules-only: 01=0.551, 02=0.436, 03=0.373, 04=0.458, 05=0.486, 06=0.24, 07=0.347, 08=0.477, 09=0.356, 10=0.439

Spearman per JD, E1 haiku-5-5 facts + keywords: 01=0.645, 02=0.554, 03=0.477, 04=0.623, 05=0.541, 06=0.319, 07=0.447, 08=0.576, 09=0.458, 10=0.531

Spearman per JD, E2 haiku-5-5 JD-aware: 01=0.819, 02=0.756, 03=0.675, 04=0.553, 05=0.788, 06=0.452, 07=0.716, 08=0.793, 09=0.826, 10=0.738

Band confusion, E0 rules-only, all (rows silver mapped band, columns product band)

| silver \ product | A | B | C | D |
|---|---|---|---|---|
| A | 0 | 0 | 0 | 0 |
| B | 0 | 5 | 7 | 0 |
| C | 1 | 22 | 313 | 37 |
| D | 0 | 3 | 230 | 192 |

Band confusion, E0 rules-only, Vietnamese

| silver \ product | A | B | C | D |
|---|---|---|---|---|
| A | 0 | 0 | 0 | 0 |
| B | 0 | 2 | 0 | 0 |
| C | 0 | 14 | 49 | 8 |
| D | 0 | 2 | 55 | 30 |

Bucket confusion, E0 rules-only, all (rows silver bucket, columns product bucket)

| silver \ product | best_fit | good | junior | bad_fit | wrong_placement | manual_review |
|---|---|---|---|---|---|---|
| best_fit | 0 | 0 | 0 | 0 | 0 | 0 |
| good | 0 | 5 | 7 | 0 | 0 | 0 |
| junior | 0 | 4 | 137 | 4 | 12 | 0 |
| bad_fit | 0 | 12 | 139 | 40 | 25 | 0 |
| wrong_placement | 0 | 3 | 199 | 31 | 192 | 0 |

Band confusion, E1 haiku-5-5 facts + keywords, all (rows silver mapped band, columns product band)

| silver \ product | A | B | C | D |
|---|---|---|---|---|
| A | 0 | 0 | 0 | 0 |
| B | 0 | 5 | 7 | 0 |
| C | 1 | 19 | 329 | 24 |
| D | 0 | 2 | 195 | 228 |

Band confusion, E1 haiku-5-5 facts + keywords, Vietnamese

| silver \ product | A | B | C | D |
|---|---|---|---|---|
| A | 0 | 0 | 0 | 0 |
| B | 0 | 2 | 0 | 0 |
| C | 0 | 10 | 51 | 10 |
| D | 0 | 1 | 40 | 46 |

Bucket confusion, E1 haiku-5-5 facts + keywords, all (rows silver bucket, columns product bucket)

| silver \ product | best_fit | good | junior | bad_fit | wrong_placement | manual_review |
|---|---|---|---|---|---|---|
| best_fit | 0 | 0 | 0 | 0 | 0 | 0 |
| good | 0 | 5 | 7 | 0 | 0 | 0 |
| junior | 0 | 1 | 150 | 2 | 4 | 0 |
| bad_fit | 0 | 13 | 139 | 44 | 20 | 0 |
| wrong_placement | 0 | 2 | 174 | 21 | 228 | 0 |

Band confusion, E2 haiku-5-5 JD-aware, all (rows silver mapped band, columns product band)

| silver \ product | A | B | C | D |
|---|---|---|---|---|
| A | 0 | 0 | 0 | 0 |
| B | 0 | 5 | 6 | 1 |
| C | 0 | 13 | 331 | 29 |
| D | 0 | 0 | 86 | 339 |

Band confusion, E2 haiku-5-5 JD-aware, Vietnamese

| silver \ product | A | B | C | D |
|---|---|---|---|---|
| A | 0 | 0 | 0 | 0 |
| B | 0 | 1 | 0 | 1 |
| C | 0 | 6 | 53 | 12 |
| D | 0 | 0 | 15 | 72 |

Bucket confusion, E2 haiku-5-5 JD-aware, all (rows silver bucket, columns product bucket)

| silver \ product | best_fit | good | junior | bad_fit | wrong_placement | manual_review |
|---|---|---|---|---|---|---|
| best_fit | 0 | 0 | 0 | 0 | 0 | 0 |
| good | 0 | 5 | 5 | 1 | 1 | 0 |
| junior | 0 | 1 | 134 | 16 | 6 | 0 |
| bad_fit | 0 | 11 | 97 | 85 | 23 | 0 |
| wrong_placement | 0 | 0 | 74 | 12 | 339 | 0 |

CV ids: fx-cb-016, fx-cb-026, fx-si-040, pub-101, pub-1038, pub-1065, pub-1101, pub-1116, pub-1139, pub-1157, pub-1233, pub-1278, pub-1376, pub-1424, pub-1454, pub-149, pub-1510, pub-1516, pub-1527, pub-1562, pub-1628, pub-1691, pub-1729, pub-1805, pub-1821, pub-1844, pub-1853, pub-1970, pub-2027, pub-2061, pub-2092, pub-2108, pub-2154, pub-2187, pub-2204, pub-2283, pub-2319, pub-232, pub-2476, pub-2565, pub-2571, pub-2590, pub-2593, pub-2604, pub-2639, pub-2716, pub-272, pub-2721, pub-2893, pub-2895, pub-2968, pub-2988, pub-3068, pub-379, pub-462, pub-489, pub-552, pub-686, pub-726, pub-758, pub-788, pub-837, pub-855, pub-892, pub-967, pub-968, vn-001, vn-004, vn-005, vn-012, vn-013, vn-015, vn-016, vn-018, vn-031, vn-033, vn-034, vn-038, vn-041, vn-044, vn-046

## Dev subset (60 CVs), all four engines

| Metric (target) | E0 rules-only all | E1 haiku-5-5 facts + keywords all | E2 haiku-5-5 JD-aware all | E3 sonnet-5-5 JD-aware all | E0 rules-only VI | E1 haiku-5-5 facts + keywords VI | E2 haiku-5-5 JD-aware VI | E3 sonnet-5-5 JD-aware VI |
|---|---|---|---|---|---|---|---|---|
| Spearman pooled (>= 0.7) | 0.565 FAIL | 0.658 FAIL | 0.804 PASS | 0.832 PASS | 0.598 FAIL | 0.77 PASS | 0.857 PASS | 0.84 PASS |
| Spearman worst JD (>= 0.7) | 0.24 FAIL | 0.23 FAIL | 0.41 FAIL | 0.391 FAIL | 0.077 FAIL | 0.182 FAIL | 0.378 FAIL | 0.363 FAIL |
| Band agreement (>= 0.8) | 0.657 FAIL | 0.777 FAIL | 0.88 PASS | 0.915 PASS | 0.624 FAIL | 0.818 PASS | 0.894 PASS | 0.918 PASS |
| wrong_placement recall (>= 0.95) | 0.504 FAIL | 0.691 FAIL | 0.94 FAIL | 0.911 FAIL | 0.595 FAIL | 0.797 FAIL | 0.919 FAIL | 0.919 FAIL |
| Spearman pooled, core rule without the 30 floor | 0.611 | 0.619 | 0.645 | 0.711 | | |
| Band agreement, core rule without the 30 floor | 0.598 | 0.637 | 0.647 | 0.617 | | |
| CVs / pairs | 60 / 600 | 60 / 600 | 60 / 600 | 60 / 600 | 17 CVs | 17 CVs | 17 CVs | 17 CVs |
| wrong_placement pairs (all / VI) | 282 | 282 | 282 | 282 | 74 | 74 | 74 | 74 |

Cost and latency (extraction cold; cached reruns cost $0):

| Engine | $ per CV cold | $ per (CV, JD) cold | ms per CV cold (median) | ms per call cold (median) | ms per CV cached | AI calls / calls | fallbacks |
|---|---|---|---|---|---|---|---|
| E0 rules-only | 0.0 | 0.0 | 3 | 0 | 3 | 0 / 60 | {'ai_off': 60} |
| E1 haiku-5-5 facts + keywords | 0.00076 | 7.6e-05 | 4492 | 4520 | 46 | 58 / 60 | {'low_confidence': 2} |
| E2 haiku-5-5 JD-aware | 0.0052 | 0.00052 | 26971 | 2492 | 48 | 600 / 600 | none |
| E3 sonnet-5-5 JD-aware | 0.091 | 0.0091 | 30490 | 3056 | 30 | 600 / 600 | none |

Spearman per JD, E0 rules-only: 01=0.62, 02=0.493, 03=0.49, 04=0.516, 05=0.593, 06=0.24, 07=0.435, 08=0.468, 09=0.336, 10=0.635

Spearman per JD, E1 haiku-5-5 facts + keywords: 01=0.678, 02=0.673, 03=0.569, 04=0.615, 05=0.589, 06=0.23, 07=0.551, 08=0.594, 09=0.498, 10=0.695

Spearman per JD, E2 haiku-5-5 JD-aware: 01=0.846, 02=0.717, 03=0.819, 04=0.75, 05=0.744, 06=0.41, 07=0.727, 08=0.787, 09=0.747, 10=0.838

Spearman per JD, E3 sonnet-5-5 JD-aware: 01=0.798, 02=0.77, 03=0.866, 04=0.748, 05=0.81, 06=0.391, 07=0.796, 08=0.867, 09=0.853, 10=0.834

Band confusion, E0 rules-only, all (rows silver mapped band, columns product band)

| silver \ product | A | B | C | D |
|---|---|---|---|---|
| A | 0 | 0 | 0 | 0 |
| B | 1 | 1 | 6 | 0 |
| C | 0 | 17 | 251 | 42 |
| D | 0 | 0 | 140 | 142 |

Band confusion, E0 rules-only, Vietnamese

| silver \ product | A | B | C | D |
|---|---|---|---|---|
| A | 0 | 0 | 0 | 0 |
| B | 1 | 1 | 0 | 0 |
| C | 0 | 12 | 61 | 21 |
| D | 0 | 0 | 30 | 44 |

Bucket confusion, E0 rules-only, all (rows silver bucket, columns product bucket)

| silver \ product | best_fit | good | junior | bad_fit | wrong_placement | manual_review |
|---|---|---|---|---|---|---|
| best_fit | 0 | 0 | 0 | 0 | 0 | 0 |
| good | 0 | 2 | 6 | 0 | 0 | 0 |
| junior | 0 | 3 | 82 | 6 | 20 | 0 |
| bad_fit | 0 | 6 | 132 | 39 | 22 | 0 |
| wrong_placement | 0 | 0 | 128 | 12 | 142 | 0 |

Band confusion, E1 haiku-5-5 facts + keywords, all (rows silver mapped band, columns product band)

| silver \ product | A | B | C | D |
|---|---|---|---|---|
| A | 0 | 0 | 0 | 0 |
| B | 1 | 2 | 4 | 1 |
| C | 0 | 18 | 269 | 23 |
| D | 0 | 0 | 87 | 195 |

Band confusion, E1 haiku-5-5 facts + keywords, Vietnamese

| silver \ product | A | B | C | D |
|---|---|---|---|---|
| A | 0 | 0 | 0 | 0 |
| B | 1 | 1 | 0 | 0 |
| C | 0 | 12 | 79 | 3 |
| D | 0 | 0 | 15 | 59 |

Bucket confusion, E1 haiku-5-5 facts + keywords, all (rows silver bucket, columns product bucket)

| silver \ product | best_fit | good | junior | bad_fit | wrong_placement | manual_review |
|---|---|---|---|---|---|---|
| best_fit | 0 | 0 | 0 | 0 | 0 | 0 |
| good | 0 | 3 | 4 | 0 | 1 | 0 |
| junior | 0 | 4 | 95 | 8 | 4 | 0 |
| bad_fit | 0 | 6 | 132 | 42 | 19 | 0 |
| wrong_placement | 0 | 0 | 84 | 3 | 195 | 0 |

Band confusion, E2 haiku-5-5 JD-aware, all (rows silver mapped band, columns product band)

| silver \ product | A | B | C | D |
|---|---|---|---|---|
| A | 0 | 0 | 0 | 0 |
| B | 0 | 4 | 3 | 1 |
| C | 0 | 10 | 259 | 41 |
| D | 0 | 0 | 17 | 265 |

Band confusion, E2 haiku-5-5 JD-aware, Vietnamese

| silver \ product | A | B | C | D |
|---|---|---|---|---|
| A | 0 | 0 | 0 | 0 |
| B | 0 | 2 | 0 | 0 |
| C | 0 | 7 | 82 | 5 |
| D | 0 | 0 | 6 | 68 |

Bucket confusion, E2 haiku-5-5 JD-aware, all (rows silver bucket, columns product bucket)

| silver \ product | best_fit | good | junior | bad_fit | wrong_placement | manual_review |
|---|---|---|---|---|---|---|
| best_fit | 0 | 0 | 0 | 0 | 0 | 0 |
| good | 0 | 4 | 2 | 1 | 1 | 0 |
| junior | 0 | 0 | 85 | 10 | 16 | 0 |
| bad_fit | 0 | 6 | 93 | 75 | 25 | 0 |
| wrong_placement | 0 | 0 | 16 | 1 | 265 | 0 |

Band confusion, E3 sonnet-5-5 JD-aware, all (rows silver mapped band, columns product band)

| silver \ product | A | B | C | D |
|---|---|---|---|---|
| A | 0 | 0 | 0 | 0 |
| B | 0 | 2 | 5 | 1 |
| C | 0 | 7 | 290 | 13 |
| D | 0 | 0 | 25 | 257 |

Band confusion, E3 sonnet-5-5 JD-aware, Vietnamese

| silver \ product | A | B | C | D |
|---|---|---|---|---|
| A | 0 | 0 | 0 | 0 |
| B | 0 | 0 | 1 | 1 |
| C | 0 | 3 | 88 | 3 |
| D | 0 | 0 | 6 | 68 |

Bucket confusion, E3 sonnet-5-5 JD-aware, all (rows silver bucket, columns product bucket)

| silver \ product | best_fit | good | junior | bad_fit | wrong_placement | manual_review |
|---|---|---|---|---|---|---|
| best_fit | 0 | 0 | 0 | 0 | 0 | 0 |
| good | 0 | 2 | 3 | 2 | 1 | 0 |
| junior | 0 | 1 | 96 | 9 | 5 | 0 |
| bad_fit | 0 | 4 | 127 | 60 | 8 | 0 |
| wrong_placement | 0 | 0 | 25 | 0 | 257 | 0 |

CV ids: fx-si-033, pub-1076, pub-1230, pub-1514, pub-1547, pub-1560, pub-1672, pub-1764, pub-1890, pub-1964, pub-1974, pub-2053, pub-2153, pub-2164, pub-2178, pub-2202, pub-2216, pub-2262, pub-2362, pub-2363, pub-2364, pub-2399, pub-2472, pub-2529, pub-2540, pub-2645, pub-2777, pub-2786, pub-2889, pub-2907, pub-3021, pub-3024, pub-3079, pub-336, pub-347, pub-403, pub-508, pub-598, pub-669, pub-672, pub-723, pub-868, pub-969, vn-002, vn-003, vn-006, vn-008, vn-014, vn-020, vn-021, vn-022, vn-024, vn-025, vn-026, vn-027, vn-042, vn-043, vn-045, vn-048, vn-049

## Limits of silver

- One model's labels (claude-fable-5-2), spot-checked by another model, not human ground truth. Labels that look wrong are listed by id in `bench/TUNING.md` and not fitted.
- The Vietnamese slice is small and has few best_fit pairs. best_fit is rare in silver, so band A is barely tested.
- Silver judges meaning from the full JD text; E0 and E1 match hand-written keywords, so part of their gap is criteria quality.
- E2/E3 criteria texts were tuned on dev only; test was run once per engine.
