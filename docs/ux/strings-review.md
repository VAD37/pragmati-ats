# Strings review

Reviewed 14 Dec 2026 against [screens.md](screens.md), at `855469c`. Labels live in `web/src/core/strings.ts`, but most on-screen text is still inline in components; move every string below into `strings.ts` (or tenant terminology) as you fix it. Tenant-dependent labels read `ui.terminology` keys; add the keys to `tenants/*.yaml` (api builder) in the same change.

## A. `web/src/core/strings.ts`

| Key | Now | Replace with | Why |
|---|---|---|---|
| `shortlist`, `shortlistCount` | `Send shortlist (n)` | term `send_shortlist`: Carbon `Send to Risk Committee`, Silico `Send blind shortlist` + ` ({n})`; 0 ticked → disabled + hint `Tick people to send` | names the next step in the persona's own workflow |
| `demoBatch` | `Load demo batch` | keep text; render only for fde and admin | recruiters never see "demo" |
| `dropHint` | `Drop CVs here (PDF, DOCX, TXT). Each file is masked before any AI call.` | `Drop CVs here · PDF, DOCX, TXT · masked before any AI call` | budget, one line at 1366 |
| `openEvidence` / `closeEvidence` | `Close evidence` | `Close` | heading already says what closes |
| `saveBand` | `Save band` | `Save band change` | |
| `createLink` | `Create review link` | Carbon `Create review link`, Silico `Create client link` (term `create_link`) | |
| `confirmSpend` | `Confirm Batch Spend` | keep (DS §5.2) | |
| `inspector` | `FDE Inspector` | keep | |
| `tabRuns` | `Runs & cost` | delete (unused; tabs are `Events`, `Controls`) | |
| `killSwitch` | `Turn AI off` | keep, and use it in Inspector (now `Kill switch`) | |
| `noCvs` | `No CVs yet. Drop files above or load the demo batch.` | `No CVs on this job yet.` + button `Choose files` | one line + one action |
| `noMatch` | `Nobody matches these filters.` | keep + button `Clear filters` (not `Load demo batch`) | |
| `showRaw` / `hideRaw` | | keep; use only on an expanded Inspector line | |
| (new) | — | `addToShortlist: 'Add to shortlist'`, `onShortlist: 'On shortlist'`, `remove: 'Remove'`, `showList: 'Show ranked list'`, `sendAnswer: 'Send answer'`, `clearFault: 'Clear fault'` | |

## B. `web/src/core/util.ts`

| Now | Replace with | Why |
|---|---|---|
| `BAND_LABEL` = `Strong`, `Good`, `Partial`, `Low` | `Strong Criteria Match`, `Partial Match — Verify Gaps`, `Low Alignment — Hold`, `Manual Review Required` | DS §2.2 mandatory labels (G3). Biggest drift: Risk Committee reads "B · Good" as approval |
| `partLabel` | keep | |

## C. Shell (`components/Shell.tsx`)

| Now | Replace with | Why |
|---|---|---|
| topnav `term('nav_1','Jobs')` … `'Sync'` with no keys in silico.yaml → shows `Jobs`, `Talent Pool`, `Sync` | add `nav_1..nav_4` = `Active Demands`, `Unified Talent Pool`, `Shortlists & Guest Links`, `ERP Webhooks`; highlight Active Demands on `/jobs/*` | SIL §3.1 |
| crumb `{productName} / Job Requisitions` | `Job Requisitions / {job title}` after the wordmark | "where am I" |
| `term('job') + 's'` (gives `Pod Demand / Roles`) | term `job_plural` (`Job Requisitions`, `Active Demands`) | broken plural |
| `{downstream_sync} synced` (`VN-PaySync Pre-Payroll Handoff synced`, `Bench-Allocation ERP Sync synced`) | Carbon: nothing (banner only when locked). Silico: `Bench ERP Synced · {ms} ms` | noise for P-CR; doubled word |
| `Sovereign VPC · RLS Active` / `Isolation Active` | `Vietnam Sovereign VPC · RLS Active` / `Pod Isolation Active` | DS §3.1, SIL §3.1 |
| AI quota pill shown to Silico fde/admin in the top bar | Carbon fde/admin only; Silico never in the top bar (Inspector only) | G5 |
| rail `Shortlists & links` | `Shortlists & Review Links` | |
| rail `Shared core` for every role | fde and admin only | P-CR never needs it |
| rail HCM item tooltip `{m} (not part of this demo)` | `Not part of this demo` | |
| kill banner `… Active. Scores come from keyword rules only.` | `AI Scoring Paused — Deterministic Keyword Triage Active · since {HH:MM} ICT` + link `Turn AI on` (fde, admin) | DS text; second sentence repeats |
| budget banner `AI budget reached — new AI scoring is held. Cached results still work.` | `AI budget reached · New CVs use keyword rules · Cached results still work` | says what happens next |
| avatar `Signed in as role (demo sign-in)`, raw `branch_manager` | `Role` + title-case names (`Branch manager`) | G4 |

## D. Ranked list (`screens/RankedList.tsx`)

| Now | Replace with |
|---|---|
| subline `Unit: … · n CVs · criteria confirmed` | `{unit label}: {unit} · {n} CVs · Criteria confirmed · A {a} · B {b} · C {c} · D {d}` |
| no pre-selection; primary disabled on open | pre-tick Band A (rules in screens.md §1) + line `Band A ticked by default ({n}). Change the ticks before sending.` |
| `Include {bench} Roll-Offs` (gives `Include Internal Bench Roll-Offs`) | `Include Bench Roll-Offs ({n})` |
| columns `Band and score`, `Reason` | `Band · score`, `Why (from the CV)`; reason without leading `{score} · {band} ·` |
| `Showing the first 50 of n. Use filters to narrow.` | `Showing 50 of {n}. Filter to narrow.` |
| `DEMO_BATCH_FILES = 120` sent to `/estimate` | send the real file count from the API (screens.md O1) |
| cost modal body `This batch has not been scored before, …` | `{f} CVs are new, so the AI reads each once. Re-sorting afterwards costs $0.00.` |
| `Cached CVs` = `est.cold ? 0 : fresh` | value from the API |
| `Quota left this month` | `AI quota left this month` |
| error `The ranked list failed to load` | `The ranked list did not load. Nothing was lost.` |
| toast `Upload failed. Nothing was lost; try again.` | `Upload did not finish. Nothing was lost. Retry` |

## E. Row flags (`components/ui.tsx`)

| Now | Replace with |
|---|---|
| `Instruction flagged` | `Hidden instruction ignored` |
| `Needs OCR` (row) | `Needs OCR or human read` |
| `Assessment failed` | `Codility: FAIL` |
| `Locked: {message.slice(0,34)}` / `Pod lock` | `Soft-Locked · other pod` / `Hard-Locked · other pod` (full message in tooltip) |
| `Duplicate` | `Duplicate · {source}` |
| `IngestBadge` `Parsed: complete` | `Parsed: {p}/{p} pages` |
| `Keyword Match` | keep; add ` · AI timeout` / ` · AI unsure` / ` · AI off` when the row has `fallback_reason` |

## F. Batch drawer (`screens/UploadDrawer.tsx`)

| Now | Replace with |
|---|---|
| header `Batch {run_id}` | `Batch · {n} CVs` (no id) |
| `x / y CVs parsed` | `{done} / {total} CVs scored · ETA ~{s} s` |
| `{done} Cached or fresh · Run cost $` | Carbon `{c} Cached ($0.00) · {f} Fresh ({$})`; Silico `{c} cached · {f} new` |
| (missing) | guard line `{m} masked · {i} hidden instructions ignored · {k} keyword fallback · {o} need a person` |
| `Needs OCR or a person to read it.` | `Needs OCR or human read` |
| footer `Results appear in the list as they finish. Safe to close this drawer or navigate away.` | `Results stream into the list. Safe to close or move on.` |
| done state has only `Close` | primary `Show ranked list` |

## G. Evidence pane (`screens/EvidencePane.tsx`)

| Now | Replace with |
|---|---|
| `Why this band?` toggle hiding the reason | reason always visible under the band |
| (missing) | primary `Add to shortlist` / `On shortlist` + `Remove` |
| `Original {b}, changed by a person` | `Was {b}, changed by {role} · reason logged` |
| injection banner (2 sentences, 27 words) | `Hidden instruction on {p.1 · L3} was ignored. Scored on the CV text.` |
| (missing fallback line) | `Scored by keyword rules: {the AI timed out \| the AI was unsure \| AI is off}.` |
| `No quote found for this part, so it scored 0.` | `No quote in the CV for this part, so it scored 0.` |
| `Missing: nothing in the CV supports this part.` | keep |
| `Change the band (a person decides; logged)` | `Change band` |
| placeholder `Reason (at least 20 characters)` | `Why (at least 20 characters)` |
| AI tab counts `NAME:1  EMAIL:1` / `nothing masked` | `{n} lines sent · {k} details masked` then `Name 1 · Email 1 · Phone 2`; empty `Nothing personal found to mask.` |
| error `Extraction failed: the evidence could not be loaded` | `Evidence did not load. Nothing was lost.` |

## H. Shortlist modal and page

| Now | Replace with |
|---|---|
| title `Send n person/people for review` | Carbon `Send {n} candidates to Risk Committee`; Silico `Send {n} engineers to the client, blind` |
| `Held, not included by default: …` | `{name} is interviewing in another pod. Left off this link.` + `Include anyway` |
| (missing) | Codility block `{name} failed the coding assessment. Untick to leave off.` |
| `Hide identity (blind profiles)`, default on for both | Carbon `Also hide employers and profile links`, default off; Silico `Blind profile · always on` (no checkbox) |
| `Redaction preview (stripped on the server before the link exists)` | `Removed on the server before the link exists`; Silico adds `PDF metadata` |
| `Review link ready`; status `active`/`revoked` raw | `Link ready`; `Active` / `Expired` / `Revoked` |
| `Issued and logged. The reviewer needs no login.` | `No login needed. Logged.` |
| page h1 `Shortlist and guest links`; `People (n)`; `Revoke` | h1 = nav label; table with `Answer` column; `Revoke link` |
| page empty `… choose Shortlist.` (no such button) | `Nobody shortlisted yet. Tick people on a ranked list.` + `Open ranked list` |

## I. Guest page (`screens/Guest.tsx`)

| Now | Replace with |
|---|---|
| Silico header has no brand | wordmark `SILICO TALENT`, sub `Prepared for {Client Pod} · {n} engineers`; footer `Silico Talent Platform` |
| Carbon sub missing | `Prepared for Risk Committee · {unit} · {n} candidates`; footer `Pragmati TalentFlow HCM` |
| strip `Read-Only Scoped Review · … masked · identity stripped on the server` | tenant strings in screens.md §3a (term `guest_strip`) |
| 4 buttons from config (`Approve Candidate, Request Changes, Hold, Decline`; `Request Interview, Hold, Keep in Pool, Pass`) | 3: Carbon `Approve Candidate` · `Request Changes / Hold` · `Decline`; Silico `Request Interview` · `Hold / Keep in Pool` · `Pass` (fix `guestActions` in both yaml) |
| chip `PII Redacted Pre-Inference` | `Masked before AI` |
| `{n} identifying tokens masked in total.` | fold into `Removed on the server: …` line |
| reason dialog buttons `Back` / `Send` | `Back` / `Send answer` |
| bar `Reviewing as guest · scope: this shortlist only` | `Answering as guest · this shortlist only` → `{n}/{total} answered` → `All answered. The recruiter sees your answers.` |
| no auto-advance after an answer | open the next unanswered person |
| `Loading…` | `Loading the shortlist` |
| `This link has expired or was revoked.` + `Ask the sender for a new link.` | `This link has expired or was revoked. Ask the person who sent it for a new one.` |
| `Your answer was not saved. Nothing was lost; try again.` | `Your answer was not saved. Nothing was lost. Send again.` |

## J. Inspector (`screens/Inspector.tsx`)

| Now | Replace with |
|---|---|
| event row = raw `name` + `k=v` props (`JSON.stringify`) | logs.md line: `HH:MM:SS · level icon · summary · cost` + metric chip; raw only on expand |
| tiles only on `Controls` | status line + `Time to shortlist` + logs.md cost header at the top of `Events` |
| time tile `Math.round(s/60) min` (shows `0 min`) | `18 min 12 s`; `no data yet` when null |
| button `Kill switch` | `Turn AI off` |
| `AI scoring` sub `On` | status line `AI on · real calls` / `mock replies` / `AI off since HH:MM ICT` + `{productName} only` |
| `AI timeout`, `Low confidence`, `Clear` | `Inject AI timeout`, `Inject low confidence`, `Clear fault` |
| `Active: ai_timeout` | `Fault on: AI timeout · next new CVs fall back` |
| `Only the FDE role can inject faults.` | `Only the FDE role injects faults.` |
| ROI `hirepulse per year usd: $75,000` | `HirePulse $75,000 / year` · `Internal build $2,000 / month` |
| kill modal body `… for this tenant only. People are not rejected automatically.` | `This deployment scores new CVs by keyword rules. Others keep AI.` |

## K. Shared core (`screens/CorePanel.tsx`)

| Now | Replace with |
|---|---|
| `Total core: x%` badge | `{x}% core across 5 axes · target 60–75% · In range / Out of range` + `From shared-core.json, checked in CI.` |
| error `Manifest missing: …could not be read` | `The shared-core manifest did not load. Nothing was lost.` |

## L. App and Home

| Now | Replace with |
|---|---|
| `Loading…` (app, home) | `Loading` + skeleton |
| `No jobs yet.` | `No open {job_plural} for your role.` |
| `/soon/:key` `Not part of this demo.` | keep |

## Status (web UX builder, 14 Dec 2026)

Done: A (all keys; labels in `web/src/core/strings.ts`, tenant words from `ui.terminology`: `send_shortlist`, `create_link`, `shortlist_title`, `guest_strip`, `guest_prepared`, `job_plural`, `bench_chip`, `sync_pill`, `nav_1..4`, `isolation`), B, C, D, E, F, G, H, I, J, K, L, plus both `guestActions` lists and `reason_min` keys.

Done with a gap, waiting on the API:
- C Silico pill `Bench ERP Synced · {ms} ms`: pill shows without `{ms}`; needs a sync latency field.
- C kill banner `since HH:MM`: read from the latest `ai.off` event (fde/admin only); other roles see no time.
- D bench chip count: shown only while the chip is on (rows are absent otherwise); needs `bench_count` on `/ranked`.
- F guard line (`{m} masked · {i} hidden instructions ignored · {k} keyword fallback`) and cached/fresh counts: not on `/api/runs/{id}`; only `{o} need a person` and Carbon run cost show. ETA is measured in the browser.
- G `Hidden instruction on {span}`: span guessed from the masked lines; needs `injection_span` on the evidence. `changed by {role}`: needs the override role, so it reads `a person`.
- I guest `Prepared for {unit}`: needs `unit` on `/api/guest/{token}`; falls back to the tenant unit label. Codility and bench pills on guest items need `flags` per profile.
- J `Time to shortlist`/cost header read `/metrics` keys `cost_per_cv_cold_usd`, `cost_per_eval_blended_usd`, `cost_per_run_usd`, `budget`, `roi` (assumption flags shown as `Assumption`).

Not done: `cv.opened` is no longer sent from the UI (server emits it); the per-CV sub-lines of a run roll up show events, not `cv-12 · 78 · B · AI` summaries.
