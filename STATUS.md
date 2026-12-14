# Status

Updated: 14 Dec 2026 12:52 GMT+7 (first live deploy). Next updates: 15 Dec 12:00 and 20:00.

| Deployment | URL | Commit | State |
|---|---|---|---|
| Carbon Bank | https://ats-carbon.vad37.com | 71668ee | live, real AI (claude-haiku-5-5), demo data reset 12:50 |
| Silico | https://ats-silico.vad37.com | 71668ee | live, real AI, demo data reset 12:50 |
| Judges and ops | https://ats.vad37.com | 71668ee | landing page, `/mcp` (read-only MCP), `/telemetry/` (Grafana) |

## Numbers so far
- Shared core (capability units, data room v2.0 method): 70.5% core, 10.3% adapter, 19.2% config (Carbon 15.4%, Silico 14.1%). Per axis: modules 71.4, workflows 56.2, backend/AI 78.6, API 76.5, UI 70.6. Lines of code view: 93.3% core. CI gate: 60-75% on capabilities, hard fail.
- Real AI cost on live: about $0.0004 per CV cold (Haiku, ~1,600 tokens in, ~500 out); re-sorts $0.00 from cache.
- Scorer vs silver: pending (benchmark running on 249 labelled CVs).

## In progress
- Integration builder: full demo path against the real API, both tenants.
- E2E walks (tests/e2e), then cold persona tests on screenshots.
- Silver multi-engine benchmark.
- Architecture drift fixes (docs/reviews/arch-1237.md findings D03-D06) after the integration pass.

## Known gaps
- BLOCKER (14 Dec ~14:00): the Anthropic API key hit its account usage limit ("regain access on 2027-01-01"). Every AI call on both URLs now falls back to keyword rules (Keyword Match). Needs the owner: raise the limit in the Anthropic console or supply another key. Then run `scripts/demo-reset.sh all` to re-score with the model.
- A score under 30 that is not wrong_placement gets bucket bad_fit (should be outside 30-54 rule); checking against the benchmark.
- Tenant-id branching left in core (app.py:103, Guest.tsx:24, ShortlistModal.tsx:13): warned by the shared-core check, fix queued.
- OCR not implemented: the scanned teller PDF goes to Band D "Manual Review Required" by design.

Decisions: see DECISIONS.md.
