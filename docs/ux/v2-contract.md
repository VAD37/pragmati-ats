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
- Carbon: left rail 220 px. Wordmark, then `{jobs}` → `/`, `{links}` → `/shortlist`, FDE only `Shared core` → `/core`. The four HCM modules are icon-only, muted, not clickable, name in `title`.
- Silico: 56 px top nav. `SILICO TALENT`, pod switcher (pod name + lock icon, `title="Pod Isolation Active"`), `{jobs}`, `{links}`. FDE only: `Shared core`.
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
- h2 `{job title}` (`data-quote`). Primary **`Rank the CV pool`** → `POST /api/jobs/{id}/score-pool`. `Skip` (ghost) → `/jobs/:id`.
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

Persona: P-J through P-FDE. Question: "How much is shared?" FDE only.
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
- Home `Needs you` rule 4 button: `Rank the CV pool` (same words as step 3).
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
- Step 3: primary `Rank the CV pool ({n})` where n = CVs held. `Skip` lands on the job, whose empty state is title `No CVs ranked yet`, primary `Rank the CV pool`, secondary `Add CVs`.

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
