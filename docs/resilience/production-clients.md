# Resilience review: production readiness against real client workflows

Review date 14 Dec 2026. The jury question: "Would this survive Carbon Bank or Silico in production?" Each row checks a client ask from the Clean Data Room v2.0 (§1 Pragmati, §2 Carbon, §3 Silico) against what the system does. Evidence comes from three places. **Code** is read at `git show HEAD` (a14f4ca); file:line refers to that commit. **Local** means I ran the app from a clean `git archive` of b3a3625 with mock AI against a throwaway Postgres (`ats-prod-pg`, removed by name afterwards); since then, only dedupe code in `engine.py` and `views.py` has changed. **Live** means 14 read-only GETs to both URLs, still on 3c90049, sent with User-Agent `ats-prod-review/1.0`, with no writes and no AI calls. I left out scenarios that the other domain files already grade (AI-, DS-, SEC-, OPS-, X-). Where a client workflow builds on one of them, the row says so and adds only what is new.

Grades: **HANDLED** means it works today. **PARTIAL** means it is safe on the demo path but a realistic production variant breaks it. **NONE** means there is no defence. **Demo?** says whether a jury member could hit it during the showcase (Y) or only a pilot client would (prod). Fix sizes: S is under half a day, M is 1 to 2 days, L is more.

## Measured (local M1 server time; live round trip)

| Probe | Result |
|---|---|
| Live `GET /api/jobs` ×10 (both hosts, about 18 CVs each) | 226–366 ms round trip; `/api/health` 246 ms, so nearly all of it is tunnel RTT |
| Local `GET /api/jobs/cb-teller/ranked`, seed (about 6 CVs) | p50 12 ms, p95 13 ms |
| Local: upload 500 `.txt` CVs in one POST to cb-teller | POST 871 ms (202); run done in 11.3 s with mock AI |
| Local ranked, 500 CVs in one job | p50 383 ms, **p95 491 ms** (re-weight p95 527 ms; `/api/jobs` p95 452 ms) |
| Local upload of 1,001 files | **400 "Too many files. Maximum number of files is 1000"** (Starlette default) |
| Real AI per CV (ai-cost.md AI-07) | 3–6 s, 4 workers per API process (`engine.py:34`) |

The ranked list re-scores every row from `cv_lines` on every GET (`views.py:45-54`), and `/api/jobs` does that once per job (`views.py:139-145`). Latency therefore grows linearly with CVs per job. At 500 CVs on an M1 it already passes the §1.4 target of **P95 ≤ 450 ms**. The Pi is slower.

## Summary

| Id | Scenario | L | I | Grade | Demo? | Fix |
|---|---|---|---|---|---|---|
| PROD-01 | 500-CV Monday bulk upload from 12 branches | H | H | PARTIAL | prod | M |
| PROD-02 | SLA ≥ 99.90 %, P95 ≤ 450 ms at pilot volume | certain | H | PARTIAL | prod | L |
| PROD-03 | ITviec/TopDev ZIP imports, cross-board duplicates | H | M | NONE | prod | M |
| PROD-04 | Two recruiters screen the same req at once | H | M | PARTIAL | prod | S |
| PROD-05 | Req re-opened, closed with zero hires, or criteria changed after the shortlist went out | H | H | NONE | Y | M |
| PROD-06 | Candidate withdraws after the client approved | M | H | NONE | Y | S |
| PROD-07 | Agency claims a candidate the internal sourcer found ($15K dispute) | M | H | PARTIAL | Y | M |
| PROD-08 | Internal branch-transfer applicant (Carbon) | M | H | NONE | prod | M |
| PROD-09 | Rehire of a former employee; "Do-Not-Rehire" list | M | H | PARTIAL | Y | S |
| PROD-10 | Client VP asks for 10 more, answers twice, or answers a ref that does not exist | H | M | PARTIAL | Y | S |
| PROD-11 | Silico pod lead acts on another pod's req | M | H | NONE | Y | M |
| PROD-12 | Pod B submits an engineer whom Pod A has just placed (submit/lock workflow) | H | H | NONE | Y | M |
| PROD-13 | Payroll lock or salary edit lands during a Carbon offer | M | H | NONE | Y | L |
| PROD-14 | Core Banking 48 h pre-start feed; 30-day handover overlap | certain | H | NONE | prod | M |
| PROD-15 | Bench ERP placement webhook fails for 2 hours | M | M | NONE | prod | S |
| PROD-16 | Citrix VDI 15-min idle timeout eats a half-written review; 1366×768 | H | M | NONE | Y | S |
| PROD-17 | Erasure request while the candidate is on a live guest link | M | H | NONE | Y | L |
| PROD-18 | US or EU VP opens a 72 h link across a weekend and time zones | H | M | PARTIAL | Y | S |
| PROD-19 | Vietnamese-only JD, or a hiring manager's vague must-haves | H | H | PARTIAL | prod | M |
| PROD-20 | English readiness (40 % of US rejections) and Codility signals | H | M | PARTIAL | Y | S |
| PROD-21 | 18 tenants on one platform: noisy neighbour, config drift, shared-core upgrade | certain | H | PARTIAL | Y | L |
| PROD-22 | Data migration from the old HCM | certain | H | NONE | prod | L |
| PROD-23 | Zalo-only candidates (80 % of tellers) | certain | M | NONE (agreed Phase 2) | Y | L |

Counts: HANDLED 0, PARTIAL 10, NONE 13 (PROD-23 is Phase 2 by agreement in data room §5.6). The unsafe client asks are graded separately at the end: 5 safe, 4 unsafe.

---

## PROD-01. 500-CV Monday bulk upload from 12 branches: PARTIAL
- **Today.** Upload is one multipart request, and every file is read into memory before the 202 (`app.py:226-232`). Processing runs in-process on `asyncio` tasks with 4 workers per API container (`engine.py:34`, `:395`). Locally, 500 CVs return a 202 in 0.9 s and finish in 11 s with mock AI. This retires the old `<25`-CV chunked 504s (§2.1 #8).
- **Breaks at.** More than 1,000 files gives a 400 (measured). The Cloudflare tunnel caps a request body at 100 MB, so 500 real PDFs with photos (200 KB to 2 MB each) will not fit in one POST (estimate, not tested). The web sends every file in one request (`web/src/core/api.ts:19-20`), and the API container is capped at 300 MiB (`deploy/compose.node.yml:29`). With real AI the run takes 500 × 3–6 s / 4 ≈ **6–12 min**, and 12 branch uploads share the same 4 workers. A restart mid-batch loses the work (X-01).
- **Cost.** 500 × about $0.0035 (`carbon.yaml:72-76`) ≈ $1.75, which is 35 % of the $5 monthly allowance. The third such Monday switches the tenant to keyword-only (AI-04).
- **Fix (M).** Chunked or resumable upload from the browser (50 files per request), a durable job queue (Postgres `SKIP LOCKED`, the same pattern as the outbox), and an allowance sized per tenant from real volume.
- **Jury.** "Async ingestion is real and fixes the 504s. Monday-scale volume needs a durable queue and chunked upload, and on one Pi it is a 10-minute job."

## PROD-02. SLA ≥ 99.90 %, P95 ≤ 450 ms at pilot volume: PARTIAL
- **Today.** Live round trip is 0.23–0.37 s at demo volume. Locally, ranked p95 is 491 ms at 500 CVs. One Pi, one container per tenant, no HA, and every deploy is a short full outage (OPS-14). 99.90 % allows 43 min of downtime a month.
- **Fix (L).** Store the scored row and re-score only on weight changes, or cache the result per (job, weights) and paginate the ranked list. Run two API replicas behind the proxy with a managed Postgres, and do rolling deploys.
- **Jury.** "At demo volume we are well inside 450 ms. The read path is linear in CVs, so we would cache it before pilot. A Pi will not give you 99.9 %; that needs the managed stack."

## PROD-03. ITviec/TopDev imports, cross-board duplicates: NONE
- **Today.** The parser takes pdf, txt, md and docx (`pipeline/parse.py:1,47`). It does not read the 48-hour ITviec ZIP, and no board adapter exists. The board of origin is not stored, so a cross-board duplicate is caught only by contact dedupe (DS-04), not shown as "also on TopDev".
- **Fix (M).** A `JobBoardPort` with a ZIP intake adapter that sets `source_board`.
- **Jury.** "Bulk ingest replaces copy-paste; the board connectors are adapters on the roadmap."

## PROD-04. Two recruiters screen the same req at once: PARTIAL
- **Local.** Two concurrent `POST /api/shortlists` with the same 3 CVs created shortlists 1 and 2, both of which got links. Two concurrent overrides (A and D) on one CV both returned 200, and the last write won silently (row shows D by `recruiter`). Overrides store a role and no person (`app.py:320`).
- **Gap.** There is no req owner or assignee, no "already shortlisted by someone else" warning, and no optimistic concurrency.
- **Fix (S).** A warning when a CV is already on an active shortlist for the job; `If-Match` on overrides; a user id once real sign-in exists.
- **Jury.** "Nothing corrupts, but two people can send overlapping shortlists today. A soft warning closes it."

## PROD-05. Req re-opened, closed with zero hires, or criteria changed after send: NONE
- **Today.** `jobs` has no status, opened or closed date, or close reason (`001_init.sql:8`). Silico's exploratory RFP reqs (15 of 20 a week close with 0 hires, §3.1 #10) cannot be marked as such or kept off billing. The guest page re-scores live on each open (`guest.py:98-105`), so a criteria or rule change after the link was sent changes what the Risk Committee is looking at. DS-10 covers verdicts shifting; the decision snapshot is DS-12.
- **Fix (M).** A req lifecycle (`open | on_hold | closed_filled | closed_no_hire | reopened`) with a reason. Freeze the guest payload when the link is sent.
- **Jury.** "Criteria are confirmed before scoring. Re-opening a req and freezing what the approver saw are the next two features."

## PROD-06. Candidate withdraws after the client approved: NONE
- **Today.** A guest answer is only a row in `guest_answers` (`app.py:453`). It moves no submittal and no lock (local: lock stayed `AVAILABLE` after "Request Interview"). Carbon has no submittals at all (seed `pods: []`, `submittals: []`), so withdrawal cannot be recorded. In Silico, status changes are free-form: local `PLACED → SUBMITTED` returned 200, and the lock dropped to `AVAILABLE` (`app.py:471-479`). The sibling submittals cancelled by PLACED stay cancelled, and the placement webhook already sent is never reversed.
- **Fix (S).** A `WITHDRAWN` status, a transition table that refuses moves back out of PLACED, a `placement.reversed.v1` outbox event, and a "withdrawn" badge on the guest page.
- **Jury.** "Today you would revoke the link. A proper withdrawal state with a reversal event is a small fix."

## PROD-07. Agency claims a candidate the internal sourcer found: PARTIAL
- **Today.** The data model has `source_type`, `agency` and `agency_ownership_expires_at` (`001_init.sql:17`), and the 180-day window is set on first insert from config (`engine.py:260`). **But the upload API cannot set any of them.** Metadata comes only from the seed's `file_meta` keyed by file name (`app.py:232`). Local: a POST with `source_type=external_agency, agency=Alpha HR` stored `external_direct, agency NULL`. A real agency CV never starts a clock.
- **Evidence for a dispute.** The only timestamp is `cv_documents.created_at`, the ingest time, not when the email reached `agency-intake@`. There is no dispute view or export, and nothing stops a recruiter from re-uploading the same file as direct.
- **Fix (M).** An intake adapter for the agency mailbox that stamps the sender, `received_at` and the message id. A source picker on upload. An append-only ownership ledger per candidate with a one-page dispute export.
- **Jury.** "The model and the 180-day rule exist and the seeded duplicate shows it. Recording the agency on real intake is the missing piece, and the $15K disputes depend on it."

## PROD-08. Internal branch-transfer applicant (Carbon): NONE
- **Today.** `source_type` allows only `internal_bench | external_direct | external_agency` (`001_init.sql:17`). No port looks up the employee in HCM, so the duplicate payroll tax record (§2.1 #10) is not prevented. Nothing hides a confidential internal applicant from their own branch manager, because RLS works on job tier only.
- **Fix (M).** `internal_transfer` source, an `EmployeeLookupPort` on PeopleCore, and a per-candidate confidentiality flag in RLS.
- **Jury.** "Internal mobility is a Phase 2 adapter in the data room; we would not claim it today."

## PROD-09. Rehire of a former employee; Do-Not-Rehire list: PARTIAL
- **Today.** No path imports a list into a prompt, so the hard reject in §5.6 holds by absence. But there is also no governed `rehire_eligibility` flag with an audited reason. A former employee looks like any external candidate.
- **Fix (S).** A structured HR-set flag with reason and actor, shown to people only and never sent to the AI.
- **Jury.** "We refuse the blacklist in the prompt. The replacement is an HR-owned flag with an audit reason."

## PROD-10. Client VP asks for 10 more, answers twice, or answers a missing ref: PARTIAL
- **Local.** `POST /api/guest/{token}/answer` with `ref: "Engineer #99"` on a 3-person link returned 200. The same engineer on two links got "Request Interview" and "Pass", and both were stored. There is no "send me more" action. A second shortlist restarts refs at `#01`, so "Engineer #01" means different people on two links. Forwarding is covered by SEC-06.
- **Fix (S).** Validate `ref` against the link, add a "Request more profiles" guest action that notifies the recruiter, and give refs stable per-candidate ids per job.
- **Jury.** "Answers are captured per link and a revoked link returns 410. Ref validation and 'request more' are small fixes."

## PROD-11. Silico pod lead acts on another pod's req: NONE
- **Local.** A `pod_lead` cookie reads 3 rows of `si-go` (EU pod) through `/ranked`, the same finding as SEC-12. **New:** `submittal_status` checks only that the role is in `permissions.submittal_status` (`app.py:468`), not that the submittal belongs to the caller's pod. Any pod lead can PLACE another pod's engineer, which cancels the other pods' submittals and fires the ERP webhook.
- **Fix (M).** A `pod_id` on the session and pod RLS on `submittals`, `jobs` and `cv_documents`.
- **Jury.** "Lock messages never name the rival client. Hard pod isolation at the database is not built, and we say so."

## PROD-12. Pod B submits an engineer Pod A just placed: NONE
- **Today.** No API creates a submittal (local `POST /api/submittals` returned 404). Submittals and bench engineers come only from the demo reset (`reset.py:77,91`). Locks therefore work only for seeded pairs. The `SOFT → HARD → PLACED` state machine exists (`locks.py`), but production has no way to enter it.
- **Fix (M).** `POST /api/submittals` from a shortlist, a transition table, a lock check that refuses (409) when another pod holds a hard lock, and a scheduled pull of Bench ERP roll-offs.
- **Jury.** "The lock rule and the blind message are real. The intake that feeds it is seeded for the demo."

## PROD-13. Payroll lock or salary edit lands during a Carbon offer: NONE
- **Today.** Carbon has no offer or submittal record, so `VN-PaySync`'s `HireEventPort` is never reached on a real path. The only touch point is a `sync_locked` notice when a link is created (`app.py:371-380`). `matrix_approval` is a router-only mock with an in-memory dict and no port (`adapters/matrix_approval/__init__.py:6,38`), and core never calls it. The v14.xlsm salary freeze lives only inside that mock. Architecture rule 5 says to report it as a stub.
- **Fix (L).** An offer entity with amount and approvals, a core DAG engine with the route from config, a freeze on salary change after Risk sign-off, and a hold queue (not a retry) across the 48 h lock (OPS-11).
- **Jury.** "Screening to Risk Committee review is built. Offer, payroll and dual approval are designed as adapters and mocked, not wired."

## PROD-14. Core Banking 48 h pre-start feed; 30-day handover overlap: NONE
- **Today.** No pre-hire event kind exists; the outbox only sends `placement`. PeopleCore has one static slot that is never filled (`adapters/peoplecore_budget/__init__.py:6`), so the 30-day overlap cannot be shown, although `architecture.md:38` claims it.
- **Fix (M).** A `prehire.v1` event scheduled at start − 48 h, and slot accounting with an overlap window in the PeopleCore adapter.
- **Jury.** "Both are adapter work behind ports that exist; neither is built."

## PROD-15. Bench ERP placement webhook fails for 2 hours: NONE
- **Today.** A 5xx or timeout retries at 4+8+16+32+64 s and is `dead` after 6 tries, about 2 min (`outbox.py:14,42`). OPS-10 covers the 30-min lock; a 2-hour outage loses every placement in it. There is no requeue endpoint, so competing pods in the ERP are never auto-closed.
- **Fix (S).** Retry for 24 h with a capped backoff, `dead` only after that, a requeue action, and a dead-letter count in health.
- **Jury.** "Signed, idempotent and retried, yes. The retry window is far too short for a real outage, and it is a one-line change plus a requeue button."

## PROD-16. Citrix VDI idle timeout eats a half-written review; 1366×768: NONE
- **Today.** Override reasons and guest reasons live only in React state. No draft is saved to the server, and `localStorage` holds only link URLs and notices (`web/src/core/screens/*`). A VDI logoff loses the text. Interview notes, the thing recruiters lose today (§2.2), do not exist as a feature. The e2e walks run at 1440×900 (`tests/e2e/playwright.config.ts:14`), so 1366×768 is untested, although `design-system.md` D8 asks for it.
- **Fix (S).** A debounced `PUT /api/drafts/{key}` for every free-text field and one e2e pass at 1366×768.
- **Jury.** "Nothing auto-saves yet. Server drafts are a small, known fix."

## PROD-17. Erasure request while the candidate is on a live guest link: NONE
- **Today.** SEC-10 and DS-14 cover the missing erase path. **New in the workflow:** `shortlist_items.cv_id` has no cascade (`001_init.sql:70`), so a manual delete of a shortlisted CV fails. Until someone revokes it, the guest link keeps serving the profile to the client. Silico's 90-day (US) and 180-day (EU) MSA retention has no setting per pod.
- **Fix (L).** Erase means revoke the candidate's links, blank the PII, write a tombstone in a hash-chained audit, and run a retention job per pod.
- **Jury.** "Roadmap with a design (crypto-shred plus tombstone). Not built."

## PROD-18. US or EU VP opens a 72 h link across a weekend: PARTIAL
- **Today.** Expiry is stored in UTC and the guest page shows a relative countdown, which is safe across zones. The expired page prints the time in Asia/Ho_Chi_Minh with no zone label (`Guest.tsx:66`). A link sent Friday 17:00 ICT expires Monday 17:00 ICT, which is 02:00 Monday in California: gone before the VP's first coffee. The page offers no extend option; it only says "ask them for a new link".
- **Fix (S).** Show the time in the viewer's zone with its label, let the sender pick working days, and add an "ask for more time" button that notifies the sender.
- **Jury.** "Links are time-boxed by design. Our weekend maths for US clients needs a business-day option."

## PROD-19. Vietnamese-only JD, or vague must-haves from a hiring manager: PARTIAL
- **Today.** Criteria are pre-seeded and confirmed (the demo is safe), with bilingual synonyms written by hand (`fixtures/seed/carbon.json`, cb-teller `"kiểm đếm tiền|cash handling|…"`). Production has no authoring flow, no lint for vague or unmeasurable must-haves ("good attitude"), and no translation of keywords. A JD in only one language weakens the keyword fallback against CVs in the other.
- **Fix (M).** A criteria editor with a lint step: each must-have needs evidence keywords in both languages, plus a protected-attribute blocklist (see unsafe asks).
- **Jury.** "We do not let an LLM write criteria. A person confirms them, and the next step is a linter for vague or biased must-haves."

## PROD-20. English readiness and Codility signals: PARTIAL
- **Today.** A FAILED Codility caps the band at B and never ranks first (`silico.yaml` rules, `ranking.py:41-43`). Language facts reach the blind profile. There is no structured English-readiness rubric or vetting note, so the 40 % first-5-minute rejections stay unaddressed.
- **Fix (S).** An `english_readiness` fact (recruiter-entered, with a structured scale), shown on the blind profile.
- **Jury.** "Codility is enforced. English readiness needs a recruiter-entered field, not AI guessing."

## PROD-21. 18 tenants on one platform: PARTIAL
- **Good.** One image, one database per tenant, and identical core migrations. Behaviour comes from config flags; CI checks the shared-core split.
- **Gaps.** About 240 MiB per tenant (API plus DB, OPS baseline) × 18 ≈ 4.3 GiB, which is more than the Pi holds. The tenant yaml is loaded with `yaml.safe_load` and no schema check (`config.py:123`), so a typo silently falls back to defaults: config drift. Migrations run at each API boot (`db.py` `migrate`), so a migration that fails on one tenant's data takes only that tenant down, but with no canary order. There is no per-tenant CPU cap and no AI concurrency limit across tenants.
- **Fix (L).** A JSON Schema for tenant config in CI, staged rollout (canary tenant first), per-tenant resource quotas, and a fleet view.
- **Jury.** "The architecture is per-tenant by design. The fleet tooling for 18 tenants is not built."

## PROD-22. Data migration from the old HCM: NONE
- **Today.** No import path exists for open reqs, candidate history, prior agency ownership clocks or past decisions. The only way in is CV upload or the demo seed.
- **Fix (L).** A one-off importer per source (CSV/JSON to `candidates`, `jobs`, `submittals`) that keeps the original timestamps, plus a dry-run report.
- **Jury.** "Cutover needs an importer; we would plan it per client in the first 30 days."

## PROD-23. Zalo-only candidates: NONE (agreed Phase 2)
- No candidate messaging port of any kind. Data room §5.6 puts Zalo OA in Phase 2 as a `FEAT-07` adapter. **Jury:** "Acknowledged, and out of the 90-day scope by agreement."

---

## Unsafe or out-of-scope client asks: would we refuse safely?

| Ask a client might spring | What happens today | Safe? |
|---|---|---|
| "Auto-reject everyone below 40" | No rejected status exists (DS-09); D reads "Manual Review Required" | Safe (by absence; no written refusal in the UI) |
| "Rank by salary expectation" | Salary is masked to `[SALARY]` before the AI; no salary fact; only 4 weight parts | Safe |
| "Score culture fit from LinkedIn" | URLs are masked; no fetch or port | Safe |
| "Send named CVs to our US client, they insist" (Silico) | `always_blind` is forced server-side (`app.py:389`) | Safe |
| "Have the AI say hire/reject, write the interview questions" | Owner decision: no verdicts (`handover/screening-findings.md:6`) | Safe |
| "Import our Do-Not-Rehire sheet into the AI" | No import path, but criteria text goes into the prompt verbatim and has no lint, so an FDE can type "not previously terminated" or "under 35" as a must-have | **Unsafe: accepted via seed/config** |
| "Demote non-elite universities / anyone without IELTS" | Generic `rules:` can set `cap_band` on any fact match (`ranking.py:41-43`); no review or protected-attribute check | **Unsafe: accepted via config** |
| "Skip Risk Committee for tellers" | No approval gate in core (PROD-13), so there is nothing to refuse | **Unsafe: nothing enforces dual control** |
| "Give our AM standing write access" (SBV Circular 09) | Any visitor is `fde` with reset and kill rights today (SEC-01, fix in progress) | **Unsafe until SEC-01 lands** |

## Top 5 production gaps (ordered by deal risk)
1. **Workflow after the shortlist is not built.** No submittal creation, offer, withdrawal, approval DAG or payroll path (PROD-06, 12, 13, 14). Locks, PaySync and matrix approval work only from seed or mocks.
2. **Agency ownership cannot be recorded on real intake** (PROD-07). The $15K dispute fix depends on it.
3. **Pod isolation is missing for both reads and writes** (PROD-11). A pod lead can PLACE another pod's engineer.
4. **Scale and SLA.** A single request and in-process queue, a 1,000-file cap, P95 over 450 ms at 500 CVs, and one Pi (PROD-01, 02, 21).
5. **Bias guard on criteria and rules** (unsafe asks, PROD-19). Free-text criteria and `cap_band` rules accept protected or proxy attributes unchecked.
