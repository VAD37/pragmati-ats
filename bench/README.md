# bench: scoring engines against the silver labels

Compares scoring engines to the silver labels (claude-fable-5-2, 249 CVs x 10 JDs). Every engine feeds the same deterministic 0-100 rule; no model outputs a score.

| Engine | What the model does | Code in |
|---|---|---|
| E0 | nothing (rules-only extraction) | `ats_core.pipeline` |
| E1 | haiku-5-5 extracts JD-independent facts, keywords match them | `ats_core.pipeline` |
| E2 | haiku-5-5 per (CV, JD): verdict met/partial/not_found + line ids per criterion, years + role line ids | `bench/engines/jdaware.py` |
| E3 | as E2 with sonnet-5-5, dev60 subset only | same |

Rule variants applied to every engine in `run.py` (candidates for core, see `reports/silver-benchmark.md`): score floor 30 outside wrong_placement (scoring.md anchors), backend/data/devops count as adjacent families. E2/E3 also know the families mobile, qa, non_swe.

## Run
```
uv run python bench/split.py                                   # keeps existing assignments, adds new ids
uv run python bench/run.py --engine e0 --split dev             # free
uv run python bench/run.py --engine e2 --split dev60           # dev subset of 60 CVs (used for E3)
uv run python bench/run.py --engine e1 --split test --report   # writes reports/silver-benchmark.md
```
`--engine e0|e1|e2|e3`, `--split dev|dev60|test|all`. Replies are cached on disk under `.agents/local/silver/extract_cache*` (key = masked text + criteria hash + prompt + model), so reruns and re-weighting cost $0. Spend is appended to `.agents/local/silver/spend.jsonl` (cap $15). API key: `ANTHROPIC_API_KEY` env, else the `.env` line of the old repo; never printed.

## Dev / test rule
Builders tune `bench/criteria/` and the E2 prompt on dev only and log each change in `TUNING.md`. A reviewer runs `--split test` once per engine; `--report` rebuilds `reports/silver-benchmark.md` from the saved results. Never fit to labels that look wrong; list them in `TUNING.md`.

## Privacy
CV text, silver reasons, per-pair results and worst cases stay in `.agents/local/silver/` (gitignored). Text is masked before any call; the run aborts if the PII scan finds residue. Committed files hold ids and aggregates only.
