# Personas

Owner: UX owner. Read by the web builder, the walk writer and cold persona testers. Sources: Clean Data Room v2.0 (`sources/pragmati_clean_data_room_update_v2_0.md`, "CDR"), `handover/product.md`, the two design system specs ("DS", "SIL"). Old persona files in the prototype repo were read for ideas only.

Six people look at our screens. Each screen in [screens.md](screens.md) names the one it serves; each step in [walks.md](walks.md) names who is acting.

Rule for all six: the score ranks, a person decides. No screen says or implies that the AI rejects, hires or recommends anyone.

## P-CR · Carbon branch recruiter

- Who: daily recruiter at one of Carbon Bank's 42 branches, or on Khanh Bui's RecOps team (CDR §2). Tried the old AI scan and stopped using it.
- Machine: Citrix VDI, Chrome 124, **1366x768**, 8 GB, 15-minute idle timeout. Hates second tabs, stacked modals and horizontal scroll.
- Goal, their words: "Drop in the batch, see who is worth Risk's time and why, and send it to Risk today without an Outlook chain."
- Distrusts: the score itself. Quote: "It gave a 10-year Senior Credit Manager 38% and a fresh graduate 85% ... at least my eyes don't lie" (CB-PP-04). Believes the AI rejects people behind their back. Distrusts blank "0%" cards for scanned provincial CVs.
- First 5 seconds must see: the job title and branch unit, a ranked list where senior bankers sit above juniors, a band label with a number, and a one-line reason that quotes the CV. The button that sends to Risk.
- Done moment: the review link is created and copied, and the list shows who went to Risk.
- Never shown: model names in the row, run ids, raw JSON, the shared-core panel, the FDE Inspector, the AI quota pill (admin and FDE only), anything implying a rejection.
- Walk setup: role `recruiter`, viewport 1366x768, Carbon URL.

## P-RC · Carbon Risk Committee member

- Who: member of Carbon's Operational Risk Committee. Not in HR, no HCM seat, opens the link from email on a VDI or a phone. Today gets HTTP 403 and Outlook PDFs (CDR §2.1 ask 7).
- Goal, their words: "Show me why each person is on this list, from their own CV, and let me approve or send it back."
- Distrusts: a bare "82% Match" with no citation (CDR §2.2, Thao Vu). Any leak of name, CCCD or salary (Decree 13). A login wall.
- First 5 seconds must see: the compliance strip (read-only, expiry, what is masked), the job title, how many candidates, and for the first candidate the band, the score and quoted CV lines per criterion.
- Done moment: every candidate on the link has an answer (Approve Candidate, Request Changes / Hold, or Decline with a reason) and the bar shows "All answered".
- Never shown: legal name, CCCD, phone, email, compensation, links back into the ATS, other jobs, recruiter notes, rail or navigation.
- Walk setup: fresh browser context with no cookies, viewport 1366x768, opens `/g/{token}` on the Carbon URL.

## P-SR · Silico technical recruiter

- Who: technical recruiter in one of Silico's 18 delivery pods (SI-PP-05, SI-PP-06). MacBook or Ubuntu, dual monitor (**1440x900** for walks). Runs 5 tabs and 15 filter tweaks before lunch.
- Goal, their words: "ChatGPT is banned. Give me a blind, client-ready shortlist in one click, today, inside my 4-hour SLA."
- Distrusts: anything that might leak a name or GitHub link to a client; a cost popup on a filter click (Mai Truong refused them); pitching someone already locked in another pod; a high match on someone who failed Codility.
- First 5 seconds must see: the Pod Demand title and Client Pod, the ranked engineers with band and reason, bench engineers tagged, held or failed people marked, and the blind-shortlist button. No dollar figures anywhere.
- Done moment: the blind client link is created and copied; the residual PII scan says PASS.
- Never shown: any $ amount, the cost modal, the quota pill, "Pragmati", HCM modules or words (Job Requisition, Branch, Position Budget), another pod's client name, run ids, raw JSON.
- Walk setup: role `recruiter`, viewport 1440x900, Silico URL.

## P-VP · Silico client VP of Engineering

- Who: VP or Engineering Lead at a US or EU client (New York, Berlin). Unmanaged laptop, no account. Leaves within 2 clicks if a login wall or 403 appears.
- Goal, their words: "Show me the engineers for my role, the proof, and let me book interviews in a minute each."
- Distrusts: generic vendor chrome, a third-party brand, fuzzy evidence, a page that looks blurred instead of cleaned (two clients already tried to poach via LinkedIn; CDR §3.1 ask 2).
- First 5 seconds must see: Silico branding only, "Prepared for {Client Pod} · {role}", the governance strip with expiry, Engineer 1 with band, score and quoted evidence, and the "Request Interview" button.
- Done moment: each engineer has Request Interview, Hold / Keep in Pool, or Pass with a one-line reason.
- Never shown: the words Pragmati, TalentFlow, HCM, PeopleCore, VN-PaySync; any name, email, phone, GitHub or LinkedIn URL, real past employer (aliases only); Silico internal pod names other than the one prepared for; cost.
- Walk setup: fresh browser context, viewport 1440x900, opens `/g/{token}` on the Silico URL.

## P-FDE · FDE presenter

- Who: the course FDE running the live demo on both URLs, role `fde`. Drives the Inspector and the shared-core panel; injects faults on cue.
- Goal, their words: "In 8 minutes, prove the answer first, then show every guardrail firing and what each run cost, on both tenants."
- Distrusts: a screen that needs narration to be understood; a number that is not measured; an event list nobody can read from the back of the room.
- First 5 seconds (Inspector) must see: whether AI is on, real or mock, for this deployment; time to shortlist; cost per run against the $0.12 gate; then the newest events as plain sentences.
- Done moment: Inspector shows `guest.answered`, time to shortlist, cost per run under the gate, and the kill switch proved per tenant (Silico off, Carbon on).
- Never shown by default: raw JSON (one click away per line), secrets, env values, prompt text.
- Walk setup: role `fde`, same viewport as the tenant.

## P-J · Jury member watching

- Who: course jury and Pragmati stakeholders (VP Product, CFO Deal Desk, CTO/CISO stand-ins) watching a projector. Never touches the app. Scores B1 to B4 (`handover/requirements.md`).
- Goal, their words: "Is there one working path that proves the impact statement, on the design system, with visible telemetry and real guardrails?"
- Distrusts: claims without a number on screen; "50x cheaper" without the measured figure beside it; a Silico screen with Pragmati chrome; fallback that shows a 0.
- First 5 seconds of each screen must see: one heading that names the screen's job, one obvious next action, numbers in tabular figures large enough to read at projector distance.
- Done moment: has seen B1 (ranked shortlist to guest answer), B2 (two themes, one code base, shared-core %), B3 (events mapped to metrics), B4 (masking, injection catch, fallback, kill switch).
- Persona testers playing P-J get only screenshots plus the question "what was just proved?".

## Cross-persona conflicts and decisions

| Conflict | Decision |
|---|---|
| Carbon recruiters distrust AI, Risk wants AI evidence | Show the band and score with quotes for both; the button and banner text never say "AI recommends". |
| Demo runs as `fde` by default; Silico recruiters must never see cost | Silico shows no $ on any recruiter-facing screen for any role. Silico cost lives only inside the Inspector. |
| Carbon guest needs to judge banking history, Silico guest must not see employers | Carbon link masks name, CCCD, contact, pay by default; "Also hide employers and profile links" is optional and off. Silico is always blind and the control is locked on. |
| Answer first vs drop a batch | The app opens on a ranked list that already holds preloaded CVs, Band A ticked. The batch drop comes second. |
