Source: the official final showcase requirements document, received as `~/Downloads/final_showcase_requirements_document.md` on 9 Dec 2026 at 21:35 (GMT+7). Copied verbatim below the line.
It supersedes the dates and format in [../04-final-pitch/spec.md](../04-final-pitch/spec.md). Do not edit the text below the line.

---

# Forward Deployed Engineering (FDE) — Final Showcase Requirements Document

## 1. Overview & Showcase Goals

The **Final Deployment Showcase** is the capstone milestone of the Forward Deployed Engineering (FDE) program. Rather than presenting a standard software demo, learners operate as Forward Deployed Engineers stepping into an executive boardroom to win formal endorsement for deploying **Pragmati’s AI-Driven Applicant Tracking System (ATS)**. *(Note: All requirements, rubrics, and timelines below apply uniformly to every participating learner/squad.)*

Every submission and live presentation must achieve three core goals:

1. **Showcase Cross-Functional FDE Capabilities:** Demonstrate fluency across **Business Viability**, **Product & User Desirability**, and **Engineering Feasibility**—showing how technical decisions connect directly to commercial and operational reality.
2. **Showcase the FDE Problem-Solving Approach:** Prove mastery of the end-to-end FDE methodology—navigating ambiguity, validating hypotheses with stakeholders and users, managing trade-offs, and driving quantifiable business outcomes.
3. **Showcase High-Quality FDE Outputs:** Present a high-conviction, interactive prototype that demonstrates a deep understanding of the target businesses, end-users, recruiting operations, and scalable multi-client architecture.

---

## 2. Showcase Audience, VIP Jury Panel & Format

### Who Will Be in the Room
* **Hiring & Industry Leaders:** Business and engineering leaders from multiple companies actively looking to **hire FDEs** or **build internal FDE teams**. The showcase serves as both a capstone assessment and a direct career visibility platform.
* **VIP Jury Panel:** Senior industry leaders acting as a multi-stakeholder decision board. Panelists will interrogate learners from three distinct perspectives:
  * **Pragmati (Platform Leadership):** Evaluates platform scalability, architecture reuse (60%–75% shared core), SaaS unit economics (ARR, gross margins, LLM/compute DevEx), guardrails, and protection against bespoke customization traps.
  * **Silico (Client Stakeholder Perspective):** Evaluates workflow desirability, brand/white-label adaptability, onboarding friction, recruiter productivity, and operational ROI.
  * **Carbon Bank (Client Stakeholder Perspective):** Evaluates enterprise integration readiness, compliance/PII controls, operational reliability, risk mitigation, and measurable hiring impact.

### Live Showcase Format (25 Minutes per Slot)
* **15 Minutes (Hard Stop):** Executive Presentation + Live "Aha!" Prototype Demonstration.
* **10 Minutes:** Multi-Perspective VIP Jury Q&A and Deployment Negotiation. *(For multi-member squads, all members should be prepared to participate during Q&A.)*

---

## 3. Deliverable Scope & Format Guidelines

The final submission synthesizes all four weeks of FDE work into **two required deliverables** and **one optional backup deliverable**. *(Note: Learners do **not** need to re-submit separate Week 1–4 homework files; relevant insights, metrics, and validation outcomes must be synthesized directly into the final deck and prototype.)*

| Deliverable | Requirement Level | Accepted Format & Access Requirements | Purpose at the Final Showcase |
| :--- | :--- | :--- | :--- |
| **1. Presentation Deck** | **Mandatory** | **PDF** attachment or **view-accessible link** (Google Slides, Figma Slides, or Pitch) with permissions unlocked for reviewers. | Communicates the FDE problem-solving narrative, business case, 60%–75% shared-core strategy, user validation insights, architectural trade-offs, and deployment ask. |
| **2. Interactive Prototype** | **Mandatory** | **Live hosted URL** (strongly preferred—e.g., Vercel, Netlify, Replit, Figma interactive link) accessible without local setup. *If local-only, you must include a 3–5 minute screen-recording walkthrough for asynchronous review.* | Proves high-quality FDE execution live via the signature **"Aha!" critical-path flow**, brand/operational fit, telemetry measurability, and runtime guardrails. |
| **3. Codebase / Back-end Repository** | **Optional (Backup Only)** | Public or reviewer-accessible Git repository link with a brief `README`. | Unlikely to be requested live during the 15-minute slot; serves only as supporting technical evidence if the VIP Jury probes implementation details, mock services, or guardrails. |

---

## 4. Acceptance Criteria

To demonstrate genuine FDE value and qualify for the Final Showcase, submissions must satisfy the following core mandates and deliverable acceptance criteria.

### Core FDE Value Mandates

1. **60%–75% Shared Core Requirement (Cost Savings + Business Expansion):**
   * Every proposed solution **must achieve a 60%–75% shared core** across the AI-ATS feature, reserving the remaining **25%–40%** for client-specific configuration, integrations, and brand adaptation.
   * **How to Measure:** Measured across **functional modules, core recruiting workflows, backend/AI orchestration services, API contracts, and base UI components**—*not* literal lines of code.
   * **Why This Matters:** Learners must clearly quantify and visually distinguish *what is shared* vs. *what is configured/adapted* across clients to demonstrate tangible **R&D and maintenance cost savings** while unlocking **new commercial expansion opportunities** without turning Pragmati into a bespoke custom-development shop.

2. **Dual-Client Coverage Mandate (Silico & Carbon Bank):**
   * Submissions **must address both Silico and Carbon Bank** in their product, commercial, and architectural strategy.
   * **Allowed Prioritization Exception:** Learners may prioritize building/deploying for **one customer first** *only if* they present a rigorous justification grounded in both **Business Viability** (e.g., revenue payback, margin risk, go-to-market sequencing) and **Engineering Feasibility** (e.g., capacity constraints, integration complexity, data readiness) **AND** clearly demonstrate that the underlying 60%–75% shared-core architecture is ready to roll out to the second customer in the near future without major rework.

---

### A. Presentation Deck Acceptance Criteria

#### 1. FDE Approach & Executive Storytelling
* **Clear Narrative Structure:** Uses an executive-ready arc (e.g., Situation–Complication–Resolution or Pyramid Principle) that leads with the business problem and recommendation rather than a chronological list of features built.
* **Evidence of Validation:** Explicitly shows how assumptions were tested against clinic inputs, stakeholder feedback, and user/candidate validation—highlighting what changed as a result.

#### 2. Product & User Desirability
* **Grounded Personas & Journeys:** Clearly identifies key personas (Recruiters, Hiring Managers, Candidates) and pinpoints the exact operational bottlenecks being solved across Silico and Carbon Bank contexts.
* **UX Measurability Baseline:** Defines clear user experience targets using course frameworks (**E-E-S**, **HEART**, and/or **Kano Model**) tied directly to the critical path.
* **Closed-Loop Feedback Plan:** Briefly outlines how post-deployment user signals (In-App Telemetry + Customer Voice across Inner/Outer loops) will drive ongoing iterations.

#### 3. Business Viability & Quantifiable Outcomes
* **Dual-Sided Value Case:** Connects the solution to both **Pragmati’s platform economics** (cost savings from the **60%–75% shared core**, expansion vs. new-logo ARR, Gross Margin, LLM token/compute DevEx) and **Client Recruiting ROI** (e.g., Time-to-Hire, Time-to-Shortlist, Cost-per-Hire, Recruiter Capacity).
* **Prioritization Rationale (If Applicable):** If sequencing one client before the other, provides a clear commercial and capacity-backed rationale alongside the expansion path to the second client.
* **Mathematical Impact Statement:** Includes at least one clear, defensible impact equation linking technical delivery to business KPIs:
  $$\text{Technical Intervention} \rightarrow \Delta \text{ Leading Product/UX Metric} \rightarrow \Delta \text{ Lagging Business KPI}$$

#### 4. Engineering Feasibility, Trade-offs & Ask
* **Multi-Client Solution Architecture (60%–75% Shared Core Proof):** Clearly illustrates how the **60%–75% shared core** operates alongside modular adapters/configurations to serve both Silico and Carbon Bank (or cleanly onboard the second client in Phase 2) without forking into unmaintainable custom codebases.
* **Defensible Trade-offs & Risks:** Summarizes key **"Build vs. Buy"** / architectural decisions (ADRs), candidate **PII & data readiness** handling, and top technical/AI integration risks with concrete mitigations.
* **Clear Deployment Ask:** Closes with a realistic, phased rollout plan (e.g., pilot scope vs. full rollout) so stakeholders have a concrete decision to endorse.

---

### B. Interactive Prototype Acceptance Criteria

#### 1. Signature "Aha!" Critical-Path Flow
* **End-to-End & Impact-Focused:** Runs smoothly end-to-end without broken links, focusing on the high-leverage **"Aha!" workflow** that directly proves the Mathematical Impact Statement (rather than spending demo time on login screens or generic CRUD forms).
* **Operational & Data Realism:** Backed by realistic mock services/data pipelines reflecting updated Clean Data Room inputs (realistic requisitions, candidate profiles, HR workflows, and domain terminology).

#### 2. Design System & Multi-Client Brand Fit (Demonstrating Shared Core)
* **Pragmati Design System Alignment:** Adheres cleanly to the provided **Pragmati Design System** so the ATS feels native to Pragmati’s enterprise ecosystem.
* **Brand & Workflow Adaptability (Optional Silico Track):** Demonstrates how shared UI/workflow components seamlessly adapt across client configurations—including clean, token-based theme/configuration switching aligned with the provided **optional Silico Design System** if delivering a Silico-branded experience.

#### 3. Measurability & Live Telemetry
* **Live Instrumentation Proof:** Visibly demonstrates structured JSON telemetry events firing during key UI interactions (e.g., via an on-screen debug drawer, live console, or mini-dashboard) mapped directly to the defined UX and business metrics.

#### 4. Engineering Guardrails & Operational Controls
* **At Least One Active AI/HR Guardrail:** Demonstrates a deterministic safeguard in action (e.g., candidate PII masking prior to LLM scoring, resume prompt-injection defense, strict JSON rubric validation, or token/cost cap).
* **Graceful Degradation / Fallback State:** Shows how the UI and system recover cleanly when an AI call fails, times out, or returns low-confidence output.
* **Per-Tenant Operational Control:** Demonstrates a working feature flag or kill-switch enabling independent control of AI capabilities across clients.

---

### C. Optional Codebase / Back-end Acceptance Criteria *(Backup Only)*

* **Not Required for Live Presentation:** Learners should **not** plan to walk through code during the 15-minute showcase unless explicitly asked during Q&A.
* **Standby Readiness (If Submitted):** Accessible repository link with a brief `README` documenting the 60%–75% shared-core separation, architecture/API contract assumptions, runnable mock services or data pipelines, and any critical-path tests or LLM evaluation scripts used to verify the prototype.

---

### D. Live Delivery & Q&A Readiness Criteria

* **Time Discipline:** Presentation + live demo strictly fits within **15 minutes** with smooth transitions between slides and the live prototype.
* **Stakeholder Fluency:** Learners can confidently defend trade-offs in clear business and engineering language when questioned from the perspectives of **Pragmati**, **Silico**, and **Carbon Bank**.

---

## 5. Graduation Policy & Showcase Grading Rubric (1–5 Scale)

### Course Graduation vs. Final Showcase Qualification

| Outcome Tier | Requirement | Policy Details |
| :--- | :--- | :--- |
| **Course Graduation** *(Pass / Fail)* | **Complete Submission + Genuine Due Diligence** | Learners pass and graduate from the FDE program as long as they submit all mandatory deliverables by the deadline and demonstrate genuine FDE effort and original engineering/product thinking. Learners fail graduation **only** if they fail to submit or submit work showing no due diligence (e.g., unedited, generic AI-generated slop). |
| **Final Showcase Qualification** *(Competitive Gate)* | **$\ge 60\%$ Overall Score AND No Dimension $< 2$** | The **60% threshold** ($3.0 / 5.0$ weighted average or $12 / 20$ total points) applies **strictly to qualifying for the live Final Showcase** on Dec 19th. Additionally, no single rubric dimension may score below **2** (preventing major blind spots in engineering, business, or product readiness). Qualified learners who choose not to present live still graduate from the course. |

### Weighting & Score Calculation
* **Equal Dimension Weighting (25% Each):** All four evaluation dimensions carry an equal **25% weight** ($4 \times 25\% = 100\%$).
* **Overall Score Formula:**
  $$\text{Overall Score (\%)} = \left( \frac{0.25 \cdot S_{\text{Eng}} + 0.25 \cdot S_{\text{Biz}} + 0.25 \cdot S_{\text{Prod}} + 0.25 \cdot S_{\text{FDE}}}{5} \right) \times 100\%$$
* **Asynchronous Review Note for Dimension 4 (Dec 15–16 Gate):** During the pre-showcase qualification review, **FDE Delivery Approach** is evaluated on **deck narrative coherence (SCR / Pyramid Principle), clarity of FDE trade-offs & deployment ask, and how clearly the prototype demonstrates its "Aha!" flow** (an optional 3–5 minute walkthrough video link may be included to aid async review). Live 15-minute pacing and VIP Q&A handling are evaluated during compulsory rehearsals and the Dec 19th Showcase.

### Rating Scale Definitions
* **1 — Not Meeting Expectations:** Fundamental gaps in FDE readiness; does not meet baseline showcase standards.
* **2 — Developing:** Partially addresses requirements but contains noticeable gaps in rigor, cohesion, or execution.
* **3 — Meeting Expectations:** Solid, complete FDE execution satisfying all mandatory acceptance criteria cleanly.
* **4 — Exceeding Expectations:** Strong cross-functional synthesis with thoughtful trade-offs and high polish across most dimensions.
* **5 — Beyond Expectations:** Exceptional, boardroom-ready FDE caliber; immediately compelling to executive stakeholders and hiring leaders.

| Evaluation Dimension & Weight | 1 — Not Meeting Expectations | 3 — Meeting Expectations | 5 — Beyond Expectations |
| :--- | :--- | :--- | :--- |
| **1. Engineering Execution** *(25%)* | Architecture is generic, fragile, or relies on bespoke/forked builds failing the 60%–75% shared-core mandate. Prototype breaks or relies on static mocks with no live telemetry, missing AI/PII guardrails, or no fallback/kill-switch controls. | Clean modular architecture clearly demonstrating **60%–75% shared core** across modules/services/UI with documented API/data assumptions and Build vs. Buy rationale (supporting both Silico & Carbon Bank, or clear Phase 2 readiness). Interactive prototype runs smoothly end-to-end with realistic Clean Data Room inputs, live JSON telemetry firing, at least one active AI/PII guardrail, graceful degradation, and a working per-tenant kill-switch. | Production-minded, cleanly decoupled architecture (e.g., Ports & Adapters) where the **60%–75% shared core** is visibly proven in both system design and prototype behavior. Prototype feels enterprise-grade, seamlessly toggles client branding/configs, surfaces real-time telemetry tied directly to KPIs, and handles adversarial edge cases (e.g., PII redaction, prompt injection, or latency fallback) effortlessly. |
| **2. Business Understanding** *(25%)* | Treats the ATS purely as a coding exercise; lacks financial logic, ignores Pragmati’s platform unit economics, or proposes high-cost custom features that erode gross margins. Mathematical impact statement is missing or arbitrary. | Clearly balances **Pragmati platform viability** (cost savings from 60%–75% shared core, ARR impact, LLM/compute DevEx) and **Client ROI** across Silico and Carbon Bank (or provides a sound viability/feasibility justification for sequencing one first). Presents a logical, defensible Mathematical Impact Statement backed by reasonable unit-economic assumptions. | Demonstrates sharp commercial judgment across Pragmati, Silico, and Carbon Bank. Quantifies exact cost-saving leverage of the **60%–75% shared core** alongside margin protection and expansion upside; defends sequencing, pricing/ROI assumptions, and phased investment trade-offs effortlessly under tough CFO/executive Q&A. |
| **3. Product / User Understanding** *(25%)* | Generic personas and superficial workflows disconnected from real HR/recruiting operations. Ignores design system consistency, lacks UX measurement baselines, or shows little evidence of user/stakeholder validation. | Grounded personas and journeys addressing real recruiting/candidate friction across client contexts. Adheres cleanly to the Pragmati (and optional Silico) Design System, establishes clear UX baselines (E-E-S, HEART, Kano), incorporates clinic/validation feedback, and outlines a closed-loop feedback workflow. | Deep empathy for both enterprise HR operations and job candidates—the signature **"Aha!" flow** eliminates genuine workflow bottlenecks with intuitive explainability and trust cues. Demonstrates rigorous hypothesis-driven iteration directly traced to clinic inputs and user validation, paired with a crisp Inner/Outer telemetry feedback loop. |
| **4. FDE Delivery Approach** *(25%)* | Disorganized or feature-factory presentation ("here is what we built"); lacks executive framing, fails to connect slides to the prototype, exceeds the 15-minute live limit, or becomes defensive/vague during multi-stakeholder Q&A. | Structured executive narrative (SCR / Pyramid Principle) that cleanly ties the business case to the prototype, explains FDE trade-offs, and closes with a concrete phased deployment ask. *(Live)* Delivered within the 15-minute hard stop with smooth deck-to-demo flow and logical answers across Pragmati, Silico, and Carbon Bank Q&A. | Commands the room like a seasoned senior FDE. Seamlessly weaves business case, live "Aha!" proof, and technical reality into a persuasive story; proactively anticipates competing stakeholder tensions (Pragmati vs. Silico vs. Carbon Bank) and negotiates practical, feature-flagged deployment options that win immediate panel endorsement. |

---

## 6. Provided Resources & Compulsory Support

To ensure all learners operate on a level playing field and deliver executive-grade quality, the program provides the following extra supports:

1. **Design System Documentation *(Released at Saturday Clinic — Dec 12th)*:**
   * **Pragmati Design System Doc (Provided):** Official baseline styling, components, and UI patterns to ensure enterprise-grade visual consistency.
   * **Silico Design System Doc (Optional / Provided):** Available for learners choosing to demonstrate a white-labeled, Silico-branded standalone ATS experience.
2. **Clean Data Room *(Released at Saturday Clinic — Dec 12th)*:**
   * A consolidated, cleaned repository containing all updated clinic inputs, validated stakeholder constraints, and reference data so all learners work from one accurate source of truth.
   * *Note:* Direct links to the Clean Data Room and Design System Docs will be shared live during **this week’s Saturday Clinic (Saturday, Dec 12th)** and followed up via course communication channels.
3. **Rehearsal & Showcase Support — COMPULSORY (Online Only):**
   * **Format & Duration:** **Online only** (Zoom / Google Meet), **30–45 minutes per session**.
   * **Minimum Requirement:** Every learner/squad confirmed for the Final Showcase **must complete at least one compulsory rehearsal session** between **Thursday, Dec 17th and Friday, Dec 18th**. Booking slots will be shared immediately upon showcase confirmation on Dec 16th.
   * **Focus:** Dry-run timing verification (15-minute hard stop), deck narrative sharpening, live prototype stress-testing (including fallback/backup checks), and mock VIP Q&A coaching. Failure to complete at least one compulsory rehearsal session may result in removal from the live showcase lineup.

---

## 7. Key Dates, Submission Channel & Qualification Process

### Key Dates Summary *(All Cutoffs in GMT+7)*

| Milestone | Date & Cutoff Time | Channel & Action Required |
| :--- | :--- | :--- |
| **Supporting Docs Release** | **Saturday, Dec 12th** *(During Clinic)* | Links to Pragmati/Silico Design System Docs & Clean Data Room provided at the Saturday Clinic. |
| **Final Submission Deadline** | **Tuesday, Dec 15th — 11:59 PM GMT+7** | **Via Email:** Confirm commitment to complete the course and submit all required deliverables. |
| **Qualification Results & Final Confirmation** | **Wednesday, Dec 16th — 11:59 PM GMT+7** | **Via Email:** Evaluation results sent on Dec 16th; qualified learners ($\ge 60\%$, no dimension $< 2$) confirm live showcase commitment by **11:59 PM GMT+7**. |
| **Compulsory Rehearsal & Support** | **Thu, Dec 17th – Fri, Dec 18th** | **Online Only:** Attend at least one **30–45 minute** rehearsal, prototype check, and Q&A coaching session. |
| **Final Deployment Showcase** | **Saturday, Dec 19th** *(Exact schedule sent Dec 16th)* | Live 15-minute pitch + prototype demo and 10-minute VIP Jury Q&A. |

---

### How to Submit (Email Submission Protocol)
* **Submission Channel:** Send your complete final package **via Email** to `[Program Coordinator Email — to be confirmed at Saturday Clinic]`.
* **Required Subject Line Format:** `[FDE Final Submission] <Learner / Squad Name> — Pragmati AI-ATS`
* **Email Body Checklist:**
  1. Explicit one-line statement confirming your commitment to complete the FDE course.
  2. Link or attachment for your **Presentation Deck** (PDF or unlocked Google Slides / Figma link).
  3. Link to your **Interactive Prototype** (live hosted URL preferred; if local-only, include a 3–5 minute walkthrough video link).
  4. *(Optional)* Link to your **Backup Codebase / Repository** (`README` included).
  5. *(Optional)* Short 3–5 minute video walkthrough link if helpful for reviewers evaluating your prototype asynchronously.

---

### Step-by-Step Qualification Flow

#### Step 1: Confirm Course Completion Commitment & Submit Deliverables *(By Tue, Dec 15th, 11:59 PM GMT+7)*
* Submit all required deliverables **via email** following the protocol above. Complete submissions demonstrating genuine due diligence satisfy the **Course Graduation** requirement.

#### Step 2: Acceptance Criteria & Rubric Review *(60% Showcase Qualification Gate)*
* Instructors and mentors evaluate all submitted deliverables against the **Acceptance Criteria (Section 4)** and **Grading Rubric (Section 5)** across all four equally weighted (25%) dimensions.
* To qualify for the live Final Showcase, submissions must achieve at least **60% overall** ($3.0 / 5.0$ weighted average or $12 / 20$ points) **with no individual dimension below 2**.

#### Step 3: Confirm Commitment to the Final Showcase *(By Wed, Dec 16th, 11:59 PM GMT+7)*
* Evaluation results and showcase invitations are sent **via email** on Wednesday, Dec 16th.
* Qualified learners must reply **via email by 11:59 PM GMT+7 on Wednesday, Dec 16th** to formally confirm their participation in the live showcase and book their online rehearsal slot.

#### Step 4: Compulsory Online Rehearsal & Live Showcase *(Dec 17th – Dec 19th)*
* Confirmed presenters complete **at least one 30–45 minute online rehearsal session** (Thu Dec 17 – Fri Dec 18) before presenting live at the **Final Deployment Showcase on Saturday, Dec 19th**. *(Final showcase venue/online link and slot order will be confirmed in the Dec 16th email.)*

---

## 8. Recommended 15-Minute Pitch & Demo Flow *(Quick Reference)*

To help learners balance business storytelling, live prototyping, and architectural depth within 15 minutes, we recommend the following pacing:

| Time | Segment | Key Focus |
| :--- | :--- | :--- |
| **0:00 – 2:30** | **Problem & Business Case** | SCR hook, Pragmati vs. client tension (Silico & Carbon Bank—or justified sequencing rationale), target personas, and Mathematical Impact Statement. |
| **2:30 – 9:00** | **Live "Aha!" Prototype Demo** | End-to-end critical path using Clean Data Room scenarios, Pragmati/Silico design fit, live JSON telemetry firing, active guardrail/fallback, and per-tenant kill-switch. |
| **9:00 – 13:00** | **Architecture, 60%–75% Shared Core & Validation** | Shared-core vs. configurable layer breakdown (cost savings + expansion across Silico & Carbon Bank), Build vs. Buy & PII/AI risk mitigations, user validation findings, and closed-loop telemetry/feedback system. |
| **13:00 – 15:00** | **Phased Rollout & Endorsement Ask** | Concrete pilot rollout plan, success metrics, and clear deployment ask to open the 10-minute VIP Jury Q&A. |

---

## 9. Recommendations & Suggested Actions for Learners

To maximize your score on the 1–5 rubric and stand out to hiring leaders on **Saturday, Dec 19th**, follow these practical recommendations and immediate actions:

### Strategic & Scoping Recommendations
1. **Make the 60%–75% Shared Core Visually Obvious:** Include one dedicated, clean architecture/capability breakdown slide that color-codes **Shared Core (60%–75%)** vs. **Tenant Adapters & Brand Config (25%–40%)**. Explicitly tie that ratio to concrete engineering savings (fewer codebases to maintain, faster client onboarding) and commercial expansion across Silico and Carbon Bank.
2. **Be Deliberate About Silico vs. Carbon Bank Scope:** Address both clients cleanly. If you choose to sequence one client ahead of the other, include a crisp **"Why Client X First, Client Y Next"** slide backed by unit economics, risk, and engineering capacity—plus a clear diagram proving zero architectural dead-ends for Phase 2.
3. **Optimize for Depth on One "Aha!" Flow—Not Breadth:** Do not waste build or demo time on login screens, settings pages, or basic CRUD tables. Invest 80% of your polish into the single end-to-end workflow that visibly proves your Mathematical Impact Statement.
4. **Ground Everything in the Clean Data Room:** As soon as the **Clean Data Room** drops at Saturday Clinic (Dec 12th), audit your slides and mock data against it. VIP panelists will quickly spot generic placeholder data (e.g., "John Doe / Test Job 1") versus authentic scenarios reflecting updated clinic inputs.
5. **Use the Provided Design Systems Strictly:** Leverage the **Pragmati Design System** (and **optional Silico Design System** if building a Silico-branded view) out of the box. Clean, native-feeling enterprise UI signals strong product craftsmanship without burning hours reinventing components.

### Prototype Hardening & Live Demo Recommendations
6. **Make Telemetry & Guardrails Visually Self-Evident:** Judges cannot credit what they cannot see. Build a clean toggleable **"FDE Inspector / Telemetry & Controls Drawer"** into your prototype so you can show JSON events firing live, trigger an AI guardrail/fallback state, and flip a per-tenant kill-switch in 60 seconds without switching windows or digging into browser dev tools.
7. **Eliminate Live Demo Failure Modes:** Host your prototype on a reliable URL, pre-seed deterministic mock data, and test every click path before submitting. Prepare a **short, silent backup screen recording** of your "Aha!" flow queued in a hidden appendix slide just in case live connectivity fails.

### Suggested Action Checklist (Now Through Dec 19th)
* **[ ] Step 1 — Audit Current Progress Against Acceptance Criteria (Dec 9th – Dec 11th):** Review your current artifacts against Section 4 and Section 5 (especially the **60%–75% shared-core proof**, Silico + Carbon Bank strategy, Mathematical Impact Statement, and active guardrails) to identify gaps before Saturday.
* **[ ] Step 2 — Collect & Sync With Clean Data Room & Design Systems (Saturday, Dec 12th Clinic):** Attend Saturday’s clinic to receive the official links; immediately align all mock data payloads, stakeholder assumptions, and UI components with the Clean Data Room and Pragmati/Silico Design System docs.
* **[ ] Step 3 — Freeze Prototype Scope & Harden Guardrails (Dec 13th – Dec 14th):** Lock your "Aha!" critical path, verify live hosted deployment, test live JSON telemetry, fallback states, and per-tenant feature flags, and stop adding unvalidated last-minute features.
* **[ ] Step 4 — Submit Final Package via Email (By Tue, Dec 15th — 11:59 PM GMT+7):** Email your final deck, hosted prototype URL (or walkthrough video if local-only), optional backup repo link, and course completion confirmation before the cutoff.
* **[ ] Step 5 — Confirm Showcase Participation & Book Rehearsal (By Wed, Dec 16th — 11:59 PM GMT+7):** Check your email for evaluation results; if qualified ($\ge 60\%$, no dimension $< 2$), reply by **11:59 PM GMT+7** to confirm your live slot and book your 30–45 minute online rehearsal.
* **[ ] Step 6 — Prepare a 3-Perspective VIP Q&A Cheat Sheet (Dec 16th – Dec 17th):** Draft crisp 30-second answers (with appendix backup slides if helpful) for likely questions from each jury lens:
  * *Pragmati lens:* "How does this stay at 60%–75% shared core as we onboard our 10th client? What happens to gross margins if LLM usage spikes?"
  * *Silico lens:* "Will this feel native to our brand and recruiters' daily habits, or are you forcing Pragmati's workflows on us?"
  * *Carbon Bank lens:* "How is candidate PII protected before hitting an LLM, and what happens if the AI service goes down mid-hiring cycle?"
* **[ ] Step 7 — Complete Compulsory Online Rehearsal Like the Real Event (Thu, Dec 17th – Fri, Dec 18th):** Run a full timed dry run during your **30–45 minute online session** (aiming for **13:30–14:00** to leave a safety buffer under the 15-minute hard stop), test screen-sharing transitions, and incorporate mentor feedback ahead of **Saturday, Dec 19th**.