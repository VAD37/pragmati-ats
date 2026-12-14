# Pragmati Design System Specification (`v2.0`)

| Field | Specification |
| :--- | :--- |
| **Document ID** | `PRG-DS-2026-v2.0` |
| **Owner** | Product Design — UX Research & Design Systems (`ORG-RD-02`) |
| **Target Application** | `pragmati-react-workbench` (Desktop Web SPA — Core HCM & TalentFlow AI-Native ATS) |
| **Color Mode** | Light Mode Only |
| **Viewport Scope** | Desktop Only (`1366×768` minimum floor to `1920×1080+` wide displays; mobile web out of scope) |
| **Multi-Client Customization** | **Not Supported in v2.0.** This system governs Pragmati’s canonical brand and product UI only. Client white-labeling, theme overrides, and tenant-adaptive shells are out of scope pending validation of the experimental Forward Deployed Engineering (FDE) Task Force charter. |

---

## 1. Design Principles & Environmental Constraints

Pragmati sits between rigid global ERPs (SAP SuccessFactors, Workday) and lightweight SMB HR apps (BambooHR, Base.vn). The interface must communicate **institutional precision without legacy bloat**.

* **VDI-First Rendering Discipline:** Every pattern must run cleanly inside locked-down Windows 11 Citrix VDI thin clients (`1366×768`, 8 GB RAM, Chrome Enterprise v124, 15-minute idle session timeout). Ban `backdrop-filter: blur()`, heavy Gaussian shadows, WebGL, and continuous polling animations.
* **Compact Enterprise Density (Default):** Optimize for high-density operational scanning so recruiters and HR Ops coordinators abandon offline Excel trackers (`Carbon_Matrix_Hire_Tracker_v14.xlsm`) without horizontal scrolling on `1366×768` screens.
  * *Product Backlog Note (Exploratory):* High-velocity tech prospects (e.g., Silico) and future Pragmati modernization tracks have requested a more breathable, modern spacing tier (`comfortable` density). Density tokens are structured below to allow future expansion without breaking the compact default.
* **Forensic Trust Over AI Hype:** Probabilistic AI output must look calm, verifiable, and distinct from deterministic System-of-Record HR data. Never use sparkle icons, neon purple gradients, or anthropomorphic certainty copy (*"98% Perfect Fit"*, *"AI recommends hiring"*).
* **Bilingual Parity by Default:** All components must render UTF-8 NFC Vietnamese diacritics (`ế`, `ộ`, `ử`) and English at equal visual legibility with zero text clipping or vertical collision.

---

## 2. Visual Foundations & Design Tokens

### 2.1 Color System (Modern Precision Teal & Blue-Slate)

All text-to-surface pairings must meet a minimum **`4.5:1` WCAG AA** contrast ratio.

| Token Role | CSS Variable | Hex | Usage |
| :--- | :--- | :--- | :--- |
| **Brand Primary** | `--prg-brand-primary` | `#0F766E` | Primary CTAs, active nav indicators, key links, focus rings |
| **Brand Hover** | `--prg-brand-hover` | `#0D9488` | Interactive hover state on primary buttons and links |
| **Brand Pressed** | `--prg-brand-pressed` | `#115E59` | Active/pressed state on primary actions |
| **Brand Subtle Bg** | `--prg-brand-subtle` | `#F0FDFA` | Selected table row tint, active left-rail item background |
| **Brand Subtle Border** | `--prg-brand-border` | `#99F6E4` | Border for brand-tinted callouts and selected states |
| **Canvas Background** | `--prg-bg-canvas` | `#F8FAFC` | Main application background behind cards and tables |
| **Surface Default** | `--prg-bg-surface` | `#FFFFFF` | Cards, drawers, modals, table rows, inputs |
| **Surface Muted** | `--prg-bg-muted` | `#F1F5F9` | Table headers, disabled inputs, secondary button fills, rail chrome |
| **Border Default** | `--prg-border-default` | `#E2E8F0` | Card outlines, table gridlines, section dividers (`1px solid`) |
| **Border Strong** | `--prg-border-strong` | `#CBD5E1` | Input borders, secondary button outlines, hover borders |
| **Text Primary** | `--prg-text-primary` | `#0F172A` | Headings, primary data cells, candidate names |
| **Text Secondary** | `--prg-text-secondary` | `#334155` | Body copy, labels, secondary metadata |
| **Text Muted** | `--prg-text-muted` | `#64748B` | Captions, timestamps, placeholders, inactive icons |
| **AI Surface Accent** | `--prg-ai-accent` | `#4338CA` | Left-edge accent bar and icon color for probabilistic AI containers |
| **AI Surface Tint** | `--prg-ai-bg` | `#EEF2FF` | Restrained background tint for `AI-EvidenceCard` headers/chips |
| **AI Surface Border** | `--prg-ai-border` | `#C7D2FE` | `1px solid` border distinguishing AI-generated blocks from HCM data |

### 2.2 Locked AI Confidence & Governance Semantics

Confidence band hex values are strictly bound to Pragmati's deterministic HITL routing tiers.

| Governance Band / Status | Score / Condition | Indicator Hex | Text Hex | Surface Bg | Border Hex | Mandatory Label |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Band A — High Evidence** | `0.80 <= S <= 1.00` | `#059669` | `#065F46` | `#ECFDF5` | `#A7F3D0` | `Strong Criteria Match` |
| **Band B — Partial / Adjacent** | `0.55 <= S < 0.80` | `#D97706` | `#92400E` | `#FFFBEB` | `#FDE68A` | `Partial Match — Verify Gaps` |
| **Band C — Low Alignment** | `0.30 <= S < 0.55` | `#475569` | `#334155` | `#F1F5F9` | `#CBD5E1` | `Low Alignment — Hold` |
| **Band D — Insufficient / Error** | `S < 0.30` or `parse_err` | `#DC2626` | `#991B1B` | `#FEF2F2` | `#FECACA` | `Manual Review Required` |
| **System Lock / Critical Alert** | Payroll Freeze / P0 | `#B91C1C` | `#7F1D1D` | `#FEF2F2` | `#FCA5A5` | Contextual Compliance Banner |
| **Info / Queued Async** | Redis Job In-Flight | `#0369A1` | `#075985` | `#F0F9FF` | `#BAE6FD` | `Batch Queued / Streaming` |

### 2.3 Typography & Bilingual (VN/EN) Guardrails

* **Font Stack:**
  * Primary UI: `'Inter', 'Be Vietnam Pro', -apple-system, BlinkMacSystemFont, sans-serif`
  * Monospace (Citations, Audit Hashes, FinOps Telemetry): `'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace`
* **Vietnamese Diacritic Protection:**
  * Never set `line-height` below `1.45` on `12px–14px` body copy, table cells, or pill badges.
  * **Ban `text-transform: uppercase`** on all Vietnamese UI labels, buttons, and table headers (uppercase stacked diacritics reduce scan speed and clip). Use Title Case or Sentence Case with `font-weight: 600`.
  * Allow `15%–25%` horizontal flex buffer on buttons, tabs, and badges so Vietnamese translations never wrap awkwardly or truncate mid-word.
* **Tabular Numerals:** Apply `font-variant-numeric: tabular-nums` to every AI score (`0.82`), latency readout (`185 ms`), headcount, currency value (`$0.08`), and timestamp.

| Token | Size | Line Height | Weight | Usage |
| :--- | :--- | :--- | :--- | :--- |
| `--prg-text-page-title` | `20px` (`1.25rem`) | `1.35` (`27px`) | `600` | Top-level view headings (e.g., Requisition Detail) |
| `--prg-text-section` | `15px` (`0.9375rem`) | `1.40` (`21px`) | `600` | Drawer titles, card group headings, modal headers |
| `--prg-text-body` | `13px` (`0.8125rem`) | `1.50` (`19.5px`) | `400` / `500` | Default compact enterprise UI text, form inputs, rationales |
| `--prg-text-table` | `12.5px` (`0.78125rem`) | `1.45` (`18px`) | `400` / `500` | High-density candidate & requisition data grid cells |
| `--prg-text-label` | `12px` (`0.75rem`) | `1.45` (`17.5px`) | `600` | Table column headers, form labels, status badges |
| `--prg-text-mono` | `11.5px` (`0.71875rem`) | `1.45` (`17px`) | `500` | Citation spans (`p.3 · chars 4820–5110`), audit IDs, `$0.08/eval` |

### 2.4 Spacing, Density, Radii & Flat Elevation

* **Base Unit:** `4px` grid (`4, 8, 12, 16, 20, 24, 32`).
* **Compact Enterprise Spacing Defaults:**
  * Page outer padding: `16px` (`--prg-space-4`)
  * Card / drawer internal padding: `12px`–`16px`
  * Grid / split-pane gutter: `16px`
  * Data table row height: `38px` (`min-height: 36px`, `max-height: 40px`)
* **Border Radii (Sharp Enterprise Geometry):**
  * `--prg-radius-sm`: `4px` (buttons, inputs, badges, tags, table controls)
  * `--prg-radius-md`: `6px` (cards, banners, drawers, dropdown menus)
  * `--prg-radius-lg`: `8px` (modals only)
  * `--prg-radius-pill`: `9999px` (strictly for status dots and count chips)
* **Elevation (VDI-Safe Flat Model):**
  * Level 0 (Canvas): `#F8FAFC`, no border, no shadow.
  * Level 1 (Cards & Panels): `#FFFFFF`, `1px solid #E2E8F0`, `box-shadow: none`.
  * Level 2 (Sticky Headers / Toolbars): `#FFFFFF`, `1px solid #E2E8F0` bottom border, `box-shadow: 0 1px 2px rgba(15, 23, 42, 0.05)`.
  * Level 3 (Popovers, Slide-Over Drawers, Modals): `#FFFFFF`, `1px solid #CBD5E1`, `box-shadow: 0 4px 12px rgba(15, 23, 42, 0.10)`. Backdrop overlay uses flat `rgba(15, 23, 42, 0.45)` with **zero blur**.
* **Motion:** Maximum `120ms ease-out` opacity/border transitions; zero spring physics or continuous keyframes except a lightweight CSS border-spinner or linear progress bar for active uploads.

### 2.5 Regional Data Formatting Defaults

* **Currency:** Default to **USD** (`$0.08`, `$0.25`, `$285,000`) for FinOps metering and commercial views; support an explicit `VND` display formatter (`125.000.000 ₫`, dot thousands separators) for local Vietnamese offer letters and `VN-PaySync` payroll surfaces.
* **Timestamps:** Display `DD MMM YYYY, HH:mm ICT` (e.g., `12 Dec 2026, 14:35 ICT`) in all tables and audit trails; expose full ISO-8601 UTC (`2026-12-12T07:35:18Z`) on hover tooltip for State Bank of Vietnam (SBV) audit inspection.

---

## 3. Application Shell & Layout Architecture

### 3.1 Default Workbench Shell (Collapsible Left Rail)

Designed to fit cleanly within a `1366×768` Citrix VDI viewport while supporting Pragmati's full suite (`PeopleCore`, `VN-PaySync`, `TimeGrid`, `PerfCycle 360`, `TalentFlow`):

* **Left Navigation Rail:**
  * Expanded width: `220px` (module groups + icon + label).
  * Collapsed width: `56px` (icon-only with instant hover tooltip; auto-collapses when split-pane candidate inspection drawer opens on viewports `< 1440px`).
  * Surface: `#F1F5F9` with `1px solid #E2E8F0` right border.
* **Top Utility Bar (`48px` fixed height):**
  * Left: Breadcrumb trail (`TalentFlow ATS / Requisitions / REQ-2026-0412`).
  * Right: `FinOps-CostGuardPill` (Admin/TA Lead roles only), Security Context Lock Chip (`Vietnam Sovereign VPC · RLS Active`), Language Toggle (`EN | VI`), User Avatar/Role menu.
* **Persistent System Banner Slot (Directly below Top Utility Bar):**
  * Reserved for zero-dismissal runtime alerts (`VN-PaySync 48h Payroll Lock Active` or `AI Kill-Switch Active — BM25 Fallback`).
* **Main Workspace Canvas:**
  * Supports a **List + Right Slide-Over Inspector** (`60%` virtualized candidate table / `40%` `AI-EvidenceCard` + raw CV preview) so recruiters never lose table scroll position or trigger multi-tab VDI clutter.
* **Exploratory Layout Note (Future Modernization):** A **Top-Navigation-Only (`56px`)** horizontal shell (removing the left rail entirely to maximize horizontal split-pane real estate) is tracked as an exploratory layout option for future modernized versions of Pragmati.

### 3.2 External Guest Reviewer Packet Layout (Zero-Navigation Shell)

Used when a non-HR Risk Committee approver or external client hiring lead opens a time-boxed tokenized review URL generated by `Guest-ReviewTokenModal` (zero `hcm_employees` seat login required):

* **Zero Left Rail / Zero Suite Navigation:** Eliminates cross-module leaks and visual noise.
* **Mandatory Top Compliance Strip (`40px`, `#FFFBEB` / `#FDE68A` border):** Displays `Read-Only Scoped Review · Expires in 71h 42m · Legal Name, CCCD & Compensation Masked per Decree 13`.
* **Centered 2-Column Packet Body (`max-width: 1200px`):** Left column renders the redacted CV viewer + `CV-INGEST-BADGE`; right column renders `AI-EvidenceCard` + structured rubric checklist.
* **Sticky Bottom Action Bar (`56px`, `#FFFFFF` with `1px solid #CBD5E1` top border):** Displays Reviewer identity/token scope on the left and two primary actions on the right (`Request Changes / Hold` and `Approve Candidate`).

---

## 4. Tier 1 — Core UI Primitives

### 4.1 Buttons

Height: `32px` (compact default) or `28px` (table inline action). Horizontal padding: `12px`. Radius: `4px`. Font: `13px / 500`.

| Variant | Background | Text | Border | Hover State |
| :--- | :--- | :--- | :--- | :--- |
| **Primary** | `#0F766E` | `#FFFFFF` | `none` | `#0D9488` |
| **Secondary** | `#FFFFFF` | `#0F172A` | `1px solid #CBD5E1` | `#F8FAFC` + `#94A3B8` border |
| **Ghost / Quiet** | `transparent` | `#334155` | `none` | `#F1F5F9` |
| **Danger** | `#DC2626` | `#FFFFFF` | `none` | `#B91C1C` |
| **Disabled (All)** | `#F1F5F9` | `#94A3B8` | `1px solid #E2E8F0` | `cursor: not-allowed` |

### 4.2 Form Inputs, Selects & Filter Chips

* **Inputs & Selects:** `32px` height, `#FFFFFF` fill, `1px solid #CBD5E1` border, `4px` radius, `13px` text (`line-height: 1.45`). Focus state uses `2px solid #0F766E` outline with `1px` offset (no soft glow blur).
* **Filter Chips:** `26px` height, `#F1F5F9` fill, `1px solid #CBD5E1` border, `4px` radius. Active chips switch to `#F0FDFA` fill + `1px solid #0F766E` border + `#0F766E` text.
  * *FinOps Interaction Rule:* Toggling filter chips on an evaluated requisition must never fire uncached LLM re-scoring; filter updates evaluate client-side or against cached extractions with an instant `Cached ($0.00)` indicator.

### 4.3 Virtualized Data Table (`react-window`)

* **DOM Cap:** Strictly virtualized at **`<= 50` rendered DOM rows** per viewport to prevent Citrix VDI memory exhaustion.
* **Header Row:** `34px` height, sticky top, `#F1F5F9` fill, `1px solid #E2E8F0` bottom border, `12px / 600` Title Case text (`#334155`).
* **Body Row:** `38px` height, `#FFFFFF` fill (hover `#F8FAFC`, selected `#F0FDFA` with `3px` `#0F766E` left inset indicator), `1px solid #E2E8F0` bottom border.
* **Column Alignment:** Left-align text/names; right-align numeric metrics, timestamps, and currency (`tabular-nums`).

### 4.4 Badges, Banners, Drawers, Modals & Toasts

* **Status Badges:** `22px` minimum height, `0 8px` horizontal padding, `4px` radius, `12px / 600` text (`line-height: 1.45`), `1px solid` semantic border + subtle tinted fill (never solid neon pills).
* **System Banners:** Full-width `40px` bar, `1px` bottom border, leading icon + single-line deterministic message + optional inline audit/action link.
* **Slide-Over Drawers:** Fixed right overlay (`480px` standard, `640px` wide for split CV review), `#FFFFFF` fill, `1px solid #CBD5E1` left border, sticky header + scrollable body + sticky footer.
* **Modals:** Centered (`440px` confirmation, `560px` complex form), `8px` radius, flat dark scrim (`rgba(15, 23, 42, 0.45)`), explicit Escape-key dismissal unless blocking a FinOps/Compliance gate.
* **Toasts:** Bottom-right stack, max 3 visible, `360px` width, `6px` radius, `1px solid #CBD5E1`, auto-dismiss `5s` for non-critical confirmations; sticky manual dismiss for errors.

---

## 5. Tier 2 — Pragmati TalentFlow ATS Domain Patterns

### 5.1 Brand Voice & Copy Governance Matrix

| Surface Context | Mandatory Tone | Prohibited Pattern | Approved UI Copy Example |
| :--- | :--- | :--- | :--- |
| **AI Match & Ranking** | Evidence-based, probabilistic, non-deterministic | Black-box certainty (*"AI recommends hiring"*, *"98% Perfect Fit"*) | `Skill Coverage: 0.82 (High Evidence) — 5 of 6 required FastAPI/PostgreSQL competencies verified in CV pages 1–3.` |
| **Async Queue & Latency** | Explicit progress, deterministic ETA, resumable state | Blocking browser spinners or opaque HTTP 504 timeouts | `Batch queued (24/150 CVs parsed). Results stream incrementally; safe to navigate away.` |
| **External Guest Portal** | Role-scoped, zero-friction, PII-minimized | Forcing `hcm_employees` login walls (`HTTP 403`) | `Read-only Review (Expires in 72h). Candidate legal name & compensation masked per Decree 13.` |
| **Compliance & Payroll Freeze** | Authoritative, audit-linked, unambiguous | Silent auto-overrides or unlogged warning dismissals | `VN-PaySync 48h Lock Active: Offer start date deferred to next cycle; Risk-Committee ID logged.` |

### 5.2 Runtime Interruption & Guardrail Escalation Hierarchy

| Runtime Condition | Escalation Tier | Visual Pattern & Required User Action |
| :--- | :--- | :--- |
| **`VN-PaySync` 48h Payroll Lock Active** | **Level 1 — Persistent Banner + Field Lock** | Non-dismissible crimson/amber banner pinned below Top Utility Bar + Offer Drawer start-date input disabled with deferred cycle notice and audit ID. |
| **Per-Tenant AI Kill-Switch Active (BM25 Fallback)** | **Level 1 — Persistent Banner + Degraded Table** | Non-dismissible slate/amber banner (`AI Scoring Paused — Deterministic Keyword Triage Active`); AI confidence columns visibly muted and replaced with deterministic `Keyword Match (BM25)` pills. |
| **FinOps Cache Miss `> $0.25/batch`** | **Level 2 — Blocking Confirmation Modal** | Halts execution before LLM invocation; displays fresh vs. cached CV count, projected batch USD cost, remaining monthly quota, and requires explicit `Confirm Batch Spend` click. |
| **`Partial Extraction` CV Truncation** | **Level 3 — Inline Card Warning** | Amber `Partial Extraction` badge on `CV-INGEST-BADGE` inside candidate row and `AI-EvidenceCard` with a one-click `Re-Parse Full Document` retry button. |

### 5.3 Standardized Enterprise Component Specifications

#### 1. `ATS-AsyncBatchDrawer`
* **Purpose:** Replaces synchronous blocking uploads on `/api/v1/ats/requisitions/ingest-evaluate` so VDI browsers remain responsive (`< 250ms` initial `HTTP 202` ACK).
* **Anatomy:**
  * Header: Job ID (`JOB-88412`), timestamp, status pill (`Queued` / `Streaming` / `Completed` / `Partial Failure`).
  * Progress Strip: Determinate horizontal bar (`#0F766E`) + tabular counter (`24 / 150 CVs parsed · ETA ~18s`).
  * FinOps Split Line: `128 Cached ($0.00) · 22 Fresh Inference ($1.54 est.)` using `tabular-nums`.
  * Per-CV Stream List: Virtualized status rows (`Parsed`, `Redacted`, `Scored`, or `Parse Error — Manual Review`).
  * Footer Note: `"Results stream incrementally via SSE; safe to close drawer or navigate away."`

#### 2. `CV-INGEST-BADGE`
* **Purpose:** Prevents silent character slicing (remediating the legacy `MAX_CHARS = 4096` truncation defect) by proving full-document coverage.
* **States:**
  * *Complete (Default):* Muted slate chip (`#F1F5F9` / `#334155`), monospace text: `Parsed: 4/4 pages (11,420 chars)`.
  * *Partial / Truncated (Sev-2 Warning):* Amber chip (`#FFFBEB` / `#92400E` / `#FDE68A` border) + warning icon: `Partial Extraction: 1/4 pages (4,096 chars)` + inline `Re-Parse` button.
  * *Parse Error:* Crimson chip (`#FEF2F2` / `#991B1B`): `Extraction Failed — Open Raw PDF`.

#### 3. `AI-EvidenceCard`
* **Purpose:** Renders explainable match rationales while visually separating probabilistic AI output from deterministic HRIS records.
* **Visual Framing (Subtle AI Accent):** `#FFFFFF` body enclosed in `1px solid #C7D2FE` with a `3px solid #4338CA` left border and `#EEF2FF` header band (zero sparkles or gradients).
* **Anatomy:**
  * Header: Band A–D Confidence Badge (e.g., `#059669` `0.82 · Strong Criteria Match`) + Trust Chips (`PII Redacted Pre-Inference`, `RLS Context Verified`).
  * **3-Part Provenance List** (Mandatory for every match bullet):
    1. **Claim:** Competency evaluated (e.g., *Production FastAPI & PostgreSQL Schema Design*).
    2. **Source Span:** Clickable monospace citation chip (`p.3 · chars 4820–5110`) that highlights and scrolls the adjacent raw PDF viewer to the exact verbatim snippet.
    3. **Counter-Evidence / Missing Signals:** Dedicated sub-block listing JD requirements absent from the CV (e.g., *Missing: State Bank of Vietnam Circular 09 audit experience*).
  * Collapsible Audit Footer (Admin/InfoSec toggle): `embedding_model_version`, `prompt_hash`, `citation_span_id`, and `sha256(cv_bytes)` cache status.
  * **HITL Disposition Guardrail:** Advancing a Band C/D candidate (or logging a rejection) opens an inline structured justification box (`minLength: 20 chars`) bound to the reviewer's SSO identity—autonomous rejection is strictly disabled.

#### 4. `FinOps-CostGuardPill`
* **Purpose:** Surfaces real-time AI inference spend to Talent Ops leads and Tenant Admins to protect Pragmati's `65.0%` gross margin floor and `$0.08/eval` unit target.
* **States:**
  * *Cached Zero-Cost (Default on filter tweaks):* Emerald-tinted subtle pill: `Cached Extraction · $0.00 LLM cost`.
  * *Normal Quota (`< 80%` monthly allowance):* Neutral bordered pill in top utility bar: `AI Quota: $142 / $300 (47%)`.
  * *Warning Quota (`>= 80%` monthly allowance):* Amber pill (`#FFFBEB` / `#92400E`): `AI Quota: 84% Used — Tier-1 Pre-Filter Active`.
  * *Threshold Modal Trigger:* Any action projected to exceed `$0.25/batch` in fresh LLM spend triggers the blocking confirmation modal defined in Section 5.2.

#### 5. `Matrix-ApprovalGraph`
* **Purpose:** Replaces linear single-manager chains and offline Excel trackers with a visual parallel Directed Acyclic Graph (DAG) approval stepper.
* **Anatomy:**
  * Horizontal or compact vertical node layout (fits `1366px` viewport without horizontal scroll).
  * Supports **Parallel Quorum Branches** (e.g., `Branch Manager` and `Operational Risk Committee` stacked vertically inside a single parallel stage bracket).
  * Each node card (`1px solid #E2E8F0`, `6px` radius) displays: Approver Role, Assigned Actor (or Committee Pool), Status Badge (`Approved`, `Pending`, `SLA Escalated`), remaining SLA countdown (`48h` quorum timer), and immutable audit footer (`timestamp_utc` + truncated `decision_hash`).
  * SLA Breach State (`> 48h`): Node border turns `#D97706`, badge displays `Escalated — Auto-Reminder Sent`.

#### 6. `Guest-ReviewTokenModal`
* **Purpose:** Generates scoped, passwordless/OTP review URLs for non-HR internal reviewers (e.g., Risk Committee) and external hiring leads without requiring paid `hcm_employees` seats.
* **Anatomy:**
  * Scope Selector: Single Candidate Packet vs. Anonymized Shortlist.
  * Expiry Picker: `24h`, `48h`, `72h` (default max `72h`).
  * Field-Level Redaction Preview (Locked On by Default): Read-only checklist confirming `Legal Name`, `National ID (CCCD)`, `Phone / Email`, and `Compensation Band` are masked prior to link generation.
  * Token Output Bar: One-click copy URL + `Revoke Active Link` control + immutable issuance audit log confirmation.

---

## 6. Engineering Handoff: Copy-Paste Tokens & Tailwind Config

### 6.1 `tokens.css`

```css
/* ==========================================================================
   Pragmati Design System v2.0 — Core Design Tokens (Light Mode · Desktop)
   Owner: Product Design (ORG-RD-02) | Target: pragmati-react-workbench
   ========================================================================== */

@import url('https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700&family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap');

:root {
  /* --- Brand: Modern Precision Teal --- */
  --prg-brand-primary: #0f766e;
  --prg-brand-hover: #0d9488;
  --prg-brand-pressed: #115e59;
  --prg-brand-subtle: #f0fdfa;
  --prg-brand-border: #99f6e4;

  /* --- Neutrals: Blue-Slate --- */
  --prg-bg-canvas: #f8fafc;
  --prg-bg-surface: #ffffff;
  --prg-bg-muted: #f1f5f9;
  --prg-border-default: #e2e8f0;
  --prg-border-strong: #cbd5e1;
  --prg-text-primary: #0f172a;
  --prg-text-secondary: #334155;
  --prg-text-muted: #64748b;
  --prg-text-disabled: #94a3b8;

  /* --- Probabilistic AI Accent (Restrained Slate-Indigo; No Gradients) --- */
  --prg-ai-accent: #4338ca;
  --prg-ai-bg: #eef2ff;
  --prg-ai-border: #c7d2fe;

  /* --- Locked AI Confidence Bands (DOC-GOV-2026-3.3) --- */
  --prg-band-a-solid: #059669;
  --prg-band-a-text: #065f46;
  --prg-band-a-bg: #ecfdf5;
  --prg-band-a-border: #a7f3d0;

  --prg-band-b-solid: #d97706;
  --prg-band-b-text: #92400e;
  --prg-band-b-bg: #fffbeb;
  --prg-band-b-border: #fde68a;

  --prg-band-c-solid: #475569;
  --prg-band-c-text: #334155;
  --prg-band-c-bg: #f1f5f9;
  --prg-band-c-border: #cbd5e1;

  --prg-band-d-solid: #dc2626;
  --prg-band-d-text: #991b1b;
  --prg-band-d-bg: #fef2f2;
  --prg-band-d-border: #fecaca;

  /* --- Operational & Info Semantics --- */
  --prg-info-solid: #0369a1;
  --prg-info-text: #075985;
  --prg-info-bg: #f0f9ff;
  --prg-info-border: #bae6fd;

  --prg-lock-solid: #b91c1c;
  --prg-lock-text: #7f1d1d;
  --prg-lock-bg: #fef2f2;
  --prg-lock-border: #fca5a5;

  /* --- Typography (Bilingual VN/EN Parity) --- */
  --prg-font-sans: 'Inter', 'Be Vietnam Pro', -apple-system, BlinkMacSystemFont, sans-serif;
  --prg-font-mono: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;

  --prg-lh-heading: 1.35;
  --prg-lh-body: 1.5;
  --prg-lh-compact: 1.45; /* Minimum floor for Vietnamese diacritic safety */

  /* --- Compact Enterprise Density & Shell Dimensions --- */
  --prg-rail-width-expanded: 220px;
  --prg-rail-width-collapsed: 56px;
  --prg-topbar-height: 48px;
  --prg-row-height-compact: 38px;
  --prg-control-height: 32px;
  --prg-gutter: 16px;

  /* --- Sharp Enterprise Radii --- */
  --prg-radius-sm: 4px;
  --prg-radius-md: 6px;
  --prg-radius-lg: 8px;

  /* --- VDI-Safe Flat Elevation (Zero Blur) --- */
  --prg-shadow-none: none;
  --prg-shadow-sticky: 0 1px 2px rgba(15, 23, 42, 0.05);
  --prg-shadow-overlay: 0 4px 12px rgba(15, 23, 42, 0.1);
  --prg-scrim: rgba(15, 23, 42, 0.45);

  /* --- Z-Index Scale --- */
  --prg-z-sticky: 10;
  --prg-z-banner: 20;
  --prg-z-drawer: 40;
  --prg-z-modal: 50;
  --prg-z-toast: 60;

  /* --- Motion (VDI-Safe) --- */
  --prg-transition-fast: 120ms ease-out;
}

/* Global Bilingual & Numeric Guardrails */
body {
  font-family: var(--prg-font-sans);
  font-size: 13px;
  line-height: var(--prg-lh-body);
  color: var(--prg-text-primary);
  background-color: var(--prg-bg-canvas);
  -webkit-font-smoothing: antialiased;
}

.prg-tabular {
  font-variant-numeric: tabular-nums;
}

.prg-focus-ring:focus-visible {
  outline: 2px solid var(--prg-brand-primary);
  outline-offset: 1px;
}
```

### 6.2 `tailwind.config.ts`

```ts
import type { Config } from 'tailwindcss';

const config: Config = {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        prg: {
          brand: {
            DEFAULT: 'var(--prg-brand-primary)',
            hover: 'var(--prg-brand-hover)',
            pressed: 'var(--prg-brand-pressed)',
            subtle: 'var(--prg-brand-subtle)',
            border: 'var(--prg-brand-border)',
          },
          canvas: 'var(--prg-bg-canvas)',
          surface: 'var(--prg-bg-surface)',
          muted: 'var(--prg-bg-muted)',
          border: {
            DEFAULT: 'var(--prg-border-default)',
            strong: 'var(--prg-border-strong)',
          },
          ink: {
            primary: 'var(--prg-text-primary)',
            secondary: 'var(--prg-text-secondary)',
            muted: 'var(--prg-text-muted)',
            disabled: 'var(--prg-text-disabled)',
          },
          ai: {
            accent: 'var(--prg-ai-accent)',
            bg: 'var(--prg-ai-bg)',
            border: 'var(--prg-ai-border)',
          },
          bandA: {
            solid: 'var(--prg-band-a-solid)',
            text: 'var(--prg-band-a-text)',
            bg: 'var(--prg-band-a-bg)',
            border: 'var(--prg-band-a-border)',
          },
          bandB: {
            solid: 'var(--prg-band-b-solid)',
            text: 'var(--prg-band-b-text)',
            bg: 'var(--prg-band-b-bg)',
            border: 'var(--prg-band-b-border)',
          },
          bandC: {
            solid: 'var(--prg-band-c-solid)',
            text: 'var(--prg-band-c-text)',
            bg: 'var(--prg-band-c-bg)',
            border: 'var(--prg-band-c-border)',
          },
          bandD: {
            solid: 'var(--prg-band-d-solid)',
            text: 'var(--prg-band-d-text)',
            bg: 'var(--prg-band-d-bg)',
            border: 'var(--prg-band-d-border)',
          },
          info: {
            solid: 'var(--prg-info-solid)',
            text: 'var(--prg-info-text)',
            bg: 'var(--prg-info-bg)',
            border: 'var(--prg-info-border)',
          },
          lock: {
            solid: 'var(--prg-lock-solid)',
            text: 'var(--prg-lock-text)',
            bg: 'var(--prg-lock-bg)',
            border: 'var(--prg-lock-border)',
          },
        },
      },
      fontFamily: {
        sans: ['Inter', 'Be Vietnam Pro', '-apple-system', 'BlinkMacSystemFont', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
      fontSize: {
        'prg-title': ['20px', { lineHeight: '1.35', fontWeight: '600' }],
        'prg-section': ['15px', { lineHeight: '1.40', fontWeight: '600' }],
        'prg-body': ['13px', { lineHeight: '1.50' }],
        'prg-table': ['12.5px', { lineHeight: '1.45' }],
        'prg-label': ['12px', { lineHeight: '1.45', fontWeight: '600' }],
        'prg-mono': ['11.5px', { lineHeight: '1.45', fontWeight: '500' }],
      },
      borderRadius: {
        'prg-sm': '4px',
        'prg-md': '6px',
        'prg-lg': '8px',
      },
      boxShadow: {
        'prg-sticky': '0 1px 2px rgba(15, 23, 42, 0.05)',
        'prg-overlay': '0 4px 12px rgba(15, 23, 42, 0.10)',
      },
      spacing: {
        'prg-rail': '220px',
        'prg-rail-collapsed': '56px',
        'prg-topbar': '48px',
        'prg-row': '38px',
      },
    },
  },
  plugins: [],
};

export default config;
```

### 6.3 Quick Implementation Checklist for Engineers

* **Do** use `1px solid #E2E8F0` borders instead of box-shadows on cards and panels to keep Citrix VDI compression crisp.
* **Do** pair `tabular-nums` with every score, cost, latency, and timestamp cell.
* **Do** render `CV-INGEST-BADGE` on every candidate row/card so silent `4,096`-character truncation is visibly impossible.
* **Don't** apply `uppercase` utility classes to Vietnamese table headers, tabs, or status badges.
* **Don't** apply `backdrop-blur-*` on modal scrims or drawers.
* **Don't** auto-reject Band C/D candidates or hide `AI-EvidenceCard` provenance spans behind click-only tooltips—keep Claim, Source Span, and Missing Signals scannable on open.