# UI gate (tests/ux)

Measures every screen state on both tenants against the budgets in `docs/ux/v2-contract.md` (B, as amended by H and I). Rule: `docs/ux/gate.md`.
Needs the mock UI: `VITE_MOCK=1 node web/node_modules/vite/bin/vite.js web --port 5191 --strictPort --mode mock`.

```
uv run --no-project --with playwright python -I tests/ux/metrics.py [--strict] [--only NAME ...] [--tenant default|silico] [--base http://localhost:5191]
uv run --no-project --with playwright python -I tests/ux/shots.py --label before|r1|r2|after [--only NAME ...] [--tenant ...] [--base ...]
```
- `metrics.py` prints a table, the offending strings and one PASS/FAIL line per screen. `--strict` exits 1 on any failed target or any non-optional SKIPPED screen; `scripts/ci-local.sh` runs it in `== ux`.
- Outputs go to `.agents/local/ux-v2/` (gitignored): `metrics-latest.json`, `metrics-history/`, `shots/<label>/<tenant>-<screen>.{png,-full.png,txt}`. Override with `UX_OUT`.
- Carbon is 1366x768 (`?tenant=default`), Silico 1440x900 (`?tenant=silico`), fresh browser context each, language set to EN (`boot_steps`).

## screens.json
- `screens[]`: `name`, `path` (`{first_job}` is resolved from the page), `steps` (`click`, `check`, `fill`, `press`, `wait`, `copy_to`, `nav`), `require`, `scope`, `list_selector`, `row_selector`, `budget`, `optional`, `gate`, `shape_exempt`.
- Selectors are a string or a fallback list; `data-testid` first. A state that fails to load is SKIPPED with the reason (retried once).
- To add a screen: append an object, run `metrics.py --only <name>`, then set its `budget` from the contract table. `optional: true` for routes or data that may not exist yet.

## Budgets map to the contract
- `budget` = contract B table as amended: `words_above_list`, `clickables_above_list` (ranked list 30 / 9 per H3), `row_words` (10 per H3), `row_flags` (1), `row_tags` (3), `row_band_chips` (exactly 1), `max_string_words` (8). `null` = not checked. Global default at the top, screen values override.
- Every screen: 0 duplicate strings, 0 hits of the banned patterns (contract A, `BANNED` in `metrics.py`), exactly 1 enabled `[data-primary], [data-testid="primary-action"]` per surface (page, each open drawer or modal; `primary: [0, 1]` for Shortlists), same DOM shape on both tenants.
- Text inside `[data-quote]` and `[data-ds]` is skipped for words, duplicates, banned patterns and the string limit. The guest body (`shape_exempt`) is out of the shape check; its shared parts are not.
- Test ids the config assumes beyond the contract: `needs-you` (Home list), `musthaves`/`musthave`/`evidence` (pane), `guest-body`, `inspector`, `drawer`, `list`. Add them or change the config.
