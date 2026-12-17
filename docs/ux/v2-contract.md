# UX v2 screen contract

Written 15 Dec 2026. Overrules `docs/ux/screens.md` and, where they conflict, `docs/ux/personas.md` (row content, see 0.3). The DS specs in `sources/` still win over this file.
Builders: what is written here in `code` goes on screen, word for word. Anything not listed for a screen is not on that screen. Do not add helper text.

## 0. Binding decisions

1. One layout. Page bodies are the same DOM for both tenants. Only the shell chrome, tokens, density and `{term}` words differ.
2. Every surface (page, drawer, modal) has exactly one primary button. Mark it `data-primary`. Everything else is secondary, an icon, or behind a disclosure.
3. Owner, 15 Dec: a candidate row shows a name, one percent chip, at most 3 tags and at most 1 flag. No reason line, no must-have dots, no second-model chip. Must-haves, quotes, reasons, second check and the AI view live only in the evidence pane.
4. No login, password, ops code, account or settings surface. No `/soon/*` routes or nav.
5. Routes: `/` Home, `/jobs/new`, `/jobs/:id`, `/shortlist`, `/g/:token`, `/core` (FDE). Inspector is a drawer (FDE).

## A. Voice

Pattern: a title (≤ 5 words), then bare facts as a list or a `·` line. No sentence explains the system, reassures, or instructs. A fact appears once per screen. Buttons are verb + object, ≤ 3 words. Toasts are ≤ 3 words, past tense (`Link copied`). No toast for a role change.

Before → after, from today's strings:
- `Possible manipulation found` / `Possible manipulation` / `1 thing was found in this CV. The system acted on it. A person decides what happens next.` → title `Possible manipulation found`, then `Found:`, then bullets such as `Hidden instruction to the screening AI · p.2 L13`.
- `Band A ticked by default (2). Change the ticks before sending.` → deleted. The button reads `Send to Risk (2)`.
- `Drop CVs here · PDF, DOCX, TXT · masked before any AI call` + source select + 2 buttons above the list → one `Add CVs` menu. Inside the drawer: `Drop PDF, DOCX or TXT`.
- `The ranked list did not load.` + `Nothing was lost.` → `List did not load` + button `Retry`.

Banned in visible text (metrics script, case-insensitive):
```
\b(the system|a person|will|you can|nothing was lost|please|by default|in order to|so that|so you)\b
\b(this (is|was|cv|page|link|deployment)|your (role|answer|ticks)|ask (them|the)|check the|use .+ to)\b
\b(recommend\w*|reject\w*|hire[sd]?)\b
[a-z]\. [A-Z]          two sentences in one string
[a-z]{3,}\.$           a UI string that ends in a full stop
```
Exempt: nodes marked `data-quote` (CV text, criteria text, names, job titles, guest reasons) and `data-ds` (DS literal strings listed in F).

Terms (`{key}` in this file; from SIL §2.4 and §3.1):

| Key | Carbon | Silico |
|---|---|---|
| `{jobs}` | Job Requisitions | Active Demands |
| `{new_job}` | New job | New demand |
| `{unit}` | Branch | Client Pod |
| `{person}` / `{people}` | Candidate / candidates | Engineer / engineers |
| `{send}` | Send to Risk | Send blind shortlist |
| `{links}` | Shortlists | Shortlists & Guest Links |
| `{board}` | VietJobs board | agency inbox |
| `{footer}` | Pragmati TalentFlow HCM | Silico Talent Platform |

Silico shows no `$` on any screen except inside the Inspector. Silico shows none of: Pragmati, TalentFlow, HCM, Job Requisition, Branch.

## B. Budgets

Words = visible words in the page body, not counting `data-quote` nodes. Clickable = any visible button, link, input, select or tab. "Above the list" = before the first data row.

| Screen | Words above the list | Clickables above the list | Row |
|---|---|---|---|
| Shell, recruiter | ≤ 16 | ≤ 6 | n/a |
| Home | ≤ 30 above `Needs you` | 1 (`{new_job}`) | job row ≤ 6 words, 0 flags |
| New job, each step | ≤ 25 | ≤ 6, plus criteria lines | criterion = 1 line |
| Job ranked list | ≤ 30 (was ~95) | ≤ 8 (was ~20) | ≤ 8 words, ≤ 3 tags, ≤ 1 flag |
| Evidence pane | ≤ 45 above must-haves | ≤ 5, + 2 in a finding block | item = 1 line |
| Send modal | ≤ 30 | ≤ 7 | n/a |
| Shortlists | ≤ 15 | ≤ 2 | ≤ 8 words |
| Guest | ≤ 40 after the strip | ≤ 3 in the bar | item = 1 line |
| Inspector | ≤ 30 above events | ≤ 6 | event ≤ 8 words |
| Shared core | ≤ 25 | 1 | n/a |

Every surface: 0 duplicate facts, 0 banned-pattern hits, exactly 1 `data-primary` (0 on Shortlists when nothing is unsent), no string over 8 words outside `data-quote` and `data-ds`. Carbon and Silico page bodies have the same DOM shape.

## C. Screens

Shared states, used everywhere unless a screen says otherwise:
- Loading: skeleton rows, no visible text (`aria-busy`, sr-only `Loading`).
- Error: `{Thing} did not load` + `Retry`.
- Empty: one title ≤ 4 words + the screen's primary button.

### C1. Shell, role switch, Guide (foundation agent)

Persona: all. Question: "Where am I, and who am I viewing as?"
- Carbon: left rail 220 px. Wordmark, then `{jobs}` → `/`, `{links}` → `/shortlist`. The four HCM modules are icon-only, muted, not clickable, name in `title`.
- Silico: 56 px top nav. `SILICO TALENT`, pod switcher (pod name + lock icon, `title="Pod Isolation Active"`), `{jobs}`, `{links}`. FDE can open `Shared core` from the role menu (demo) or toolbar (pilot).
- Top bar, right, in order: quota pill (Carbon, FDE only, `AI Quota: $4.20 / $25 (17%)`), security chip (Carbon `PII masked · RLS active`; Silico none, the lock icon covers it), `Guide`, `Viewing as` select (`Recruiter`, `FDE`), FDE only `Inspector`.
- Carbon breadcrumb: `TalentFlow ATS / {jobs} / {job title}`.
- Banner slot under the top bar: degraded states only (C12).
- First visit lands as `Recruiter`. Switching is instant, no prompt.

Guide card: 280 px, bottom right, shown on first visit, closed by `x`, reopened by `Guide`. Title `Guide`. Numbered step links (section D), a tick on visited steps. Nothing else.

Removed: avatar menu, ops code prompt and its 4 strings, role toast, `Unified Talent Pool`, `ERP Webhooks`, `Modules` heading, `Bench ERP (demo data)` pill (now a row in Inspector › Health), the long host line (now the chip's `title`), `Not part of this demo`.

### C2. Home `/` (J)

Persona: P-CR, P-SR. Question: "What needs me, and which job do I open?" 5-second read: four numbers, up to five lines with one button each, the jobs.
1. h1 `{jobs}`. Right: **`{new_job}`** (primary) → `/jobs/new`.
2. Stat strip, 4 tiles, big tabular number over a label: `Open`, `CVs`, `Flagged`, `Awaiting answer`. Values: job count, sum `cv_count`, sum `flagged_open`, sum `sent − answered`. A tile whose field is missing from the API is not rendered.
3. `Needs you`: up to 5 lines, each = job title + one secondary button (section E). No lines: `Nothing waiting`.
4. Jobs table. Columns `{jobs}` (title), `{unit}`, `CVs`, `Fit`. `Fit` is one 4-segment bar in the band colours, counts in `title` (`A 2 · B 3 · C 2 · D 2`). Row click → `/jobs/:id`. Newest first.

States: empty `No jobs yet` + `{new_job}`. Error `Jobs did not load` + `Retry`.
Removed: the redirect to one job. Roles: recruiter and FDE see the same page.

### C3. New job `/jobs/new` (J)

Persona: P-CR, P-SR. Stepper, not clickable: `1 Job text` · `2 Criteria` · `3 Rank CVs`. h1 `{new_job}`.

**Step 1.** Question: "What is the job?"
- `Start from`: two radio cards, title only: `Pasted text`, `An existing job`.
- Pasted text: textarea, label `Job text`. Primary **`Draft criteria`**, off under 40 characters.
- An existing job: select, label `Copy from`, listing jobs. Primary **`Copy criteria`**.
- `Cancel` (ghost) → `/`.
- Loading: button reads `Drafting`, spinner. Error: `Draft failed` + `Retry`.
- Call: `POST /api/jobs/draft {text}`. For a copy, use the criteria of the chosen job; if the client has none, send that job's title as `text`.

**Step 2.** Question: "Are these the right criteria?"
- `Title` input, `{unit}` input, both prefilled from the draft.
- One source tag: `AI draft`, `Keyword draft` (`source:'keywords'`) or `Copied from {title}` (`source:'similar'`).
- `Must-haves · {n}`: one compact editable line per criterion (text input, keyword icon with count, remove icon). The keyword icon opens that line's keyword chips. `+` icon adds a line; its keywords seed from its text.
- `Skills · {n}` and `Nice-to-haves · {n}`: chip inputs. `Years` number input.
- The criteria area scrolls; the footer with the buttons is sticky. No cap on lines. The draft aims for ≤ 8 must-haves; 15 must work.
- Primary **`Confirm criteria`** → `POST /api/jobs` → step 3. `Back` (ghost).
- Error 4xx: the server's message on the offending line, and `Fix {n} lines` beside the button.

**Step 3.** Question: "Rank the CVs we already hold?"
- h2 `{job title}` (`data-quote`). Primary **`Rank pool`** → `POST /api/jobs/{id}/score-pool`. `Skip` (ghost) → `/jobs/:id`.
- Running: a determinate bar + `{done} / {n} ranked`, polled from `GET /api/runs/{run_id}`, and a link `Open job`. On finish → `/jobs/:id`.
- Error: `Ranking stopped` + `Retry`. AI off: same screen; rows arrive with the `Keyword Match` chip.

Removed versus the pilot: template and HR-position cards, position select, upload step, all hint lines. Roles: recruiter and FDE.

### C4. Job ranked list `/jobs/:id` (L: RankedList, tiles)

Persona: P-CR (1366x768), P-SR (1440x900). Question: "Who do I send?" 5-second read: job title, names top-down with a percent, the send button with its count.
1. h1 `{job title}`. One facts line: `{unit name} · {n} CVs`.
2. Right: **`{send} ({n})`** (primary; `{send}` and disabled when n = 0) → Send modal. Then `Add CVs` (menu), `More` (menu).
3. Filter row: four band tabs `A {n}` `B {n}` `C {n}` `D {n}` (toggle; none active = all; the DS label in `title`), search input with placeholder `Name`, a status dot (`title` Carbon `Cached ($0.00)`, Silico `Instant Cached`).
4. Table head: `{person}`, `Score`, `Tags`. No tick-all box.
5. Row, one line, DS height (38 px Carbon, 44 px Silico): tick box, name, score chip, tags, flag. Row click opens the evidence pane (C6); the list shrinks to 60%.

Score chip: `96%` in the locked band colours. `title` and `aria-label`: `Band A · Strong Criteria Match`. No readable text: the chip reads `No text` in Band D colours, never `0%`. Degraded: C12.

Tags, max 3, in this order, each 1–2 words:
1. Years: `9 yrs`. Omit when unknown.
2. `Missing {n}`: only when must-haves are unmet. Nothing when all are met. Does not grow with the number of must-haves.
3. One tenant tag. Carbon: `Agency` or `Internal`; nothing for direct. Silico, first match: `Codility fail`, `Locked`, `Bench`. Full text in `title`.

Flag, max 1, first match: `Flagged` (manipulation, unreviewed) · `Partial Extraction` · `Duplicate` · `Band changed` · answer state (`Sent`, `Approved`, `Hold`, `Declined`; Silico `Interview`, `Hold`, `Pass`). All other flags show only in the pane.

Top Band A rows arrive ticked, as today. The count on the primary button is the only trace.

`Add CVs` menu: `Upload files` · `Pull from {board}` · `Load demo batch`. → C5.
`More` menu: `Weights` (popover: 4 sliders + `Reset`) · `Second check ({n} ticked)` · `Flagged only` · Silico `Bench only`.

Removed, and where it went:
- `A · Strong Criteria Match` text in rows → chip `title`; shown in full in the pane header.
- `Sonnet 78 · B`, `Disagrees`, `Not checked` chips → pane, `Second check`.
- Why column, must-have dots, `Open` button → pane; the row is the button.
- Meta line (`Criteria confirmed · A 2 · B 3…`) → band tabs. Criteria → pane must-haves.
- `Upload → shared shortlist: 412 s (target…)` → Inspector tile.
- Drop zone, source select, `Choose files`, `Load demo batch` → `Add CVs`.
- 4 sliders, `Cached ($0.00)` badge, `Include Bench Roll-Offs` chip → `More`, status dot.
- `Pull new applications…`, `Second check (2 CVs, about $0.00)` header buttons → menus.

States: empty `No CVs yet` + `Add CVs` shown as primary. No match: `No match` + `Clear`. Error: `List did not load` + `Retry`.
`Flagged only` (FlaggedPanel): the same rows, filtered; heading `Flagged · {n}`; link `All CVs`. Home's `Review {n} flagged` lands here with the first flagged CV open.
Roles: recruiter and FDE identical. A view-only session: primary disabled, `title="View only"`.

### C5. Add CVs drawer (L: UploadDrawer, KeywordConfirm)

`UploadDrawer.test` checks expanded archive counts, separate receipts for identical filenames, cancellation after a failed preview and an empty second import.

Persona: P-CR. Question: "Did my batch go in?" DS `ATS-AsyncBatchDrawer`, 480 px.
- Before a run (Upload files): `Drop PDF, DOCX or TXT`, select `Source` (`Direct`, `Agency`, `Internal`), primary **`Choose files`**.
- Running, in order: header `{run id} · {time}` + status pill (`Queued`, `Streaming`, `Completed`, `Partial Failure`); bar + `24 / 150 CVs parsed · ETA ~18s`; split line Carbon `128 Cached ($0.00) · 22 Fresh ($1.54 est.)`, Silico `128 cached · 22 fresh`; per-CV rows = file name + one status (`Parsed`, `Redacted`, `Scored`, `Parse Error — Manual Review`); footer `Safe to close`.
- Pull done: `{n} new · {f} flagged` + button `Show flagged` (only when f > 0). Nothing new: `No new applications`.
- Carbon only, projected fresh spend over $0.25: blocking modal, title `Score {n} new CVs?`, facts `Fresh {n}` · `Cached {n}` · `Projected $1.54` · `Quota left $158`, primary `Confirm Batch Spend`, `Cancel`.
- Error: `Upload stopped` + `Retry`.
- KeywordConfirm (sending while rows are keyword-only): title `Keyword scores only`, facts `{k} of {n} ranked by keyword rules` · `Band match vs reference: 63% (AI 83%)`, primary `Wait for AI`, secondary `Send anyway`.

Removed: `Results stream into the list. Safe to close or move on.`, `Lost contact with the batch…`, `Waiting for the first file`, the paused-batch confirm sentence.

### C6. Evidence pane (E: EvidencePane; L: IntegrityReport, SecondCheck)

Persona: P-CR, P-SR. Question: "Why this score, and can I trust it?" Right slide-over, 40% (DS §3.1). 5-second read: percent with its band label, what is missing, any finding.
1. Header: name. Icons: `More` (menu: `Change band`, `Erase candidate`), close.
2. Card header (AI accent frame): badge `96% · Strong Criteria Match` (the one place the label is spelled out), chip `PII Redacted Pre-Inference`, ingest badge `Parsed: 4/4 pages (11,420 chars)`. Silico adds the full pills: `Codility: 92/100 (PASS)`, `English: C1 Client-Ready`, lock badge, `Internal Bench · Rolling Off in 14d (26 Dec 2026)`, `Agency: {name} · Owned until {date}`.
3. Primary **`Add to shortlist`**; after: `On shortlist` with a tick, click again removes. Band C or D: an inline box `Why (20+ characters)` must be filled first. Silico hard lock: disabled.
4. Finding block, only when one exists. Title + facts, no body text:
   - `Possible manipulation found` / `Found:` / one bullet per finding, `{what} · {line ref}`; findings from the second check end `· second check`. Two secondary buttons: `Exclude`, `Clear`. After a decision they become one line: `Excluded · {role} · {time}` or `Cleared · {role} · {time}`.
   - `No readable text` / `Needs OCR or human read`.
   - `Partial Extraction: 1/4 pages (4,096 chars)` + `Re-Parse`.
   - Silico: `Soft-Locked · Interviewing in another delivery pod · Review window: 48h`.
   - Keyword-scored: `Keyword rules · AI paused`.
5. Tabs: `Evidence` · `AI view`.
6. Evidence tab:
   - `{met} of {total} must-haves` + one thin meter.
   - Unmet items first, under `Missing`. Each item is one line: mark, criterion text cut to one line (`data-quote`).
   - Met items: mark, criterion, one mono citation chip `p.1 · L2`. Chip click opens `AI view` at that line. Item click expands the quote.
   - Met items sit behind a disclosure `{met} met`, closed when total > 6, open otherwise. 15 must-haves = header, meter, unmet lines, one closed `9 met` line.
   - Then three one-line facts, each expandable to its citations: `Years 9 · 7 asked`, `Skills 8 of 9`, `Nice-to-haves 2 of 3`.
7. `AI view` tab: the masked CV lines with line refs, the cited line highlighted, one facts line `{n} details masked`.
8. Disclosures at the bottom, closed:
   - `Second check`: with a result, the header reads `Second check · 78% · B` and a `Disagrees` tag when it lands in another band or ≥ 15 points away; body = `Why:` bullets with citation chips. Without a result: button `Run second check`. Unavailable: `Not run · {cause}`.
   - `Audit` (FDE only): model version, prompt hash, citation id, cache status.
- `Change band`: select + `Why (20+ characters)` + `Save`.
- `Erase candidate` modal: title `Erase {name}?`, facts `Deleted: CV text, name, file, contact, in every job` · `Kept: scores and log` · `Cannot be undone`, danger `Erase`, `Cancel`. After: toast `Erased` and the receipt id.
- Second check confirm (from `More` on the list): title `Second check · {n} CVs`, facts `Model: {model}` · Carbon only `Cost: about {$}` · `{k} already checked`, primary `Run`, `Cancel`.

Removed: `Claim`, `Source Span`, `Missing signals` labels (the layout shows them); the score summary line (`53 · C · 2/5 must-haves…`); `No manipulation found`; the injection banner sentence and `What the system did` (both merged into the one finding block; the block event is in the Inspector); `Personal details hidden before the AI read it` ×2; `fitNote`; `bandDNote`; `-12 against the first pass`; the `$0.01` label.
States: loading skeleton. Error `Evidence did not load` + `Retry`. Roles: recruiter and FDE; `Audit` FDE only.

### C7. Send modal (E: ShortlistModal)

Persona: P-CR, P-SR. Question: "What exactly goes out?" DS `Guest-ReviewTokenModal`, 560 px.
1. Title `{send} · {n}`.
2. The n names on one line (`data-quote`).
3. `Expires`: `24h` `48h` `72h` (72h selected).
4. `Masked`: read-only ticked chips. Carbon: `Legal Name`, `National ID (CCCD)`, `Phone / Email`, `Compensation Band`, plus an optional box `Hide employers and links`. Silico, all locked: `Legal Name`, `Phone & Email`, `Header/Footer Text`, `PDF Metadata`, `GitHub / LinkedIn URLs`, `Employer Aliases`.
5. Facts, only when true: `{n} not second-checked` · `{alias}: Codility fail` · `{k} keyword-only`.
6. Primary **`Create link`**. `Cancel`.
7. After create: the URL field, primary **`Copy link`**, `Open as guest`, `Revoke Active Link`, and one line `Logged · {time}`. Silico adds the pill `Residual PII Scan: PASS ({n} tokens stripped)`. `Done` closes.

Blocked: title `Review {n} flagged first` + the names as links into the pane; no primary. Scan fail: `Residual PII Scan: FAIL` and no URL.
Removed: `No login needed. Every open is logged.`, `Hidden before the link exists`, `Blind profile · always on`, `Identity hidden`, the separate unchecked-send confirm, `viewerCantSend`.
Error: `Link not created` + `Retry`.

### C8. Shortlists `/shortlist` (E: ShortlistPage)

Persona: P-CR, P-SR. Question: "Who has answered?"
1. h1 `{links}`.
2. `Not sent · {n}` (only when people are ticked and unsent): names + **`{send} ({n})`** (primary).
3. `Sent`: one row per link: job title, `{n} sent`, `{k} answered`, `Expires 71h` or `Expired` / `Revoked`. Row click expands the answers, one line per person: alias + `Approved` / `Hold` / `Declined · {reason}` (Silico `Interview` / `Hold` / `Pass · {reason}`). Row icons: open as guest (when the token is known this session), revoke.
- A person held back by the privacy scan: tag `Held back`.

States: empty `No shortlists yet` + `Open {jobs}`. Removed: `Link issued. The URL was shown once…`, `Nobody shortlisted yet. Tick people on a ranked list.`

### C9. Guest `/g/:token` (G)

Personas: Carbon P-RC, "Why is each person here, and do I approve?" Silico P-VP, "Which engineers do I interview?" No rail, no nav, no link into the app. Same DOM for both.
1. Strip, 40 px, `data-ds`, from tenant config:
   - Carbon: `Read-Only Scoped Review · Expires in 71h 42m · Legal Name, CCCD & Compensation Masked per Decree 13`
   - Silico: `Scoped Read-Only Shortlist · Expires in 71h 18m · Candidate Identity & Contact Info Stripped Server-Side (Anti-Poaching & GDPR Compliant)`
2. Header: tenant wordmark only. One line: `Prepared for {audience} · {job title}`.
3. Left list, 320 px: one item per person = alias (`Candidate 1`, `Engineer #01`), score chip, answer tag once answered. Click selects.
4. Right canvas, for the selected person:
   - alias and role line; badge `87% · Strong Criteria Match`; Silico pills `Codility: 92/100 (PASS)`, `English: C1 Client-Ready`, `Available` or `Bench`.
   - `{met} of {total} must-haves` + meter. Unmet first under `Missing`. Each met item is one line: mark, criterion, the quote cut to one line (`data-quote`); click expands the full quote and its line ref. Met items collapse behind `{met} met` when total > 6.
   - `Years`, `Skills`, `Nice-to-haves`: one line each, as in C6.
   - Disclosure `Redacted CV`, closed, ingest badge on its header.
   - Keyword-scored shortlist: one line `{k} of {n} ranked by keyword rules`.
5. Sticky bar, 56 px. Left: `Guest link · {k} of {n} answered`. Right, three buttons:
   - Carbon: `Decline` (ghost), `Request Changes / Hold` (secondary), **`Approve Candidate`** (primary).
   - Silico: `Pass` (ghost), `Hold / Keep in Pool` (secondary), **`Request Interview`** (primary).
   - `Decline` / `Pass` open a one-line input, placeholder `Reason, one line`, then `Send`.
   - After an answer: the answer as a tag + `Change`; the next unanswered person is selected. All done: `All {n} answered`.
6. Footer: `{footer}`.

Never shown: see personas.md P-RC and P-VP. Silico: no `$`, no Pragmati word.
States: expired or revoked: title `Link expired`, fact `Sent by {sender}` when known. Save failed: `Answer not saved` + `Retry`. Empty: `No one on this shortlist`. Person held back: list item `Held back`, not selectable.
Removed: `Answering as guest · this shortlist only`, `All answered. The recruiter sees your answers.`, `Privacy check passed: no names…` (Silico keeps the scan pill in C7 only), `Hidden before sharing` heading, `This was already answered. Use Change your answer…`, `Missing: no quote in the CV supports this part.` (now the `Missing` group).

### C10. Inspector drawer (I)

Persona: P-FDE, with P-J watching. Question: "Is AI on, what did it cost, what just fired?" FDE only. 480 px, right.
1. Status line: `AI on · real calls`, `AI on · mock replies` or `AI off since 14:02 ICT · keyword rules`.
2. Three tiles: `Time to shortlist` `412 s` `target ≤ 15 min` · `Cost per run` `$0.031` `gate ≤ $0.12 · was $4.12` · `Cost per eval` `$0.0005` `target ≤ $0.08`. No data: `—`.
3. Tabs: `Events` · `Controls` · `Health`.
4. Events: chips `All` `Guards` `Cost` `Guest`. One line per event: time, event name (mono), ≤ 4 words of facts, the metric it feeds as a muted tag. Click shows the raw JSON. Empty: `No events yet`.
5. Controls:
   - Primary **`Turn AI off`** (or `Turn AI on`). Confirm: title `Turn AI off for {tenant}?`, facts `New CVs: keyword rules` · `Other tenants: unchanged`, input `Reason (logged)`, button `Turn AI off`.
   - `Faults`: `AI timeout` · `Low confidence` · `Provider limit` · `Clear`. Active: tag `Fault on: {name}`.
   - `Reset demo data` (danger). Confirm: title `Reset demo data?`, facts `Removed: uploads, links, overrides, jobs created live` · `Seed data reloaded`, danger `Reset`.
6. Health: `Cause`, `Since`, `CVs affected`, `Fallback share`, `Bench ERP · demo data` (Silico), degraded windows table, pending allowance request with `Approve` / `Decline`. Disclosures, closed: `More metrics` (saved this batch, cache hit rate, override rate, ROI estimate, budget), `Runbook` (text unchanged, exempt from A).

Removed: `Only the FDE role injects faults.`, `No events yet. Upload or re-sort to see them.`, both reset sentences, the event sentences, `This deployment scores new CVs…`.
Errors: `Events did not load` + `Retry`; a failed switch: toast `Switch failed`.

### C11. Shared core `/core` (I: CorePanel)

Persona: P-J through P-FDE. Question: "How much is shared?" On Carbon, judges open `/core` directly. Silico FDE navigation is described in C1.
1. h1 `Shared core`.
2. One big number `70.5%`, beside it `target 60–75%`.
3. One stacked bar: shared, Carbon, Silico, with a legend.
4. Table, one row per axis: `Axis`, `Shared`, `Carbon`, `Silico` (capability units).
5. Facts line: `shared-core.json · checked in CI`.
6. Disclosure `Lines of code`, closed.

Removed: `From shared-core.json, checked in CI.`, `Core is large because it is built once; adapters are thin mocks.`

### C12. Degraded and kill switch (foundation: DegradedBanner; rows L; pane E)

One banner in the shell slot, not dismissible while the state holds:
- Kill switch: `AI Scoring Paused — Deterministic Keyword Triage Active` (`data-ds`). FDE: one link `Turn AI on` → Inspector › Controls.
- Budget or provider limit: `AI budget reached — Keyword Triage Active`.
- Recovered (dismissible): `AI scoring is back · {k} keyword-only` + FDE button `Re-score with AI`; running `{done} / {k} re-scored`.
- Slow AI or one failed call: no banner.

Rows scored by rules: the percent chip is replaced by a muted slate chip `Keyword Match`, the keyword score in `title`. Such rows are never pre-ticked. Sending them → KeywordConfirm (C5). Pane → the `Keyword rules · AI paused` line (C6). Guest → one line (C9).
Removed: `1 of 5 CVs keyword-screened`, `Keyword scores only: nothing ticked. Check the quotes, then tick.`, the 30-word keyword tooltip, `Ask admin to re-score`, `Request more allowance` for recruiters (admin flow stays in Inspector › Health), `Turned off by…` (Health).

## D. Guide steps

Each step is a link. `{first}` = the first job from `GET /api/jobs`. `/jobs/:id` reads three query flags (L): `?cv=top` opens the top row's pane, `?send=1` opens the Send modal, `?flagged=1` sets `Flagged only`.

| # | Carbon | Silico | Target |
|---|---|---|---|
| 1 | Open a job | Open a demand | `/jobs/{first}` |
| 2 | Read one candidate's evidence | Read one engineer's evidence | `/jobs/{first}?cv=top` |
| 3 | Send to Risk | Send blind shortlist | `/jobs/{first}?send=1` |
| 4 | Answer as Risk | Answer as the client | `/shortlist` |
| 5 | Create a job from text | Create a demand from text | `/jobs/new` |

## E. Home "Needs you"

Input: `GET /api/jobs`. At most one line per job: the first rule that matches. Sort lines by rule number, then newest job. Show the first 5. Each line = job title + one button.

| # | Rule | Button | Goes to |
|---|---|---|---|
| 1 | `flagged_open > 0` | `Review {n} flagged` | `/jobs/:id?flagged=1` |
| 2 | `answered > 0` | `Read {n} answers` | `/shortlist`, that job's link open |
| 3 | `band_counts.A > 0` and no `sent` | `{send}` | `/jobs/:id` |
| 4 | `cv_count == 0` | `Rank the pool` | `/jobs/new?job={id}` (opens step 3) |

A job that is sent and waiting has no line. A missing optional field counts as 0.

## F. Spec compliance

| Mandatory item | Spec line relied on | Where in v2 |
|---|---|---|
| Band colours | DS §2.2, SIL §2.1 "Locked Semantic Tokens (Do Not Override)" | Score chip, band tabs, Fit bar |
| Band label text | DS §2.2 gives the label per band and no placement; the only placement is §5.3.3 "Header: Band A–D Confidence Badge (e.g. `0.82 · Strong Criteria Match`)" | Spelled out once, in the evidence card header (pane, guest). Row chip and tabs: `title` + `aria-label` |
| Reasons and provenance | DS §3.1 "List + Right Slide-Over Inspector (60% … candidate table / 40% `AI-EvidenceCard` + raw CV preview)"; §5.3.3 puts the "3-Part Provenance List" in the card anatomy; §4.3 lists no rationale column | Pane only (C6): claim, citation chip, `Missing` group |
| HITL justification | DS §5.3.3 "inline structured justification box (`minLength: 20 chars`)" | C6 step 3, `Change band` |
| Ingest badge, partial | DS §5.2 L3, §5.3.2 | Row flag `Partial Extraction`; pane badge + `Re-Parse` |
| Async batch drawer | DS §5.3.1 anatomy | C5, footer cut to `Safe to close` |
| Cached filter indicator | DS §4.2 "instant `Cached ($0.00)` indicator"; SIL §3.1 "quiet inline `Instant Cached` status dot" | Status dot with `title` (C4) |
| Cost modal over $0.25 | DS §5.2 L2; off for Silico per SIL §3.1 | C5, Carbon only |
| Quota pill | DS §3.1 "(Admin/TA Lead roles only)" | Top bar, Carbon, FDE only |
| Kill-switch banner and pills | DS §5.2 L1 | C12, DS literal |
| Guest strip, bar, actions | DS §3.2; SIL §3.2 | C9, literal strings |
| Guest token modal | DS §5.3.6; SIL §4.1 scrub strip | C7 |
| Silico row signals | SIL §4.2–4.5 | One tenant tag in the row (owner decision 0.3); full pills in the pane and guest |
| Shell | DS §3.1; SIL §3.1 "4 focused navigation links only" | C1; 2 live links, no dead ones |
| Terminology | SIL §2.4 | Term table (A) |
| Telemetry, guardrails, kill switch | Brief §4 "Live Instrumentation Proof", "Per-Tenant Operational Control" | C10 |
| Shared core 60–75% | Brief §4 | C11 |

Known gaps against the spec, accepted: language toggle `EN | VI` (not built); Carbon guest uses the SIL list-left layout with the CV in a disclosure, not DS §3.2 two columns (one-layout rule); the scope selector of DS §5.3.6 is implied by the tick count; `RLS Context Verified` chip and `Pod Isolation Active` text sit in `title` attributes.

## G. File ownership

Disjoint. Touch only your files; add strings to your own strings file.

| Group | Files | Sections |
|---|---|---|
| L | `RankedList`, `tiles`, `SecondCheck`, `FlaggedPanel`, `KeywordConfirm`, `UploadDrawer`, `IntegrityReport` | C4, C5, finding block and second check of C6, rows of C12 |
| E | `EvidencePane`, `ShortlistModal`, `ShortlistPage` | C6, C7, C8 |
| G | `Guest` | C9 |
| I | `Inspector`, `CorePanel` | C10, C11 |
| J | `Home`, `NewJob` and criteria review, `mock/index.ts` additions, `api.ts` / `types.ts` additions | C2, C3, D targets, E |
| Foundation | Shell, Guide, role switch, DegradedBanner, tokens, CSS, `components/ui.tsx` | C1, C12 banner, shared primitives (score chip, tag, flag, facts block, disclosure, meter) |

L renders `IntegrityReport` and `SecondCheck` as components that E mounts in the pane; their props stay as today. If a primitive is missing from `ui.tsx`, ask the foundation agent; do not fork one.

## H. Amendments after the cold read (15 Dec, binding; they overrule the sections above)

Three cold readers (Carbon recruiter, Silico recruiter, jury visitor) read sections C to E before any build. These fix what they got wrong or had to guess. Budgets change only where stated.

**H1. One selection idea: the shortlist.** A row tick, the pane button and the send count are the same state.
- C4 table head for the tick column: `Shortlist`. Pane primary stays `Add to shortlist` ⇄ `On shortlist`, and toggles the row's tick.
- C7: the names are removable chips (`x` on each). Removing one unticks the row.

**H2. Send says who and how.**
- C7 title: `{send} · {n}`. Primary: `Create review link`. After create: primary `Copy link`, then `Email link` (a `mailto:` with the link in the body), `Open as guest` (always a new tab), `Revoke Active Link`.
- C7 blocked state gets a primary: `Open flagged ({n})` → `/jobs/:id?flagged=1`.

**H3. Labels a first-time reader guessed wrong.**
- Band tabs: one leading label `Band`, then `A 2` `B 3` `C 2` `D 2`.
- Flagged is a tab, not a menu item: `Flagged {n}` after the band tabs, shown only when n > 0. `Flagged only` leaves the `More` menu. Clickables above the list: ≤ 9.
- Row tag: `Missing 2 must-haves` (was `Missing 2`). Row budget: ≤ 10 words.
- Row flag: `Possible manipulation` (was `Flagged`), the same words as the pane title.
- Status dot gets one visible word: `Cached`.
- Pane tab: `Masked CV` (was `AI view`). Disclosure: `Second AI check` (was `Second check`), also in the `More` menu and its confirm title.
- Home tiles: `Open jobs`, `CVs`, `Flagged`, `Awaiting answer`. Jobs table bar column head: `Bands A–D`, each segment shows its count.
- Home `Needs you` rule 4 button: `Rank pool` (same words as step 3).
- Shortlists: `Held back · privacy scan`.
- Role select options: `Recruiter`, `FDE · engineer view`.

**H4. Home says what the product is, once.** One facts line under the h1: `CVs ranked with evidence · PII masked before AI`. Home budget stays ≤ 30 words above `Needs you`.

**H5. Shortlists show answers without a click.** A sent row reads: job title, `{k} of {n} answered`, then answer tags with counts (`2 Approved`, `1 Hold`). Expanding still shows one line per person with the reason.

**H6. Add CVs has an end.** When a run completes, the drawer's primary is `View ranked list` (closes the drawer; the list is already updated).

**H7. New job step 1 has a sample.** Ghost button `Use sample` beside the `Job text` label fills the textarea from `GET /api/jobs/sample-jd` (`{title, unit, text}`).

**H8. Guide: 6 steps, ticked on completion, never a dead end.** Card title `Guide · 6 steps`.

| # | Carbon | Silico | Target | Ticks when |
|---|---|---|---|---|
| 1 | Open a job | Open a demand | `/jobs/{first}` | the list renders |
| 2 | Read one candidate's evidence | Read one engineer's evidence | `/jobs/{first}?cv=top` | a pane opens |
| 3 | Send to Risk | Send blind shortlist | `/jobs/{first}?send=1` | a link is created |
| 4 | Answer as Risk | Answer as the client | the newest guest link, new tab | an answer is saved |
| 5 | Create a job from text | Create a demand from text | `/jobs/new` | a job is created |
| 6 | See guardrails and cost | See guardrails and cost | switches to FDE, opens Inspector | Inspector opens |

- Step 4 is disabled with the tag `After step 3` until a link exists in this browser.
- Screens report completion through `guideDone(key)` from `components/Guide.tsx` (keys `open`, `evidence`, `send`, `answer`, `newjob`, `inspector`). E also stores the newest guest URL with `setGuideGuestUrl(url)`. L, E, G, J and I each call their own key.
- When tenant config carries a sibling deployment URL, the card ends with one link: `Open {other tenant}`.

**H9. Pre-ticked rows are visible.** The tick column head reads `Shortlist · {n}`. Ticked rows carry a brand-subtle tint. Locked, held, flagged and keyword-scored rows are never pre-ticked. The list is sorted by score, highest first; the `Score` head shows a down arrow.

**H10. Shortlists keep the link and the names.** Recruiter side only: an expanded person line reads `{alias} · {real name}` and the answer. A sent row has a `Copy link` icon whenever the URL is known in this browser, beside open-as-guest and revoke.

**H11. New job says what each step does.**
- Term `{job}`: Carbon `job`, Silico `demand`. Use it in `An existing {job}`, stepper `1 {Job} text`, label `{Job} text`.
- Step 2: `{unit}` is a select of the units already in `GET /api/jobs`, with free text allowed. Primary: `Create {job}` (was `Confirm criteria`).
- Step 3: primary `Rank pool ({n})` where n = CVs held. `Skip` lands on the job, whose empty state is title `No CVs ranked yet`, primary `Rank pool`, secondary `Add CVs`.

**H12. A disabled action shows its cause.** A disabled primary carries one tag beside it: Silico hard lock `Locked by another active delivery pod` (`data-ds`), view-only `View only`, step 1 `40+ characters`.

**H13. Home `Needs you` rule 3** opens `/jobs/:id?send=1`.

Known and left: the guest `Pass` button beside the DS pill `Codility: 92/100 (PASS)`; both strings are DS literals.

## I. Owner decision, 15 Dec 15:00: everything in the design system specs exists (binding; overrules C, F and the "accepted gaps")

The specs' items are all on screen. The voice rules still hold: a DS item appears as its DS literal string (`data-ds`), once, with no sentence around it.

**I1. Language toggle `EN | VI`** (DS §3.1, SIL §3.1), top bar, both tenants, kept in localStorage.
- Every strings file exports `en` and `vi` with the same keys. Builders write both for their own strings. Vietnamese uses full diacritics, sentence case, no uppercase words (DS §2.3), and may be 1.5× the English word budget.
- Tenant term words (`{jobs}`, `{unit}`, `{send}` …) have `vi` values in `strings/terms.ts`.
- CV text, criteria, names and server-written labels stay in their source language. DS literal strings stay in English in both languages.
- Budgets and metrics are measured in `EN`.

**I2. Guest page body follows each spec; everything else on it is shared.** Shared: strip, header, score badge, evidence card, must-haves list, action bar, states. The body layout comes from tenant config (`packet` or `split`), not from a second component.
- Carbon, DS §3.2 "Centered 2-Column Packet Body (max-width 1200px)": left column = redacted CV viewer + ingest badge; right column = evidence card + must-haves. One candidate at a time; a stepper above the columns: `Candidate 1 of 3`, previous and next icons, answer tag per candidate.
- Silico, SIL §3.2 "Split-Pane Client Evaluation Layout (max-width 1280px)": left rail 320 px = anonymised list with band badge, `Codility` pill, `English` tag, `Available` / `Bench`; right canvas = blind profile + evidence card + collapsible feedback card.
- The DOM-shape check exempts the guest body; the shared parts must still match.

**I3. Trust and context chips are visible, not hover text.**
- Evidence card header: `PII Redacted Pre-Inference` and `RLS Context Verified` (DS §5.3.3).
- Carbon top bar: security chip (DS literal `Vietnam Sovereign VPC · RLS Active`; the demo host is not a sovereign VPC, so the chip reads `Demo host · RLS Active` and the DS literal is its `title`), `EN | VI`, avatar with the role menu (`Viewing as`).
- Silico top bar: pod switcher `{pod} · Isolated RLS`, `Bench ERP · 142ms` pill (`title="demo data"`), `Pod Isolation Active` lock indicator, `EN | VI`, avatar with the role menu.
- Carbon list: `Cached ($0.00)` indicator in the filter row. Silico: `Instant Cached` dot with its label.
- Shell: breadcrumb in the top bar (Carbon), rail 220 px collapsing to 56 px icon-only when the pane opens under 1440 px wide, banner slot under the top bar.

**I4. Nav shows every item the specs name.** Not-built items stay in the nav and open one page: title = the item's name, one tag `Coming soon`. No other text.
- Carbon rail: `TalentFlow` group (`{jobs}`, `{links}`), then modules `PeopleCore`, `VN-PaySync`, `TimeGrid`, `PerfCycle 360` with icon and label.
- Silico top nav, 4 links: `Active Demands`, `Unified Talent Pool`, `Shortlists & Guest Links`, `ERP Webhooks`.
- Route: `/soon/:key`. This overrules 0.4 and 0.5 for nav only; there is still no login or settings surface.

**I5. Send modal has the scope selector** of DS §5.3.6, and every other part of that component's anatomy.

**I6. Still minimal by the owner's earlier decision:** the row shows the percent chip with the band label in `title` and `aria-label`; the label is spelled out in the pane and guest badge, and on the band tabs' `title`. Section J lists every remaining DS item and where it lives.

## J. Design system checklist (15 Dec, binding; overrules C, H, I where they differ)

Audit of DS §1–6.3 and SIL §1–5.3 against C+H+I. One line per item that still needs action. "DS wins" = spec anatomy beats an earlier contract cut; "owner wins" = spec gives an example, not a rule. Data: `fixtures/seed/*.json`, `web/src/mock/index.ts`, `web/src/core/types.ts`.

- [F] Full token set, DS §6.1 + SIL §5.1 (`--prg-band-{a..d}-{solid,text,bg,border}`, `--prg-info-*`, `--prg-lock-*`, `--prg-ai-*`, `--prg-z-*`, `--sil-topnav-*`, `--sil-bench|lock-soft|lock-hard|agency-*`) → `tokens.css` + `silico-theme.css` on `<html data-tenant>`; components use vars only (missing in contract)
- [F] Type DS §2.3 / SIL §2.3: `Inter`+`Be Vietnam Pro`, `JetBrains Mono` for citations/IDs/costs, Silico `Plus Jakarta Sans` h1 + guest header; scale `--prg-text-*`; line-height ≥ 1.45; zero `uppercase` anywhere (I1 says VI only: DS wins) (missing)
- [F] `tabular-nums` on every score, cost, count, latency, timestamp (DS §2.3, §6.3) → score chip, tiles, drawer counters, Inspector (missing)
- [F] Timestamp format `12 Dec 2026, 14:35 ICT`, ISO UTC `2026-12-12T07:35:18Z` in `title` (DS §2.5; hover is the spec's own placement) → one `fmtTime()` in `ui.tsx`, used for every `{time}` (missing)
- [F] Currency: USD `$0.08`; VND `125.000.000 ₫` formatter (DS §2.5) → `fmtVnd()`; used by Carbon `Position Budget` (J line below) (missing)
- [F] Density + radii, DS §2.4 / SIL §2.3: row 38/44, control 32/36, gutter 16/20, radius 4/6/8 vs 6/8/12; `9999px` only for dots and count chips → the score chip is a 4 px badge, not a pill (missing)
- [F] Flat elevation L0–L3, scrim `rgba(15, 23, 42, 0.45)`, zero blur; Silico card shadow allowed; motion ≤ `120ms ease-out`, no keyframes but spinner/progress → CSS (missing)
- [F] No sparkle icons, no gradients, no `backdrop-filter` (DS §1, §6.3) → lint in the metrics script (missing)
- [F] Buttons DS §4.1 Primary/Secondary/Ghost/Danger/Disabled, 32 px (28 px in rows), `13px/500`; inputs 32 px; focus ring `2px solid` brand, `1px` offset (§4.2) → `ui.tsx` (missing)
- [F] Filter chips DS §4.2: 26 px, muted fill; active = brand-subtle fill + brand border + brand text → band tabs, `Flagged`, Bench chip use `<FilterChip>` (missing)
- [F] Status badge DS §4.4: 22 px, `0 8px`, 4 px radius, `12px/600`, tinted bg + `1px` semantic border, never solid → score chip, tags, flags, pills (missing)
- [F] Banner DS §4.4: 40 px, leading icon, one line, optional audit/action link; lock colours for compliance, slate/amber for kill switch → `DegradedBanner` (missing)
- [F] Modal DS §4.4: 440 confirm / 560 form, 8 px; Escape closes except FinOps/compliance gates (`Confirm Batch Spend`, `Turn AI off`). Drawer: 480/640 px, sticky header + body + sticky footer (missing)
- [F] Toasts DS §4.4: bottom right, ≤ 3, 360 px, 6 px, 5 s; errors sticky with `x` → stack sits above the Guide card, never under it (missing)
- [F] Silico top nav SIL §3.1: 56 px `#18181B`, `#FAFAFA` text; Carbon bar 48 px, rail `#F1F5F9`, collapsed icons with an instant CSS tooltip, not `title` (DS §3.1) (missing)
- [F] `SIL-ErpSyncPill` top bar: healthy literal `Bench ERP Synced · 142ms · v2.1 Schema`; amber `ERP Maintenance Lock — 3 Events Queued (Auto-Retry 01:31 ICT)` (conflicts with I3 `Bench ERP · 142ms`: DS §4.6 wins; static demo data)
- [F] L1 payroll lock DS §5.2 / §5.1: banner `VN-PaySync 48h Payroll Lock Active`, lock colours, link `Risk-Committee ID logged` → Carbon when seed `flags.paysync_locked` (missing; Inspector fault turns it on)
- [F] `tenant-config.ts` SIL §5.2, every key: `tenantMode`, `shellLayout` (`left_rail`/`top_nav`), `density`, `showCoreHcmChrome`, `showRecruiterFinOpsPopups`, `terminology.*`, `adapters.*` → mock config uses DS names; gate on flags, never tenant id (missing)
- [F] Terms SIL §2.4 not yet in A: `{hiring_manager}` `Branch Hiring Manager`/`Client Engineering Lead`, `{approver_gate}` `Branch + Risk Committee`/`Delivery Pod Lead + Client Review`, `{internal}` `Internal Mobility Transfer`/`Internal Bench (Rolling Off)`, `{downstream}` `VN-PaySync Pre-Payroll Handoff`/`Bench-Allocation ERP Sync`, `{reviewer}` (`reviewerRole`) → `strings/terms.ts` (missing)
- [F] `footer_brand` SIL §2.4 → `{footer}` also in the app shell: rail foot (Carbon), page foot (Silico) (missing; guest only today)
- [F] AI framing DS §1/§2.1 for every probabilistic block outside the pane: `AI draft` source tag, `Second AI check` body → AI tint + border tokens (missing)
- [L] Virtualized table DS §4.3: `react-window`, ≤ 50 DOM rows; head 34 px sticky, muted fill, Title Case `12px/600`; `Score` right-aligned → RankedList (missing)
- [L] Open row = `#F0FDFA` + 3 px brand left inset (DS §4.3); ticked rows keep H9 tint only → two distinct states (missing)
- [L] `CV-INGEST-BADGE` on every row (DS §6.3) vs owner 0.3 → icon-only page glyph, slate/amber/crimson, DS literal in `aria-label`; partial still the flag (conflict with 0.3: both kept)
- [L] Kill switch DS §5.2 L1: chip literal `Keyword Match (BM25)` (C12 says `Keyword Match`: DS wins); band tabs and `Score` head muted while on (missing)
- [L] `FinOps-CostGuardPill` cached state `Cached Extraction · $0.00 LLM cost` (DS §5.3.4) → Weights popover footer after a re-sort, Carbon (missing)
- [L] Second AI check confirm: projected fresh spend > $0.25 → the same L2 modal and `Confirm Batch Spend` (DS §5.3.4 "any action"), Carbon only (missing)
- [L] Drawer DS §5.3.1: split literal `22 Fresh Inference ($1.54 est.)` (C5 `Fresh`: DS wins); `Queued`/`Streaming` pill in info tokens; brand determinate bar; per-CV list virtualized (fix)
- [L] Drawer footer DS §5.3.1 `Results stream incrementally via SSE; safe to close drawer or navigate away.` as `data-ds` (C5/F cut to `Safe to close`: DS wins, I allows `data-ds`)
- [L] `SIL-BenchSupplyTag` filter DS literal `Include Bench Roll-Offs [{n}]` as a filter chip after the band tabs, from `Ranked.bench_count` (conflicts with C4 `Bench only` in `More`: DS wins; ≤ 10 clickables)
- [L] `SIL-AgencyOwnershipPill` duplicate alert (SIL §4.5) → Add CVs per-CV row, violet inline banner `Duplicate · Agency-owned until {date}` (missing; fixture `DUP_AGENCY`, date static +180 d)
- [L] `SIL-QualitySignalStrip` caution (SIL §4.4): ticking a Codility-fail row shows amber inline banner `Codility: 41/100 (FAIL — 4d ago)` above the table (missing; fixture `CODILITY`)
- [L] Source select options use `{internal}` term (`Internal Mobility Transfer` / `Internal Bench (Rolling Off)`); row tag stays `Internal`/`Bench` (fix)
- [E] `AI-EvidenceCard` frame DS §5.3.3: white body, `1px solid #C7D2FE`, `3px solid` AI accent left border, `#EEF2FF` header band (C6 says "AI accent frame": spell it out)
- [E] Provenance scannable on open (DS §6.3): met items open by default at any count; `{met} met` can collapse them (conflicts with C6.6 "closed when total > 6": DS wins)
- [E] Ingest badge parse-error state, crimson `Extraction Failed — Open Raw PDF` for `ingest: failed|needs_ocr` (DS §5.3.2) (missing); pages/chars not in `Row`/`Evidence` → J adds `ingest_pages`, `ingest_chars` to mock
- [E] Audit footer labels as DS keys, mono: `embedding_model_version`, `prompt_hash`, `citation_span_id`, `sha256(cv_bytes)` (DS §5.3.3) (fix; only `model`, `cache_hit` exist, rest static)
- [E] HITL box DS §5.3.3 also on `Exclude` (a logged rejection); saved line shows role + `fmtTime` (missing for Exclude)
- [E] Pane primary + HITL box in the drawer's sticky footer (DS §4.4 drawer anatomy) (conflicts with C6.3 position: DS wins)
- [E] `SIL-CollisionBanner` (SIL §4.2): soft-lock line in the pane renders as an amber inline banner; C7 shows it too if a soft-locked person is ticked (missing)
- [E] `SIL-PodLockBadge` all four states: `Available`, `Soft-Locked`, `Hard-Locked` (`Offer Accepted in another delivery pod`), `Placed` (slate) (missing 2; J adds a hard-locked and a placed engineer to the Silico mock)
- [E] `SIL-BlindCVRedactor` (SIL §4.1): Silico pane `More` › `Blind CV` → 960 px drawer: masked lines with hits | editable blind summary; strip `Residual PII Scan: PASS ({n} tokens stripped)` + six chips; primary `Add to Client Guest Shortlist`, `Regenerate Blind PDF (Silico Template)` (missing; data `masked_lines`, `pii_counts`)
- [E] Scope selector DS §5.3.6 literals `Single Candidate Packet` / `Anonymized Shortlist` (I5 names no strings) (missing)
- [E] Send modal fact `To: {approver_gate}` (SIL §2.4 approver term) (missing)
- [E] Payroll lock DS §5.1 literal `VN-PaySync 48h Lock Active: Offer start date deferred to next cycle; Risk-Committee ID logged.` → C7 when `SendNotice.kind == 'sync_locked'`, `data-ds` (missing)
- [E] `Matrix-ApprovalGraph` (DS §5.3.5; Carbon, `adapters.matrixApprovalDag`) → Shortlists expanded sent row: `Recruiter`, then parallel bracket `Branch Manager` + `Operational Risk Committee`; node = role, actor, `Approved`/`Pending`/`SLA Escalated`, `48h`, `fmtTime` + 8-char `decision_hash`; > 48 h amber `Escalated — Auto-Reminder Sent` (missing; data: job `approvals` in carbon seed + guest answers, hash static)
- [G] Strip colours: Carbon `#FFFBEB`/`#FDE68A` (DS §3.2), Silico `#EFF6FF`/`#BFDBFE` (SIL §3.2) (missing; C9 gives only the text)
- [G] Sticky bar left = reviewer identity + scope (DS §3.2): `{reviewer} · {scope} · {k} of {n} answered` (fix C9 `Guest link · …`)
- [G] Carbon `Request Changes / Hold` and `Approve Candidate` are both "primary actions" in DS §3.2 vs rule 0.2 — OWNER CALL (default: rule 0.2, Approve primary)
- [G] HITL DS §5.3.3: `Approve Candidate` / `Request Interview` on Band C/D, and Carbon `Decline`, open `Why (20+ characters)` (mock `reason_min` already says 20 for Decline) (missing)
- [G] Silico list item `Engineer #01 — {role title}` (SIL §3.2), not the alias alone; English audio-sample link (SIL §4.4, optional) not built, no audio data (missing)
- [G] Silico `Pass` input placeholder `1-line tech reason` (SIL §3.2 `Pass (Log 1-Line Tech Reason)`) (fix)
- [G] Carbon packet: a citation chip click scrolls and highlights the left-column CV line (DS §5.3.3 "adjacent raw PDF viewer") (missing)
- [I] Quota meter for Silico (SIL §3.1 "visible exclusively in … FDE Inspector"): `AI Quota: $4.20 / $25 (17%)` pill in the Inspector header, both tenants (missing)
- [I] Quota warning state `AI Quota: 84% Used — Tier-1 Pre-Filter Active`, amber, when `budget.spent_usd / cap_usd ≥ 0.8`; same rule for the Carbon top-bar pill (F) (missing)
- [I] Health rows titled `{downstream}`: Carbon `VN-PaySync Pre-Payroll Handoff` (lock state), Silico `Bench-Allocation ERP Sync` with all three `SIL-ErpSyncPill` states (missing)
- [I] Slate note `Duplicate Event ID Acknowledged — No Double Allocation` (SIL §4.6) in the Bench ERP row's expansion; Faults add `Payroll lock` (Carbon), `ERP lock` (Silico) to demo L1 banner + amber pill (missing; static demo data)
- [I] `Placed` side effect (SIL §4.2): event `erp.placement_webhook` in Events when a placed engineer exists (static demo data)
- [J] Carbon step 2 `Position Budget` select, value `fmtVnd(salary_budget_vnd)` e.g. `1.450.000.000 ₫`; Silico suppressed (SIL §2.4; DS wins over C3 "removed")
- [J] Step 2 `{hiring_manager}` input, prefilled from the draft, feeds the approval graph actor (SIL §2.4) (missing)
- [J] Step 3 rank run uses the `ATS-AsyncBatchDrawer` strip: counter `{done} / {n} CVs parsed · ETA ~{s}s` + split line (DS §5.3.1) (fix C3 `{done} / {n} ranked`)
- [J] Mock additions for E/G/L lines above: `ingest_pages`, `ingest_chars`, one hard-locked + one placed Silico engineer, `owned_until`, `codility`, `english` tier, `decision_hash` (missing data)

Covered: locked band colours (C4, F); band labels and literals (I6); provenance claim/span/missing groups (C6); HITL box on C/D shortlist and `Change band` (C6); `Partial Extraction` + `Re-Parse` (C6, C4 flag); L2 cost modal anatomy, Carbon only (C5); recruiter FinOps silence on Silico (A, C5); kill-switch banner literal (C12); guest strips text, wordmark, 2 layouts, 40/56 px bars, Silico actions (C9, I2); token modal expiry, masks, copy, revoke, `Logged` (C7, H2); `Residual PII Scan` pill (C7); trust chips, `EN | VI`, avatar = `Viewing as`, pod switcher, `Pod Isolation Active`, breadcrumb, rail 220/56, banner slot (I1, I3); all nav items + `/soon/:key` (I4); quota pill FDE-only Carbon top bar (C1); 60/40 list + slide-over (C4, C6); Silico zero Pragmati words and no `$` (A); NDA-blind lock wording (C6); banned certainty copy (A regex); percent chip over the DS `0.82` example (owner wins: example, not rule).

## K. Impact statement amendments (15 Dec; they overrule C, H and I where they conflict)

**K1. Send delivers the link (E).** C7 adds `Send to`: one row per reviewer from tenant config, `{audience}` + email input, prefilled with the tenant's demo reviewer address, editable. Carbon rows `Branch Manager`, `Risk Committee`; Silico `Client lead`.
Primary `Send link` (was `Create review link`), off while a row's email is empty. After: one line per reviewer `{audience} · Sent · {time}` + icons copy, open as guest, revoke. `Email link` is removed. The sent line's `title` reads `demo mail adapter`; the Inspector shows `link.delivered`. — needs backend: `recipients` + `audience` on links, one link per recipient, mock mail port on the outbox
**K2. Decision log (E).** C8 expanded person: `{alias} · {real name}`, then one line per reviewer `{audience} · {answer} · {time}`, reason under it (`data-quote`). Tag `Decided` when every reviewer answered. — needs backend: answers per link with `audience`
**K3. Approval graph, Carbon (E).** C8 expanded row head: DS `Matrix-ApprovalGraph`, two nodes `Branch Manager`, `Risk Committee`, each `Pending` / `Approved` / `Hold` / `Declined`, built from K2. — backend exists once K2 lands
**K4. Position and payroll facts, Carbon (E, L).** C7 facts, only when true: `No free position` · `Payroll sync held · 48h`; else `Position: {n} free`. C4 facts line gains `Position: {n} free`. — backend exists for C7 (`notices`); C4 needs backend: `position` on `GET /api/jobs/{id}` (later)
**K5. Next step after an answer (E).** C8 person line with `Approved` or `Interview`: status tag (`Submitted`, `Interview`, `Offer accepted`, `Placed`) + one secondary button, the next step only: `Set interview` → `Offer accepted` → `Mark placed`. `Placed` shows `Sent to {Bench ERP | VN-PaySync}` or `Sync held`.
Home `Needs you` rule 2b: `Decided` and not placed → `Set next step` → `/shortlist`. — needs backend: submittal created at send; `submittal_id`, `status` on shortlist items. Route `POST /api/submittals/{sid}/status` exists
**K6. Drop on the job (L).** `/jobs/:id`, any state: files dropped anywhere open C5 already running, `Source` = `Direct`. Overlay while dragging: `Drop to add`. — backend exists
**K7. Bench tab, Silico (L).** Filter row: `Bench {n}` after the band tabs, shown when n > 0. Bench rows load with the list. `Bench only` leaves `More`. — backend exists (`include_bench=1`, `bench_count`)
**K8. New job, fewer presses (J).** Step 1: `Pasted text` preselected. Step 2 primary `Create and rank` (create, then `score-pool`, land on `/jobs/:id` with the bar in the facts line); secondary `Create only`. Step 3 is removed; stepper `1 {Job} text` · `2 Criteria`. — backend exists
**K9. Answers reach the recruiter (Foundation).** Nav item `{links}` carries a count chip of unread answers. No toast. — backend exists (`answered` on `GET /api/jobs`)
**K10. Contact (E).** C8 person line, after `Approved` or `Interview`: `Show contact` reveals email and phone, logged. — needs backend: `contact` on `GET /api/cvs/{id}`, writer roles (later)
**K11. Events (J-api).** Emit `job.created`, `link.delivered`, `decision.logged` (every reviewer answered), `submittal.moved`. Inspector tile `Time to shortlist` starts at `job.created` when no upload exists. — needs backend: four `emit` calls
**K12. No export, no print.** The review link is the packet; K2 is the log. — nothing to build

Source and reasoning for K: [v2-impact.md](v2-impact.md) (job walk per client, gaps, click counts). The owner's rule, 15 Dec: every piece of the recruiter's work exists inside the app, so nothing is copied to mail, Excel, Slack or the workbook; and the path stays short. Aha clicks, role arrives → link in the reviewer's hands → answer seen: Silico 8 + an outside tool → 6; Carbon 8 to 11 + outside tools → 6, both reviewers in one send.

K changes to earlier sections: H2's `Create review link`, `Copy link` primary and `Email link` are replaced by K1. H7, H11 step 3 and Guide step 5 follow K8 (two steps; `Use sample` stays). C4's `Bench only` and J's Bench chip are K7. Owner call from J, settled: the Carbon guest bar keeps one primary, `Approve Candidate`; `Request Changes / Hold` is secondary.

## L. Build order and cut list

Every builder works in this order and commits after each tier, so a late cut loses the tail, not the path.
- **P0, the Aha path, both tenants, EN:** the screen's elements in C as amended by H, I and K; states; the guide hooks; its DS literals.
- **P1:** every J line tagged with the builder's group; `vi` strings.
- **P2:** polish of rare states (parse error, 409 lock, scan fail), motion.
Cut order when time runs out, decided by the orchestrator only: K10 contact, K4 job-page position fact, `SIL-BlindCVRedactor` drawer, `Coming soon` pages beyond title and tag. Never cut: Home, new job, ranked list, evidence pane, send, shortlists with the decision log, guest, guide, Inspector, language toggle.

## M. Test ids and marks the gate reads (`tests/ux/metrics.py`; builders must set them)

- `data-testid`: `page-title` (h1), `list` (the main list or table), `row`, `band-chip` (exactly one per candidate row), `tag`, `flag`, `filters`, `needs-you`, `evidence` (the pane), `musthaves`, `musthave`, `guest-body`, `inspector`, `drawer`, `guide`, `role-switch`, `shell-nav`.
- `data-primary` on the one primary button of each surface. `data-surface` on every drawer and modal root (modals also carry `role="dialog"`).
- `data-quote` on text that comes from data (CV lines, criteria, names, job titles, guest reasons). `data-ds` on design-system literal strings. Both are exempt from word, duplicate and banned-pattern checks, so never put your own copy inside them.
- Budgets live in `tests/ux/screens.json`. A builder who needs a budget raised says so in the report; only the orchestrator edits that file.

## N. Screen files

The gate checks that every file under `web/src/core/screens/` is named here before it merges (contract before code).

| File | Contract |
|---|---|
| `Home` | C2, E, H4, K5, K9, S1 |
| `NewJob`, `newjob/StepText`, `newjob/StepCriteria`, `newjob/model` | C3, H7, H11, H12, K8 |
| `RankedList`, `FlaggedPanel`, `KeywordConfirm`, `UploadDrawer`, `IntegrityReport`, `SecondCheck` | C4, C5, C6 finding and second check, H1, H3, H6, H9, K6, K7, S2 |
| `RankedList.test`, `ListParts.test` | tests of the row above |
| `EvidencePane`, `ShortlistModal`, `ShortlistPage` | C6, C7, C8, H5, H10, I5, K1–K5, S1, S2, S4, T |
| `shortlist/LinkSecurity` | R1, R2 |
| `shortlist/HireSteps` | T1–T3 |
| `Guest`, `guest/parts` | C9, I2, I3, K2 |
| `Inspector`, `inspector/EventsTab`, `inspector/ControlsTab`, `inspector/HealthTab`, `inspector/eventFacts`, `inspector/inspector.test` | C10, K11 |
| `CorePanel` | C11 |
| `Soon` | I4 (`Coming soon` for nav items not built) |
| `Kit` | dev-only reference of the kit, not gated |
| `Pool`, `Pool.test` | O, S2, S3 |
| `RankedList.window.test`, `listSecond` | C4, P2 |
| `evidence/OriginalFile` | P1 |
| `newjob/ImportDrawer` | P3 |
| `mail/EmailView`, `mail/EmailView.test` | Q |
| `JobRoute` | W2 (unknown job: not-found state with a link to Jobs) |
| `Handoffs`, `Handoffs.test` | U |

## O. Talent pool (owner feedback, 15 Dec 16:10)

Owner: "Silico missing massive mock pods to show real shared CV database" and "where is module to show what exist?". The nav item `Unified Talent Pool` (Silico `nav_2`) stops being `Coming soon`.

- Persona: P-SR. Question in five seconds: how many engineers exist, how many are free, is this person already taken in another pod.
- Route `/pool`. h1 = the nav label. Facts line `{n} engineers · {n} pods`. No primary button: the page reads.
- Tiles, each a filter: `Available`, `Soft-locked`, `Hard-locked`, `Placed`, `Bench`.
- Filters: pod chips with counts (`All pods` first), search by role or skill.
- Row, same grid as the ranked list: ref · role · `{n} yrs` · ≤ 3 skill tags · ≤ 1 lock flag (`Soft lock · {pod}`, `Hard lock`, `Placed`) · where ranked, as ≤ 3 percent chips with the demand and pod in the title. ≤ 10 words.
- Row opens a slide-over: facts, every demand the person was ranked for (demand, pod, percent), lock with pod and time, agency ownership. Titles and facts only.
- A pod-scoped role never sees another pod's client or demand: the lock shows without the pod name.
- Lock rules across pods (backend, `docs/silico-locks.md`): a soft lock warns; a hard lock or placement blocks new sends in other pods, and on links already sent the guest sees a withdrawn placeholder and cannot answer for that person.
- Data: `GET /api/pool` (`docs/ux/v2-api.md`, Talent pool).
- Budgets: ≤ 30 words and ≤ 14 clickables above the list (5 tiles, up to 7 pod chips, search), 0 primaries.

## P. Work the recruiter had to leave the app for (owner feedback, 15 Dec 16:50)

Owner: "why can't I preview the original pdf", "why is the second AI check a filter/button", "why is the secondary AI score hidden far away", "where is the module to import a job from PeopleCore", "where is the massive external import CV workflow", "what is PII masked, why is it listed everywhere", "if this text is removed, does the website stay the same?". P overrules earlier sections where they differ.

1. **Original file.** Evidence pane tabs: `Evidence`, `CV text`, `Original`. `Original` shows the file as received (PDF in a frame, text as a page) and `Open in new tab`. Internal roles only; never a guest link. No tab when no file is stored.
2. **Second AI score.** The Score cell shows the first score chip, then `2nd {n}%` in band colours when a second check exists; a spinner while it runs. When the bands differ the row's one flag reads `Scores differ`. Started by `Run second check (n)` beside the send button when rows are ticked. No `More` menu: weights open from the `Score` header. The evidence header shows both scores side by side.
3. **Import a job.** New job step 1: `Import from {source}` (name from tenant config) opens a drawer of open requisitions or demands: title · unit · `{n} open` · budget. One import per ref; an imported row reads `Imported` and links to its job. The job shows `{source} · {ref}` on the jobs list and its header. A budget on the requisition prefills `Position Budget`.
4. **Import CVs.** One button `Import CVs` on the job page opens one drawer: drop files or a `.zip`; then sources as rows (label · `{n} waiting` · `Import`); then `Recent imports` (source · time · status · scored · failed · duplicates · no text · needs review). Recruiter question: which files need another upload? `View files` reopens the receipt with failed filenames, repeated-name ordinals and separate no-text results. After a lost upload response, check Recent imports before submitting again. Keep one primary action per drawer, status ≤ 6 words, buttons ≤ 3 words.
5. **Chase and audit.** Shortlists: `Remind` on a link still owed an answer, then `Reminded {time}`; `Export` menu (`CSV`, `Print`) on an open shortlist; `Reject…` with a required one-line reason; the last step reads `Mark placed → {downstream}`. `Expires` shows once per shortlist.
6. **Deletion test.** A string stays only if removing it loses a fact or an action. Removed: the Home slogans, privacy and trust chips on the list, evidence header and guest page, `Cached` cost labels for non-engineer roles, `Scope` rows, repeated counts. Privacy facts: at most one per screen, in plain words, where the recruiter decides (`Hidden from reviewer: …` in the send modal). Design-system literals for them live in the evidence pane's audit block (FDE role) and the Inspector, each with a plain title.
7. **Plain tags.** `Needs review` (was `Flagged`), `Partly read`, `Agency-owned`, `Keyword match`, column `Fit`. The design-system literal is the tag's title.

## Q. Review email (teacher review, 15 Dec: "email template with shortlink, JD context", manager and Risk Committee workflows)

Carbon's Branch Manager and Risk Committee have no ATS seat and approve from Outlook; Silico's client lead the same from any mail client. The email is the product they see first. Q overrules C7, C8 and C9 where they differ.

**Q0. The email (not a screen; the tenant writes it).** Words in tenant config `review_mail`, one template per audience, one code path (`core/ats_core/mailtpl.py`). Order: greeting `{audience},` · lead · what this audience decides · `Answer by {time} · Link expires {time}` · button `Open shortlist` · job block (role · years, ref, must-haves) · one line per person (alias on a blind link, name on a named link · score · `must-haves k of n` · ≤ 1 flag · `Open`) · checks (Risk Committee) · `Opening a link records nothing…` · sender · footer. Full sentences allowed, no filler. Silico: Silico brand, no Pragmati word, blind only. A link only opens the guest page; nothing is recorded by a GET.

**Q1. Send modal (C7): `Preview email`.** Persona P-CR, P-SR. Question: "What will the reviewer get?"
- One secondary button `Preview email` (icon `eye`) on the `Send to` head, beside `Edit`. It toggles an inline panel inside the modal, never a second modal.
- Panel: one tab per recipient (`{audience}`) when there are two or more; `Subject` + the subject (`data-quote`); the email in a frame. Links in a preview are inert (no link exists yet).
- Closed is the default. Budget unchanged with the panel closed: ≤ 30 words, ≤ 7 clickables.

**Q2. Shortlists (C8): `View email`.** Persona P-CR, P-SR. Question: "What did this reviewer get, and did it arrive?"
- Each reviewer line in an open row gets one secondary button `View email` (icon `eye`). Nothing else changes on the row.
- It opens a drawer (640): title `Email · {audience}`; one facts line: delivery word (`Sent` / `Queued` / `Failed`) · time; `Link not stored here` when this browser does not hold the reviewer's link. Then the subject (`data-quote`) and the email in a frame.
- Buttons in the email open the guest page in a new tab while this browser holds the link from the send; otherwise they are inert and the key shows as `abc…`.
- Primary `Done` closes the drawer.

**Q3. Guest (C9): `?c={ref}`.** `/g/:token?c=Candidate%20%2303` opens with that person selected; an unknown or held ref falls back to the first unanswered person. No other change; the answer still needs the click on the bar.

Cold read of Q1–Q2 (15 Dec, three fresh readers: Carbon recruiter, Silico recruiter, jury): all three named both screens' job and the next click (`Preview email`, then `Send link`; `View email`, then `Remind`). Two of three read `Link hidden` as revoked or disabled: renamed `Link not stored here`.

## R. Link security (teacher review, 15 Dec evening; overrules C8, C9 and P5 where they differ)

Teacher: "secure link (not just password but real tokenized feature)" and "security issue". Carbon's CISO holds the renewal until he sees an isolated, audited reviewer link. Backend: `docs/ux/v2-api.md` "Link security". Persona P-CR (and P-J watching); question: "Is each reviewer link scoped, used, and still live?"

**R1. Shortlists, each reviewer link line** (`link-line`, existing). Unchanged facts first (audience, address, delivery, `Reminded`). Then one security line, `data-testid="link-sec"`:
- Live link: `Read-only · this shortlist · expires {time}`; `title` = `{Blind | Named} view · read, answer`. Dead link: the facts line above already reads `Revoked` or `Expired`, so the security line keeps only the use facts below (no fact twice).
- `Opened {n} · last {time}`, or `Not opened`. Add `· {k} refused` when attempts after revoke, expiry or out of scope exist (`title`: `Tries after revoke, expiry or out of scope`).
- Actions on the line: `Reissue` (secondary, small, icon `refresh`, `title` `New link mailed · old one revoked`) on the newest link of a reviewer with an address, live or dead. Revoke stays the trash icon that asks once. After `Reissue`: toast `Old link revoked`; the new line appears (old line reads `Revoked`); copy and open-as-guest work for the new link in this browser.
- `Expires` leaves the expanded head: each link carries its own expiry (a reissued link has a new one). Overrules P5 "`Expires` shows once per shortlist".
- Another builder's `View email` sits on the same line; the security line is its own element under the facts, so the two never share a node.

**R2. Shortlists, expanded head.** `Export` menu: `CSV`, `Link audit`, `Print`. `Link audit` downloads `link-audit-{id}.csv`. Error toast `Export failed`.

**R3. Guest page (C9).** No new element. The strip (`guest_strip`, both tenants) stays the one place for scope and expiry; its `title` gives the exact expiry (`fmtTime`). The page sets `noindex` and `no-referrer` meta tags (not visible).

Budgets: the Shortlists budget (≤ 15 words, ≤ 2 clickables above the list) is unchanged: Q adds nothing above the list. A link line is ≤ 14 words outside `data-quote`.
Cold read, 15 Dec (Haiku playing Carbon recruiter, Silico recruiter, jury; element list only): all three read the security line right (scope, expiry, opens). Misses, fixed above before the build: `blocked` had no cause (now `refused` with the cause in `title`); none could tell that `Reissue` kills the old link (now the toast says `Old link revoked` and the button `title` says it). Not ours: `Open as guest` was guessed by two readers (C7/C8 wording).

## S. Multi-pod workflow and the finalist lock (teacher review, 15 Dec 20:00)

Teacher: "workflows of multipod" and "client mock data of shared engineer pool. One engineer get pick and candidate and finalist then they shouldnt be picked by other client. Engineer locked for hiring after interview approval." Q overrules earlier sections where they differ. One layout: the pod control and the lock chips exist only where the tenant has pods (config), never as a second layout. Backend rules: `docs/silico-locks.md`.

**S1. Pod control** (shell top bar, Silico; replaces the static pod name). Persona P-SR. Question: "Which pod am I working for?"
- One select, `aria-label` `Pod`, `data-testid="pod-switch"`.
- Recruiter and FDE: `All pods`, then each pod name. Filters Home (tiles, `Needs you`, jobs) and Shortlists to that pod's demands. Kept in this browser. A new demand made while a pod is picked lands in that pod.
- Role menu adds `Pod lead` (from tenant `role_labels`). As pod lead the select lists pod names only (no `All pods`): the pod led. The server then shows only that pod's demands, shortlists and links. No password.
- Shell budget unchanged (the select takes the static name's place).

**S2. One lock chip** for a person another pod holds. ≤ 3 words. Never the other pod, demand or client.
- Labels: `Locked · finalist` (another pod's client approved the interview), `Locked · offer`, `Placed`. On a tenant that locks only from the offer, a finalist elsewhere reads `Finalist elsewhere` and does not block.
- Ranked list (C4): the chip takes the tenant-tag slot. A blocking lock disables the row's tick box (`title` = the tenant lock message) and the row is never pre-ticked. Evidence pane: the primary is disabled with the H12 tag.
- Pool (O): the chip takes the flag slot, no pod name. Tiles read `Available`, `Finalist`, `Offer`, `Placed`, `Bench`.

**S3. Stage line** (Pool slide-over, under `Lock`). Heading `Stages`. One line per demand the viewer may see: demand title (`data-quote`), then the steps reached with times, `Submitted {time} · Finalist {time} · Offer {time} · Placed {time}`; an exit ends `Rejected` or `Withdrawn`. Another pod's hold is only the S2 chip. Nothing when no demand.

**S4. Shortlists** (C8, K5). Stage words `Submitted`, `Finalist`, `Offer accepted`, `Placed`. Next-step button `Mark finalist` (was `Set interview`). A move refused because another pod got there first: toast `Locked elsewhere`; the row reloads.

**S5. The path per pod, clicks only:** pod control → `New demand` → `Import from ERP` → `Create and rank` → tick → `Send blind shortlist` → the client answers on the guest link → `Mark finalist` (now locked for every other pod) → `Offer accepted` → `Mark placed → Bench ERP` → `Sent to Bench ERP`. `Reject…` on a finalist frees the engineer for every pod.

## U. Hand-offs `/handoffs` (teacher review, 15 Dec: "a full end to end workflow"; overrules 0.4 and I4 for these two nav items)

Today the chain stops at `Placed`: nothing visible happens in payroll or the ERP. The nav items `Payroll Handoff` (Carbon `nav_4`, a new rail item under Shortlists) and `ERP Webhooks` (Silico `nav_4`, was `/soon/sync`) open this one screen. Same layout both tenants; the system name comes from the adapter (`VN-PaySync`, `Bench ERP`), the title from `nav_4`. The other `Coming soon` items stay. Backend: `docs/ux/v2-api.md` "Hand-offs".

- Persona: P-CR and P-SR (recruiter after `Mark placed`), P-FDE (presenter showing held then sent). Question: "Did each placed person reach {system}?"
- h1 = `{nav_4}`. Facts line: `{system}` · `{n} sent` · `{k} held` · `{f} failed` (a count only when not 0). When the receiver is locked, one flag `{system} locked` (`title` `New hand-offs wait`).
- List, newest first, one row per placed person. Columns: `{person}` · `Job` · `Status` · `Position` · `Receipt` · `Updated`.
  - Row: name (`data-quote`; Silico `Engineer #NN`) · job title (`data-quote`) · state: tag `Sent` / `Queued` (icons `check` / `clock`), or the row's one flag `Held` / `Failed` (`title` = the receiver's last answer) · tag: position ref (`REQ-…`, `DMD-…` or the job id; `title` `Position in {source}`) · tag: the receiver's ref (`PS-0001`, `ERP-PL-0001`) when sent (`title` `Reference from {system}`) · time, `· {n} tries` when more than 1.
  - ≤ 12 words outside `data-quote`, ≤ 3 tags, ≤ 1 flag.
  - A failed row ends with `Retry` (icon `refresh`). The first failed row's `Retry` is the page's one primary; no failed row = no primary.
- `Retry` toast: `Sent` / `Still held` / `Retry failed`.
- Polls every 5 s (`poll()`), so a release in the Inspector shows `Sent` without a reload.
- Shortlists (C8): the row's sync tag (`Sent to {system}`, `Sync held`, `Sync queued`, `Sync failed`) links here.
- States: empty `No hand-offs yet` + primary link `Open shortlists`; error `Hand-offs did not load` + `Retry`.
- Silico: no money, no `Pragmati` (the payload's pay never reaches the ERP and never shows here).
- Budgets: ≤ 24 words and ≤ 2 clickables above the list; row as above; primary 0 or 1.
- Presenter path, Carbon: Inspector `Payroll lock` → Shortlists `Mark placed → VN-PaySync` → tag `Sync held` → `Payroll Handoff`: `Held` → Inspector clear → row `Sent · PS-0001`; the job shows `No free position`. Silico: Inspector `ERP lock` → `Mark placed → Bench ERP` → `ERP Webhooks`: `Held` → clear → `Sent · ERP-PL-0001`.

Cold read of U (15 Dec, one fresh Haiku playing Carbon recruiter, Silico recruiter and jury; element list only): all three named the screen's job (did each placed person reach payroll / the ERP) and the next click (`Retry` on a failed row). Guessed labels, fixed above before the build: `Ref` held two different refs (now two columns, `Position` and `Receipt`, each tag with a `title`); `Locked` did not say what (now `{system} locked`); `Held` gave no reason (the flag's `title` is the receiver's answer). Kept, because the tenant names them: the nav titles and system names.

## W. Guide step 3 and dead ends (tidy pass, 15 Dec; overrules D and C4 where they differ)

**W1. Guide step 3 opens the send dialog and sends nothing.** The step links to `/jobs/{first}?send=1`. On arrival the job page opens the Send dialog once the list has loaded and at least one person is pre-ticked. The dialog lists who would go. A link is created only by the user's own click on `Send link`; the step turns done only then (`guideDone('send')` in the dialog). Opening the step twice creates nothing. If nobody is pre-ticked the page stays on the list and the dialog does not open.

**W2. Unknown job id.** `/jobs/:id` where `GET /api/jobs/{id}` answers 404 (an id that never existed, or the other tenant's) shows one state in place of the list: `{Job} not found` (`{job_word}`, capitalised) and one link to Jobs (`nav_1`, to `/`). No retry button, no list skeleton. Test id `job-gone`.

**W3. One years figure.** The years in the role read the same on the row tag, the evidence line and the reviewer page: the scorer's relevant years (`{n} years {label} ({asked} asked)` in the score reason and the `years` part), shown with at most one decimal. The evidence line reads `{n} yrs · {asked} asked`; it no longer falls back to score points.

**W4. Words.** `Send to Risk` replaces `Send to Risk Committee` on Carbon. `Rank pool` replaces `Rank the CV pool`. Toasts: `Locked elsewhere`, `Reminded already`. The keyword confirm shows one fact (`Keyword only · {k} of {n}`); the hard-coded reference rates are gone.

## V. Speed (15 Dec night, after the live node hung on polled reads; `docs/perf.md`)

No word, chip, button or layout changes. What the user sees is the same screen, sooner.

**V1. Guide step links** (H8, `components/Guide.tsx`). Each step link has its target from the first paint: the first job id each role saw is kept in this browser with the rest of the guide state, and the jobs list only confirms it once per page load. A browser that never saw a job keeps today's `/` until the list answers.

**V2. Shortlists** (C8, S4, `ShortlistPage`). Each poll round reads the list, the open shortlist's detail, and another shortlist's detail only the first time or when its row in the list changed (an answer, a link, a count). Opening a row reads its detail at once. Row tags, counts and the `Not sent` card are unchanged.

**V3. Ranking the pool** (C4). The progress status stays `{done} / {n} ranked` (≤ 6 words) beside the CV count while the run moves; each round's list reload no longer re-scores the whole job, so the count moves at the scoring rate.

## T. Hire steps after the answers (teacher review, 15 Dec evening: "a full end to end workflow"; overrules C8, K5, S4 where they differ)

Teacher: "a full end to end workflow". Today `Interview`, `Offer accepted` and `Placed` are labels with no date, no amount, no rule. Backend: `docs/ux/v2-api.md` "Hire steps". One layout for both tenants; the offer field is config (`hire_steps.offer.field`): Carbon an amount, Silico a start date. Persona P-CR, P-SR. Question: "Who still owes an answer, and what is this person's next step?"

**T1. Shortlists, person line** (C8 expanded, `data-testid="person"`). One next thing per person, in this order:
- Someone still owes an answer: status `Waiting: {audience}` (`data-testid="waiting"`, ≤ 6 words; more than one: `Waiting: {a}, {b}`). No step button.
- A reviewer answered hold: on that decision line, secondary `Ask again` (icon `send`). It opens one inline row: input `Note for {audience}` (required, ≤ 200), `Send`, `Cancel`. After: toast `Asked again`; the decision line reads `Asked again` (pending tag) with the note under it (`data-quote`). `Reject…` stays on the person head.
- Every reviewer approved, stage `Submitted`: one inline step row (`data-testid="step"`): `datetime-local` (aria-label `Interview time`, prefilled next working day 09:00), input `Place or link` (optional), secondary `Set interview`. One click sets it. Overrules S4's `Mark finalist`; the stage word stays `Finalist`.
- Stage `Finalist`: step row: Carbon number input `Offer, VND/month` + date `Start date` (optional); Silico date `Start date` (prefilled +14 days). Secondary `Offer accepted`.
- Stage `Offer accepted`: `Mark placed → {downstream}` (unchanged).
- Toasts: `Interview set`, `Offer saved`, `Asked again`; refused: `Not approved yet`, `Above position budget`, `Locked elsewhere`.

**T2. Step facts** (one `ev-dots` line under the person head, `data-testid="step-facts"`, only the facts that exist): `Interview {time}` · `{place}` (`data-quote`) · Carbon `Offer {amount} VND/month` (roles that may see salary; others `Offer set`) · `Start {date}`. Silico never shows an amount or a currency.

**T3. Salary-edit freeze, Carbon** (stage `Offer accepted`, salary roles only). Icon button `Edit offer` (pencil) beside the amount: inline number input + `Save` + `Cancel`. A change after Risk approved: toast `Offer saved` and `Waiting: Risk Committee`; Risk's decision line reads `Offer changed` (pending tag, `title` = `Risk Committee approval reopened`); `Mark placed` is hidden until Risk approves again on the same link. No separate flag: the fact shows once.

**T4. Send modal, sent state** (C7 after send). One line under the sent lines: `Answers in` + link `{links}` to `/shortlist?job={id}` (opens that job's row). Nothing else changes.

Budgets: Shortlists unchanged above the list (≤ 15 words, ≤ 2 clickables): T adds nothing above the list. Per person: ≤ 1 step row, ≤ 3 clickables in it, status ≤ 6 words. Send modal sent state: +1 line, +1 link.
Cold read, 15 Dec (fresh Haiku as Carbon recruiter, Silico recruiter, jury; element list only): all three named the part's job and the next click at each stage (`Set interview` → `Offer accepted` → `Mark placed`) and the hold path (`Ask again`, note, `Send`). Miss fixed before build: `Over budget` read as "whose budget?" → `Above position budget`. Guessed labels not from T: `VN-PaySync`, `Bench ERP`, `Locked elsewhere` (S4 and K5 words).

## X. Decision states after pilot review

These amendments supersede conflicting labels in S and C. Existing budgets and tenant vocabulary apply.

- UploadDrawer, recruiter. Files or ZIP with a total size and count limit. File count is the number of documents inside. Cost preview distinguishes fresh, cached, manual and skipped items where enabled. One import action. Each file keeps its own progress even with repeated names. No work and retry are distinct.
- ShortlistModal and SecondCheck, recruiter. Remove from this list only after server confirmation. A failed check needs review. An unavailable check names affected profiles, offers Back or explicit confirmation, and never implies an AI pass. Distinct required reviewers use different addresses.
- ShortlistPage and EmailView, recruiter. The demo creates review links without sending real mail. Preview is inert. Each active recipient has a separately copyable subject and body with that recipient's current link. Expired and revoked links have no active copy action. Reissue replaces a link.
- ShortlistPage and HireSteps, pod lead. Booking a final interview reserves one engineer. Withdrawal closes that submission with a reason and releases its hold. A competing hold keeps its owner private. Other people can progress. The bank's pending reviewer stays visible after expiry.
- EvidencePane and RankedList, recruiter. Band change keeps its reason. A lower-band exception has a saved rationale. Unreadable material calls for manual review. A missing score has no numerical value.
- Guest and guest/parts, reviewer. A reopened decision returns to the unanswered queue. A withdrawn profile drops out of that queue. An unreadable document has no score or recruiter note.
- UploadDrawer history, recruiter. Recent imports show failed and manual counts. View files reopens the receipt by batch. Every unfinished file is identifiable.
- ShortlistPage, recruiter. Resuming a draft uses the last selection including removals. Superseded reviews keep the recorded outcome. Current actions belong to the latest review.

### Cold read corrections for X

- Home and RankedList. Job and person names open their records and look like links. Review names the flag count. Existing Home and ranked budgets stand.
- EvidencePane and SecondCheck. Compare scores opens the second check at its reasons. Original file labels the source. Keep seven actions above the list.
- ShortlistModal and ShortlistPage. Before link creation show that no email goes out. Review links use the creation time and review number to distinguish repeat requests for the same role. Keep the eight-word row budget.
- Shell, Guide, and session controls. In an authenticated pilot the verified person's role and pod are fixed. No demo impersonation, tour, or reset. Sign-in failure must not show demo data. The public demo retains the role menu and tour.
- Inspector, HealthTab, DegradedBanner, StepText, and NewJob. In pilot mode remove synthetic data actions and demo controls. Read-only operational facts remain available by role. Reviewers see their assigned packet. Staff see assigned addresses, manual delivery, expiry, preview and copy, with no impersonation link.
- Guest and EmailView. Two cold readers took the read-only heading to mean they could not decide. The guest strip names the expiry and the protected fields. The message discloses access logging and distinguishes opening a link from saving a decision. A pilot email must not promise accountless access.
- ShortlistModal and LinkActions. In the public guided walk, the reviewer's action is primary while their link is active and the answer step is unfinished. Done closes the receipt. No additional button. The authenticated version offers manual delivery only.

## Y. Second AI check beside shortlist actions (17 Dec)

- RankedList (P-CR at 1366×768, P-SR at 1440×900). Which CVs am I checking or sending? `Add CVs`, `Second AI check ({n})`, primary `Send to Risk ({n})` or `Send blind shortlist ({n})` by tenant, adjacent in the page header. Zero leaves both selection actions visible and disabled, with unnumbered labels. Both actions use the checked rows for this job, including the default checkboxes. Filters and search change only what is visible. The second check is available to its existing roles and tenant settings, subject to the configured batch limit. Existing send gates apply.
- EvidencePane (P-CR, P-SR). Why this score, and what did the second check say? `Second AI check` beside the first score opens confirmation for this CV in one click. `Check running` or `Not run · {cause}` appears in the same area. When a result exists, the first score and `2nd {n}%` sit together and `Compare scores` opens the cited reasons. The comparison starts with the point difference and up to three changed criteria. Each shows its first and second verdict and the available citations. The cited fit reason is shown once. A summary appears when it adds information. `Add to shortlist` remains the primary. A keyword-scored CV carries `Keyword Match`. Tenant-wide AI availability stays in the existing shell banner.
- SecondCheck confirmation (P-CR, P-SR). Which CVs am I authorizing? `Second AI check · {n} CVs`, where n is the number of names the preview can check. Model, `{k} already checked · skipped` when applicable, and estimated cost where enabled. In cache-only mode, names cover cache hits and the unavailable count covers the rest. Primary `Run` or `Confirm Batch Spend` at the existing threshold, and `Cancel`. With no checks to run, the heading has no count and `Done` closes the dialog. The launch uses the named CVs from the preview. The API retains authorization and launch controls.
- Existing budgets apply. RankedList ≤ 30 words and ≤ 10 controls above the rows, evidence ≤ 45 words and ≤ 7 controls above the criteria, one primary per surface. Use the existing teal or cobalt primary, slate neutrals, and indigo evidence frame with tenant typography. Counts align within the header controls. C4, C6, P2 and earlier labels yield to these states.
- Contract-only cold read passed with a Carbon recruiter, a Silico recruiter and a jury reader. All three found the two selection actions with the default checkboxes and the one-click candidate check.
