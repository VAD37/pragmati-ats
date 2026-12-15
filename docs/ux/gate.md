# UI gate

Applies to every change a user can see under `web/src`. Written 15 Dec 2026 after the owner judged the rebuild "a huge step back from the pilot": the rebuild had personas and walks on paper, but they ran after the build and reviewers scored code against the contract. This file makes the order binding.

When time is short, cut features. Never cut a gate.

## 1. Before any screen is built

- Each screen in the contract names: one persona (`personas.md`), the one question it answers, ONE primary action, and its budgets (words above the fold, clickable elements, words per row).
- Copy is a title plus a bare list of facts. No sentence that explains the system, reassures, or tells the reader what to do.
- Word limits (the pilot's, restored): heading ≤ 5 words, button ≤ 3 words plus a number, hint ≤ 6, status line ≤ 6, toast ≤ 3. No paragraph under a heading. Longer text goes in a `title` or shows only on an error.
- The contract comes before the code. A changed file under `web/src/core/screens` with no section in the current screen contract fails the gate.
- The contract lists elements and short labels. It never holds paragraphs for builders to paste.
- Cold read of the contract: three readers (Carbon recruiter, Silico recruiter, jury member) get only a screen's element list. Each says what the screen is for and what they click next. A miss means the screen is rewritten before anyone builds it.
- One layout for both tenants. Only shell chrome, colour tokens, density and term words differ.

## 2. While building

- The builder runs `uv run --no-project --with playwright python -I tests/ux/metrics.py --only <screen> --base <mock url>` (see `tests/ux/README.md`) on both tenants and reads its own screenshots before committing.
- A row is: name, one score chip, at most 3 tags, at most 1 flag. Reasons and must-haves live in the evidence pane.
- No login, password, ops code or settings page in the demo path.

## Amendments binding on this gate

The contract (`v2-contract.md`) was amended after this file was written. These are the only exceptions to sections 1 and 2; a gate run reads them as allowed. Each is named once here and owned by its contract section.

- **I2, guest page body.** "One layout for both tenants" has one exception: the guest page body is `packet` (Carbon, DS 3.2) or `split` (Silico, SIL 3.2), chosen by tenant config. Why: the two specs name two different bodies. The shared parts (strip, header, score badge, evidence card, must-haves, action bar) still match, and the metrics script exempts only the body (`shape_exempt: guest-body`).
- **I3, chrome chips and role menu.** The top bar carries the specs' visible chips (security chip, `Pod Isolation Active`, the `Bench ERP` pill on Silico) and an avatar role menu (`Viewing as`). Why: the design system lists them as mandatory. The role menu is not a login; no password or code exists. The chips are `data-ds` literals, shown once.
- **I4, coming-soon nav.** Not-built nav items (`PeopleCore`, `VN-PaySync`, `TimeGrid`, `PerfCycle 360`, `ERP Webhooks`) stay in the nav and open `/soon/:key`: the item's name and one tag, `Coming soon`. Why: the specs name them. This overrules "no `/soon/*`" for nav only; there is still no settings surface. `/pool` (section O) is a normal route.
- **P2, second score chip.** A row may show a second chip `2nd {n}%` (test id `second-chip`) once a second check exists, plus the one flag `Scores differ`. Why: the owner asked for the second AI score to be visible on the list, not only in the pane. The first chip stays the only `band-chip`; the metrics script counts the second one apart.
- **P5, human reject.** `Reject…` (with a required one-line reason) is allowed on Shortlists. Why: a person closing out a finalist is an action, not a recommendation. The banned `reject\w*` pattern still applies to every other string, and `Rejected` reads only as a stage word.
- **J, ingest glyph.** Every row ends with an icon-only ingest glyph (`CV-INGEST-BADGE`, DS 6.3); the DS literal is its `aria-label`. Why: the design system requires it on every row, and the owner's four-part row (name, chip, tags, flag) predates it. It adds no visible words.
- **Send dialog, facts list (15 Dec).** The dialog's facts list (`ul.sm-facts`: `Position: n free`, a failed test, a keyword-only count) exists only when there is a fact, so the shape check leaves it out on both tenants (`shape_optional` in `tests/ux/screens.json`). The send-dialog screens open with the rows the app pre-ticks; the script ticks nothing itself, because a person locked by another pod cannot be ticked. Why: these follow the data, not the tenant.

## 3. Before merge to `main`

All of these, logged in `docs/ux/rounds.md` as before → after per round:

On Windows, run the gate as `scripts/ci-docker.sh` from Git Bash (Python checks on Linux in Docker, web and ux on the host; `--py-only`, `--web-only`, `--no-ux`).

1. **Metrics** (`scripts/ci-local.sh` runs it and fails on a miss): per-screen budgets from `tests/ux/screens.json` (ranked list: ≤ 30 words and ≤ 10 clickable elements above the list (9 plus the Bench chip on a bench-staffing tenant); row ≤ 10 words, ≤ 3 tags, ≤ 1 flag); 1 primary action per surface; 0 duplicate facts; 0 explainer sentences; Carbon and Silico page bodies the same DOM shape.
2. **Cold persona walks, screenshots only.** Run by the `persona-tester` agent (`.claude/agents/persona-tester.md`, a fresh Haiku) with the questions in [persona-quiz.md](persona-quiz.md). The walker never sees the contract or the code. Pass: each persona finishes its task and names the next click within 20 s per screen. CI cannot call a model, so the result is recorded in `docs/ux/rounds.md` and named in the merge commit.
   - Carbon recruiter, 1366x768: send the right 2 people to Risk.
   - Silico recruiter, 1440x900: share a blind shortlist for the pod.
   - Risk Committee and client VP: answer every candidate on the guest page.
   - First-time visitor: get through the demo with the guide, no help.
   - Recruiter with a new role: create a job from pasted text and rank the pool.
   - **Missing-work walk** (added 15 Dec after the owner found four absent features): the same walker gets the persona's whole working day as a task list (get the job from the HCM system, bring in CVs in bulk from outside, open the original file, compare both AI scores, send, chase, move to interview) and the screenshots, and answers for each task: done in the app / done outside the app / cannot tell. Any "outside the app" is a finding. The comprehension quiz alone cannot find a feature that is not there.
   - **Deletion test** (owner's rule, 15 Dec): for every visible string and chip, the walker answers "if this were removed, would I lose a fact or an action?". Every "no" is deleted. A label the walker had to guess in two rounds is renamed or removed, never kept because a spec names it; a spec literal that readers cannot use lives once, in the audit disclosure or the Inspector.
3. **Design critique** with the Impeccable rubric (`.agents/local/impeccable/.../reference/critique-rubric.md`) on both tenants: no axis below "good".
4. **Spec check** against `sources/` (design system mandatory items, no Pragmati chrome on Silico, no $ for Silico recruiters).
5. **Owner look**: screenshots of Home and the job page go to the owner before the merge.

## Why this file exists (15 Dec investigation)

- The pilot's UI quality came from merge-blocking checks: a cold screenshot read, a screen-check script, tight word limits, contract before code.
- The handover pack dropped them. `handover/lessons.md` said "too many process docs" and its Keep list named no UX check. No decision recorded the drop.
- The rebuild wrote personas and contracts 5 minutes after the first web build, fixed exact prose in the contract, and tests then asserted that prose.
- 31 of the rebuild's 140 commits touched `web/src`; no owner UX round ran before the verdict.

## Rules for reviewers

- Judge whether the persona can do the task, not whether the code matches the contract.
- Findings go back to builders as classes of problem, never as the walker's exact task text or test strings.
- A reviewer never fixes what it reviews. Fix, then a fresh reviewer.

## Rules for orchestrators

- Fan out builders only after section 1 passes and the shared kit (`web/src/core/components/KIT.md`, `/kit`) has had one critique.
- Mock and real API must both be walked once: the mock alone does not pass a flow.
- A handover that narrows scope must say which existing features stay reachable. Dropping a feature the pilot had (jobs list, new job, rank the pool) is a decision for `DECISIONS.md`, not a side effect.
