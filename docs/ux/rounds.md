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

## Round 3 (15 Dec 2026, 16:50–17:40)

Trigger: the owner's review ("why can't I preview the original pdf", "why is the second AI check a filter", "where is the module to import a job from PeopleCore", "where is the massive external import", "what is PII masked, why is it listed everywhere", "if this text is removed does the website stay the same?").

New gate steps (gate.md): the missing-work walk and the deletion test. Both were run once, by a cold reader per tenant, on the round-2 screenshots.

Missing-work walk, 20 tasks per persona:
- Carbon recruiter: outside the app for PeopleCore import, bulk CVs from boards and agencies, second score at a glance, chasing a reviewer, payroll handover (not found, though it exists), audit export, cross-job search, notes.
- Silico recruiter: outside the app for chasing the client, export, notes, bulk import; could not tell for original file, second check, lock effect on a sent shortlist.
- Built this round: original file tab, second score on the row, job import from the HCM/ERP source, one Import CVs drawer with sources and batches, Remind, CSV/Print export, Reject with a reason, downstream named on the last step.
- Not built: notes for a colleague, cross-job search, "opened" status on a link, real job-board adapters, Zalo intake.

Deletion test: about 80 strings named by the two readers. Removed for the recruiter role: Home slogans, trust and privacy chips on list, evidence header and guest page, cost and cache labels, scope rows, repeated counts. Privacy terms visible per screen: Home 3 → 0, list 2 → 0, evidence 7 → 0, send modal 3 → 1 (Carbon; Silico the same or better).
Left: Guide pill, product name three times in the chrome, `ICT` on every time, Home tile `Flagged` vs list `Needs review`, mock numbers that differ between the pool and a demand's list.

Data fixes found by the walks: one `#NN` per person per job on every screen; `Awaiting answer` counted at the source; approval graph, row chips and decision lines from one function; mock CV lines match the job's domain.

Gate on the merged branch: Python in Docker 565 passed, 2 skipped (commit `c8f0ed3`); shared-core 67.3% of 98 units; guard eval passed; web 122 tests; strict UX gate PASS on all 13 states, both tenants (commit `d5c4aac`).
Not yet run on this build: cold comprehension walks and the design critique on the new drawers and the Shortlists additions; a browser walk of the new features on the real backend is in progress.

## 16 Dec · Pilot review

The first cold read used independent states. The Carbon reader scored the next action 6/12 and the jury reader 9/12. Both recruiters guessed which repeated job title was their new batch. The design review scored each tenant 26/36 across the nine observable heuristics. Recovery was unobserved. The strongest action on the receipt was Done while the guide expected a reviewer response.

Changes made from that evidence include named flag counts, linked jobs and candidates, Compare scores, Original file, review numbers with creation times, manual delivery before and after link creation, and a primary Answer as Risk or Answer as client in the guided demo. The pilot never displays a staff impersonation link. The access notice now distinguishes a logged open from a decision.

The repeated cold read used browser captures of a single submission per tenant. Both workflows scored 10/12 for the six common actions. Readers found the role, send, reviewer and answer controls. They had to infer the exact change to the default selection and how to return from the guest tab. The browser test now also captures the actual single selection, Carbon approval and Silico release. These captures are synthetic. No timed human test was performed.

Strict checks passed on 14 gated states per tenant with zero required skips. Ranked Carbon had 22 words and eight actions above the list, Silico 23 and nine. Row word maxima were ten and eight respectively. The production frontend build and 169 tests passed. Cold reviews used independent Codex agents. Owner review and a timed walkthrough remain unverified.

## 17 Dec 2026 · Second check and original documents

Recruiters had to open filters to find a second check. Both tenants now show it on the list and on the candidate. Cold screenshot readers flagged a count that included skipped people and a comparison that left the changed criterion unclear. The confirmation now names runnable people and separates skipped rows. The pane pairs both scores with their difference and the supporting lines. A fresh reader found the controls and identified the changed evidence. These were agent readings without human timing.

The strict mock check measured 26 words and nine controls above Carbon rows and 27 and ten on Silico. Both evidence panes had six controls. Zero failures or required skips.
