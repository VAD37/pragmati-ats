# Logs review: current telemetry against docs/ux/logs.md

Reviewed `core/ats_core/telemetry/events.py` and `registry.py` (commit dc7ac77), the emit call sites in `engine.py`, `app.py`, `views.py`, `outbox.py`, and `web/src/core/screens/Inspector.tsx`. The API builder fixes sections A and B; the web builder fixes section C. Templates use the placeholders and enum words from `docs/ux/logs.md` section 3.

## A. Cross-cutting defects (fix first)

| # | Where | Problem | Fix |
|---|---|---|---|
| A1 | `events._cv` | Uses `p["file"]` first. Fixture filenames are candidate names (`bui-thanh-tam-credit-officer-retail.pdf`), so names go to the projector and stdout | `_cv(p) = f"cv-{p['cv_id']}"`; drop `file` from event props (`engine.py` `base`) |
| A2 | `events._usd` | Strips trailing zeros: `$0.004`, `$0.0041` in one column | `f"${v:.4f}"`; `$0.00 (cached)` when `cached`; `$0.00 (no AI)` on fallback; budgets and caps `f"${v:.2f}"` |
| A3 | `emit()` cost | `cost = float(p.get("cost_usd") or 0)` stores 0 on every event; Inspector shows `$0.0000` on clicks | store `NULL` unless the event is in `COST = {ai.call, extraction.cached, list.filtered, run.finished, ai.fallback}`; add a `cached` bool to the row and the stdout line |
| A4 | `emit()` level | Only info/warn/guard; no `cost` | `COST` set → `cost`; `identity.hidden` → `guard`; `pod.lock_warned` → `warn`; `file.triaged` → `warn` unless `ingest == "complete"`; `run.finished` → `warn` if `failed`; `fault.set` with `fault=None` → `info` |
| A5 | `emit()` stdout | `ts` in UTC `Z`; field order starts with tenant | `ts` ISO with `+07:00`; order `ts, level, summary, cost_usd, cached, name, metric, tenant, actor, run_id, job_id, cv_id` |
| A6 | `describe()` actor | No sentence names who acted | pass the `actor` role into `describe()`; label `fde` → `FDE`, `recruiter` → `Recruiter`, `admin` → `Admin`, `hiring_manager` → tenant term, guest token → `Guest`, `system` → no actor word |
| A7 | `describe()` jobs | Prints the job id slug (`job cb-ccm`) | resolve `job_title` once per emit (or pass it in props), cut to 24 chars |
| A8 | `engine.ingest_cv` | On a cache hit emits `ai.call` (cache_hit) and `extraction.cached`: two lines for one fact | emit `ai.call` only on a real call; on a hit emit `extraction.cached` with `cost_usd: 0, cached: true, model` |
| A9 | `engine.ingest_cv` | `guardrail.shown` right after `pii.masked` / `cv.instruction_flagged` / `budget.held` doubles the line | keep the event (metric needs it), add `fold: true` to its props; Inspector hides folded lines and shows the guard icon on the parent |
| A10 | `cv.opened` | Emitted by `GET /api/cvs/{id}` and again by `EvidencePane.tsx` `fire('cv.opened')`: `override_rate` denominator doubles | keep the server emit, drop the UI `fire` |
| A11 | `registry.py` metric tags | `ai.call` → `cost_per_eval_cached` (the contract sums `ai.call` cost into cost per run); `run.started` → `cost_per_run` (feeds nothing); `budget.held` → `cost_per_run` | `ai.call` → `cost_per_run`; `run.started` → `None`; `budget.held` → `budget`; `extraction.cached` stays `cache_hit_rate`; `list.filtered` stays `cost_per_eval_cached` |
| A12 | `describe()` fallback | Six UI events have no template and render the raw dotted name | add the templates below |
| A13 | `error.shown`, `outbox.retry` | Raw exception text (`str(e)[:200]`) goes into the sentence | map to a plain cause (`the PDF is password-locked`, `no reply`, `already uploaded`); raw text stays in props as `detail` |

## B. Template replacements (exact event name → new template)

| Event | Current output | New template |
|---|---|---|
| `cvs.uploaded` | `6 CVs dropped on job cb-ccm` | `{actor} dropped {n} CVs on {job}` |
| `file.triaged` | `Read bui-thanh-tam-….pdf: complete` | `{cv} read: {pages} pages, {ingest words}` (add `pages` to props) |
| `run.started` | `Run 3 started on job cb-ccm` | `Run {run_id} started: {n} CVs for {job}` (add `n` = run total to props) |
| `run.finished` | `Run 3 finished: 6 CVs scored, 2 from cache, cost $0.021, 41.2 s` | `Run {run_id} done: {n} CVs, {cached} cached, {calls} AI calls, {usd}, {s} s`; with failures `Run {run_id} done, {failed} failed: {ok} of {n} CVs scored, {usd}, {s} s`. Note: `cvs` counts `ai_calls` rows, not CVs; take `n` from `runs.total` and add `ai_calls` = count where `screened_by='ai' AND NOT cache_hit` |
| `ai.call` | `AI read <filename> with claude-…: 3,210 in / 412 out tokens, $0.0041, 2.3 s` | `AI read {cv}: {tokens_in} tokens in, {tokens_out} out, {s} s`; prefix `Mock ` when `ATS_AI=mock`. Model goes to the expand |
| `extraction.cached` | `Reused stored facts for <filename>` | `{cv} scored from cache: no AI call` |
| `pii.masked` | `Masked 7 personal details in <filename> before the AI call` | `{cv}: hid {n} personal details before the AI call ({top 3 kinds, lower case})` |
| `cv.instruction_flagged` | `Flagged hidden instruction in <filename> (line p1.L14); scored normally` | `{cv}: hidden instruction at p.{page} · L{n} ignored; scored normally` |
| `guardrail.shown` | `Guardrail shown: pii` | folded when `fold`; else `{kind word} guard shown to {actor}` |
| `ai.fallback` | `AI not used for <filename> (ai_timeout); scored by keyword rules` | `{cv} scored by keyword rules: {reason words}` |
| `ai.off` | `AI switched off for this deployment: <reason>` | `{actor} paused AI on this site: {reason}` |
| `ai.on` | `AI switched back on for this deployment` | `{actor} turned AI back on` |
| `fault.set` | `Fault injection set to ai_timeout` / `… to none` | `{actor} injected a fault: {fault words}. New CVs use keyword rules` / `{actor} cleared the injected fault` |
| `budget.held` | `AI budget reached ($5.01 of $5.00); new CVs use keyword rules` | `AI budget used: ${spent:.2f} of ${cap:.2f}. New CVs use keyword rules` |
| `list.filtered` | `List re-sorted for 24 CVs from stored facts, cost $0.00` | `{actor} re-sorted {n} CVs from stored facts: no AI call` (cost column shows `$0.00 (cached)`) |
| `band.viewed` | `band.viewed` | `{actor} filtered to Band {band}: {n} CVs` (UI sends `band`, `n`) |
| `cv.opened` | `CV 12 opened` | `{actor} opened {cv} ({score} · {band})` (add `score`, `band` to props) |
| `reason.opened` | `reason.opened` | `{actor} read why {cv} scored {score} · {band}` |
| `span.opened` | `span.opened` | `{actor} checked the quote at p.{page} · L{n} in {cv}` (UI sends `line_id`) |
| `ai_input.opened` | `ai_input.opened` | `{actor} viewed the masked text the AI saw for {cv}` |
| `band.overridden` | `Band changed B to A for CV 12` | `{actor} moved {cv} from Band {from} to {to}: "{reason, 30 chars}"` (add `reason` to props in `app.py`) |
| `shortlist.added` | `3 CVs added to shortlist 5` | `{actor} shortlisted {n} CVs for {job}` |
| `identity.hidden` | `Identity hidden for the guest link` | `Identity hidden on the {job} shortlist: {n} details removed` (add `removed` total) |
| `guest.link_sent` | `Guest link created (blind, 72 h)` | `{actor} sent a {blind|named} guest link for {job} ({h} h), {t} after upload` (`t` = time since first `cvs.uploaded` for the job: the metric, shown live) |
| `guest.opened` | `Guest opened the shortlist` | `Guest opened the {job} shortlist ({blind|named})` |
| `guest.answered` | `Guest answered: Request Interview` | `Guest chose {action} for profile {ref}` |
| `link.revoked` | `Guest link 4 revoked` | `{actor} revoked the guest link for {job}` |
| `outbox.sent` | `Message 42 delivered` / `(already had it)` | `{port words} delivered: {what}`; duplicate `… (already had it, ignored)` |
| `outbox.retry` | `Message 42 not delivered (<exception>); attempt 2` | `{port words} failed: {plain cause}. Try {k} of {max}, next in {s} s`; dead `{port words} gave up after {k} tries: {plain cause}` |
| `pod.lock_warned` | `Candidate 7 is locked by another pod (soft)` | `cand-{id} is interviewing in another pod: {status} lock, check before booking` |
| `inspector.toggled` | `inspector.toggled` | `{actor} opened the Inspector` / `{actor} closed the Inspector` |
| `core.viewed` | `core.viewed` | `{actor} opened the shared-core panel: {pct}% core` |
| `demo.reset` | `Demo data reset` | `{actor} reset the demo data: {jobs} jobs reseeded` |
| `error.shown` | `Error: <exception text>` | `{where words} failed for {cv}: {plain cause}. Nothing else was lost` |

## C. Inspector (`web/src/core/screens/Inspector.tsx`, `types.ts`)

- `InspectorEvent.level` adds `'cost'`; icon per level (dot, coin, shield, triangle) with `aria-label`; lock tokens on `ai.off`, `budget.held`, dead outbox.
- Cost cell blank when `cost_usd` is null; `$0.00 (cached)` when `cached`; 4 decimals otherwise.
- Hide `fold` events; show the run roll-up and the cost header from `docs/ux/logs.md` section 4; merge repeated `list.filtered` within 10 s.
- Metric chip after the cost cell; raw JSON (name, props, actor, ids) only in the expand.
- Time hover shows ISO UTC.
