# Screening brief for the next agent

Screening policy, 14 December 2026. Keep the core API on Anthropic `claude-haiku-5-5`, Low effort. Keep AI screening **below $0.10 per run**. The product's $0.12 Deal Desk target and monthly tenant allowance still apply. Neither relaxes the owner's limit. This supersedes the earlier proposal to promote Sonnet after a ranking test.

## What runs

1. Parse the CV, inspect hidden text and metadata, then mask personal data. Flag instructions and remove those lines from the evidence available to both the model and keyword rules.
2. Reuse a valid assessment for the same masked CV, job criteria, prompt, model and relevant screening rules. On a miss, ask Haiku once for evidence against the job. A retry consumes the same run's allowance. There is no separate AI attack screen or automatic premium review.
3. Validate cited lines and compute the checklist score in code. Check dates, copied requirements and unsupported skill lists. Keep the CV visible and score its remaining evidence normally, as B4 requires. A flag calls for a recruiter to inspect the evidence. It never establishes fraud or justifies automatic rejection.
4. When a call cannot fit, use the labelled keyword fallback. Preserve the manual review path for unreadable files. Sorting and reweighting reuse stored evidence.

## What counts as a run

One upload or explicit re-score for one job has one run ID. The reference workload is 150 new CVs. The ceiling applies even to larger batches. Reserve against $0.099 before each provider attempt, including parallel workers and retries. Keep uncertain charges reserved. A cache hit costs zero. A new run must not be created automatically to escape a limit.

| Cold screening scenario | Cost for 150 |
|---|---:|
| Haiku at the measured product mean of $0.00051 | $0.0765 |
| Sonnet at the earlier bench mean of $0.0091 | $1.365 |
| Haiku or Luna at 2,000 input and 300 output tokens each | $0.0525 |

The first two are projections from observed averages. The third is a token scenario. The difference between $0.0765 and $0.099 covers variation and retries. No premium pass is budgeted. These figures exclude infrastructure and human review.

## Where the rebuild enforces it

Migration `112_run_budget.sql` adds the run reservation and stop flag. Apply it before starting the new API. The Anthropic adapter reserves each attempt in PostgreSQL. The hold uses serialized request bytes plus 2,048 tokens of framing headroom and the maximum output. This conservative estimate can send a CV to keyword scoring before recorded spend reaches $0.099. The Inspector reports known usage, not outstanding holds. If actual usage exceeds a reservation, stop further calls. This cannot reverse an unexpected provider charge.

The reviewer directive filter now catches 9/9 isolated instructions from the benchmark, up from 5/9. These are regression examples used to improve the filter. Keep fresh attack cases separate. A whole line containing an instruction is excluded, so review legitimate work claims on that same line manually.

## What to verify before release

- Check the actual provider path with mock responses. Concurrent attempts, a timeout followed by retry, cache hits, a held budget and explicit re-score must respect the same ceiling per run. Keep the monthly cap, provider hold and kill switch effective.
- Replay isolated English and Vietnamese instructions, hidden text, fake evaluations, skill stuffing, inflated years and benign QA language. Verify the evidence and score as well as the flag. Confirm old cached answers cannot reintroduce newly excluded instructions.
- Run the pipeline tests and guard evaluation in the rebuild. Report missed cases and false alarms. The deployment owner controls promotion. A passing synthetic suite cannot certify all future documents.

## Evidence and spend

The [benchmark report](../../pragmati-ats-prototype/silver/exp/crosscheck.md) covers 54 subscription sessions and 216 synthetic entries including repeats. Luna Low identified 9/9 isolated instructions and Haiku Low identified 7/9. Both sometimes increased scores on edited profiles. Those experimental alert fields are separate from the production checklist. Astra High judged synthetic cases only. The original 2,490 labels came from Fable Medium. Opus supplied the blind ranking on 24 cases. Neither reference measures recruiter agreement.

The rebuild's 14 December 17:40 GMT+7 status itemizes $39.03 in one-time labels, $6.74 in initial benchmarks, $18.59 in other experiments and $2.04 in later build tests. That totals $66.40 in documented items. The experiment report lists $18.48. The $0.11 difference remains unreconciled. The same status lists $0.043 on the live node separately. Do not add overlapping figures or infer available credit from this snapshot. Check the current ledger before paid work. The subscription comparison added no project API charges.

Keep real profiles and replies local. Use small synthetic regressions and offline aggregates. Do not rerun the full silver set. Keep Fable out of production and use the existing Anthropic adapter. The rebuild lives at `/Users/vad/projects/pragmati-ats`. Its orchestrator owns release checks and deployment.
