# Silver set report, 14 Dec 2026

249 CVs, each scored by `claude-fable-5-2` against 10 job descriptions: 2,490 labelled pairs. One rubric version for every label (`prompt_sha 531de5265295`). Numbers come from `silver/report-data.json` (made by `analyze.py`). The labels and CV text stay in `.agents/local/silver/`.

## What is in it

| Source | CVs | Notes |
|---|---|---|
| Public, Djinni candidate profiles (MIT) | 190 | real anonymised IT profiles, short (median ~1,050 chars), self-written |
| Vietnamese engineers | 49 | real CVs, OCR'd and masked on this machine, English text; 20% of the set |
| Our synthetic fixtures | 10 | calibration anchors from the old prototype |

One planned CV (`pub-1163`) failed every retry and is left out. JDs: 7 live postings (Airwallex, Canonical, AvePoint, OKX ×3, Binance) and 3 local ones written for Silico, Carbon Bank and a Vietnamese product company. See `jds/README.md`.

## Buckets

| Bucket | Pairs | Planned minimum |
|---|---|---|
| best_fit | 1 | 50 |
| good | 36 | none |
| bad_fit | 756 | 50 |
| junior | 426 | 50 |
| wrong_placement | 1,271 | 20 |

**The best_fit quota failed.** The labeller only gives best_fit when every must-have is proven in the CV text, and it marks a must-have "partial" when the CV names the tech without the years or depth the JD asks for. Short self-written profiles rarely prove 5 or 6 must-haves. The 250-CV cap left no room to swap in stronger CVs. Only 32 CVs reach 55 or more for any JD.

Top scores per JD (score of the 1st, 5th and 10th CV): jd-01 74/66/50, jd-02 70/60/50, jd-03 66/50/45, jd-04 62/45/36, jd-05 50/45/42, jd-06 62/50/33, jd-07 48/46/42, jd-08 72/54/45, jd-09 50/45/42, jd-10 90/64/50.

## How far to trust it

- **Stable.** 24 CVs scored twice (240 pairs): same bucket 93.8%, mean score difference 1.6 points, Spearman 0.96.
- **Strict, and one model's view.** Mean score is about 20 of 100. An Opus spot-check of 30 random pairs is below. No human has labelled these yet. The owner's 30-pair check is in `review/spot_check.md`.
- **Fair across sources on average.** Best score per CV: Vietnamese 37.0, public 38.0. Vietnamese CVs take 1 to 4 of each JD's top 10.
- **Families behave as expected.** QA and non-SWE CVs land in wrong_placement for these all-developer JDs (169 of 170 QA pairs). Backend CVs spread over bad_fit, junior and good.

## How to use it as a benchmark

- Use the ranking, not the buckets: Spearman of your score against the silver score per JD, plus overlap with the silver top 5 and top 10 per JD.
- For bucket agreement, use the classes the set has enough of: wrong_placement, junior, bad_fit, and "55 or more" as the positive class.
- Keep 30% of CVs as a held-out test split, run only by a reviewer (see `handover/scoring.md`).

## Cost (feeds the cost analysis)

| Measure | Value |
|---|---|
| Total spend, all calls incl. 24 re-scores and failed calls | $39.03 |
| Per CV (10 JDs in one call) | $0.143 |
| Per CV-JD pair | $0.0143 |
| Per 1,000 CVs × 10 JDs | about $143 |
| Mean tokens per call | 1,862 input, 35,535 cache read, 2,938 output |
| Median latency | 26 s |

Output tokens are most of the cost. A labeller at this price is fine for a benchmark. It is far above the data room's $0.12 per run gate for production screening, which is why the product scorer stays deterministic.

## Spot-check (Opus, 30 random pairs)

An Opus reviewer judged 30 random pairs before reading the labeller's reasoning. Verdict: pass, with caveats.

- Same bucket on 25 of 30 pairs (83%). Mean score difference 2.9 points.
- Slightly strict. Weak fits pile up at 30 to 32 with little spread inside the band.
- Missing languages (Chinese, Vietnamese) and specific tech (Kafka, Flink) are judged correctly. Short public profiles are not penalised for brevity beyond the rubric.
- Two rubric gaps cause most of the disagreements:
  1. **Backend to the data JD.** The labeller sometimes treats a backend CV as adjacent to jd-07 and sometimes not. The rubric line "data↔backend-python" is ambiguous.
  2. **Unstated years.** A CV that does not state its years sometimes becomes "junior". The rubric means junior only when the CV is clearly below the bar.
- The sample held 17 wrong_placement pairs, 1 good and no best_fit, so the top of the scale is barely checked.

**Next version (v2), not run.** Clarify those two rubric lines in `prompt.md`, re-score only pairs that sit at 29 to 32 or are labelled junior with no years evidence, and spot-check 20 pairs scored 55 or more. Until then, prefer rank measures over bucket measures.

## Limits

- Public profiles are short summaries, not full CVs, and skew to Ukraine and Eastern Europe.
- Vietnamese CVs are all in English. No Vietnamese-language CV survived OCR filtering.
- Real JDs: 3 of 7 give no years, so `min_years` was estimated. Two OKX roles also ask for Chinese.
- The labeller and any future LLM scorer may share biases. Keep Fable out of the product's scoring path.
