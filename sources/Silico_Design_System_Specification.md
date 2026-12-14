# Silico Design System Specification (`v1.0 — FDE White-Label Theme & Standalone Override Pack`)

| Field | Specification |
| :---- | :---- |
| **Document ID** | `SIL-DS-2026-v1.0` (Optional FDE White-Label Extension of `PRG-DS-2026-v2.0`) |
| **Relationship to Pragmati Core** | **Layered Override — Not a Fork.** Inherits `60%–75%` of its component primitives, accessibility rules, and AI trust contracts from `PRG-DS-2026-v2.0`, overriding only brand tokens, shell layout, density, terminology, and Silico-specific standalone adapters |
| **Target Environment** | Dual-monitor MacBook Pro / Ubuntu workstations (`16–32 GB RAM`, `500 Mbps` fiber, `1440x900` to `2560x1440` viewports) \+ unmanaged foreign US/EU client laptops on corporate VPNs |
| **Color Mode** | Crisp Light Mode (high-contrast tech workbench aesthetic) |
| **Deployment Mode** | `tenant_mode = 'standalone'` (Zero Pragmati Core HCM / `PeopleCore` / `VN-PaySync` chrome) |

## 1\. Strategic Framing & Override Boundaries

Silico is a 1,900-engineer offshore software delivery hub across 18 recruiting pods fulfilling US, EU, and Singapore enterprise accounts. Unlike Carbon Bank’s regulated Citrix VDI banking environment, Silico’s delivery leads and foreign client VPs of Engineering expect a fast, modern, proprietary-feeling engineering talent platform—free of Pragmati HCM logos, Vietnamese payroll menus, or HR department codes.

To enforce the **60%–75% Shared Core** mandate during live FDE prototypes, this system draws a strict architectural boundary between **locked Pragmati Core invariants** and **allowed Silico tenant overrides**:

| Layer | Locked in Pragmati Core (`60%–75%` Shared) | Overridden for Silico (`25%–40%` Tenant Config) |
| :---- | :---- | :---- |
| **Color Semantics** | All 4 AI Confidence Bands (`#059669`, `#D97706`, `#475569`, `#DC2626`), error/info semantics, and `>= 4.5:1` WCAG AA contrast | Brand primary/hover/subtle accents (`Electric Cobalt`), neutral canvas/border tint (`Zinc-Graphite`), and dark-ink top bar |
| **Typography & Bilingual** | `Inter` \+ `Be Vietnam Pro` body/table parity, `JetBrains Mono` citations, `line-height >= 1.45`, `tabular-nums`, and Vietnamese uppercase ban | Optional `Plus Jakarta Sans` geometric display font for page titles, white-label headers, and guest shortlist hero cards |
| **Layout & Density** | Underlying React primitives (`react-window` virtualized table, drawers, modals, `AI-EvidenceCard`, `ATS-AsyncBatchDrawer`, `CV-INGEST-BADGE`) | **Top-Navigation-Only (`56px`) Shell** (suppresses left rail & all Core HCM modules) \+ **Comfortable Modern Density** (`44px` table rows, `36px` controls, `6px–8px` radii) |
| **Trust & Guardrails** | 3-Part Provenance Rule, zero autonomous rejections, backend PII stripping, pre-filtered `pgvector` RLS, and SHA-256 Redis caching | Silico-specific adapters: 1-click server-side blind CV redactor, blind multi-pod Soft/Hard locks, Bench ERP roll-off/webhook pills, Codility/English tags, and silent recruiter caching (no cost-warning popups) |

## 2\. Visual Token Overrides (Electric Cobalt & Zinc-Graphite)

Silico replaces Pragmati’s institutional Teal/Blue-Slate palette with a sharper, modern software-engineering palette so toggling `data-tenant="silico"` produces an unmistakable visual transformation in live demos without touching component markup.

### 2.1 Brand & Neutral Token Overrides

| Token Role | CSS Variable (Overrides `tokens.css`) | Pragmati Default | Silico Override | Usage |
| :---- | :---- | :---- | :---- | :---- |
| **Brand Primary** | `--prg-brand-primary` | `#0F766E` (Teal) | **`#2563EB`** (Electric Cobalt) | Primary CTAs, active nav tabs, focus rings, pod badges |
| **Brand Hover** | `--prg-brand-hover` | `#0D9488` | **`#1D4ED8`** | Hover state on primary actions and links |
| **Brand Pressed** | `--prg-brand-pressed` | `#115E59` | **`#1E40AF`** | Active/pressed state |
| **Brand Subtle Bg** | `--prg-brand-subtle` | `#F0FDFA` | **`#EFF6FF`** | Selected candidate row, active filter chip fill |
| **Brand Subtle Border** | `--prg-brand-border` | `#99F6E4` | **`#BFDBFE`** | Selected row accent, client-pod tag outline |
| **Canvas Background** | `--prg-bg-canvas` | `#F8FAFC` | **`#FAFAFA`** | Neutral zinc-white workspace canvas |
| **Surface Default** | `--prg-bg-surface` | `#FFFFFF` | **`#FFFFFF`** | Cards, blind CV preview canvas, drawers, modals |
| **Surface Muted** | `--prg-bg-muted` | `#F1F5F9` | **`#F4F4F5`** | Table headers, secondary pills, disabled fills |
| **Border Default** | `--prg-border-default` | `#E2E8F0` | **`#E4E4E7`** | Crisp `1px` neutral borders |
| **Border Strong** | `--prg-border-strong` | `#CBD5E1` | **`#D4D4D8`** | Inputs, interactive card hovers, dividers |
| **Text Primary** | `--prg-text-primary` | `#0F172A` | **`#09090B`** | Headings, candidate handles/names, primary values |
| **Text Secondary** | `--prg-text-secondary` | `#334155` | **`#3F3F46`** | Body copy, skill rationales, rubric notes |
| **Text Muted** | `--prg-text-muted` | `#64748B` | **`#71717A`** | Timestamps, secondary metadata, placeholders |
| **Top-Nav Chrome Bg** | `--sil-topnav-bg` *(New)* | N/A | **`#18181B`** (Deep Graphite) | High-contrast top utility bar anchoring Silico’s white-label identity |
| **AI Surface Accent** | `--prg-ai-accent` | `#4338CA` | **`#4F46E5`** | Restrained indigo left-edge accent for `AI-EvidenceCard` |

*Locked Semantic Tokens (Do Not Override):* `--prg-band-a-solid` (`#059669`), `--prg-band-b-solid` (`#D97706`), `--prg-band-c-solid` (`#475569`), `--prg-band-d-solid` (`#DC2626`) remain identical to Pragmati Core so AI calibration means the exact same thing across every tenant.

### 2.2 Multi-Pod & Supply-State Semantic Additions

| Semantic State | CSS Variable | Solid Hex | Text Hex | Surface Bg | Border Hex | Usage |
| :---- | :---- | :---- | :---- | :---- | :---- | :---- |
| **Internal Bench Supply** | `--sil-bench-*` | `#0284C7` | `#075985` | `#F0F9FF` | `#BAE6FD` | Rolling-off Silico engineers synced from Bench-Allocation ERP |
| **Pod Soft-Lock (Interviewing)** | `--sil-lock-soft-*` | `#D97706` | `#92400E` | `#FFFBEB` | `#FDE68A` | Active final-stage submittal in another pod (client name hidden) |
| **Pod Hard-Lock / Placed** | `--sil-lock-hard-*` | `#DC2626` | `#991B1B` | `#FEF2F2` | `#FECACA` | Offer accepted or placed in another pod (blocks new submittals) |
| **Redaction Verified (Clean)** | `--sil-redacted-*` | `#059669` | `#065F46` | `#ECFDF5` | `#A7F3D0` | Backend anti-poaching PII strip confirmed (`0` residual tokens) |
| **Agency Owned (180d Clock)** | `--sil-agency-*` | `#7C3AED` | `#5B21B6` | `#F5F3FF` | `#DDD6FE` | Candidate submitted via one of 8 external headhunter agencies |

### 2.3 Breathable Modern Density, Typography & Elevation Overrides

Because Silico’s 18 pods run on dual-monitor MacBook Pro and Ubuntu workstations rather than `1366x768` Citrix VDI thin clients, Silico activates Pragmati’s exploratory **Comfortable Modern Density** tier:

* **Display Typography:** `'Plus Jakarta Sans', 'Inter', 'Be Vietnam Pro', sans-serif` for page titles (`22px / 600`) and guest portal headers; body, tables, and Vietnamese diacritic safeguards (`line-height >= 1.45`, no Vietnamese `uppercase`, `tabular-nums`) stay locked to Pragmati Core.  
* **Spacing & Control Sizing:**  
  * Table row height: **`44px`** (up from `38px` compact default)  
  * Button & input height: **`36px`** (up from `32px`)  
  * Card padding & layout gutters: **`20px`** (up from `16px`)  
* **Geometry & Elevation:**  
  * `--prg-radius-sm`: `6px` (buttons, inputs, badges)  
  * `--prg-radius-md`: `8px` (cards, drawers, panels)  
  * `--prg-radius-lg`: `12px` (modals, guest shortlist cards)  
  * Subtle elevation permitted on MacBook/web surfaces (`0 1px 3px rgba(9, 9, 11, 0.06), 0 1px 2px rgba(9, 9, 11, 0.04)`), still avoiding heavy WebGL or expensive blur animations.

### 2.4 Domain Terminology Mapping (Zero-HCM Standalone Copy)

Every shared UI template pulls labels through a tenant terminology dictionary so Core HCM jargon never leaks into Silico’s workspace:

| Core Key | Pragmati (`hcm_coupled`) Label | Silico (`standalone`) Label |
| :---- | :---- | :---- |
| `org_scope` | Org Unit / Branch | **Client Pod** (`pod_us_fintech`, `pod_eu_retail`) |
| `position_budget` | Position Budget (`hcm_positions`) | *Suppressed — Hidden in UI* |
| `requisition` | Job Requisition | **Pod Demand / Role** |
| `hiring_manager` | Branch Hiring Manager | **Client Engineering Lead** |
| `approver_gate` | Branch \+ Risk Committee | **Delivery Pod Lead \+ Client Review** |
| `candidate_source_internal` | Internal Mobility Transfer | **Internal Bench (Rolling Off)** |
| `downstream_sync` | `VN-PaySync` Pre-Payroll Handoff | **Bench-Allocation ERP Sync** |
| `footer_brand` | Pragmati TalentFlow HCM | **Silico Talent Platform** *(100% White-Label)* |

## 3\. Standalone Shell & White-Label Guest Portal

### 3.1 Top-Navigation-Only Workbench Shell (`56px`)

Silico drops the collapsible `220px` left rail entirely to maximize horizontal width for side-by-side **120-CV Shortlist Table \+ Blind CV / Evidence Inspector** workflows:

* **Top Navigation Bar (`56px`, `#18181B` Deep Graphite background, `#FFFFFF` text):**  
  * **Left:** Silico Geometric Wordmark (`SILICO TALENT`) \+ **Client Pod Scope Switcher** dropdown (`US FinTech Pod · Isolated RLS`, `EU Retail Pod`, `SG Cloud Pod`) so pod boundaries are visibly reinforced at all times.  
  * **Center:** 4 focused navigation links only — `Active Demands`, `Unified Talent Pool` *(External \+ Bench)*, `Shortlists & Guest Links`, `ERP Webhooks`. Zero links to `PeopleCore`, `VN-PaySync`, `TimeGrid`, or `PerfCycle 360`.  
  * **Right:** `SIL-ErpSyncPill` (`Bench ERP · 142ms`), Pod RLS Lock Indicator (`Pod Isolation Active`), `EN | VI` switcher, Recruiter Avatar.  
* **Recruiter FinOps Silence Rule:** `FinOps-CostGuardPill` and blocking `$0.25` spend popups are **suppressed for daily recruiters** so 5-tab, 15-tweak shortlist sprints stay instant. Instead, filter clicks show a quiet inline `Instant Cached` status dot; quota meters remain visible exclusively in Admin / Delivery Director / FDE Inspector views.

### 3.2 100% White-Label External US/EU Client Shortlist Portal

Designed for VPs of Engineering in New York, Berlin, or Singapore opening a passwordless tokenized link (`0%` HTTP 403):

* **Zero Pragmati Chrome:** Header carries **Silico** branding \+ Client Pod label (`Prepared for US FinTech Pod · Senior Go/K8s Engineers`) with zero mention of Pragmati, Vietnamese payroll, or HR seat logins.  
* **Top Governance Strip (`40px`, `#EFF6FF` / `#BFDBFE` border):** `Scoped Read-Only Shortlist · Expires in 71h 18m · Candidate Identity & Contact Info Stripped Server-Side (Anti-Poaching & GDPR Compliant)`.  
* **Split-Pane Client Evaluation Layout (`max-width: 1280px`):**  
  * **Left Rail (`320px`):** Anonymized candidate list (`Engineer #01 — Principal Java Architect`, `Engineer #02 — Staff Go/K8s Engineer`) displaying Band A–D badge, `Codility` status pill, `English Readiness` tag, and `Available / Bench` indicator.  
  * **Right Canvas:** Server-redacted Silico-branded blind technical profile \+ 3-Part `AI-EvidenceCard` citations \+ collapsible structured feedback card.  
* **Sticky Bottom Action Bar:** One-click **`Request Interview`**, **`Hold / Keep in Pool`**, or **`Pass (Log 1-Line Tech Reason)`** so valuable client technical vetting enriches Silico’s shared candidate pool instead of vanishing in Slack.

## 4\. Tier 2 — Silico Standalone & Multi-Pod Domain Patterns

These six Silico patterns compose directly onto Pragmati’s shared core primitives (`ATS-AsyncBatchDrawer`, `AI-EvidenceCard`, `CV-INGEST-BADGE`, `Guest-ReviewTokenModal`):

### 4.1 `SIL-BlindCVRedactor` (1-Click Server-Side CV Anonymizer & Anti-Poaching Preview)

* **Purpose:** Replaces banned public ChatGPT and 20–40 min/CV manual Word redaction with a deterministic, server-side 1-click blind profile generator (`<= 15 min` per 8-CV batch).  
* **Anti-Poaching Rule:** Never uses CSS `filter: blur()` or hidden DOM nodes—the backend strips PII before returning the preview JSON or rendering the downloadable PDF.  
* **Anatomy:**  
  * Split-screen modal or wide drawer (`960px` on wide displays): **Left Pane** \= Raw Extracted CV (highlighted redaction hits); **Right Pane** \= Live Silico-Branded Blind Summary (editable before export).  
  * **Automated Scrub Verification Strip:** Displays green pill `Residual PII Scan: PASS (14 tokens stripped)` with itemized checklist chips: `Legal Name`, `Phone & Email`, `Header/Footer Text`, `PDF Metadata`, `GitHub / LinkedIn URLs`, `NDA Client / Employer Aliases`.  
  * **Footer Actions:** `Regenerate Blind PDF (Silico Template)` and `Add to Client Guest Shortlist`.

### 4.2 `SIL-PodLockBadge` & `SIL-CollisionBanner` (Blind Multi-Pod Availability Locking)

* **Purpose:** Eliminates Availability Gap \#2 (double-pitched engineers and late EU/US VP interview cancellations) while strictly preserving cross-client NDAs.  
* **State Matrix:**  
  * `Available` (`#ECFDF5` / `#065F46`): Open for submittal to any pod.  
  * `Soft-Locked` (`#FFFBEB` / `#92400E`): *"Interviewing in another delivery pod · Review window: 48h"* — displays an amber inline `SIL-CollisionBanner` warning Pod B before booking client rounds, **never revealing Pod A’s client name**.  
  * `Hard-Locked` (`#FEF2F2` / `#991B1B`): *"Offer Accepted in another delivery pod"* — disables the `Submit to Client Pod` button automatically.  
  * `Placed` (`#F4F4F5` / `#3F3F46`): Auto-cancels competing pending submittals and dispatches Bench ERP placement webhook.

### 4.3 `SIL-BenchSupplyTag` (Rolling-Off Internal Bench Discovery)

* **Purpose:** Solves Availability Gap \#1 (`~50%` of Silico placements) by making rolling-off engineers from Silico’s Bench-Allocation ERP instantly searchable across all 18 pods alongside external CVs.  
* **Visual Pattern:** Crisp sky-blue badge (`#F0F9FF` / `#075985` / `#BAE6FD` border) pinned directly beneath the candidate name: `Internal Bench · Rolling Off in 14d (26 Dec 2026)` \+ quick-filter toggle in the Unified Talent Pool (`Include Bench Roll-Offs [24]`).

### 4.4 `SIL-QualitySignalStrip` (Codility & Client-Readiness Vetting)

* **Purpose:** Prevents embarrassing client submissions (such as pitching a `91%` AI-matched engineer who failed Codility 4 days earlier) and tackles the `40%` first-5-minute US client rejection rate.  
* **Anatomy:** Compact horizontal pill row pinned inside the candidate table row and `AI-EvidenceCard` header:  
  * **Coding Assessment Pill:** `Codility: 92/100 (PASS)` in emerald OR `Codility: 41/100 (FAIL — 4d ago)` in crimson (triggers an automatic inline caution banner if a recruiter attempts to shortlist a failed candidate).  
  * **Communication Rubric Pill:** `English: C1 Client-Ready` (structured 4-tier rubric replacing subjective `"OK-ish"` Excel notes) \+ optional redacted 60-second audio-sample link in the guest portal.

### 4.5 `SIL-AgencyOwnershipPill` (Headhunter Fee-Dispute Shield)

* **Purpose:** Prevents `$15K` duplicate fee disputes across Silico’s 8 external headhunter agencies (`agency-intake@silico.vn`, `30%` of hard Rust/AI hires).  
* **Visual Pattern:** Muted violet chip (`#F5F3FF` / `#5B21B6`): `Agency: ApexTech VN · Owned until 10 Jun 2027` \+ duplicate alert banner if an internal sourcer or second agency attempts to upload the same email/phone/LinkedIn hash inside the 180-day protection window.

### 4.6 `SIL-ErpSyncPill` (Bench-Allocation ERP Webhook Health & Nightly Lock Guard)

* **Purpose:** Gives CTO Jason Dang (`SH-7`) and Pod Leads transparent visibility into `<500ms` Bench ERP synchronization while cleanly handling Silico’s `01:00–01:30 ICT` nightly maintenance lock and `HTTP 409 Conflict` duplicate rules.  
* **States:**  
  * *Healthy:* Emerald dot \+ `Bench ERP Synced · 142ms · v2.1 Schema`  
  * *Nightly Lock Queued (`01:00–01:30 ICT`):* Amber pill \+ `ERP Maintenance Lock — 3 Events Queued (Auto-Retry 01:31 ICT)`  
  * *Idempotent Duplicate (`HTTP 409` Handled):* Muted slate audit note inside webhook drawer (`Duplicate Event ID Acknowledged — No Double Allocation`).

## 5\. Engineering Handoff: Drop-In White-Label Override Pack

Drop `silico-theme.css` right after Pragmati’s `tokens.css`. Toggling `document.documentElement.dataset.tenant = 'silico'` switches branding, density, typography, and radii live at runtime with **zero component duplication**.

### 5.1 `silico-theme.css` (Layer Directly Over Pragmati `tokens.css`)

```css
/* ==========================================================================
   Silico Design System v1.0 — FDE White-Label Theme Override Layer
   Requires: tokens.css (Pragmati Design System v2.0 Base)
   Activate: <html data-tenant="silico">
   ========================================================================== */

@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@500;600;700&display=swap');

:root[data-tenant='silico'] {
  /* --- Brand Override: Electric Cobalt --- */
  --prg-brand-primary: #2563eb;
  --prg-brand-hover: #1d4ed8;
  --prg-brand-pressed: #1e40af;
  --prg-brand-subtle: #eff6ff;
  --prg-brand-border: #bfdbfe;

  /* --- Neutral Override: Crisp Zinc-Graphite --- */
  --prg-bg-canvas: #fafafa;
  --prg-bg-surface: #ffffff;
  --prg-bg-muted: #f4f4f5;
  --prg-border-default: #e4e4e7;
  --prg-border-strong: #d4d4d8;
  --prg-text-primary: #09090b;
  --prg-text-secondary: #3f3f46;
  --prg-text-muted: #71717a;
  --prg-text-disabled: #a1a1aa;

  /* --- AI Surface Accent (Matches Cobalt Workbench; 4 AI Bands Remain LOCKED) --- */
  --prg-ai-accent: #4f46e5;
  --prg-ai-bg: #eef2ff;
  --prg-ai-border: #c7d2fe;

  /* --- Silico-Specific Shell & Supply Semantics --- */
  --sil-topnav-bg: #18181b;
  --sil-topnav-text: #fafafa;
  --sil-topnav-muted: #a1a1aa;

  --sil-bench-solid: #0284c7;
  --sil-bench-text: #075985;
  --sil-bench-bg: #f0f9ff;
  --sil-bench-border: #bae6fd;

  --sil-lock-soft-solid: #d97706;
  --sil-lock-soft-text: #92400e;
  --sil-lock-soft-bg: #fffbeb;
  --sil-lock-soft-border: #fde68a;

  --sil-lock-hard-solid: #dc2626;
  --sil-lock-hard-text: #991b1b;
  --sil-lock-hard-bg: #fef2f2;
  --sil-lock-hard-border: #fecaca;

  --sil-agency-solid: #7c3aed;
  --sil-agency-text: #5b21b6;
  --sil-agency-bg: #f5f3ff;
  --sil-agency-border: #ddd6fe;

  /* --- Typography Override (Display Only; Body Keeps Bilingual Inter + Be Vietnam Pro) --- */
  --sil-font-display: 'Plus Jakarta Sans', 'Inter', 'Be Vietnam Pro', sans-serif;

  /* --- Breathable Modern Density & Top-Nav Shell Overrides --- */
  --prg-rail-width-expanded: 0px;
  --prg-rail-width-collapsed: 0px;
  --prg-topbar-height: 56px;
  --prg-row-height-compact: 44px;
  --prg-control-height: 36px;
  --prg-gutter: 20px;

  /* --- Modern Software Radii & Subtle Elevation --- */
  --prg-radius-sm: 6px;
  --prg-radius-md: 8px;
  --prg-radius-lg: 12px;
  --prg-shadow-card: 0 1px 3px rgba(9, 9, 11, 0.06), 0 1px 2px rgba(9, 9, 11, 0.04);
}

:root[data-tenant='silico'] h1,
:root[data-tenant='silico'] .sil-display-title {
  font-family: var(--sil-font-display);
  letter-spacing: -0.015em;
}
```

### 5.2 `tenant-config.ts` (Runtime Mode, Terminology & Feature-Flag Adapter)

```ts
export type TenantId = 'carbon_bank' | 'silico';

export interface TenantUIConfig {
  tenantId: TenantId;
  tenantMode: 'hcm_coupled' | 'standalone';
  brandName: string;
  shellLayout: 'left_rail' | 'top_nav';
  density: 'compact' | 'comfortable';
  showCoreHcmChrome: boolean;
  showRecruiterFinOpsPopups: boolean;
  terminology: {
    orgScope: string;
    requisition: string;
    reviewerRole: string;
    internalSupply: string;
    downstreamSync: string;
  };
  adapters: {
    blindCvRedactor: boolean;
    multiPodLocking: boolean;
    benchErpWebhook: boolean;
    vnPaySyncLockGuard: boolean;
    matrixApprovalDag: boolean;
  };
}

export const TENANT_CONFIGS: Record<TenantId, TenantUIConfig> = {
  carbon_bank: {
    tenantId: 'carbon_bank',
    tenantMode: 'hcm_coupled',
    brandName: 'Pragmati TalentFlow',
    shellLayout: 'left_rail',
    density: 'compact',
    showCoreHcmChrome: true,
    showRecruiterFinOpsPopups: true,
    terminology: {
      orgScope: 'Branch / Org Unit',
      requisition: 'Job Requisition',
      reviewerRole: 'Operational Risk Committee',
      internalSupply: 'Internal Mobility Transfer',
      downstreamSync: 'VN-PaySync Pre-Payroll',
    },
    adapters: {
      blindCvRedactor: false,
      multiPodLocking: false,
      benchErpWebhook: false,
      vnPaySyncLockGuard: true,
      matrixApprovalDag: true,
    },
  },
  silico: {
    tenantId: 'silico',
    tenantMode: 'standalone',
    brandName: 'Silico Talent Platform',
    shellLayout: 'top_nav',
    density: 'comfortable',
    showCoreHcmChrome: false,
    showRecruiterFinOpsPopups: false,
    terminology: {
      orgScope: 'Client Pod',
      requisition: 'Pod Demand',
      reviewerRole: 'External Client Engineering Lead',
      internalSupply: 'Internal Bench (Rolling Off)',
      downstreamSync: 'Bench-Allocation ERP',
    },
    adapters: {
      blindCvRedactor: true,
      multiPodLocking: true,
      benchErpWebhook: true,
      vnPaySyncLockGuard: false,
      matrixApprovalDag: false,
    },
  },
};

export function applyTenantTheme(tenantId: TenantId): TenantUIConfig {
  if (tenantId === 'silico') {
    document.documentElement.dataset.tenant = 'silico';
  } else {
    delete document.documentElement.dataset.tenant;
  }
  return TENANT_CONFIGS[tenantId];
}
```

### 5.3 Quick Implementation Checklist for Learners Using the Silico Track

* **Do** apply `silico-theme.css` on top of Pragmati’s `tokens.css` rather than duplicating React components—this visually proves your **60%–75% Shared Core** to the VIP Jury.  
* **Do** verify zero Pragmati logos, `hcm_positions` inputs, or `VN-PaySync` banners appear anywhere in Silico’s workbench or External Client Shortlist Portal.  
* **Do** strip candidate names, phones, emails, headers/footers, and GitHub/LinkedIn URLs at the mock API / server layer inside `SIL-BlindCVRedactor` (never CSS blur).  
* **Do** keep `SIL-PodLockBadge` strictly NDA-blind (*"Locked by another active delivery pod"*, never naming the competing client).  
* **Don't** interrupt Silico recruiters with `$0.25` AI cost warning modals during rapid filter tweaks—rely on SHA-256 caching (`$0.00`) and keep FinOps telemetry inside the Admin / FDE Inspector Drawer.