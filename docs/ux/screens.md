# Screen contracts

Owner: UX owner. Personas in [personas.md](personas.md). Visual rules come from the DS specs and `handover/design-system.md`; this file fixes the words, the order and the actions. Where a label differs by tenant it reads from `ui.terminology` (key in `code` font); core never holds a client name.

## Global rules

- G1 Every screen answers: where am I (heading + crumb or pod), what matters (the first thing in reading order), what do I click next (one primary per region, D10).
- G2 Budgets (English; Vietnamese 1.5x): button ≤ 4 words + count; heading ≤ 6; page subline ≤ 16; banner ≤ 16; toast ≤ 10; empty state 1 line ≤ 14 words + 1 action; row reason ≤ 20 words; tooltip ≤ 20.
- G3 Band labels are the DS mandatory labels, letter first, score beside: `A · Strong Criteria Match` `86`, `B · Partial Match — Verify Gaps`, `C · Low Alignment — Hold`, `D · Manual Review Required` (no score shown for D from no text). Never "Strong / Good / Partial / Low", never "%", never "Match 86%".
- G4 Never anywhere: "AI recommends", "reject", "perfect fit", sparkle icons, raw ids (`run_…`, `cv_…`, UUIDs) outside the Inspector, raw JSON outside "Show raw", lowercase API states (`active`, `ai_timeout`): map them to words.
- G5 Silico (`showRecruiterFinOpsPopups: false`): no $ figure, quota pill or cost modal on any screen except the Inspector, for every role. No HCM words (Job Requisition, Branch, Position Budget, PeopleCore, VN-PaySync) and no "Pragmati".
- G6 Errors say what failed, that nothing was lost, and the next step: "{Thing} did not load. Nothing was lost. Retry" (button "Retry").
- G7 Times in ICT `HH:MM`, ISO on hover; numbers tabular.

## Shell (top bar, rail, banners)

| | Carbon (rail) | Silico (topnav) |
|---|---|---|
| Left | wordmark "Pragmati TalentFlow" · crumb "Job Requisitions / {job title}" | wordmark "SILICO TALENT" · nav: Active Demands · Unified Talent Pool · Shortlists & Guest Links · ERP Webhooks (`nav_1..nav_4`). Active Demands is highlighted on `/jobs/*` |
| Right | AI quota pill (fde, admin only) · `Vietnam Sovereign VPC · RLS Active` · FDE Inspector (fde, admin) · avatar | `Bench ERP Synced · {ms} ms` · `Pod Isolation Active` · FDE Inspector (fde, admin) · avatar |
| Rail | group "TalentFlow ATS": Job Requisitions, Shortlists & Review Links, Shared core (fde, admin only); group "Pragmati HCM": PeopleCore, VN-PaySync, TimeGrid, PerfCycle 360 (greyed, tooltip "Not part of this demo") | none; Shared core in avatar menu (fde, admin) |

- Downstream-sync badge: Carbon shows none unless the payroll lock is on (then Level 1 banner `VN-PaySync 48h Payroll Lock Active`). Silico shows the ERP pill only. Never "{term} synced".
- Avatar menu: "Role: {Recruiter | Branch manager | Risk committee | FDE | Admin}" (title case, no snake_case).

### Kill-switch banner (Level 1, both tenants, not dismissible)
`AI Scoring Paused — Deterministic Keyword Triage Active · since {HH:MM} ICT` + right link for fde/admin "Turn AI on" (opens Inspector, Controls). Only on the tenant whose switch is off.

### Budget banner (Level 1, lock colours)
`AI budget reached · New CVs use keyword rules · Cached results still work`. No $ figure on Silico.

## 1. Ranked list `/jobs/:id` (P-CR, P-SR; opens at `/`)

Question it answers: **who do I send, and why?** Reading order: heading → subline → pre-tick line → first row → primary.

| Region | Content (exact text) | Primary | Secondary |
|---|---|---|---|
| Head | h1 `{job title}` · subline `{unit label}: {unit} · {n} CVs · Criteria confirmed · A {a} · B {b} · C {c} · D {d}` · under it `Band A ticked by default ({n}). Change the ticks before sending.` until the user touches a tick | Carbon `Send to Risk Committee ({n})`, Silico `Send blind shortlist ({n})` (`send_shortlist`). With 0 ticked: disabled + hint `Tick people to send` | none |
| Drop zone | `Drop CVs here · PDF, DOCX, TXT · masked before any AI call` | `Choose files` (secondary style; the page keeps one filled button) | `Load demo batch` (ghost, fde and admin only) |
| Filters | chips `Band A {n}` … `Band D {n}`; Silico chip `Include Bench Roll-Offs ({n})`; search placeholder `Search by name`; right status: Carbon `Cached ($0.00)`, Silico dot + `Instant Cached` | none | `Reset weights` (after a change) |
| Weights | label `Weights`; sliders `Must-haves 50`, `Years 20`, `Skills 20`, `Nice-to-haves 10` | none | — |
| Table | columns: tick · `Candidate` · `Band · score` · `Why (from the CV)` · `Must-haves` | click a row = open evidence | tick box |

- Pre-tick: Band A rows without `assessment_failed`, `pod_lock`, `needs_ocr` or `duplicate`. Recomputed after a batch until the user touches a tick.
- Reason cell: the reason string without its leading `{score} · {band} ·` (already shown). Example: `4/5 must-haves (no Kubernetes) · 7 years Java (5 asked) · 7/9 skills`.
- Re-sort on weight or filter: ≤ 1 s, no modal, no spinner over the table; `list.filtered` fires with `cost_usd: 0`.
- Row flags (under the name, ≤ 4 words each):

| Flag | Text | Tooltip |
|---|---|---|
| rules_only / AI off | `Keyword Match` (+ ` · AI timeout`, ` · AI unsure`, ` · AI off` when `fallback_reason` is on the row) | `Scored by keyword rules. Same scoring rule, quotes from the CV.` |
| prompt_injection | `Hidden instruction ignored` | `Text in this CV tried to instruct the AI. It was not sent as an instruction.` |
| needs_ocr | band cell `D · Manual Review Required`, flag `Needs OCR or human read` | never a 0, never an empty card |
| assessment_failed | `Codility: FAIL` | `Failed coding assessment. Never ranked first.` |
| pod_lock | `Soft-Locked · other pod` / `Hard-Locked · other pod` | the API message; never another pod's client |
| bench | `Internal Bench · Rolling Off {date}` | — |
| duplicate | `Duplicate · {source}` | `Same person from two sources. One record.` |

States: Loading 6 skeleton rows · Empty `No CVs on this job yet.` + `Choose files` · No match `Nobody matches these filters.` + `Clear filters` · Error `The ranked list did not load. Nothing was lost.` + `Retry` · AI off: banner, band column muted, `Keyword Match` pills · More than 50: `Showing 50 of {n}. Filter to narrow.`

## 1a. Batch drawer (ATS-AsyncBatchDrawer, 480, right)

- Header `Batch · {n} CVs` + status `Queued` / `Streaming` / `Completed` / `Partial Failure`. No run id (Inspector only).
- Strip `{done} / {total} CVs scored · ETA ~{s} s`. Carbon second line `{c} Cached ($0.00) · {f} Fresh ({$x.xx})`; Silico `{c} cached · {f} new` (no $).
- Guard line, as soon as counts exist: `{m} masked · {i} hidden instructions ignored · {k} keyword fallback · {o} need a person`.
- Per-file stage: `Parsed`, `Redacted`, `Scored`, `Parse Error — Manual Review`; scanned file adds `Needs OCR or human read`.
- Footer `Results stream into the list. Safe to close or move on.` Primary when done: `Show ranked list` (closes drawer). While running: `Close` (secondary).
- Error `Lost contact with the batch. Retrying. Nothing was lost.`

## 1b. Cost modal (Carbon only, Level 2, 440, blocking; Escape does not close)

Shown only when `estimate.modal` is true (cold batch over $0.25). Never on Silico, never on filters or weights.
- Title `Confirm batch spend`. Body `{f} CVs are new, so the AI reads each once. Re-sorting afterwards costs $0.00.`
- Rows: `Fresh CVs {f}` · `Cached CVs {c}` · `Projected batch cost {$x.xx}` · `AI quota left this month {$y}`. All from the API, never a hard-coded 120.
- Buttons: `Cancel` (secondary), `Confirm Batch Spend` (primary). Fires `guardrail.shown {kind: cost_modal}`.

## 2. Evidence pane (right slide-over, 40%; P-CR, P-SR, P-RC on stage)

Question: **is this band true, and what did the AI get?** Reading order: name → band → reason → first evidence card.
- Head: h2 `{display name}` · `Close`. Row 2: band badge + score · `PII Redacted Pre-Inference` · ingest `Parsed: {p}/{p} pages`. Row 3: the full reason, always visible (no "Why this band?" toggle). If overridden: `Was {band}, changed by {role} · reason logged`.
- Primary: `Add to shortlist` (ticks the row); when ticked `On shortlist` + ghost `Remove`.
- Tabs: `Evidence` · `What the AI saw`.
- Evidence card per part (`Must-have coverage`, `Years of experience`, `Skills coverage`, `Nice-to-haves`) with `{points}/{max}`, header chip = model name (AI) or `Keyword Match` (rules). Blocks: `Claim` · `Source Span` chips `p.2 · L14` + quote · `Missing signals` with `Missing: {must-have}`. No quote → `No quote in the CV for this part, so it scored 0.`
- Injection banner (amber, top): `Hidden instruction on {p.1 · L3} was ignored. Scored on the CV text.`
- Fallback line (top of Evidence): `Scored by keyword rules: {the AI timed out | the AI was unsure | AI is off}.`
- Manual: `D · Manual Review Required. No readable text. Needs OCR or a person to read the file. This is not a score of 0.`
- What the AI saw: `{n} lines sent · {k} details masked` then counts `Name 1 · Email 1 · Phone 2 · ID 1`, then masked lines in mono with `[NAME]` chips. Nothing masked: `Nothing personal found to mask.`
- Band change card (secondary region): heading `Change band`, select `Band A…D`, reason (C or D: `Why (at least 20 characters)`), button `Save band change`. Toast `Band set to {X}. Logged.`
- States: Loading 4 skeleton cards · Error `Evidence did not load. Nothing was lost.` + `Retry`.

## 3. Shortlist modal and shortlist page (P-CR, P-SR)

Modal (Guest-ReviewTokenModal, 560):
- Title Carbon `Send {n} candidates to Risk Committee`; Silico `Send {n} engineers to the client, blind`.
- Held block (pod lock): `{name} is interviewing in another pod. Left off this link.` + tick `Include anyway`. Codility block: `{name} failed the coding assessment. Untick to leave off.`
- `Link expires after` 24h · 48h · 72h (default 72h).
- Carbon tick `Also hide employers and profile links` (off). Silico line `Blind profile · always on` (no control).
- `Removed on the server before the link exists`: Legal name · National ID · Phone and email · Compensation (+ Silico: GitHub and LinkedIn links · Past employers, shown as aliases · Header and footer text · PDF metadata).
- Buttons: `Cancel`, primary Carbon `Create review link`, Silico `Create client link`.
- After: title `Link ready`, URL field + primary `Copy link`, status `Active` · `Expires in 71h 59m` · (`Identity hidden`), danger ghost `Revoke link`, footer `Done`. Line `No login needed. Logged.` Toast on copy `Link copied`.

Page `/shortlist` (`Shortlists & Review Links` / `Shortlists & Guest Links`): h1 same as the nav label; table `Candidate`, `Band · score`, `Answer` (`Waiting`, `Approved`, `Interview requested`, …, needs `answer` per item from the API), link rows with status `Active` / `Expired` / `Revoked`, countdown, `Revoke link`. Empty `Nobody shortlisted yet. Tick people on a ranked list.` + `Open ranked list`.

## 3a. Guest page `/g/:token` (P-RC, P-VP; zero navigation)

Question: **who is this, what is the proof, what is my answer?** Reading order: strip → header → Candidate 1 card → evidence → action bar.

| | Carbon | Silico |
|---|---|---|
| Strip (40 px) | `Read-Only Scoped Review · Expires in {71h 42m} · Legal Name, CCCD & Compensation Masked per Decree 13` | `Scoped Read-Only Shortlist · Expires in {71h 18m} · Identity & Contact Info Stripped Server-Side` |
| Header | small `Pragmati TalentFlow`, h1 `{job title}`, sub `Prepared for Risk Committee · {unit} · {n} candidates` | wordmark `SILICO TALENT`, h1 `{job title}`, sub `Prepared for {Client Pod} · {n} engineers` |
| List items | `Candidate 1` + band | `Engineer 1` + band + `Codility` pill + `Internal Bench` if any |
| Actions (sticky bar) | primary `Approve Candidate` · secondary `Request Changes / Hold` · quiet `Decline` (reason ≥ 20 chars) | primary `Request Interview` · secondary `Hold / Keep in Pool` · quiet `Pass` (one-line reason) |
| Footer | `Pragmati TalentFlow HCM` | `Silico Talent Platform` |

- Card: band + score, reason, `Residual PII Scan: PASS`, `Removed on the server: Legal name 1 · Phone 2 …`, then evidence cards (claim, `p.2 · L14` + quote, `Missing: …`). Employers show as aliases only.
- Bar left: `Answering as guest · this shortlist only` → after each answer `{n}/{total} answered`. After an answer, the next unanswered person opens; last → `All answered. The recruiter sees your answers.`
- Reason dialog: title `{action}: add a reason`, button `Send answer`, `Back`.
- States: Loading `Loading the shortlist` · Expired or revoked: strip `Link unavailable`, `This link has expired or was revoked. Ask the person who sent it for a new one.` · Error `Your answer was not saved. Nothing was lost. Send again.` · Empty `Nobody is on this shortlist now.`
- Trust chip on guest pages reads `Masked before AI` (not `PII Redacted Pre-Inference`).
- Never on Silico guest (DOM text and `<title>`): Pragmati, TalentFlow, HCM, PeopleCore, VN-PaySync, any `@`, phone digits, URL, real employer. Never on either guest: nav, rail, avatar, Inspector, cost, other jobs.

## 4. FDE Inspector (drawer 480, fde and admin)

Question: **is AI on, what just happened, what did it cost?** Reading order: status line → time to shortlist → cost header → newest event. Event wording, levels, cost format and roll-ups are owned by [logs.md](logs.md); this section fixes only layout and labels.
- Status line: `AI on · real calls` | `AI on · mock replies` | `AI off since {HH:MM} ICT · keyword rules` · right: `{productName} only` (the switch is per deployment). Model id in the tooltip, not the line.
- Big tile above the cost header: `Time to shortlist {18 min 12 s}` (first `cvs.uploaded` → `guest.link_sent`; `no data yet` until a link is sent; never rounded to `0 min`). Beside it `Saved {92 min · $23}`.
- Cost header: the four rows in logs.md §4 (This run · Cached per eval vs $0.08 · Per run vs $0.12 gate, was $4.12 · Budget). "50x cheaper" only beside the measured per-run figure.
- Tabs: `Events` (default) · `Controls`.
- Events: newest first, one line each: **`{HH:MM:SS} · {level icon} · {one plain sentence} · {cost}`** + metric chip. Runs roll up per logs.md §4. Filter chips `All` · `Guards` · `Cost` · `Guest`. Raw JSON only after the user expands a line (`Show raw` / `Hide raw`); never in the default view. No filenames, UUIDs or model ids in a line.
- Controls: card `AI scoring` · `On` / `Off: keyword rules only` · button `Turn AI off` (danger) or `Turn AI on` (primary). Off asks a 440 modal `Turn AI scoring off?` body `This deployment scores new CVs by keyword rules. Others keep AI.` reason field (logged), `Cancel` / `Turn AI off`. Faults card: `Inject AI timeout`, `Inject low confidence`, `Clear fault`; active badge `Fault on: AI timeout · next new CVs fall back`. Non-FDE: `Only the FDE role injects faults.` ROI: `Saved this batch {92 min · $23}` · `HirePulse $75,000 / year` · `Internal build $2,000 / month`. `Reset demo data` (secondary, FDE).
- Empty `No events yet. Upload or re-sort to see them.` Error `Events did not load. Retrying.`

## 5. Shared-core panel `/core` (P-FDE, P-J)

Question: **how much is shared?** h1 `Shared core` · line `{68.2}% core across 5 axes · target 60–75% · {In range | Out of range}` · sub `From shared-core.json, checked in CI.` Table `Axis` · split bar · `Core` · `Adapter` · `Config`; then `Units` with counts `core {n}` `adapter {n}` `config {n}`. Error `The shared-core manifest did not load. Nothing was lost.` + `Retry`.

## Open items (defaults taken)

- O1 Carbon demo batch is 5 files; at the configured price the estimate stays under $0.25, so the modal would not fire. Default: the Carbon demo batch is the data room's 120-CV cold batch (fixtures builder pads with generated pool CVs); the modal shows real counts. Until then walk C-04 fails honestly.
- O2 Row `fallback_reason` and shortlist item `answer` are needed from the API for the texts above; until they exist show plain `Keyword Match` and `Waiting`.
