# Product

## What it is

A new applicant tracking system (ATS) from Pragmati. A recruiter drops a batch of CVs on a job, gets a ranked shortlist with reasons they can defend, and sends it to whoever decides. The old Pragmati HCM no longer hosts recruiting; it becomes a module the ATS can plug in.

| | Carbon Bank | Silico |
|---|---|---|
| Product | ATS plus the HCM module | Standalone ATS, no HCM |
| Deployment | Own URL, own database | Own URL, own database |
| Look | Pragmati DS v2.0 | Silico DS v1.0, white label |
| Mocked adapters | PeopleCore budget, VN-PaySync payroll lock | Bench ERP (roll-off intake, placement webhook) |
| Deal | $285K renewal on a 90-day clock | $135K standalone ACV, gateway to a $1.80M pipeline |

## Who uses it

- Carbon branch recruiters work on Citrix VDI at 1366x768. One said the old AI gave a 10-year credit manager 38% and a fresh graduate 85%.
- Carbon's Risk Committee will not trust a bare "82% Match" without CV citations. The CTO/CISO vetoes anything that leaks PII or lets one role read another's data.
- Silico recruiters serve 18 delivery pods. ChatGPT was banned overnight, so blind CVs take 20 to 40 minutes each by hand. Silico's delivery director refused cost popups and wants full Silico branding.
- US and EU client VPs open the Silico guest shortlist without logging in.
- At Pragmati, the VP Product needs the shared core, and the CFO's Deal Desk holds GA until cost is at most $0.12 per run.

## The demo path

1. The recruiter opens a job whose criteria are already confirmed (pre-seeded) and drops a batch of Clean Data Room CVs.
2. Each CV is masked before any AI call, injected instructions are caught, and facts are extracted.
3. A deterministic 0 to 100 score and a band rank the batch. Each row explains itself in one line with quoted evidence.
4. The recruiter changes a filter or weight. The list re-sorts at once for $0, because the facts are cached.
5. The recruiter shortlists and sends a tokenized guest link: no login, 72-hour expiry, revocable. Carbon's Risk Committee approves through it. Silico's client VP sees blind profiles redacted by the API.

Open the demo on the decision, then show how it got there (Session 8: answer first). The jury first sees a ranked shortlist ready to send. The demo has no login, settings or CRUD screens; it uses the five screens in requirements.md.

## Shape

- Each client runs its own deployment and database, and the tenant comes from deploy config at boot. Sign-in picks a role, never a client. The client name exists only in deploy config and theme tokens; that keeps client names out of core.
- Inside a deployment, Postgres roles or row-level security isolate roles, scoped per transaction. At Carbon this is a must, with a test (CISO veto).
- The shared core package covers ingestion, masking, guardrails, extraction, scoring, candidate master and submittals, guest links, telemetry, the Inspector and the base UI components.
- Outside systems sit behind ports (FEAT-07), with an outbound webhook outbox that signs, retries and uses idempotency keys.
- Front end, back end and database are real, and API calls read the database. Outside systems are mocked, documented and running: HCM/PeopleCore, VN-PaySync, Bench ERP, sign-in.

## Shared core proof

Target 60 to 75% shared and 25 to 40% adapters and config, counted across five axes. A manifest lists every unit as core, adapter or config. A script, run in CI, checks it against the code and prints the split per axis. The shared-core panel shows the split and the unit list. A reviewer agent recounts it cold before freeze. The data room's reference split is about 68% core, 16% Carbon, 16% Silico.

## Cost

The data room cost ladder: $4.12 per run today, at most $0.08 per eval cached, at most $0.12 per run for the Deal Desk gate, and $0.35 to $0.40 for a cold batch of 120 CVs. Measure the cached per-eval cost and show it in the Inspector. Quote the "50× cheaper" claim only next to the measured number.

Silico recruiters never see a cost prompt. Carbon shows the Pragmati DS blocking modal only before a cold batch over $0.25. Filters and weights never prompt.

## Glossary

- Clean Data Room v2.0: the 12 Dec clinic document. It overrides every older case figure.
- FDE: Forward Deployed Engineer, the course role. The demo is an FDE pitch to Pragmati, Silico and Carbon Bank.
- Aha path: the one end-to-end demo flow that proves the impact statement in requirements.md.
- HEART, E-E-S: UX metric frameworks from the course (Happiness, Engagement, Adoption, Retention, Task success; Effectiveness, Efficiency, Satisfaction).
- Cost ladder: the data room's AI cost targets per run, listed under Cost above.
- Cold batch: a first screening run with no cached results. It always passes the $0.25 line, so Carbon sees the modal on purpose.
- Pragmati DS v2.0, Silico DS v1.0: the two design systems. Pragmati's is required; Silico's themes the Silico URL.
- FDE Inspector: the drawer that shows live events, metrics, cost, the kill switch and fault injection.
- Shared-core five axes: functional modules, core workflows, backend and AI services, API contracts, base UI components.
- FEAT-07: the data room's name for ports and adapters (hexagonal) around the core.
- PeopleCore: Carbon's HCM, which holds budgeted headcount. Mocked.
- VN-PaySync: Carbon's payroll system, which locks for 48 hours each cycle. Mocked.
- Bench ERP: Silico's system for engineers rolling off projects. It locks 01:00 to 01:30 ICT and returns 409 on a repeated event id. Mocked.
- claude-fable-5-2: the model that labelled the silver benchmark. Keep it out of the scorer.
