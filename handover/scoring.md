# Scoring

The old engine put each CV in one of four bands from must-have gates. A hidden key sorted rows inside a band, so a recruiter had no number to read or defend. The agents that built it also wrote the labels it was tested on.

## The rule

Each CV gets a fit score from 0 to 100 per job. Given the cached extracted facts, it is deterministic: same facts and criteria in, same score out. Store the rule version with every score.

Default weights (tune on the dev split only, and log each change):

| Part | Points | How |
|---|---|---|
| Must-haves | 50 | Split evenly: met = full, partly = half, not found = 0 |
| Years | 20 | `min(1, relevant years / required years) × 20` |
| Skills | 20 | Share of the job's listed skills found in the CV |
| Nice-to-haves | 10 | Share met |

Every point needs evidence. A part with no quote scores 0. The model returns line ids and code copies the text, so quotes are always real.

The one-line reason is built from the parts, for example:
`78 · B · 4/5 must-haves (no Kubernetes) · 7 years Java (5 asked) · 7/9 skills · 1/3 nice-to-haves`

## Bands and buckets

The screen shows the number and a band, using the Pragmati DS thresholds on score/100: A is 80 and above, B 55 to 79, C 30 to 54, and D under 30 or a failed parse ("Manual Review Required").

The scorer also returns a bucket, so it can be compared with silver. Check in this order:
1. `wrong_placement`: the CV's role family does not match the job. Score capped at 29.
2. `junior`: right family, but relevant years under half of what the job asks. Score capped at 69.
3. `bad_fit`: score 30 to 54.
4. `good`: score 55 to 79, or 80 and above with any must-have not fully met.
5. `best_fit`: score 80 and above with every must-have met.

FAILED Codility: never best_fit and never ranked first. This rule lives in Silico's tenant config, not in the scorer.

## What the LLM does

- It extracts facts from the masked CV: roles with dates, skills, certifications, languages. Each fact carries its line ids, and code drops a fact whose line id does not exist.
- It never returns a score, a band, a bucket or a rank.
- Job criteria are pre-seeded and confirmed, so there is no criteria-drafting call in the demo.
- Cache extraction by a hash of the masked text, prompt version and model, so a re-score costs $0.
- Keep claude-fable-5-2 (the labelling model) out of the scorer path, or the benchmark grades itself.

## Fallback

When the AI is off, failed, killed for the tenant or not confident (too few facts, partial parse), rules-only extraction runs: dates, a skills dictionary, years from role dates. The same rule scores the result and the row shows the DS `Keyword Match` pill (internally `screened_by = rules_only`). A CV with no readable text gets Band D, "Manual Review Required", never a 0.

## Benchmark against silver/

[silver/README.md](../silver/README.md) describes the scripts. The labels live locally at `.agents/local/silver/`. They cover about 250 CVs (10 to 25% Vietnamese) against 10 job texts. claude-fable-5-2 gave each pair a 0 to 100 score, a bucket and its reasoning, on these anchors: best_fit 80 to 100, good 55 to 79, bad_fit 30 to 54, junior 30 to 69, wrong_placement 0 to 29. Precedence: wrong_placement > junior > bad_fit > good > best_fit.

Silver is one model's judgement, spot-checked by Opus, and is not human ground truth. It is strict: 1 best_fit in 2,490 pairs, mean score about 20, so rank agreement (Spearman, top-5 and top-10 overlap per job) is the main measure; see [silver/report.md](../silver/report.md). Read the 20 largest disagreements by hand before changing the rule. Write down labels that look wrong; do not fit to them.

- Run it once the demo path is green.
- Hold out about 30% of CVs, stratified by job and language, as the test split. Builders tune on the dev split only; a reviewer runs the test split.
- For band agreement, map silver buckets to bands: best_fit → A, good → B, bad_fit and junior → C, wrong_placement → D.
- The CVs are real people. Mask them before any LLM call, keep them out of logs and screenshots, and never commit them.

Starting targets (revise after the first run, and log why):

| Metric | Target |
|---|---|
| Spearman correlation with the silver score, pooled and per job | ≥ 0.7 |
| Band agreement after the mapping | ≥ 80% |
| `wrong_placement` recall | ≥ 95% |
| Cost per CV, cold and cached | Logged against the ladder |

Report each metric for all CVs and for the Vietnamese ones alone, plus the band confusion matrix, cost and latency per CV, and the 10 worst disagreements with both reasons. One command reruns the report.
