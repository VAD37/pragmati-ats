# UX v2 review rounds

Log of the gate runs in [gate.md](gate.md), newest last. Raw files: `.agents/local/ux-v2/` (not in git).

## Before (old UI, 15 Dec 2026, 14:20)

- Metrics, ranked list: Carbon 107 words above the list, 15 clickables, rows up to 35 words; Silico 131, 16, 36. Explainer sentences on both. Page shape differed per tenant. FAIL.

## Round 1 (15 Dec 2026, 15:45)

Build: `ux-v2` at `a70617a` (Home, new job, ranked list, guest, Inspector, shared core merged; evidence, send, Shortlists still old).

Metrics (`tests/ux/metrics.py`, both tenants):
- PASS: home, jobs-new, ranked, guest, inspector, core. Same page shape on both tenants.
- FAIL: evidence, send-modal, link-created, shortlist, shortlist-with-link (old screens).
- Ranked list now: Carbon 23 words above the list, 9 clickables, rows up to 8 words; Silico 25, 10, 8.

Cold persona walks (Haiku, screenshots only, quiz in [persona-quiz.md](persona-quiz.md)):
- Carbon recruiter: 4 of 4 pass (Home, ranked list, new job steps 1 and 2).
- Silico recruiter: 5 of 5 pass (Home, ranked list, new demand steps 1 and 2, 15 must-haves).
- Guests and jury: 5 of 6 pass. FAIL: Silico guest, "who sent this" (no sender named).
- Guessed labels: keyword count beside each must-have; row-end ingest glyph; `Agency`, `Locked`, `Codility fail`, `Instant Cached`; `9 · 7 asked`; `After step 3` in the guide; unread chip on Shortlists; `gate ≤ $0.12 · was $4.12`; unit of the shared-core percentage.

Impeccable critique (`critique-r1.md`), top findings:
- Guide column costs width on every route.
- Ranked list columns wander; dead space under the last row.
- Guest: partly met items listed under `Missing`; the answer label repeats three times once answered.
- Shared core: mock numbers disagree with each other; bar does not reach 100.
- Add CVs drawer: rows left without a final status; page behind not refreshed.
- One left edge is not kept on Silico; footer floats.

Decisions:
- Keep the four Home tiles (critique asked to shrink them): the owner asked for the pilot's big numbers.
- Keep `Send to Risk Committee (n)` as the Carbon primary: both recruiters read it correctly.
- Guide: open column on Home only, top-bar pill elsewhere.
- All other findings sent to the builders as classes of problem.

Gate config changes this round (`tests/ux/screens.json`, orchestrator only): Inspector budget 40 words and 8 clickables; ranked list 10 clickables (Flagged and Bench chips on Silico); shared core has no primary; drawers are not shell; list rows behind a pane or modal are exempt from the tenant shape check.
