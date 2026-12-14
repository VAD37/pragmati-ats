# Silver CV-scoring set

About 250 masked CVs (public CVs, Vietnamese CVs, 10 synthetic fixture anchors), each scored by `claude-fable-5-2` against 10 JDs. The set checks the product's scores and bands (see `handover/scoring.md`). One model made the labels, so spot-check them; `--rescore` measures consistency.

## Where things live
- Public (this repo): `silver/pool.py`, `silver/score.py`, `silver/common.py`, `silver/prompt.md` (rubric), `silver/jds/jd-XX.md` (JD front matter), `silver/test_silver.py`.
- Local only, gitignored, under `.agents/local/silver/`: `public_cvs.jsonl`, `vn_cvs.jsonl`, `jds/jd-XX.md` (full JD text), `pool.jsonl`, `labels.jsonl`, `labels_retest.jsonl`, `cost.jsonl`, `tools/.venv`.

## Privacy rules
- Never commit CV text or anything derived from it. The pool, the labels (they carry evidence quotes) and the costs stay local.
- All text is masked before use. Emails, phones, URLs and runs of 9+ digits become [EMAIL] [PHONE] [URL] [ID].
- `score.py` re-scans every CV and refuses to send one that still has PII.
- API key: the `ANTHROPIC_API_KEY` env var, else its `.env` line. The key is never printed.

## Run (from repo root; PY = `.agents/local/silver/tools/.venv/bin/python`)
Venv: `uv venv .agents/local/silver/tools/.venv && uv pip install --python .agents/local/silver/tools/.venv/bin/python anthropic jsonschema pymupdf`
1. Pool: `$PY -I silver/pool.py --out .agents/local/silver/pool.jsonl`
2. Cost estimate, no API call: `$PY -I silver/score.py --dry-run`
3. Pilot: `$PY -I silver/score.py --limit 5`
4. Full (resumable, skips scored ids): `$PY -I silver/score.py --concurrency 8`
5. Consistency: `$PY -I silver/score.py --rescore 25` (writes labels_retest.jsonl, same seed)
6. Quotas: `$PY -I silver/score.py --check` (exit 1 if unmet)
Other flags: `--ids a,b`, `--model`, `--effort` (default medium).
Tests: `$PY -I silver/test_silver.py`
7. Aggregates (public-safe): `$PY -I silver/analyze.py` writes `silver/report-data.json`.
8. Human review folder (local only): `$PY -I silver/export_review.py` writes `.agents/local/silver/review/` (ranked per JD, CVs, CSV, 30-pair spot check).
API down or capped: `silver/batch.py prepare` / `merge` scores the same batches with Fable subagents and the same validator.

## Outputs
- `labels.jsonl`: {cv_id, profile, scores[10 x {jd_id, score, bucket, must_haves, reasoning}]}.
- `cost.jsonl`: per call tokens (incl. cache), usd, latency, model.
- Result on 14 Dec: quotas met except best_fit (1 of 2,490). See `report.md`.
- Quotas: best_fit >= 50, bad_fit >= 50, junior >= 50, wrong_placement >= 20, best_fit >= 5 per JD. `good` has no quota.
- Buckets and score anchors match `handover/scoring.md`: best_fit 80 to 100, good 55 to 79, bad_fit 30 to 54, junior 30 to 69, wrong_placement 0 to 29.
- Price basis (fable-5-2): $8 in, $40 out, $0.20 cache read per M tokens. The first call runs alone to write the prompt cache, then the rest run in parallel.
