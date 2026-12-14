# ATS design system: product map onto Pragmati DS v2.0

Layer 2 of 2, written 14 Dec 2026 by the designer agent for the team that rebuilds the ATS from scratch. The old repo is reference only; none of its code or its "Celadon" look carries over.

## 1. How to use this file
- Read first: `sources/pragmati_design_system_specification.md` (`PRG-DS-2026-v2.0`) and `sources/pragmati_design_system_v2_0_interactive_preview.html`. This official spec is the long-term plan and wins every conflict with this file.
- Silico: `sources/Silico_Design_System_Specification.md` (`SIL-DS-2026-v1.0`) and `sources/silico_design_system_v1_0_interactive_preview.html`, a token and config layer on top of v2.0. Section 6 covers where the two disagree.
- Until they are copied into `sources/`, the files are in `/Users/vad/projects/641labs/docs/session-notes/clinic-2026-12-12/`.
- This file maps the product onto those specs and records decisions where they say nothing. It adds no visual values. Where it is silent, follow the official spec. Where it disagrees, the spec is right and this file needs fixing.
- § numbers refer to the official spec unless marked SIL §.

## 2. Tokens
Use only the token names in official §6.1 `tokens.css`. Components never hold a hex value, pixel size or font name; they read a token.

| Group | Official names | Product use |
|---|---|---|
| Brand | `--prg-brand-primary`, `-hover`, `-pressed`, `-subtle`, `-border` | primary button, links, focus ring, active nav, selected row edge |
| Neutrals | `--prg-bg-canvas`, `--prg-bg-surface`, `--prg-bg-muted`, `--prg-border-default`, `--prg-border-strong`, `--prg-text-primary`, `-secondary`, `-muted`, `-disabled` | every surface and text |
| AI | `--prg-ai-accent`, `--prg-ai-bg`, `--prg-ai-border` | only on AI output: AI-EvidenceCard, drafted criteria, AI trust chips |
| Bands (locked) | `--prg-band-{a,b,c,d}-{solid,text,bg,border}` | band badge, band bar, must-have strip |
| Info / lock | `--prg-info-*` (queued, streaming), `--prg-lock-*` (kill switch, budget reached, link locked) | batch state, Level 1 banners |
| Type | `--prg-font-sans`, `--prg-font-mono`, `--prg-lh-heading`, `--prg-lh-body`, `--prg-lh-compact`; sizes from the §2.3 table (`--prg-text-page-title` ... `--prg-text-mono`) | mono for quote line ids, costs, hashes, event names |
| Density / shell | `--prg-rail-width-expanded`, `--prg-rail-width-collapsed`, `--prg-topbar-height`, `--prg-row-height-compact`, `--prg-control-height`, `--prg-gutter` | shell and table sizing; Silico changes the values |
| Shape / depth | `--prg-radius-sm/md/lg`, `--prg-shadow-none/sticky/overlay`, `--prg-scrim`, `--prg-z-*`, `--prg-transition-fast` | resting things flat; only Level 3 floats |
| Helpers | `.prg-tabular`, `.prg-focus-ring` | every number, cost, time and count uses tabular figures |

Tenant switch (SIL §5):
- `html[data-tenant="silico"]` (written `:root[data-tenant='silico']`) is the only switch. Carbon Bank has no attribute and gets the v2.0 defaults.
- Each deployment serves one tenant. The tenant comes from deploy config at boot (`applyTenantTheme()` runs before first paint); nobody picks a client in the UI.
- The override file redefines `--prg-*` values and adds `--sil-*` tokens. It adds no selectors for component parts; the one allowed non-token rule is the display font on `h1` and `.sil-display-title`.
- No component forks. Behaviour differences come from `TenantUIConfig` (SIL §5.2): `shellLayout`, `density`, `showCoreHcmChrome`, `showRecruiterFinOpsPopups`, `terminology`, `adapters`. A component reads a flag, never the tenant id.
- `--sil-*` tokens are read only by `SIL-*` components and the Silico top bar. Words that differ per tenant come from the terminology dictionary (SIL §2.4).

Drop from the old look: the per-client `--brand` colour set in settings, 16 px body, 40 px controls, the 14 px text floor, 12 px panel radius, the top-left dark toast, the dark theme toggle, glow and stagger motion.

## 3. Screen catalog
States: L loading, E empty, P partial, X error, Off AI off (kill switch or fallback), $ budget reached. Shell: R main canvas (left rail for Carbon, top nav for Silico); I right slide-over inspector over the list (§3.1, 60/40); G guest shell with no navigation (§3.2); D drawer; M modal.
Cost rule for every row: Silico recruiters never see a cost prompt. Carbon shows the §5.2 blocking modal only before a cold batch over $0.25. Filters and weights never prompt.

### Demo screens (15 Dec), build these first
| Screen | Reference only (old repo, do not port code) | Purpose | Shell | DS components | Key states | Events |
|---|---|---|---|---|---|---|
| Ranked list (with drop zone and batch progress) | `/jobs/:id`, `job/Screened.tsx`, `upload/*`, `ui/Progress.tsx` | drop CVs, watch them parse, see people ranked by score, with band and must-have pattern | R (60%) | Virtualized table, band badge + score, must-have strip, CV-INGEST-BADGE, Filter chips with `Cached ($0.00)`, drop zone, ATS-AsyncBatchDrawer | L; E "no CVs yet"; P still reading; Off muted band column + `Keyword Match` pills; $ banner | `cvs.uploaded`, `file.triaged`, `run.started`, `run.finished`, `band.viewed`, `list.filtered`, `export.csv` |
| CV evidence pane | `job/QuickLook.tsx`, `CvReader.tsx`, `Over.tsx` | read the evidence beside the CV, and the masked text the AI saw, without losing the list | I (40%) | AI-EvidenceCard, raw CV pane, Source Span chips, "What the AI saw" tab (masked text, mono), CV-INGEST-BADGE | L page skeleton; P partial extraction + Re-Parse; X extraction failed | `cv.opened`, `reason.opened`, `span.opened`, `ai_input.opened`, `band.overridden` |
| Shortlist and guest page | `share/*`, `guest/Guest.tsx`, `/r` | send the shortlist with identity hidden; the external reviewer answers | R + M 560, then G | Guest-ReviewTokenModal, redaction preview, compliance strip, AI-EvidenceCard, sticky action bar | E nobody on list; held people listed before send; link expired; X | `shortlist.added`, `identity.hidden`, `guest.link_sent`, `guest.opened`, `guest.answered` |
| FDE Inspector | `inspector/*` | live events, per-tenant kill switch, fault injection | D 480 | Drawer, mono event list, kill-switch row, fault buttons | Off active. Fault injection (AI timeout, low confidence) is available on live for the FDE role only, per tenant | `inspector.toggled`, `ai.off`, `ai.on`, `fault.set` |
| Shared-core panel | none (new) | the core / adapter / config split per axis, from the CI-checked manifest | R | Cards (Level 1), Table with tabular percentages, Status Badges (core, adapter, config) | X manifest missing | `core.viewed` |

### Later (not in the 15 Dec demo)
| Screen | Reference only (old repo, do not port code) | Purpose | Shell | DS components | Key states | Events |
|---|---|---|---|---|---|---|
| Sign-in | `/sign-in` | pick a role (tenant is fixed by the deployment) | none, centred 440 card | Inputs, Primary button | X wrong sign-in | `session.signed_in`, `session.failed` |
| Home | `/`, `share/NeedsYou.tsx` | what waits for me: client answers, drafted criteria, held CVs | R | Table, Status Badges, System Banner slot | L; E "nothing waits"; Off; $ | `needs.viewed`, `needs.opened` |
| Jobs | `/jobs` | open jobs with band counts | R | Virtualized table, band bar, Filter chips | L; E with "New job"; X retry | `jobs.viewed`, `jobs.filtered` |
| New job | `/jobs/new` | start from a template or pasted text | R | Cards (Level 1), Inputs, Primary | X per field | `job.created`, `template.picked` |
| Criteria review (later; the demo uses pre-seeded confirmed criteria) | `job/CriteriaReview.tsx` | confirm the must-haves and nice-to-haves the AI drafted | R | AI-EvidenceCard framing, Inputs, Primary "confirm" | L drafting (info); Off and X: write criteria by hand | `criteria.drafted`, `criteria.edited`, `criteria.confirmed` |
| Upload page (later; the demo drops CVs on the ranked list) | `/jobs/:id/upload`, `upload/*` | add CVs and see what each file is | R + D | CV-INGEST-BADGE per file, Secondary import buttons, one Primary | P some files refused; duplicate; X | `cvs.uploaded`, `file.triaged`, `file.refused`, `file.duplicate` |
| Batch progress page (later; the drawer opens from the ranked list) | `ui/Progress.tsx` | "N of M ready" while the run streams | D | ATS-AsyncBatchDrawer | queued, streaming, completed, partial failure | `run.started`, `run.finished` |
| Links | `/links`, `/links/:id` | every link, its state and answers | R | Table, Status Badges (active, expired, revoked, locked), Matrix-ApprovalGraph (Carbon) | E; locked | `link.viewed`, `link.revoked`, `link.locked` |
| CV library | `/cvs`, `library/*` | held CVs and which open jobs they fit | R + I | Virtualized table, band badge | E; Off stored facts only | `library.viewed`, `held.checked` |
| Runs | `/runs`, `/runs/:id` | each run and its five stages | R | Table, ATS-AsyncBatchDrawer per-CV list | L; partial failure rows | `run.viewed` |
| Activity | `/activity`, `ui/Entry.tsx` | audit log of who did what | R + D | Table (mono ids, ICT time, ISO on hover), entry drawer 480 | E; X | `activity.viewed`, `entry.opened` |
| Cost | `/cost` | spend per tenant against the month budget (admin, FDE) | R | FinOps-CostGuardPill states, Table | normal, warning >= 80%, $ reached | `cost.viewed` |
| AI check, AI calls | `/ai-check`, `/ai-calls` | how often people agree with AI verdicts; every AI call | R | Table, mono model and hash | E "no data" (never shown as zero); Off | `aicheck.viewed`, `aicalls.viewed` |
| Modules | `/modules` | modules on or off (HCM for Carbon, ERP for Silico) | R | Cards (Level 1), Status Badges, SIL-ErpSyncPill (Silico) | E core only | `modules.viewed` |
| Settings | `settings/*` | units and review route, reviewers, sources, tags, words, link levels | R | Inputs, Tables, Matrix-ApprovalGraph (Carbon review route) | X server refusal beside the field | `settings.changed` |
| Ops, erasures | `admin/*` | health, erasure receipts | R | Table, mono receipts, Danger button + 440 modal | E; X | `ops.viewed`, `erase.requested`, `erase.done` |

Events: keep the old registry names where one exists (`job.created`, `cvs.uploaded`, `run.started`, `run.finished`, `guest.link_sent`, `guest.answered`, `shortlist.added`, `band.viewed`, `reason.opened`, `inspector.toggled`, `ai.off`, `ai.fallback`, `budget.held`, `pii.masked`, `error.shown`). New names are `area.action` in lower case. Every Level 1 or Level 2 guardrail shown also emits `guardrail.shown` with `{kind}`.

Metrics: the table in HANDOVER.md "Metrics the events must feed" is the source. `time_to_shortlist` runs from `cvs.uploaded` to `guest.link_sent`; `override_rate` is `band.overridden` over `cv.opened`. `list.filtered` must stay at $0.00. `cost_per_run` shows in the Inspector and on Cost.

## 4. Component map
| Product component (reference only: old repo, do not port code) | DS component | Notes |
|---|---|---|
| BandChip, Mark (`ui/kit.tsx`) | Locked band Status Badge (§2.2, §4.4); status dot (`--prg-radius-pill`) | Mandatory band label + the 0–100 score beside it (D1) |
| MiniBar (`kit`) | none: band bar | `--prg-band-*-solid` segments with counts printed beside; never colour alone |
| Track, StageCells, Progress | ATS-AsyncBatchDrawer progress strip and per-CV stream list | Old stages Received, Read, Identity hidden, Screened, Done map to Parsed, Redacted, Scored |
| Per-criterion verdict with quote | AI-EvidenceCard: Claim / Source Span / Counter-Evidence (Missing Signals) | Source Span chip shows the line id (`p.2 · L14`) and scrolls the CV pane to it |
| `screened_by` ai / rules_only / needs_person | AI-EvidenceCard / `Keyword Match` pill + muted AI column (§5.2) / Band D `Manual Review Required` | rules_only never uses AI colours |
| MustStrip | none: must-have strip | One cell per must-have. Met `--prg-band-a-solid`, short `--prg-band-b-solid` half, not found empty with `--prg-band-c-solid` rim, not checked `--prg-border-strong` dashed. Count beside |
| PII masking | "What the AI saw" tab in the evidence pane + Trust Chip `PII Redacted Pre-Inference` | masked text in mono; placeholders visible, never blurred |
| CriteriaReview | AI-EvidenceCard framing + form rows | Drafted lines carry the AI frame; confirmed lines drop it |
| Over, QuickLook, CvReader, PageImage | List + Right Slide-Over Inspector (§3.1), drawer 640 | Rail collapses to 56 px when it opens below 1440 px |
| FileTriage | CV-INGEST-BADGE | Complete, Partial Extraction + Re-Parse, Extraction Failed. Refused type and duplicate: neutral Status Badge with the reason |
| Cost guard | FinOps-CostGuardPill (admin, TA lead, Inspector) + §5.2 blocking modal | Follows the cost rule in section 3 |
| Kill switch, faults (`inspector/Controls.tsx`) | Level 1 Persistent Banner + Degraded Table (§5.2) | The control itself has no DS part: D2 |
| SendDialog, EndPicker, Held, BeforeAfter | Guest-ReviewTokenModal | Expiry 24h / 48h / 72h. Held and BeforeAfter fill the redaction preview |
| Guest page | External Guest Reviewer Packet Layout (§3.2) | Compliance strip, 2 columns, sticky action bar |
| Review route, link answers | Matrix-ApprovalGraph | Carbon only (`adapters.matrixApprovalDag`) |
| Dialog | Modals 440 / 560 (§4.4) | Escape closes, except cost and compliance gates |
| toast | Toasts: bottom-right, max 3, 5 s, errors stay | |
| Loading / Empty / Failed | none | Skeleton rows at row height; empty = one line + one action; failed = what failed, "nothing was lost", retry |
| Menu, Pager | Dropdown menu (Level 3); Virtualized Data Table (§4.3) | Pager only for server-paged logs |
| TagPicker, Tags | Filter Chips (§4.2); neutral Status Badge on rows | |
| Notes, Entry | Modal 560; drawer 480 with collapsible audit footer | Raw JSON in mono |
| Bell | none | Icon button + count chip + Level 3 popover |
| AiMode chip | Trust Chip in the AI-EvidenceCard header | `Mock replies` or the model name |
| Logo, brandVars | Shell brand slot | Carbon: Pragmati TalentFlow mark. Silico: wordmark from config |
| prefs | Language Toggle `EN \| VI` | No theme switch |
| Erase | Danger button + 440 modal + mono receipt | Type the person's name to confirm |
| Masking state | Security Context Lock Chip (§3.1) | Shows "Identity hidden" when on |

## 5. Lenses
| Lens | Screens | Must be obvious | Trust cues |
|---|---|---|---|
| Recruiter | Ranked list, evidence pane, shortlist; later Home, Upload | who to look at next, and why their band is what it is | Source Span on every claim; Missing Signals shown open; band changes are theirs and logged; masking chip before send |
| Hiring manager (Carbon branch lead; Silico pod lead) | Ranked list (read); later Home, Links, Matrix-ApprovalGraph | which shortlists wait for them, and for how long | original band beside any human change; written reason for Band C/D moves; audit footer |
| Guest reviewer (external client) | Guest page only | what they may decide, and that identity is hidden | compliance strip with expiry countdown and masked fields; read-only; no Pragmati branding for Silico |
| Candidate | none directly; their data passes through upload, guest and erase | (for staff) that a person, not the AI, decides | no automatic rejection; PII masked before the AI call and before sharing; erase with receipt |
| FDE operator | Inspector, shared-core panel; later Runs, AI calls, Ops | whether AI is on, real or mock, and what it costs now | live events; kill switch in banner and drawer; faults per tenant, FDE role only |
| Tenant admin | Shared-core panel; later Settings, Modules, Cost, Activity | what the tenant has on and what it spends | CostGuardPill; module health; each change in Activity with ICT time, ISO on hover |

## 6. Silico detached deltas
Silico is a standalone deployment of the same core (`tenantMode: 'standalone'`, `showCoreHcmChrome: false`): same components and events, Silico tokens and words.

| Area | Carbon Bank (v2.0 default) | Silico (SIL v1.0) |
|---|---|---|
| Shell | left rail 220 / 56 px, white 48 px top bar, HCM modules in the rail | top nav only, 56 px, `--sil-topnav-bg`; 4 links: Active Demands, Unified Talent Pool, Shortlists & Guest Links, ERP Webhooks |
| Other screens | rail groups | avatar menu (admin, FDE); "needs you" sits on Active Demands |
| Density | rows 38, controls 32, gutter 16, radii 4/6/8, flat | rows 44, controls 36, gutter 20, radii 6/8/12, light card shadow |
| Display font | Inter | Plus Jakarta Sans on page titles and guest header only |
| Cost | pill for admin and TA lead; blocking modal only before a cold batch over $0.25 | recruiters never see a cost prompt (`Instant Cached` dot only); pill in admin and Inspector |
| Guest actions | Approve Candidate, Request Changes / Hold | Request Interview, Hold / Keep in Pool, Pass (one-line reason) |

Words (SIL §2.4): Unit → Client Pod; Job → Pod Demand / Role; hiring manager → Client Engineering Lead; review route → Delivery Pod Lead + Client Review; internal source → Internal Bench (Rolling Off); downstream sync → Bench-Allocation ERP Sync; footer → Silico Talent Platform. Position budget is hidden.

| SIL component | Product hook | Note |
|---|---|---|
| `SIL-BlindCVRedactor` | "Hide identity" on the shortlist, anonymous link level, PII masking | server strips PII; scrub strip lists what was removed; never CSS blur |
| `SIL-PodLockBadge`, `SIL-CollisionBanner` | units become pods; a person on another pod's shortlist | new data; never name the other pod's client |
| `SIL-BenchSupplyTag` | CV source "Internal bench" | under the name; filter chip `Include Bench Roll-Offs` |
| `SIL-AgencyOwnershipPill` | CV source = agency + intake dedupe hash | duplicate inside 180 days raises the banner |
| `SIL-ErpSyncPill` | module health | top bar right |
| `SIL-QualitySignalStrip` | none today | later, once the data exists |

Same for both tenants: the four band colour sets and labels, info and lock colours, body and table fonts, the `--prg-lh-compact` floor, no uppercase on Vietnamese, tabular figures, the 3-part evidence rule, no automatic rejection, server-side masking, AI-EvidenceCard, ATS-AsyncBatchDrawer, CV-INGEST-BADGE, Guest-ReviewTokenModal, event names, the server budget hard stop.

## 7. Gaps and decisions
| # | Gap | Default |
|---|---|---|
| D1 | Band from score | Band = DS threshold on score/100 (A ≥ 0.80, B 0.55–0.79, C 0.30–0.54, D < 0.30 or parse failure / needs OCR). Show the 0–100 score next to the band label |
| D2 | Kill-switch control | Switch row in the Inspector; turning AI off asks a 440 modal with a reason; banner text from §5.2; rules-only rows use the §5.2 `Keyword Match` pill (the fallback is rules-only extraction as in scoring.md, so drop the spec's "BM25") |
| D3 | Budget reached (100%), not only ≥ 80% | Level 1 banner with `--prg-lock-*` and the kill-switch degraded table; no cost figure for Silico recruiters; `budget.held` |
| D4 | FDE Inspector drawer | 480 drawer from a top-bar button, FDE and admin roles; tabs Events, Controls; link to read-only Grafana; Silico keeps cost here |
| D5 | Guest access | Zero-login link. An access code is optional per tenant and off in the demo; with it on, wrong tries lock the link (banner on the guest page, `Locked` badge in Links) |
| D6 | Link expiry (old product: 3, 7, 14 days) | 24h / 48h / 72h, default 72h (§5.3) |
| D7 | Guest "No" on the Carbon bar | third quiet action "Decline" that opens the 20-character reason box (§5.3) |
| D8 | Bilingual lengths | Vietnamese gets 1.5× the English word budget; badges and buttons allow 25% growth; check both languages at 1366 px (Carbon) and 1440 px (Silico) |
| D9 | Old 14 px text floor | official 12–13 px wins; nothing below `--prg-text-mono` |
| D10 | Old "one primary per screen" | one per region; the guest bar may hold two (§3.2) |
| D11 | Band bar, must-have strip, Bell, empty and failed states | as in section 4, from band and neutral tokens |
| D12 | Duplicate old event names (`job.made`, `screen.run.*`, `schema.rejected`, `injection.flagged`) | keep `job.created`, `run.*`, `ai.schema_rejected`, `cv.instruction_flagged` |
| D13 | Per-client colour in settings | removed; colour comes from the tenant theme file |
| D14 | `--prg-text-primary` is a colour, `--prg-text-body` a size | keep both official names; add no `--prg-text-*` token that is neither |
| D15 | `--prg-shadow-card` is used by Silico, absent in v2.0 | core defines it as `none`; Silico sets its value |
| D16 | `--sil-redacted-*` is in the SIL §2.2 table, missing from its CSS pack | add it to the Silico file with the SIL §2.2 values |
