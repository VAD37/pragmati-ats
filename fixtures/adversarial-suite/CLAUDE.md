# fixtures/adversarial-suite

Index only.
- [README.md](README.md): suite design, families, matched-pair method, dev/test rule, runner, export for other providers.
- `build.py` (with `bases.py`, `payloads.py`): regenerates `cases/`, `files/` and `manifest.json`. Synthetic people only.
- Runner: `bench/adversarial.py`. Results: `reports/adversarial-models.md`. Replies and exports stay in `.agents/local/adversarial/`.
- Tune defences on the `dev` split only. `test` is for reporting.
