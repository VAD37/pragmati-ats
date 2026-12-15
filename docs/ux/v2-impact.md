# UX v2 against the impact statement (15 Dec)

Owner's rule: (1) every recruiter task is inside the web, no copy, no outside tool; (2) no step makes them think.
Read from: `plan.md` §2, `ux-baseline.md` §1, `handover/requirements.md`, CDR v2.0, `v2-contract.md` C/H/I, `v2-api.md`, `core/ats_core/app.py` and the adapters. Not run in a browser.

## 1. The statement in 5 lines

1. Intervention: identity hidden before the AI + AI pre-read with quoted reasons + a zero-seat reviewer link.
2. Silico leading: JD to shortlist sent < 4 h (walk ≤ 15 min). Timed by `cvs.uploaded` → `guest.link_sent` (Inspector `Time to shortlist`). `job.created` is not emitted on this checkout, so a pool-ranked job has no start event.
3. Carbon leading: days from shortlist to committee decision, and share of jobs outside the workbook. Timed by `guest.link_sent` → last `guest.answered`. `decision.logged` and `hcm.checked` are not emitted.
4. Lagging: Silico JD-to-shortlist 40 h → ≤ 3.5 h, placements per recruiter; Carbon time to offer 46 → 24 days; Pragmati AM hours on CSV glue.
5. The span ends at "link created", not "reviewer has it". Delivery and everything after the answer are untimed and unbuilt in the UI.

## 2. Job walk

`step → tool today (source) → v2 control → clicks → event`

**Silico recruiter**
- S1 demand arrives → JD in email, criteria in a doc → Home `New demand`, paste, `Draft criteria`, `Create demand` → 3 → none (`job.created` missing)
- S2 CVs in → chunked uploads, Slack `#talent-sos`, bench by DM (CDR 131, 139) → `Rank pool (n)`, or `Add CVs` › `Upload files` › `Choose files` → 1, or 3 + file dialog → `cvs.uploaded`, `run.finished`
- S3 hide identity → Google Docs, 35 min per CV (CDR 129; clinic 00:46) → automatic → 0 → `pii.masked`, `identity.hidden`
- S4–S5 read bands and reasons → Excel ranking (clinic 01:07) → pre-ticked Band A rows; row click opens the pane → 0–1 → `cv.opened`
- S6 shortlist → Excel → tick = shortlist (H1) → 0 → `shortlist.added`
- S7 link to the US client lead → PDF drops into Slack Connect (CDR 109, 148) → `Send blind shortlist (n)`, `Create review link`, `Copy link` or `Email link`, **then the recruiter's own mail or Slack** → 3 + outside tool → `guest.link_sent`
- S8 client answers → HTTP 403 without a seat → guest bar `Request Interview` → 1 per person → `guest.answered`
- S9 see the answer → Slack → Home `Read {n} answers` → 1 → none
- S10 act on `Request Interview` (reach the engineer, mark interview) → Slack, Notion (CDR 130) → **nothing**: no contact, no status control → outside tool → none
- S11 lock the engineer for other pods → Notion board, forgotten (CDR 130) → **nothing**: a send creates no submittal, so no lock → — → `pod.lock_warned` fires for seeded submittals only
- S12 placed, Bench ERP told → manual ERP entry → **nothing** in the UI; backend: `PLACED` → outbox `placement` → Bench ERP → — → `outbox.sent`

**Carbon recruiter**
- C1 job arrives, screen → `v14.xlsm`, 64% offline (DR 4.3c) → same as S1–S6 → 4 → as above
- C2 position check → HCM seat, 403 (DR 4.3c) → **nothing on screen**; the link reply already carries `notices` (budget, payroll lock) and the UI drops them → target 1 → `hcm.checked` missing
- C3 shortlist → workbook → tick → 0 → `shortlist.added`
- C4 link to the Branch Manager and the Risk Committee → Outlook PDF chains (CDR 72, 90) → one link, `Copy link`, pasted into two emails; a link names no reviewer → 3 + outside tool → `guest.link_sent`
- C5 both answer → 7 days of chasing (CDR 90) → guest `Approve Candidate` → 1 per person each → `guest.answered`. Both reviewers on one shortlist overwrite each other: `shortlist_view` keeps the latest answer per candidate across links.
- C6 decision log, who decided what and when → manual audit export (DR 1.2) → Shortlists row shows the answer only; no reviewer, no time → fails 3 of 3 → `decision.logged` missing
- C7 approved → offer, payroll → Word offer, dual Outlook sign-off (CDR 92) → **nothing** in the UI; backend: `PLACED` → `HireEventPort` → VN-PaySync, held 423 while locked → — → `outbox.sent`, `outbox.retry`

## 3. Gaps, ranked

Status on `ux4-tidy` (checked in the code, 15 Dec): gaps 1 to 4 and 6 to 10 are built; gap 5 (`Show contact`) is not built; gap 11 reversed (export and print exist); gap 12 stays later.

| # | Gap | Real? | Backend | Smallest UI addition (group) |
|---|---|---|---|---|
| 1 | Link delivery to named reviewers. `Email link` is a `mailto:`; Carbon needs two reviewers | **Built (K1).** Yes, breaks rule 1 on the Aha itself | Needs: `recipients[{audience,email}]` on `POST /api/shortlists/{sid}/links`, one link per recipient, `audience` stored on `guest_links`, delivery through the existing outbox to a mock mail port (no real mail in the demo) | Send modal: `Send to` rows from tenant config, primary `Send link` (E) |
| 2 | Decision log: who, what, when, per candidate | **Built (K2).** Yes, C6 fails | `at` is in `GET /api/shortlists/{sid}`; needs `audience` per answer and answers kept per link, not merged | Shortlists, expanded person: one line per reviewer `{audience} · {answer} · {time}`, tag `Decided` (E) |
| 3 | After the answer: submittal status, pod lock, placement, payroll | **Built (K5).** Yes, S10–S12 and C7 fall back to Slack and Excel | `POST /api/submittals/{sid}/status` exists (lock recompute, cancel others, outbox placement). Needs: a submittal created at send, and `submittal_id` + `status` on shortlist items | Shortlists, person line: one next-step button `Set interview` → `Offer accepted` → `Mark placed`, status tag (E) |
| 4 | Carbon position check | **Built (K4).** Yes, C2 has no screen | Exists: `notices` in the link reply; `GET /mock/peoplecore/budget/{job_id}`. Needs for the job page: `position` on `GET /api/jobs/{id}` | Send modal fact `Position: 1 free` or `No free position`; same fact on the job facts line (E, then L) |
| 5 | Contact details for the chosen person | **Not built.** Yes | Needs: `contact` on `GET /api/cvs/{id}` for writer roles; not returned today | Shortlists person line, after an `Approved` / `Interview` answer: `Show contact` (E) |
| 6 | `Matrix-ApprovalGraph` (DS §5) | **Built (K3).** Yes, mandatory by I | Mock only (`/mock/matrix-approval/{rid}`), not fed by guest answers. With gap 1 it derives from answers per audience | Shortlists expanded row, Carbon: two nodes `Branch Manager`, `Risk Committee`, quorum tag (E) |
| 7 | Bench roll-offs as a source | **Built (K7).** Partial: rows are hidden unless `include_bench=1`; `Bench only` sits in `More` | Exists: `GET /api/jobs/{id}/ranked?include_bench=1`, `bench_count` | Silico filter tab `Bench {n}` after the band tabs, bench rows always loaded (L) |
| 8 | Drop a batch on the job page | **Built (K6).** Partial: 3 clicks and a file dialog today | Exists: `POST /api/jobs/{id}/cvs` | Whole job page is a drop target, overlay `Drop to add`, opens the drawer running (L) |
| 9 | New job: clicks that only confirm | **Built (K8).** Yes, rule 2 | Exists | `Pasted text` preselected; step 2 creates and ranks in one press (J) |
| 10 | Payroll lock visibility | **Built (K4).** Small | Exists: `notices` kind `sync_locked` | Send modal fact `Payroll sync held · 48h` (E) |
| 11 | Export, print | **Changed: built.** CSV, audit CSV and print exist on Shortlists (P5, R). Not a gap | — | The review link is the packet; the decision lines are the log. No export control. SBV audit bundle: later |
| 12 | Salary edit freeze | Later ("Should") | Mock exists | — |

## 4. Simplicity check (role arrives → link in the reviewer's hands → answer seen)

Counted on the pool path; paste and typing are not clicks.

| Path | Contract today | After K |
|---|---|---|
| Silico | 8 clicks + 1 outside tool: `New demand`, `Draft criteria`, `Create demand`, `Rank pool`, `Send blind shortlist`, `Create review link`, `Copy link`, [mail or Slack], `Read answers` | 6, no outside tool |
| Carbon | 8 + 1 outside tool with one shared link (the log cannot say who); 11 + 2 with a link per reviewer | 6, no outside tool, both reviewers in one send |
| Upload instead of pool | +5 (`Skip`, `Add CVs`, `Upload files`, `Choose files`, file dialog, `View ranked list` in place of `Rank`) | +1 (`Create only`), then one drag |

Against `ux-baseline.md`:
- S2 "3 clicks or fewer": 3 + file dialog → one drag (K6).
- S7 "1 click after the shortlist": 3 + outside tool → 2 (`{send}`, `Send link`). Floor is 2: the modal carries the mandatory mask chips, expiry and scope selector (DS §5.3.6).
- C2 "result in 1 click": no screen → 0 clicks, a fact (K4).
- C4 "one send, both reviewers": not possible → yes (K1).
- C6 "3 of 3": 0 of 3 → 3 of 3 (K2).

Clicks removed, and how:
- `Pasted text` radio: preselected (default).
- `Rank pool`: merged into step 2's primary (auto-advance). The Carbon cost modal over $0.25 still fires (DS §5.2 L2).
- `Create review link` + `Copy link` + the mail client: one `Send link`.
- Second link for the second reviewer: one send makes both.
- `Add CVs` › `Upload files` › `Choose files`: drop on the page.
- Not removed: the Send modal itself, the Band C/D `Why` box, the flagged-first block, `KeywordConfirm`.

## 5. Contract amendments (ready to paste)

## K. Impact statement amendments (15 Dec; they overrule C, H and I where they conflict)

**K1. Send delivers the link (E).** C7 adds `Send to`: one row per reviewer from tenant config, `{audience}` + email input, remembered per `{unit}`. Carbon rows `Branch Manager`, `Risk Committee`; Silico `Client lead`.
Primary `Send link` (was `Create review link`), off until every row has an email. After: one line per reviewer `{audience} · Sent · {time}` + icons copy, open as guest, revoke. `Email link` is removed. — needs backend: `recipients` + `audience` on links, one link per recipient, mock mail port on the outbox
**K2. Decision log (E).** C8 expanded person: `{alias} · {real name}`, then one line per reviewer `{audience} · {answer} · {time}`, reason under it (`data-quote`). Tag `Decided` when every reviewer answered. — needs backend: answers per link with `audience`
**K3. Approval graph, Carbon (E).** C8 expanded row head: DS `Matrix-ApprovalGraph`, two nodes `Branch Manager`, `Risk Committee`, each `Pending` / `Approved` / `Hold` / `Declined`, built from K2. — backend exists once K2 lands
**K4. Position and payroll facts, Carbon (E, L).** C7 facts, only when true: `No free position` · `Payroll sync held · 48h`; else `Position: {n} free`. C4 facts line gains `Position: {n} free`. — backend exists for C7 (`notices`); C4 needs backend: `position` on `GET /api/jobs/{id}` (later)
**K5. Next step after an answer (E).** C8 person line with `Approved` or `Interview`: status tag (`Submitted`, `Interview`, `Offer accepted`, `Placed`) + one secondary button, the next step only: `Set interview` → `Offer accepted` → `Mark placed`. `Placed` shows `Sent to {Bench ERP | VN-PaySync}` or `Sync held`.
Home `Needs you` rule 2b: `Decided` and not placed → `Set next step` → `/shortlist`. — needs backend: submittal created at send; `submittal_id`, `status` on shortlist items. Route `POST /api/submittals/{sid}/status` exists
**K6. Drop on the job (L).** `/jobs/:id`, any state: files dropped anywhere open C5 already running, `Source` = `Direct`. Overlay while dragging: `Drop to add`. — backend exists
**K7. Bench tab, Silico (L).** Filter row: `Bench {n}` after the band tabs, shown when n > 0. Bench rows load with the list. `Bench only` leaves `More`. — backend exists (`include_bench=1`, `bench_count`)
**K8. New job, fewer presses (J).** Step 1: `Pasted text` preselected. Step 2 primary `Create and rank` (create, then `score-pool`, land on `/jobs/:id` with the bar in the facts line); secondary `Create only`. Step 3 is removed; stepper `1 {Job} text` · `2 Criteria`. — backend exists
**K9. Answers reach the recruiter (Foundation).** Nav item `{links}` carries a count chip of unread answers. No toast. — backend exists (`answered` on `GET /api/jobs`)
**K10. Contact (E).** C8 person line, after `Approved` or `Interview`: `Show contact` reveals email and phone, logged. — needs backend: `contact` on `GET /api/cvs/{id}`, writer roles (later)
**K11. Events (J-api).** Emit `job.created`, `link.delivered`, `decision.logged` (every reviewer answered), `submittal.moved`. Inspector tile `Time to shortlist` starts at `job.created` when no upload exists. — needs backend: four `emit` calls
**K12. No export, no print.** The review link is the packet; K2 is the log. — nothing to build
