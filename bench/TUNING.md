# Tuning log (dev only)

Each change is judged on dev (rules-only E0 unless noted). Test was run once per engine at the end.

## Criteria (bench/criteria)
Baseline: first-draft criteria from the JD front matter, E0 on the 78-CV dev split (113 labels): Spearman 0.584, band agreement 0.533, wrong_placement recall 0.724.

1. Added `springboot` alias (CVs write "SpringBoot"), single-entry English proxy for the "English / written communication / Vietnamese and English" must-haves in jd-02, jd-08, jd-09 (a CV written in English is evidence), narrower keywords for testing, performance, streaming, analytics in jd-04/06/07, merged Git/CI-CD in jd-03. Basis: per must-have comparison with silver verdicts (silver "partial" vs product "not_found" on language items, silver "missing" vs product "met" on over-broad terms such as `testing`, `analytics`).
2. jd-06 role family: `other` -> `backend` -> `mobile`. Silver calls backend CVs against the Android JD wrong_placement and Android CVs good; only a mobile family separates them. Core has no mobile family (maps to other), so E0/E1 cannot use it.

## Rule variants (bench/run.py, applied to every engine; candidates for core)
3. Score floor 30 outside wrong_placement. Silver in-family scores never go below 30 (scoring.md anchors bad_fit 30-54, junior 30-69); product gave 0-20 for weak in-family CVs and put them in band D. E2 dev60: band agreement 0.61 -> 0.81, Spearman 0.64 -> 0.75.
4. Adjacent families: backend/data/devops are not wrong_placement for each other. Silver had 34 of 34 data-CV vs backend-JD pairs and 12 of 12 devops-vs-backend pairs as bad_fit/junior, not wrong_placement. E2 dev60: Spearman 0.75 -> 0.80, band 0.81 -> 0.88, wrong_placement recall 0.98 -> 0.94 (fewer pairs are called wrong).

## E2 prompt / schema
5. v1 -> v2: families mobile, qa, non_swe added to the model's cv_role_family enum (qa CVs: 56 of 57 silver wrong_placement pairs were missed; mobile 24 of 29). wrong_placement recall on dev60 0.55 -> 0.98 (before rule 4). Also told the model to count years in the same kind of role even when tools differ.

Found while running E1: the pipeline crashes on a model reply with year-only dates ("2019") in `rules.finalize_roles` (IndexError). Bench normalises dates before the call returns; core should do the same.

## Silver labels that look wrong (not fitted)
Not yet listed: no label was identified as clearly wrong in the dev disagreements read so far. Disagreements read (ids, dev): pub-2735 (a payments lead with no stack named, silver 30-45 against stacks it never mentions), pub-1486 and pub-1187 (silver 50-72 with no dates or years given, "years unstated" treated as acceptable). Treated as a policy difference (silver does not penalise missing dates), not fitted.

## Spend
Logged in `.agents/local/silver/spend.jsonl`; totals in `reports/silver-benchmark.md`.
