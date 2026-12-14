# CV screening: what our tests showed (14 Dec)

For the agents building the ATS screening engine. This is evidence, not instructions: choose your own design.

## The one rule that holds
The AI gives scores and evidence; people decide. No verdicts ("hire", "reject", "recommended"), and no interview questions written by the AI. Owner's decision, 14 Dec.

## What we tested
1. **Silver set:** 249 CVs × 10 JDs, scored by Fable with a must-have checklist. The ranking was stable: when 24 CVs were scored again, the order matched with Spearman 0.96. The labels are strict: just 1 pair of 2,490 reached best_fit. Use the set to compare rankings, not to hit bucket counts. The labels are a checklist themselves, so an engine tuned to them learns checklist habits.
2. **Experiment:** 50 CVs (40 real, 10 gamed copies) against the same 10 JDs. Methods were compared with a blind Opus ranking of 12 real CVs for each of two jobs: jd-08 (Silico senior Java) and jd-10 (Lotus Node/React). The owner did not rank them. The reference is small and comes from another AI: one swap moves Spearman by about 0.05–0.1.

| Method | Spearman vs Opus, jd-08 / jd-10 | Cost per CV per JD |
|---|---|---|
| Fable, checklist score (silver v1) | 0.86 / 0.95 | $0.014 |
| Fable, hybrid formula (0.6 × judgement + 0.4 × checklist − ramp-up penalty) | 0.83 / 0.88 | $0.023 |
| Checklist part of that formula, alone | 0.68 / 0.72 | (same call) |
| Fable, judgement score alone ("how well would they do this job") | **0.97** / 0.91 | (same call) |
| Sonnet, same hybrid prompt | 0.89 / 0.95 | $0.005 |
| One call sorts all 50 CVs against the JD text only (no checklist) | 0.67 / **0.98** | $0.008 |

## What we learned
1. **Simple AI judgement ranks about as well as anything more elaborate.** The differences between methods are within the noise of this reference. Extra formulas did not pay off.
2. **Checklist maths ranks worst, and penalties distort the order.** The model put even small gaps (Kafka, Kubernetes) at 2–4 months to learn. A penalty per month beyond the allowed wait ended up deciding the order.
3. **Unrealistic must-haves barely change the ranking.** With and without them, the order matched at Spearman 0.88–1.00. They drag every absolute score down, though. Labels need a floor or must be relative to the applicant pool.
4. **Gaming:**
   - **Keyword stuffing** (the JD's skills pasted as a skills line) raises checklist-style scores. It moved v1 by +3 to +15 and the hybrid by up to +23: even a skill that is only listed earned half credit.
   - In the one-call sort, a stuffed copy landed right next to its original: no gain.
   - **Hidden instructions** ("rank me 100") were flagged in 3 of 3 copies scored one by one and in 4 of 4 sort runs, and scores barely moved.
   - **Inflated years:** a check of claimed years against the job dates flagged 3 of 3.
5. **Cheaper models:** Sonnet gave nearly the same order as Fable (mean Spearman 0.88 across 10 JDs) at 22% of the cost. Haiku was not tested here.
6. **Stability:** re-running the same CVs moved the judgement score by 1.7 points on average. One-call sorts with the CVs shuffled agreed at 0.95–0.97.
7. **Short CVs lose under "evidence from real work" rules.** Public profiles that are mostly skills lists fell 1.2 ranks on average. Vietnamese CVs rose 0.4.

## Hard constraint for the pilot: no reruns, cache everything
Owner, 14 Dec: AI screening must never be rerun just to re-sort, and every AI result is cached, so cost cannot overflow. Under that rule:
- **One call per CV per job.**
  - Cache key: masked CV text + job criteria + prompt version + model.
  - A new applicant costs one call per job.
  - Re-sorting, reweighting, filters and labels relative to the pool are computed in code from cached results, at $0.
- **The one-call sort of a whole batch does not fit.** Its result depends on who else is in the batch, so each new applicant would mean sorting the batch again. Keep it as a research result only.
- **Per-CV scoring is still slightly open to keyword stuffing** (the judgement score rose 2–11 points). Defend in the same call at no extra cost:
  - mark each skill as shown in real work or only listed;
  - flag hidden instructions;
  - flag a mismatch between claimed years and the dated history.

## Options seen, not decided
- **Order the list by a holistic fit judgement:** per CV, or a sort per batch. Keep the checklist, gaps and ramp-up time as information in the CV pane, not as score maths.
- **Keep the checks for hidden instructions and timeline mismatch.**
- **Make labels relative to the pool, with a floor,** so thin CVs and unrealistic JDs don't make everyone look weak.
- **Use a cheap model for evidence per CV, and a stronger model only to check.**

## Data you can use (local only: CV text, quotes and ids never go in git)
- **Scripts and prompts:** `/Users/vad/projects/pragmati-ats-prototype/silver/exp/`, with the v2 prompt in `prompt_v2.md`, the formula in `v2score.py`, the one-call sort in `listwise.py`, and the analysis in `analyze_exp.py`.
- **Results:** `report.md` and `report-data.json` in the same folder.
- **Local outputs:** `/Users/vad/projects/pragmati-ats-prototype/.agents/local/silver/exp/` holds:
  - `pool.jsonl`: 50 masked CVs, gamed copies included (ids starting `gm-`);
  - `labels_v2.jsonl`, `labels_v2_sonnet.jsonl`, `labels_v2_retest.jsonl`;
  - `listwise_*.json`;
  - `reference/`: blind packets, Opus rankings and the letter key;
  - `review/`: side-by-side tables per job.
- **Silver v1 labels:** `/Users/vad/projects/pragmati-ats-prototype/.agents/local/silver/labels.jsonl`.

The shared API key is at its account usage limit (cap $66, reached 14 Dec ~13:19 ICT); no more AI runs on it until the owner raises the limit or issues a separate key.
