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

## Round 2 (15 Dec 2026, 16:20)

Build: `ux-v2` at `71d35dd` (all five screen groups, both backends, round-1 fixes merged).

Metrics (`tests/ux/metrics.py --strict`, both tenants): PASS on all 11 gated states (home, jobs-new, ranked, evidence, send-modal, link-created, shortlist, shortlist-with-link, guest, inspector, core). Same page shape on both tenants.

Cold persona walks on the screens that had none in round 1 (evidence pane, send modal, link sent, Shortlists, blind CV drawer):
- Carbon recruiter: 7 of 7 pass.
- Silico recruiter: 7 of 7 pass.
- Guessed: whether `Send link` emails anyone and to which address; the three icon-only buttons on a sent line; `Decided` vs `Submitted`; what `Set interview` does; `p.1 · L2`; `Residual PII Scan`.
- Found: the mock approval graph disagreed with the decision lines under it.

Decisions:
- Sent line carries the address and the delivery state; the demo mailbox is named in its title.
- `Copy link` and `Open as guest` get visible labels; revoke stays an icon with a confirm.
- Stage and next-step button sit together; the graph derives from the decisions.

Gate config changes this round: send flow clicks `Send link` and waits for the sent line; the second-check section is exempt from the tenant shape check (its tag shows only when the second check disagrees); the guest state opens the mock demo link.

Later in round 2 (16:45), after an independent review of the gates:
- Tightened: new-job step 2 now has a budget (25 words, 6 clickables); Inspector and shared core are required, a skip fails.
- Ranked list stays at 10 clickables above the list (9 plus the Bench chip on a bench-staffing tenant); `gate.md` says so.
- New state `pool` (contract O): 0 primaries, 30 words, 14 clickables. Exempt from the tenant shape check: the pod filter, the pod count in the facts line and the row (a tenant without pods has none of them). A row carries 0 to 3 percent chips, so the one-chip rule is off for this screen.
