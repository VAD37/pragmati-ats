# UX v2 API: jobs restore + no login (J-api, 15 Dec)

Backend branch `ux2-api`. JSON everywhere; cookie session `ats_role` (signed). Errors are FastAPI `{detail}` unless shown otherwise.
Writer roles = every role except `viewer`. Mock these shapes exactly.

## Session (no login, no ops code)

`GET /api/session` -> `200`
```json
{"role": "recruiter", "roles": ["fde", "recruiter", "branch_manager", "risk_committee", "exec_hr", "admin"], "ops_roles": []}
```
- A browser with **no valid `ats_role` cookie** gets the tenant's demo role (`recruiter` on both tenants) on this call: the reply says `recruiter` and sets the cookie. So call `GET /api/session` once at boot before any write.
- `ops_roles` is always `[]` (kept for old clients). `ops_configured` is **gone**. There is no `ops_code` field anywhere; a sent `ops_code` is ignored.
- Pod tenants (Silico) also return `pod`, `pod_roles`, `pods` as before.

`POST /api/session {role, pod?}` -> `200` same shape as GET. Any role in `roles` (or `viewer`) works with no code. `400 {detail:"unknown role"}`; `429` after 30 switches a minute from one IP.

## Jobs list

`GET /api/jobs` -> `200` (RLS filtered: a role sees only its pod / tier)
```json
[{"id": "cb-ccm", "title": "Corporate Credit Manager", "unit": "Corporate Banking", "confidentiality": "standard",
  "demo_batch_size": 6, "cv_count": 12, "band_counts": {"A": 2, "B": 4, "C": 5, "D": 1},
  "created_at": "2026-12-15T08:00:00+00:00", "created_by": null,
  "flagged_open": 1, "sent": 2, "answered": 1, "pool_ranked": true}]
```
- `created_by`: `null` for seeded jobs; the creating role (for example `"recruiter"`) for a job made in the demo.
- `flagged_open`: CVs with an integrity finding and no review yet.
- `sent`: distinct candidates on a review link that is not revoked and not expired.
- `answered`: guest answers received (latest per candidate ref and link).
- `pool_ranked`: the job has at least one score.
- `pod_id`: the job's client pod (tenants with pods), `null` when none. The web's pod control (contract Q1) filters on it.
- Order: seeded jobs by id, then created jobs newest first.

## Sample job text ("Use sample")

`GET /api/jobs/sample-jd` (every role) -> `200`
```json
{"title": "SME Relationship Manager", "unit": "SME Banking, Ho Chi Minh City Branch", "text": "SME Relationship Manager\nSME Banking, ...\nRequirements\n- 5+ years ..."}
```
Silico: `{"title": "Senior Data Engineer, Payments Platform", "unit": "US FinTech Pod", ...}`. `404` when a deployment has none.
Deterministic demo path: "Use sample" -> `POST /api/jobs/draft {text}` -> confirm unchanged -> `POST /api/jobs` -> `POST /api/jobs/{id}/score-pool`. Once the orchestrator records it (`build_fixture_cache.py --new-job`), every step replays at $0.

## Draft criteria from a pasted JD

`POST /api/jobs/draft {"text": "<job description>"}` (writer roles) -> `200`
```json
{"title": "Senior Java Engineer", "unit": null,
 "criteria": {"title": "Senior Java Engineer", "role_family": "backend", "required_years": 5,
              "must_haves": [{"id": "m1", "text": "Java and Spring Boot services", "keywords": ["java", "spring boot|spring"]}],
              "skills": ["java", "kafka", "postgresql"],
              "nice_to_haves": [{"id": "n1", "text": "Kubernetes", "keywords": ["kubernetes|k8s"]}]},
 "source": "ai", "similar_job_id": null, "cost_usd": 0.0021, "masked": 2, "fallback_reason": null, "pool_size": 24}
```
- `criteria` is the exact `Criteria` shape the scorer reads (`core/ats_core/pipeline/score.py`); it also carries `title` and `role_family` (required by the scorer). `role_family` is one of backend, frontend, fullstack, data, devops, security, credit, teller, management, mobile, qa, other.
- `keywords`: every entry is required; `"a|b"` inside one entry means either word.
- `source`: `ai` (one Haiku call on the masked text, or its recorded reply at $0; `cost_usd` is then 0), `keywords` (no AI: deterministic extraction from the text), `similar` (too little in the text: criteria cloned from `similar_job_id`, a job the caller can see).
- `fallback_reason` when not `ai`: `ai_off` | `budget` | `ai_quota` | `ai_error` | `ai_timeout` | `fault` | `no_ai` | `ai_thin` (the AI draft had too little). Never an error to the user.
- `masked`: lines dropped or masked before the AI saw the text (pay, email, phone, link, contact lines).
- `pool_size`: CVs `POST /api/jobs/{id}/score-pool` would copy into a brand-new job for this caller (the latest scored CV per candidate across the jobs the role can see). Shown as `{n} CVs in pool` beside `Create and rank`.
- `400` text missing or shorter than 30 characters; `413` text longer than 20,000 characters; `403` viewer; `429` more than 10 drafts in 10 minutes from one IP.

## Create a job

`POST /api/jobs {"title", "unit"?, "criteria", "jd_text"?}` (writer roles) -> `201`
```json
{"id": "senior-java-engineer", "title": "Senior Java Engineer", "unit": null}
```
- The stored criteria are normalised (ids `m1..`/`n1..` renumbered, empty keywords filled from the text). `id` is a slug of the title (max 36 chars + suffix); a clash gets `-2`, `-3`, ...
- The job goes into the caller's pod (pod roles). Other roles may send `pod_id` (a pod id from `GET /api/session`; unknown ids are ignored); without it, a job imported with `source_ref` lands in the pod whose name equals the source item's `unit`; else no pod. Confidentiality is always `standard`.
- `422` when the criteria are refused:
```json
{"detail": "criteria refused", "reasons": ["criterion must_haves[1].text: \"Male, under 30\" refers to gender (\"male\"). ..."]}
```
  Reasons come from `criteria_lint.assert_criteria` (protected attributes) and shape checks (title missing, no must-have, a must-have with no text, more than 30 must-haves (15 is fine), `required_years` not 0–40).
- `413` `jd_text` longer than 20,000 characters; `403` viewer; `429` more than 5 jobs in 10 minutes from one IP.
- Emits `job.created` (metric `time_to_shortlist`: the clock for this job starts at creation).
- A created job is removed by the next demo reset.

## Rank the existing pool for a job

`POST /api/jobs/{id}/score-pool` (writer roles, no body) -> `202`
```json
{"run_id": 42, "n": 18, "already": 0, "est_cost_usd": 0.0089}
```
- Copies the latest CV of every candidate the caller can see (other jobs) into this job and scores it against this job's criteria.
- Progress: the existing `GET /api/runs/{run_id}` (`items[].filename` is `cv-<source cv id>`). When it is done, `GET /api/jobs/{id}/ranked` lists the pool.
- Idempotent: a second call copies nobody twice. With nothing left to do it answers `200 {"run_id": null, "n": 0, "already": 18, "est_cost_usd": 0}`.
- Cost goes through the per-run reservation and the tenant AI allowance; with AI off or over budget, keyword rules score it ($0).
- `404` job not found (or not visible); `403` viewer; `429` more than 5 pool runs in 10 minutes from one IP.

## Links, reviewers, decisions, next step (ux2-flow)

Backend branch `ux2-flow` (15 Dec). Everything old keeps working; every field below is additive unless it says "changed".
Writer roles = every role except `viewer`. No real mail is ever sent: the mail port is a mock that records the message.

### Tenant: who reviews

`GET /api/tenant` -> `guest.reviewers` (new; the `Send to` rows)
```json
{"guest": {"default_hours": 72, "always_blind": false, "ref_prefix": "Candidate",
           "reviewers": [{"audience": "Branch Manager", "email": "branch.manager@carbonbank.example"},
                         {"audience": "Risk Committee", "email": "risk.committee@carbonbank.example"}]}}
```
Silico: `"reviewers": [{"audience": "Client lead", "email": "client.lead@northwind.example"}]`. The emails are demo defaults to prefill the inputs.

### Send: one link per reviewer

`POST /api/shortlists/{sid}/links` (writer roles)
```json
{"expiry_hours": 72, "blind": true, "confirm_keyword_only": false, "confirm_unchecked": false,
 "recipients": [{"audience": "Branch Manager", "email": "branch.manager@carbonbank.example"},
                {"audience": "Risk Committee", "email": "risk.committee@carbonbank.example"}]}
```
With `recipients` -> `200`
```json
{"links": [
   {"id": 7, "url": "/g/3fJ...", "token": "3fJ...", "expires_at": "2026-12-18T09:00:00+00:00", "blind": true, "status": "active",
    "audience": "Branch Manager", "email": "branch.manager@carbonbank.example",
    "delivery": {"status": "sent", "at": "2026-12-15T09:00:01+00:00"}},
   {"id": 8, "url": "/g/9aQ...", "token": "9aQ...", "expires_at": "2026-12-18T09:00:00+00:00", "blind": true, "status": "active",
    "audience": "Risk Committee", "email": "risk.committee@carbonbank.example",
    "delivery": {"status": "sent", "at": "2026-12-15T09:00:01+00:00"}}],
 "keyword_only_count": 0, "unchecked_count": 0, "check": {"status": "passed", "reasons": [], "n": 0},
 "notices": [{"kind": "budget", "slots_free": 0, "reason": null}, {"kind": "sync_locked", "window_hours": 48}],
 "submittals": [{"cv_id": 12, "candidate_id": 9, "submittal_id": 4, "status": "SUBMITTED"}]}
```
- `url` and `token` are shown **once**, in this reply only (the DB keeps a hash). Later reads give `url: null, token: null`. Keep them in memory for "copy" and "open as guest".
- `delivery.status`: `sent` (the mock mail port took it; `at` set) | `queued` (the outbox will retry; `at` null) | `failed` (gave up) | `none` (a link made without `recipients`).
- `notices` (one list per call; `[]` when nothing is true). `{"kind": "soft_locked", "cv_ids": [12]}`: people in a final interview in another pod, on a tenant where that does not block the send (`submittal_locks.exclusive_from` is `OFFER_ACCEPTED`, the default). Carbon only: `{"kind": "budget", "slots_free": 0, "reason": null}` = no free position (K4 `No free position`); `{"kind": "sync_locked", "window_hours": 48}` = payroll sync held (K4/K10 `Payroll sync held · 48h`). A free position gives no notice: read `position` on the job for `Position: {n} free`.
- All gates run once per call, before any link is made, same 409 bodies as before: `{needs_review, check}` · `{pending, check}` · `{needs_confirm_unchecked, n, check}` · `{needs_confirm, keyword_only_count}`. `{detail, reason: "locked", cv_ids}` when a person is held through another job: hard-locked or placed anywhere else, or (Silico, `exclusive_from: INTERVIEW_FINAL`) a finalist in another pod. Nothing is created. See `docs/silico-locks.md`.
- `400 {detail}`: `recipients` empty or more than 6, an `audience` missing or longer than 60 chars or used twice, an `email` that is not an address; `expiry_hours` not 24/48/72. `503 {detail: "mail delivery is not set up"}` when the deployment has no mail adapter.
- Without `recipients` the reply is the old single `Link` (flat: `id, url, token, expires_at, blind, status, keyword_only_count, unchecked_count, check, notices`), now also with `audience: null, email: null, delivery: {status: "none", at: null}` and `submittals`.
- A send also creates one submittal (`SUBMITTED`) per person on the shortlist (held and erased profiles are skipped; a person already submitted for this job is not duplicated).

`POST /api/links/{id}/revoke` -> the `Link` (no `url`/`token`), now with `audience`, `email`, `delivery`.

### Shortlist: answers per reviewer, decided, next step

`GET /api/shortlists/{sid}` (every role) -> `200`
```json
{"id": 3, "job_id": "cb-ccm", "job_title": "Corporate Credit Manager", "unit": "Corporate Banking", "created_at": "2026-12-15T08:59:00+00:00",
 "sent_at": "2026-12-15T09:00:00+00:00", "decided_count": 1,
 "links": [{"id": 7, "url": null, "token": null, "expires_at": "2026-12-18T09:00:00+00:00", "blind": true, "status": "active",
            "audience": "Branch Manager", "email": "branch.manager@carbonbank.example",
            "delivery": {"status": "sent", "at": "2026-12-15T09:00:01+00:00"}, "keyword_only_count": 0, "rescored_note": null}],
 "items": [{"cv_id": 12, "candidate_id": 9, "display_name": "Dang Thu Trang", "score": 86, "band": "A", "...": "every Row field, second_pass, integrity",
            "ref": "Candidate #01", "alias": "Candidate #01", "held": false, "held_reason": null,
            "answer": {"action": "Approve Candidate", "reason": "", "at": "2026-12-15T09:20:00+00:00"},
            "decisions": [
              {"audience": "Branch Manager", "link_id": 7, "link_status": "active", "action": "Approve Candidate", "reason": "", "at": "2026-12-15T09:10:00+00:00"},
              {"audience": "Risk Committee", "link_id": 8, "link_status": "active", "action": null, "reason": null, "at": null}],
            "decided": false,
            "submittal_id": 4, "status": "SUBMITTED", "next_status": "INTERVIEW_FINAL",
            "sync": null}],
 "answers": [{"ref": "Candidate #01", "action": "Approve Candidate", "reason": "", "at": "2026-12-15T09:20:00+00:00"}],
 "check": {"status": "passed", "reasons": [], "n": 0}}
```
- `decisions`: one entry per reviewer link that is still active or has answered (a revoked or expired link that never answered is left out). `action: null` = pending. Each reviewer's latest answer; reviewers never overwrite each other. `audience` is `null` for a link made without `recipients`.
- `decided`: at least one entry and none pending. `decided_count`: people with `decided: true`.
- `answer` and top-level `answers` are the old "latest answer across all links" fields, kept for old code. Use `decisions`.
- `display_name` is the real name (recruiter side). The guest endpoint never returns it on a blind link.
- `submittal_id`, `status`, `next_status`: `null` before the first send. `status`: `SUBMITTED` | `INTERVIEW_FINAL` | `OFFER_ACCEPTED` | `PLACED` | `WITHDRAWN` | `REJECTED` | `CANCELLED`. `next_status` is the one forward step (`SUBMITTED` -> `INTERVIEW_FINAL` -> `OFFER_ACCEPTED` -> `PLACED`), `null` when final. Labels (K5): `Submitted`, `Interview`, `Offer accepted`, `Placed`.
- `sync`: `null` until `PLACED`; then `{"state": "sent" | "held" | "queued" | "failed", "attempts": 1, "window_hours": 48}` = the hire event to the downstream system (`ui.terminology.downstream_sync`). `held` = the downstream refused it for now (payroll lock, ERP maintenance) and the outbox retries: show `Sync held`.
- Approval graph (K3): build the nodes from `decisions` (one node per `audience`; `Pending` when `action` is null).

`GET /api/shortlists` (every role; new) -> `200`, sent shortlists newest first (`?all=1` also lists ones with no link yet)
```json
[{"id": 3, "job_id": "cb-ccm", "job_title": "Corporate Credit Manager", "unit": "Corporate Banking",
  "created_at": "2026-12-15T08:59:00+00:00", "sent_at": "2026-12-15T09:00:00+00:00",
  "pod_id": null, "n_items": 3, "withdrawn": 0, "answered": 2, "decided": 1, "placed": 0,
  "reviewers": [{"audience": "Branch Manager", "link_id": 7, "status": "active", "delivery": "sent", "answered": 2},
                {"audience": "Risk Committee", "link_id": 8, "status": "active", "delivery": "sent", "answered": 1}],
  "links": [{"id": 7, "url": null, "token": null, "expires_at": "...", "blind": true, "status": "active", "audience": "Branch Manager",
             "email": "branch.manager@carbonbank.example", "delivery": {"status": "sent", "at": "..."}, "keyword_only_count": 0, "rescored_note": null}]}]
```
- `answered`: people with at least one reviewer answer. `decided`: people every live reviewer answered. `placed`: people whose submittal is `PLACED`. RLS filtered like jobs.
- `pod_id`: the job's pod (`null` without pods). `withdrawn`: people withdrawn since the send because another pod or job now holds them; they are left out of `n_items`, `answered` and `decided` (so "k of n answered" counts only people still on offer). The jobs list's `awaiting` and `decided` leave them out too.

### Guest page

`GET /api/guest/{token}` gains `"audience": "Risk Committee"` (`null` for a link made without `recipients`). Nothing else changes; no `email`, no other reviewer's answers.
No profile carries `display_name` unless the tenant sets `guest.show_names: true` (default false; Carbon false): a named link withholds the legal name too, in every free-text field (names become `[NAME]`), in the review email, the preview, the sent-mail view and the ask-again mail (its note also has contacts, ids and amounts masked). The alias (`Candidate #01`) is the person's label everywhere a reviewer looks.
`POST /api/guest/{token}/answer` is unchanged (`{ref, action, reason, revise?}` -> `{ok, revised}`).

### Next step after an answer

`POST /api/submittals/{submittal_id}/status {"status": "INTERVIEW_FINAL"}` (roles in tenant `permissions.submittal_status`) -> `200`
```json
{"id": 4, "status": "INTERVIEW_FINAL", "global_lock_status": "SOFT_LOCKED", "next_status": "OFFER_ACCEPTED", "moved": true, "sync": null}
```
`{"status": "PLACED"}` -> `{"id": 4, "status": "PLACED", "global_lock_status": "PLACED", "next_status": null, "moved": true, "sync": {"state": "held", "attempts": 0, "window_hours": 48}}`
- `sync.state` in this reply: `queued` (handed to the outbox; it is `sent` within about a second, re-read the shortlist) or `held` (the downstream system is locked right now: `Sync held`).
- `400` unknown status; `403` role not allowed; `404` not found (or another pod's); `409 {detail}` illegal move (`"SUBMITTED to SUBMITTED..."`, backwards, final state, `"already placed with another pod"`). `409 {detail, reason: "locked_elsewhere", lock: {status}}`: a move to `INTERVIEW_FINAL` or beyond while another pod holds the person (a hard lock or placement; on Silico also a finalist: first finalist wins). Two finalists held from before the rule: the first to move on wins. A move to `REJECTED` or `WITHDRAWN` that frees the person emits `lock.released`.
- Also accepted from any open state: `WITHDRAWN`, `REJECTED`.
- Since 15 Dec the steps take data and keep the order: see "Hire steps" below. The bodies above without `interview` / `offer` now answer `400`.

### Hire steps (core/ats_core/steps.py, migration 124; contract T)

Config `hire_steps` per tenant, also on `GET /api/tenant` (without the role list):
`{"approve": "Approve Candidate", "hold": "Request Changes / Hold", "offer": {"field": "amount", "currency": "VND", "period": "month"}}` (Carbon) ·
`{"approve": "Request Interview", "hold": "Hold / Keep in Pool", "offer": {"field": "start_date"}}` (Silico).

**Order.** A forward move goes one step at a time (`409 {detail: "SUBMITTED to OFFER_ACCEPTED skips a step: next is INTERVIEW_FINAL"}`), and only once every live reviewer gave the `approve` answer for the person on the newest sent shortlist of the job that holds them. Else
`409 {"detail": "waiting for Branch Manager", "reason": "not_approved", "waiting": ["Branch Manager"], "answers": [{"audience": "Risk Committee", "action": "Request Changes / Hold"}], "frozen": false}`.
A person never sent through a review link (seeded or imported submittal) has nobody to wait for. `REJECTED` / `WITHDRAWN` stay open from any non-final state.

**Step bodies** on `POST /api/submittals/{id}/status`:
- `{"status": "INTERVIEW_FINAL", "interview": {"at": "2026-12-21T09:30:00+07:00", "place": "Room 2"}}`: `at` with a zone (`400` without); `place` optional, ≤ 120.
- `{"status": "OFFER_ACCEPTED", "offer": {"amount": 42000000, "start_date": "2027-01-04"}}` where `offer.field` is `amount`: whole positive amount, monthly, tenant currency; `start_date` optional. The position-budget port checks it: over its `max_offer` (the mock: the requisition's band + 15 %) → `409 {"detail": "the offer is above the position budget", "reason": "over_budget", "max": {"amount": 46000000, "currency": "VND"}}` (`max` only for roles in `offer.see`).
- `GET /api/shortlists/{id}` carries `"offer_max": {"amount": 46000000, "currency": "VND"}`: the highest amount the budget port accepts for the job, as the port says it (`PositionBudgetPort.check()` → `max_offer`). `null` for roles outside `offer.see`, on a `start_date` tenant, or with no budget port.
- `{"status": "OFFER_ACCEPTED", "offer": {"start_date": "2027-01-04"}}` where `offer.field` is `start_date`: an `amount` → `400 "this deployment takes a start date, not an amount"`.
- The reply and every shortlist item carry `"interview": {"at", "place"} | null` and `"offer": {"start_date", "amount", "currency", "period"} | null`. `amount` only for roles in `hire_steps.offer.see` (Carbon: recruiter, exec_hr, fde, admin); other roles get `{"start_date", "amount_hidden": true}`. Never an amount on a `start_date` tenant.
- Shortlist items also carry `"waiting": ["Branch Manager"]` (reviewers who owe an answer) and `"frozen": false`.
- `submittal.moved` gains `interview_at`, `start_date`, `offer_set: true`. Never the amount or the place. The CSV trail gains `interview_at`, `start_date`.

**Salary-edit freeze.** `POST /api/submittals/{id}/offer {"amount": 44000000}` (roles in `submittal_status` and in `offer.see`; `404` on a `start_date` tenant; `409` unless `OFFER_ACCEPTED`; same budget `409`) ->
`{"id", "status", "changed": true, "relocked": "Risk Committee", "interview", "offer", "frozen": true, "waiting": ["Risk Committee"]}`.
A changed amount after the `offer.relock` reviewer approved reopens that reviewer's answer for the person (`answer_resets`, kind `offer_changed`) and mails them (no amount, no link: "approve again"). Every forward move needs all approvals, so `PLACED` answers `409 not_approved` with `frozen: true` until that reviewer approves again on the same link (`revise: true`). The rule of the old `adapters/matrix_approval` mock now lives here; the mock is not called. Events: `offer.changed {submittal_id, candidate_id, job_id, relocked}`, `answer.reopened {shortlist_id, job_id, ref, audience, kind}`.

**Ask again.** `POST /api/shortlists/{sid}/ask-again {"ref": "Candidate #02", "audience": "Risk Committee", "note": "Loan book attached"}` (roles in `submittal_status`) -> `{"ref", "decisions": [...]}`. Only on a reviewer whose answer is the tenant `hold` (`409` otherwise) on a live link (`409 "reissue it first"`); note 1–200 characters (`400`). The answer counts as pending again; the reviewer gets one mail with the note. The decision entry carries `"reset": {"kind": "ask_again" | "offer_changed", "note", "at"}` while pending; `null` otherwise.

**Reopened on the guest page.** `GET /api/guest/{token}` reads answers with the same rule as the decisions: an answer no newer than the newest reset of this link's reviewer for that person is pending. That profile has `"answer": null` and `"reopened": {"kind": "offer_changed"}` or `{"kind": "ask_again", "note": "…"}` (the note with names, contacts, ids and amounts masked; never the offer). `POST /api/guest/{token}/answer` takes the new answer without `revise` (`{"ok": true, "revised": false}`). The ask-again mail carries the same masked note.

### Position (Carbon) and ingest facts

`GET /api/jobs/{id}` gains, only on a deployment with the position-budget adapter (Carbon; the key is absent on Silico):
```json
{"position": {"id": "cb-ccm", "free": 1, "slots": 1}}
```
`free: 0` = `No free position`. There is no `budget_vnd`: the mock has no VND figure, so none is invented.

`GET /api/jobs/{id}/ranked` rows and `GET /api/cvs/{cv_id}` gain (the old string `ingest` stays as it is, so the object has its own name):
```json
{"ingest": "complete", "ingest_facts": {"pages_parsed": 2, "pages_total": 2, "chars": 4180, "status": "complete"}}
```
`status`: `complete` | `partial` | `failed` | `needs_ocr`. `pages_parsed` = pages that gave readable text.
Ranked rows also gain, when true: `"bench_rolloff_date": "2026-12-28"` (bench roll-off), `"agency": "…"` and `"owned_until": "2027-06-13"` (agency-owned CV), next to `lock: {status: "SOFT_LOCKED" | "HARD_LOCKED" | "PLACED", message, blocks}` (another pod's hold only; one query for the whole list). `blocks: true` = this pod cannot send the person or move them to finalist or beyond: the row's tick is off (contract Q2). `GET /api/cvs/{id}` carries the same `lock` (or `null`); `GET /api/candidates/{id}/locks` too, with `blocks`.

### Events (Inspector)

- `link.delivered` `{link_id, shortlist_id, job_id, audience}`: "Review link for {job} delivered to {audience}".
- `decision.logged` `{shortlist_id, job_id, ref, reviewers}`: once per person, when every live reviewer has answered.
- `submittal.moved` `{submittal_id, candidate_id, job_id, from, to}`: at send (`from: null`, `to: "SUBMITTED"`) and at every status change.

### Settled after the build (ux2-flow, merged with `ux2-api`)

- Silico's default reviewer address is `client.lead@client-pod.example` (not `...@northwind.example`: the client behind a pod never leaves the server). Read the defaults from `GET /api/tenant`, do not hard-code them.
- `GET /api/tenant` also gives `guest.layout`: `"packet"` (Carbon) or `"split"` (Silico), and `ui.sibling`: `{"name": "Silico Talent", "url": "https://ats-silico.vad37.com"}` on Carbon, `{"name": "Pragmati TalentFlow", "url": "https://ats-carbon.vad37.com"}` on Silico (the other demo deployment, for the guide link).
- A submittal belongs to (person, job), not to one shortlist: an item on a shortlist that was never sent can already show `submittal_id` and `status` when that person was sent for the same job from another shortlist.
- Agency-owned rows (`agency`, `owned_until`) appear on Carbon after the demo batch is added (the seed's agency CVs are in the demo batch). Silico's one agency CV is a duplicate of a direct applicant, so it has no `owned_until`; it carries `duplicate_note` instead.
- The link reply's `links[].delivery.status` is `sent` in the normal case because the send delivers at once; `queued` only when the mail port fails (the outbox retries; re-read the shortlist).
- `GET /api/inspector/metrics` gains `time_to_decision_s` (send → every live reviewer answered, mean; `null` until one person is decided).
- `GET /mock/mail/messages` -> `[{"id": "MAIL-0001", "at": "...", "to": "risk.committee@carbonbank.example", "audience": "Risk Committee", "subject": "Shortlist for review: Corporate Credit Manager", "link_id": 8}]` (every role; never the link).

### Guest page: full view fields, and job counts (ux2-flow, second pass)

`GET /api/guest/{token}` -> top level gains `audience`; each profile that is not held gains (all server-built from redacted data):
```json
{"ref": "Engineer #02", "score": 88, "band": "A", "reason": "...", "evidence": {"parts": ["..."]}, "residual_pii_scan": "PASS",
 "role": "Senior Java Engineer",
 "must_haves": [{"id": "m1", "text": "Java with Spring Boot in production", "verdict": "met", "quote": "Built Spring Boot services for payments ...", "line_id": "p1.L9"},
                {"id": "m4", "text": "Kubernetes in production", "verdict": "missing", "quote": null, "line_id": null}],
 "facts": {"years": {"have": 8.0, "asked": 6.0}, "skills": {"met": 10, "total": 10}, "nice": {"met": 1, "total": 3}},
 "cv_lines": [{"id": "p1.L1", "text": "[NAME]"}, {"id": "p1.L2", "text": "Senior Java Engineer — fintech — 8 years"}, {"id": "p1.L3", "text": "Contact: [EMAIL] | [PHONE] | [ADDRESS]"}],
 "ingest": "complete", "ingest_pages": 2, "ingest_pages_total": 2, "ingest_chars": 4180, "masked_count": 14,
 "answer": {"action": "Request Interview", "reason": "", "at": "2026-12-15T09:10:00+00:00"},
 "availability": "available"}
```
- `verdict`: `met` | `partial` | `missing`. `quote` is the redacted CV line behind the verdict (`line_id` is its id in `cv_lines`); both `null` when no line supports it.
- `cv_lines` on a blind link (always on Silico; on Carbon when the link is blind): the blind-profile lines = the CV body with names, contact data, ids and links as placeholders (`[NAME]`, `[EMAIL]`, `[PHONE]`, `[ID]`, `[URL]`, `[ADDRESS]`, `[SALARY]`), employers as their alias, header/footer zones and hidden-instruction lines removed. On a named (not blind) Carbon link: the masked lines the AI saw. Never raw text.
- The extras go through the same scrub as the old fields and their own residual-PII scan; a line that fails is dropped (its must-have then has `quote: null`). They never hold a profile back.
- `facts`: any of the three keys may be absent (a job with no years asked, no skills list or no nice-to-haves).
- `answer`: the answer **this link** already holds for the person, else `null`. Never another reviewer's.
- `availability`: `"bench"` (internal bench roll-off) or `"available"` (no lock on the person); absent when the person is locked, and absent on Carbon (no pods).
- **Not sent, because the data does not hold it:** `codility` (the CV facts hold only passed/failed, no score, so no `{score, passed}`) and `english` (languages are stored as names, no level). The page's pills stay hidden; the `assessment_failed` flag in `flags` still marks a failed test.
- A held or erased profile carries none of these (as before: `held`, `held_text`, `held_reason`).
- Dead link: `410 {"detail": {"message": "link expired or revoked", "status": "revoked" | "expired", "at": "...", "sender_unit": "US FinTech Pod", "sender_role": "recruiter", "job_title": "..."}}`; unknown token: `404 {"detail": "link not found"}`.
- Silico's `ui.terminology.guest_strip` is now the full DS literal: `Scoped Read-Only Shortlist · Expires in {expiry} · Candidate Identity & Contact Info Stripped Server-Side (Anti-Poaching & GDPR Compliant)` (placeholder stays `{expiry}`).

`GET /api/jobs` rows gain `"decided": 1, "placed": 0`:
- `decided`: people on a sent shortlist of the job whom every live reviewer has answered for and whose submittal is still `SUBMITTED` (the next step is due: Home `Set next step`). It drops when the submittal moves.
- `placed`: people whose submittal for the job is `PLACED`.

## Link security (ux3-seclink, 15 Dec)

Backend `core/ats_core/linksec.py`, migration `db/migrations/122_link_access.sql`. A review link is a bearer key: 192 random bits (`secrets.token_urlsafe(24)`), only its SHA-256 stored, one link per reviewer, scoped to one shortlist, read and answer only, 24/48/72 h, revocable. Everything below is additive.

### Every link the recruiter side reads

`GET /api/shortlists/{sid}`, `GET /api/shortlists`, `POST /api/links/{id}/revoke`, the remind reply and the send reply: each link gains
```json
{"scope": {"shortlist_id": 3, "audience": "Risk Committee", "view": "blind", "actions": ["read", "answer"]},
 "opens": 3, "first_opened_at": "2026-12-15T09:12:00+00:00", "last_opened_at": "2026-12-15T10:42:00+00:00", "blocked": 1, "replaces": null}
```
- `scope.actions`: `[]` once the link is revoked or expired. `view`: `blind` (no name, contact, ids, links, employers) or `named` (Carbon, masked lines the AI saw).
- `opens`: successful guest opens. `blocked`: refused tries on this link: opens or answers after revoke or expiry, and answers outside the link's scope (a ref not on the shortlist, an action not in the tenant enum, a bad body). Unknown tokens belong to no link and are not counted here.
- `replaces`: the link id this one replaced (`Reissue`), else `null`.

### Guest page

`GET /api/guest/{token}` gains `"scope": {"view": "blind", "actions": ["read", "answer"], "people": 3}` (no shortlist id, no address).
- Every reply under `/api/guest/` (200, 404, 410, 429) carries `Cache-Control: no-store`, `Referrer-Policy: no-referrer`, `X-Robots-Tag: noindex, nofollow`. The `/g/*` page gets the same three headers from Caddy (`deploy/Caddyfile`) and the page adds `<meta name="referrer" content="no-referrer">` and `<meta name="robots" content="noindex, nofollow">`.
- `404 {"detail": "link not found"}`: unknown token, or a token that cannot be one (not 16–128 of `A–Z a–z 0–9 _ -`; no database read). The stored hash is compared with `hmac.compare_digest`.
- `410` dead link (as before); the try is logged on the link with result `revoked` or `expired`.
- `429 {"detail": "too many requests: wait a few minutes"}`: an IP with 20 unknown tokens in 10 minutes gets 429 on every guest route (real keys too) until the window rolls; any IP gets 429 past 120 guest calls a minute.
- `POST /api/guest/{token}/answer`: a refused answer (`400` unknown profile or action, `422` reason too short, `409` already answered or person withdrawn) is logged with result `refused`; a body that is not JSON is `400`, not a server error.

### Access log

`link_access(link_id, kind open|answer, result ok|expired|revoked|refused, client, ip_tag, ref, at)`, row security through its link (like `guest_answers`).
- `client`: browser family and OS only (`Chrome · Windows`, `Safari · iOS`, `Script or bot` for curl, link previewers and headless browsers, `Unknown`).
- `ip_tag`: HMAC-SHA-256 of the IP with `APP_SECRET_KEY`, 12 hex. The same IP reads the same within a deployment; the raw IP is never stored.
- `ref`: the alias on an answer row (`Candidate #02`), only when it is on the link's shortlist. Never a name, never the token.

### Reissue

`POST /api/links/{id}/reissue {"expiry_hours"?: 24|48|72}` (writer roles, 20 per 10 min per IP like a send) -> `200`, the new link with `url` and `token` **once**:
```json
{"id": 9, "url": "/g/Xk2...", "token": "Xk2...", "expires_at": "2026-12-18T11:00:00+00:00", "blind": true, "status": "active",
 "audience": "Risk Committee", "email": "risk.committee@carbonbank.example", "delivery": {"status": "sent", "at": "..."},
 "scope": {"shortlist_id": 3, "audience": "Risk Committee", "view": "blind", "actions": ["read", "answer"]},
 "opens": 0, "first_opened_at": null, "last_opened_at": null, "blocked": 0, "replaces": 8, "sla": null, "keyword_only_count": 0, "rescored_note": null}
```
- One transaction: the old link is revoked (its key is dead at once: `410`), its queued mail is stopped, a new link is made for the same audience, address, blind setting and keyword list, the reviewer's answers are copied to it, and the mail is queued on the outbox (the send path: `flow.queue_mail`), then delivered at once.
- Expiry: `expiry_hours`, else the old link's window (24/48/72).
- Works on a live, revoked or expired link. `409 {detail}`: the link has no reviewer address (an old single link), or a newer link exists for that reviewer. `404` not found or another pod's. `400` bad `expiry_hours`. `503` no mail adapter.
- Events: `link.revoked {link_id, shortlist_id, reissued: true}`, then `link.reissued {link_id, old_link_id, shortlist_id, job_id, audience, expiry_hours}`.

`POST /api/links/{id}/revoke` now also stops a mail for that link that has not gone out (outbox row -> `dead`, `last_error: "link revoked"`, `url` and `body` cut).

### Audit export for the CISO

`GET /api/shortlists/{sid}/link-audit.csv` (every role that may read the shortlist) -> `text/csv`, `Content-Disposition: attachment; filename="link-audit-{sid}.csv"`, `Cache-Control: no-store`.
```
time,event,link_id,audience,address,actor,result,client,ip_tag,person
2026-12-15T09:00:00Z,sent,7,Risk Committee,r***@carbonbank.example,recruiter,ok,,,
2026-12-15T09:00:01Z,delivered,7,Risk Committee,r***@carbonbank.example,system,ok,,,
2026-12-15T09:12:00Z,opened,7,Risk Committee,r***@carbonbank.example,guest,ok,Chrome · Windows,5e1d9a07c2b4,
2026-12-15T09:14:00Z,answered,7,Risk Committee,r***@carbonbank.example,guest,ok,Chrome · Windows,5e1d9a07c2b4,Candidate #01
2026-12-15T11:00:00Z,revoked,7,Risk Committee,r***@carbonbank.example,recruiter,reissued,,,
2026-12-15T11:00:00Z,sent,9,Risk Committee,r***@carbonbank.example,recruiter,reissue,,,
```
- `event`: `sent` | `delivered` | `opened` | `answered` | `reminded` | `revoked` | `expired` (an expiry is listed only when the link was not revoked first). Oldest first, times in UTC.
- `result` on `opened`/`answered`: `ok` | `expired` | `revoked` | `refused`; on `revoked`: `reissued` when Reissue did it; on `sent`: `reissue` for a replacement link.
- No token, address masked (`r***@domain`), people by alias only (no name on any tenant). Cells that start with `= + - @` are quoted against spreadsheet formulas.
- `404` shortlist not found or not visible. Emits `link.audit_exported {shortlist_id, job_id, n}`.

### Where the key can and cannot be seen

- Database: hash only. Events, stdout event lines, `link_access`: never. Outbox: only while the mail is pending; cut once the mail port took it, and on revoke.
- App logs: the uvicorn access log line is rewritten to `/api/guest/<token>` (`linksec.TokenLogFilter`).
- Reverse proxy: Caddy has no `log` directive, so it writes no access log. If one is added, use the `filter` encoder in the comment in `deploy/Caddyfile`. Cloudflare terminates TLS and sees the full URL; its request logs (if Logpush is on) hold keys until they expire.
- Browser: the page and API answers are `no-store` and send no Referer.

## Original file (ux2-file)

`GET /api/cvs/{cv_id}` gains `"file": {"available": true, "mime": "application/pdf", "size": 48213, "name": "nguyen-thi-hoai-teller.pdf"}`.
- `available: false` (and no other key) when no bytes are stored (rows ingested before migration `119_cv_files.sql`, a file over 10 MB, an erased person) or when the caller's role may not open files (`viewer`, i.e. no role cookie).
- `mime`: from the bytes first (`application/pdf`, `image/png|jpeg|gif|webp`), then the extension (`text/plain; charset=utf-8` for .txt/.md, the docx type), else `application/octet-stream`.

`GET /api/cvs/{cv_id}/file` → the original bytes.
- Headers: `Content-Type` (as above), `Content-Disposition: inline; filename="…"; filename*=UTF-8''…`, `X-Content-Type-Options: nosniff`, `Cache-Control: private, no-store`, `Content-Security-Policy: sandbox`, `Referrer-Policy: no-referrer`. The file is untrusted content on the app's origin: the sandbox CSP stops script in it from running as the app.
- Roles: `permissions.cv_file` in the tenant config, default every internal role of the deployment. Never `viewer` (403) and never a guest link (guest payloads stay masked; a token is not a role).
- Scope: the document is read under RLS (job tier, pod). A pod lead asking for another pod's CV, or a role outside a restricted tier, gets `404 cv not found`. `cv_files` has its own policy (rows visible only through a visible `cv_documents` row).
- `404 no original file stored for this CV` when the bytes are absent.
- Each fetch logs `cv.file_opened` (role, cv id, job id, mime; never the file name).

Storage: `cv_files(raw_sha256 PK, mime, size ≤ 10 MB, bytes, created_at)`, one row per distinct file. Every ingest path keeps the bytes (upload, demo batch, job-board pull, seed and bench roll-off on reset); a pool copy into another job reuses the same row. Erasure deletes the bytes, demo reset truncates them, an intake reset deletes the feed's files unless another document uses them.

## Talent pool

`GET /api/pool?q=&pod=&status=&limit=&offset=` (`core/ats_core/pool.py`, read-only) → `{ total, counts, pods, items }`; the Pool screen reads it (`web/src/core/api.pool.ts`, types in `types.pool.ts`, mock in `web/src/mock/pool.ts`).
- One row per person who has a CV the caller can see (all jobs, bench roll-offs included). Every query runs in the caller's RLS transaction.
- `counts {available, soft_locked, hard_locked, placed, bench}`: over the `q` and `pod` filters, not `status`. `total`: rows matching every filter. `items`: `total` sliced by `offset` and `limit` (default 200, max 500).
- `pods [{id, name, demands, engineers}]`: always the whole pool the caller may see (a pod lead: its own pod only). `engineers` = people ranked in a pod demand or locked by that pod. `[]` on a tenant without pods (Carbon). `name` is `pods.name`, never the client name.
- Filters: `q` matches `ref`, `role` or a skill (case-insensitive substring); `pod` matches the pod `id` (or its name); `status` is one of the counts keys (`bench` = has a roll-off date); an unknown status is ignored.
- `ref`: on a tenant with `guest.always_blind` (Silico) `{ref_prefix} #NN`, NN = the person's candidate id, two digits at least: one number per person for the whole page, the same for every role and filter, stable across a reset (the seed ingests in a fixed order). It is not the per-job `#NN` of the ranked list and shortlists (`guest.job_refs`). Other tenants: the name.
- `role`, `years`, `skills[≤5]`: from the stored CV extraction of the person's newest document (latest role title, else the role family; `total_years`; skill facts in CV order). `source`: `Internal bench`, the agency name, or `Direct`.
- `lock {status, pod, since, blocks}`: status from `candidates.global_lock_status`; `pod` and `since` (the submittal's `created_at`) from the strongest locking submittal; both `null` when that submittal belongs to a pod the caller may not see. `blocks`: the status holds the person for one pod (tenant `submittal_locks.exclusive_from`). The row chip never shows `pod` (contract Q2).
- `stages [{job_id, job_title, pod, status, steps: [{status, at}]}]`: the submittals the caller may see (a pod lead: its own pod's), each with the steps reached and when (`submittal.moved` events; `at: null` for a step with no event, e.g. seeded). Another pod's hold is not here.
- `seen_in [{job_id, job_title, pod, score, band}]`: the visible jobs whose ranked list holds the person (same score and band as that list, overrides included), best score first, at most 5.
- Roles: every internal role of the tenant; `viewer` (no cookie) gets 403. Rate limit 60 a minute per caller.

## Review email (ux3-mail)

The email a reviewer receives, from the tenant's template for that audience (`review_mail` in `tenants/*.yaml`; engine `core/ats_core/mailtpl.py`). One code path; Carbon and Silico differ in config only. Screens: contract Q.

### What the email holds
- Subject per audience. Carbon `Branch Manager`: `Approve for interview: {job}, {unit}`; `Risk Committee`: `Risk decision: {job} · {n} candidates · SL-0012`; Silico `Client lead`: `{n} engineers for {job}`.
- Lead, what this audience decides, `Answer by {time} · Link expires {time}` (answer-by = the reviewer SLA `chase.py` escalates on, `guest.escalate_after_hours`, never after expiry; tenant time zone `review_mail.tz`).
- Button `Open shortlist` = the reviewer's own link `/g/{token}`. One deep link per person `/g/{token}?c={ref}` (URL-encoded, `Candidate%20%2303`); the guest page opens on that person. **No GET records an answer** (mail scanners prefetch links).
- Job block: role · years asked, the job's `source_ref` when it has one, the must-haves (from the job criteria). Template facts (`Headcount`, `Position Budget`, `Audit ref SL-0012`) show only when the value is known.
- One line per person, from the guest payload: alias on a blind link, name on a named link · score · `must-haves k of n` · at most one flag (`Held back: privacy check`, `Assessment failed`, `Scanned CV, partly read`, `Keyword match only`, withdrawn, erased). A blind email holds no name, email, phone or employer; the lines go through the residual PII scan again.
- A reminder (`POST .../remind`) uses the tenant's reminder template and carries no link.

### Preview before send
`POST /api/shortlists/{sid}/mail-preview` (writer roles) `{"audience": "Risk Committee", "blind": false, "expiry_hours": 72}` -> `200`
```json
{"subject": "Risk decision: Corporate Credit Manager · 3 candidates · SL-0012", "text": "Risk Committee,\n\n...", "html": "<div ...>...</div>",
 "audience": "Risk Committee", "blind": false}
```
- The links carry the placeholder key `preview` (`/g/preview`, `/g/preview?c=...`); no link is made, nothing is queued, no AI call. `blind` is forced on where the tenant is always blind.
- `400` `expiry_hours` not 24/48/72 · `403` viewer · `404` unknown shortlist. An audience with no template of its own gets the tenant's `default` template.

### The email as sent
`GET /api/shortlists/{sid}/links/{link_id}/mail` (every role) -> `200`
```json
{"link_id": 8, "audience": "Risk Committee", "subject": "Risk decision: ...", "text": "...https://host/g/3fJ…?c=Candidate%20%2301...", "html": "<div ...>",
 "mask": "3fJ…", "stored": true, "delivery": {"status": "sent", "at": "2026-12-15T09:00:01+00:00"}}
```
- The key is cut to its first 3 characters and `…` everywhere (`mask`). A browser that kept the link from the send reply swaps `/g/{mask}` for `/g/{token}`; otherwise the links stay inert.
- `stored: true`: the copy kept on the outbox row at send time (`payload.view`; `url`, `body` and `html` are dropped after delivery). `stored: false`: a link made without mail (seeded desk), rendered again from today's data with `mask: "…"`.
- `404` unknown link, another shortlist's link, or a link with no reviewer.

### Mock mail
- `GET /mock/mail/messages` (unchanged): `[{id, at, to: "r***@domain", audience, subject, link_id}]`, never the link.
- `GET /mock/mail/messages/{id}` (new): `{id, at, to, audience, subject, link_id, text, html}` with the key masked (`/g/3fJ…`). `404` unknown id.

## Hand-offs (ux4-sync, 15 Dec)

What happens downstream when a person is placed. Shared core (`core/ats_core/handoff.py`); which systems receive the hire is adapter and config only. Screen: contract U.

### On `PLACED`
`POST /api/submittals/{id}/status {"status": "PLACED"}` (unchanged reply; `sync` now also carries `outbox_id` and, once delivered, `ref`):
1. **Position bind** (deployments with a position-budget adapter that can bind, Carbon): the hire takes one slot of its position in the PeopleCore mock, once per event id. `GET /api/jobs/{id}` then reads `position.free` one lower (`0` = `No free position`). The position is the job's `source_ref` (an imported `REQ-…`, slots = its headcount) or the job id (1 slot). `position.id` is that ref.
2. **Hire event** on the outbox (`kind: placement`, port `HireEventPort`, key `placement-{candidate_id}-{submittal_id}`, signed, idempotent):
```json
{"schema": "placement.v1", "event_id": "placement-12-7", "candidate_id": 12, "person_ref": "CAND-12", "submittal_id": 7,
 "requisition_id": "REQ-2026-0412", "position_id": "REQ-2026-0412", "job_id": "cb-teller", "job_title": "…", "unit": "…", "pod_id": null,
 "placed_at": "2026-12-15T14:05:00+00:00", "start_date": "2027-01-11", "engineer_ref": "ENG-…"}
```
- `requisition_id` / `position_id`: the job's source ref (`REQ-…`, `DMD-…`), else the job id. `person_ref`: the bench supplier's engineer id when the person came from a roll-off (matched by the roll-off's CV file), else `CAND-{id}`. No name, email or phone.
- Optional facts ride along only when the submittal row has them (columns named `interview_*`, `start_*`, `offer_*`) and the receiving adapter asks for them (`wants` by prefix): VN-PaySync takes `start_*` and `offer_*`; the Bench ERP takes `start_*` and `interview_*`, never pay. An imported demand's own `start_date` fills in when the submittal has none.

### List
`GET /api/handoffs` (any role; submittal and job RLS apply, so a pod lead sees only the pod's):
```json
{"system": "VN-PaySync", "source": "PeopleCore", "locked": false, "counts": {"sent": 1, "held": 0, "failed": 1, "queued": 0},
 "items": [{"id": 31, "submittal_id": 7, "candidate_id": 12, "who": "Lê Thu Hà", "job_id": "cb-teller", "job_title": "…", "pod_id": null,
            "position_ref": "REQ-2026-0412", "person_ref": "CAND-12", "system": "VN-PaySync", "state": "sent", "attempts": 2,
            "at": "2026-12-15T07:05:00+00:00", "ref": "PS-0001", "error": null}]}
```
- `state`: `sent` (receiver took it, a 409 duplicate counts), `held` (pending after a refusal such as a lock or the maintenance window, or the receiver is locked now), `failed` (dead letter after 13 tries), `queued` (not tried yet). `who` is `Engineer #NN` on a blind tenant. `ref` = the receiver's own reference (`PS-0001`, `ERP-PL-0001`). `error` = its last answer while not sent. `at` = delivered, last try, or queued time.
- `POST /api/handoffs/{outbox_id}/retry` (roles in `permissions.submittal_status`, rate-limited): a failed hand-off goes again now, same key. Replies with the row. `404` not visible, `409` not failed, `403` role.

### Downstream locks (Inspector faults)
`POST /api/inspector/fault {"fault": "payroll_lock"}` (Carbon) or `{"fault": "erp_lock"}` (Silico), FDE: the name the hire adapter declares (`lock_fault`); any other name `400`. It locks the receiver and leaves AI scoring alone (the `fault` setting stays null; `/api/health` and `/api/inspector/metrics` report the lock as `fault`). A lock and an AI fault are exclusive, as the Inspector shows one. `{"fault": null}` or an AI fault releases the lock: the held hire events are made due and delivered at once. Payroll answers 423 with `retry_after_s` = time left of its 48 h window, so a held event waits instead of burning its 13 tries.

### Mock receivers
- `GET /mock/vn-paysync/hires`: payroll records received (`ref`, `event_id`, refs, `start_*`, `offer_*`). 409 on a repeated event id, with the first record's `ref`.
- `GET /mock/peoplecore/positions/{id}` `{position_id, slots, slots_free, hires}`; `GET /mock/peoplecore/hires`.
- `GET /mock/bench-erp/placements`; `GET /mock/bench-erp/demands/{ref}` `{ref, seats, filled, status: open|filled}`; `GET /mock/bench-erp/engineers/{ref}` `{status: bench|placed, placement}`; roll-offs carry `status`. `POST /mock/bench-erp/_control {"locked": true}` (ops) is the same demo lock. 409 on a repeated event id carries the first placement's `ref`.
- A demo reset empties all of them and turns the locks off.
