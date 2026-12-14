# Persona walks

Owner: UX owner. One script serves two runners: Playwright walks (assert the pass condition; step id is stable, never renumber, add `C-05a` style ids for inserts) and cold persona testers (get only the persona card from [personas.md](personas.md), the screenshot and the question below). Labels in `backticks` are exact and come from [screens.md](screens.md).

## How to run

- Setup per tenant: `POST /api/admin/reset` (role fde), then set the role named in each step with `POST /api/session {role}` before that step. Carbon 1366x768, Silico 1440x900, 100% zoom. Guest steps use a fresh browser context with no cookies.
- Screenshot after each step, nothing scrolled unless the step says so. File name `{step id}.png`.
- Persona tester question for every step: "Where are you, what matters most here, and what do you click next?" Pass = the answer matches **Conclude** and names the **Next click** label (own words fine for the first two parts, the label must match).
- Wait on app state (row count, text, status badge), never on sleeps. Rerun a failure once before calling it real.
- A walk fails if any screenshot shows text from screens.md G4 or G5 lists.

## Carbon walk (job `cb-ccm` Corporate Credit Manager)

| Id | Persona · role | Screen | Conclude | Next click | Pass condition |
|---|---|---|---|---|---|
| C-01 | P-CR · recruiter | Ranked list at `/` | "Corporate Credit Manager, Corporate Banking – Credit. Seniors are on top with reasons from their CVs; Band A people are ticked; I can send them to Risk." | `Choose files` | URL `/jobs/cb-ccm`; h1 = job title; crumb `Job Requisitions / Corporate Credit Manager`; row 1 band A; `ly-khanh-linh` (fresh graduate) is C or D and below every A/B; primary `Send to Risk Committee ({n})` enabled; no horizontal scroll; no AI quota pill; no `Shared core` in rail |
| C-02 | P-CR · recruiter | Drop zone | "I add today's batch; files are masked before any AI." | (file chooser) 5 Carbon `demo_batch` files | `cvs.uploaded` event; no navigation away |
| C-03 | P-CR · recruiter | Cost modal | "This batch is new, it costs about ${x} once, re-sorting is free; I confirm." | `Confirm Batch Spend` | modal title `Confirm batch spend`; 4 rows with numbers equal to `POST /estimate`; Escape does not close; `guardrail.shown {kind: cost_modal}`. Fails while screens.md O1 is open |
| C-04 | P-CR · recruiter | Batch drawer | "The batch is scoring; one scan has no text and needs a person; nothing is lost." | `Show ranked list` | header `Batch · 5 CVs`; status reaches `Completed` or `Partial Failure`; scan file shows `Needs OCR or human read`; guard line has `masked`; no run id visible |
| C-05 | P-CR · recruiter | Ranked list | "The 12-year Credit Director is near the top with a reason; the scanned teller is Manual Review, not zero." | row of the Credit Director | `nguyen-thi-lan-anh` row in top 3, band A, reason mentions years; scanned teller row `D · Manual Review Required`, no score digits, flag `Needs OCR or human read` |
| C-06 | P-CR · recruiter | Evidence pane | "Band A because of these quoted CV lines; I can check each quote." | a `Source Span` chip | pane 40%, list still visible, rail collapsed to 56 px; reason visible without a click; ≥ 1 chip `p.N · LN` per scored part; `Missing signals` block present when a must-have is missing |
| C-07 | P-CR · recruiter | Evidence pane | "The quote is really in the CV." | tab `What the AI saw` | clicked line highlighted in raw CV; `span.opened` |
| C-08 | P-CR · recruiter | What the AI saw | "The AI got the CV with name, phone and ID replaced by labels." | `Add to shortlist` | `[NAME]` and `[PHONE]` chips visible; the candidate's real name absent from this tab; counts line `{n} lines sent · {k} details masked` |
| C-09 | P-CR · recruiter | Ranked list, weights | "I care more about years; the list re-sorts at once and costs nothing." | slider `Years` to 40 | order changes ≤ 1 s; `Cached ($0.00)` visible; no modal; `list.filtered` with cost $0 |
| C-10 | P-FDE · fde | Inspector · Controls | "I can force an AI timeout for this deployment only." | `Inject AI timeout` | badge `Fault on: AI timeout · next new CVs fall back`; `fault.set` line in Events reads as a sentence |
| C-11 | P-CR · recruiter | Ranked list | "The new CV was scored by keyword rules because the AI timed out; it still has a band and quotes." | the new row | walk uploads one unique TXT CV (cache miss); its row shows `Keyword Match` (+ ` · AI timeout` once O2 lands) and a band; evidence shows `Scored by keyword rules: the AI timed out.`; FDE then clicks `Clear fault` |
| C-12 | P-CR · recruiter | Ranked list | "My ticks are right; send to Risk." | `Send to Risk Committee (3)` | count equals ticked rows |
| C-13 | P-CR · recruiter | Shortlist modal | "Risk gets 3 candidates with name, ID, contact and pay removed, for 72 h." | `Create review link` | title `Send 3 candidates to Risk Committee`; `72h (default)` selected; removal list shows the 4 Carbon items; `Also hide employers and profile links` unticked |
| C-14 | P-CR · recruiter | Link ready | "The link exists, needs no login, and I can copy or revoke it." | `Copy link` | status `Active`; `Expires in 71h 5xm`; toast `Link copied`; `guest.link_sent` |
| C-15 | P-RC · guest | Guest page | "Read-only review for Corporate Credit Manager; names and pay are masked; Candidate 1 is Band A with quoted CV lines; I can approve." | `Approve Candidate` | strip text per screens.md; no rail, nav, avatar or Inspector; DOM has none of the candidates' real names, emails, phones, CCCD; footer `Pragmati TalentFlow HCM`; HTTP 200 without cookies |
| C-16 | P-RC · guest | Guest page | "Saved; Candidate 2 is next." | `Decline` on Candidate 2 | `1/3 answered`; Candidate 2 open; `guest.answered` |
| C-17 | P-RC · guest | Reason dialog | "Decline needs a reason of 20 characters." | `Send answer` | button disabled below 20 chars; enabled at 20 |
| C-18 | P-FDE · fde | Inspector · Events | "Guest answers arrived; time to shortlist and cost per run are on screen and under the gate." | `Controls` tab | lines `Guest chose Approve Candidate for profile 1`; `Time to shortlist` is not `no data yet`; per-run row shows `under` against $0.12; no raw JSON visible until a line is expanded |
| C-19 | P-CR · recruiter | Shortlist page | "Risk approved one, declined one." | `Revoke link` | `Answer` column `Approved`, `Declined`, `Waiting` (once O2 lands) |
| C-20 | P-RC · guest | Guest page reload | "This link is gone; ask for a new one." | none | strip `Link unavailable`; text `This link has expired or was revoked. Ask the person who sent it for a new one.`; HTTP 410 from API |
| C-21 | (API) · branch_manager | `GET /api/jobs` | — | — | `cb-cro` (exec_band_L9) absent; present for `exec_hr` |

## Silico walk (job `si-java` Senior Backend Engineer (Java/Spring), US FinTech Pod)

| Id | Persona · role | Screen | Conclude | Next click | Pass condition |
|---|---|---|---|---|---|
| S-01 | P-SR · recruiter | Ranked list at `/` | "Senior Backend Engineer for US FinTech Pod; engineers ranked with reasons; bench people tagged; Band A ticked; I can send a blind shortlist." | `Choose files` | top nav shows exactly `Active Demands` (active), `Unified Talent Pool`, `Shortlists & Guest Links`, `ERP Webhooks`; `Instant Cached` dot; no `$` anywhere in the DOM; no `Pragmati`, `HCM`, `Job Requisition`, `Branch`; bench rows show `Internal Bench · Rolling Off …` |
| S-02 | P-SR · recruiter | Drop zone → batch drawer | "Four CVs are scoring; no cost question." | `Show ranked list` | no modal appears; drawer second line has no `$`; status reaches `Completed` |
| S-03 | P-SR · recruiter | Ranked list | "The AppSec CV had a hidden instruction and was ignored; it ranks low. The Codility-failed engineer is flagged and not first. The agency CV is a duplicate." | `ha-minh-triet` row | injection row band D, flag `Hidden instruction ignored`; `Codility: FAIL` row not rank 1 and not ticked; `Duplicate` flag on the agency row |
| S-04 | P-SR · recruiter | Evidence pane | "The instruction was found and not obeyed; the score comes from the CV." | tab `What the AI saw` | amber banner `Hidden instruction on p.… was ignored. Scored on the CV text.`; `cv.instruction_flagged` in Events |
| S-05 | P-SR · recruiter | Ranked list, filters | "Adding bench roll-offs and re-weighting is instant and free." | chip `Include Bench Roll-Offs ({n})` then slider `Skills` | re-sort ≤ 1 s; no modal; still no `$`; `list.filtered` |
| S-06 | P-SR · recruiter | Evidence pane (Principal Java Architect) | "Strong Criteria Match with quotes; add him." | `Add to shortlist` | `A · Strong Criteria Match`; chips with quotes; button turns `On shortlist` |
| S-07 | P-SR · recruiter | Ranked list | "Three engineers ticked; send blind." | `Send blind shortlist (3)` | label exact; Codility-failed row unticked |
| S-08 | P-SR · recruiter | Shortlist modal | "The client gets blind profiles: name, contact, links, employers, metadata all stripped on the server." | `Create client link` | title `Send 3 engineers to the client, blind`; `Blind profile · always on`, no checkbox; Silico removal list (8 items) |
| S-09 | P-SR · recruiter | Link ready | "Link ready, no login, 72 h." | `Copy link` | `Active`, `Identity hidden`, `Expires in 71h 5xm`; `identity.hidden` line with `details removed` |
| S-10 | P-SR · recruiter | Ranked list on `si-go` | "Dao Minh Quan is interviewing in another pod; the client is not named; nothing is ticked by default." | tick his row, then `Send blind shortlist (1)` | row flag `Soft-Locked · other pod`; modal held block `… is interviewing in another pod. Left off this link.`; no other pod's client name in DOM; `pod.lock_warned` |
| S-11 | P-VP · guest | Guest page | "Silico shortlist prepared for US FinTech Pod; identities stripped; Engineer 1 is Strong Criteria Match with proof; I can request an interview." | `Request Interview` | wordmark `SILICO TALENT`; sub `Prepared for US FinTech Pod · 3 engineers`; strip per screens.md; `Residual PII Scan: PASS`; employers as aliases (`US Tier-1 Payment Bank`); DOM and `<title>` free of `Pragmati`, `TalentFlow`, `HCM`, `@`, `github.com`, `linkedin.com`, phone digits, real names; footer `Silico Talent Platform` |
| S-12 | P-VP · guest | Guest page | "Saved; Engineer 2 next; I pass with one line." | `Pass` → `Send answer` | `1/3 answered`; Pass needs ≥ 1 char; `guest.answered` |
| S-13 | P-FDE · fde | Inspector · Events | "Blind link built and answered; run cost and time to shortlist on screen; Silico cost only here." | `Controls` | status line `{productName} only`; cost header rows; guest lines readable; no filename in any line |
| S-14 | P-FDE · fde | Inspector · Controls | "I turn AI off for Silico only." | `Turn AI off` → reason → `Turn AI off` | modal `Turn AI scoring off?`; Silico banner `AI Scoring Paused — Deterministic Keyword Triage Active · since HH:MM ICT`; `ai.off` |
| S-15 | P-FDE · fde | Carbon URL, ranked list | "Carbon still has AI on." | none | no kill-switch banner on Carbon; Inspector status `AI on` |
| S-16 | P-SR · recruiter | Silico ranked list | "AI is paused; bands now come from keyword rules; nobody vanished." | `Choose files` (one unique CV) | band column muted; new row `Keyword Match`; row count unchanged before upload |
| S-17 | P-FDE · fde | Inspector · Controls | "AI back on." | `Turn AI on` | banner gone ≤ 6 s; `ai.on` |
| S-18 | P-FDE · fde | Shared core (avatar menu) | "{x}% of units are shared core, in the 60–75% target, checked in CI." | none | line `{x}% core across 5 axes · target 60–75% · In range`; 5 axes rows |

## Jury checkpoints (P-J)

Persona tester playing P-J gets these screenshots and the question "What was just proved?"

| Proof | Steps | Expected answer |
|---|---|---|
| B1 Aha path | C-01, C-05, C-15, C-18; S-01, S-11 | A ranked, cited shortlist reached the decider with no login, and time to shortlist is measured. |
| B2 Design fit | C-01 vs S-01; S-11; S-18 | Same app, two looks (Pragmati and Silico); Silico guest has no Pragmati trace; shared-core % in range. |
| B3 Telemetry | C-18, S-13 | Each step left a readable event mapped to a metric; cost per run is shown against the $0.12 gate. |
| B4 Guardrails | C-08, C-11, S-04, S-10, S-14/S-15 | Masking before AI, injection ignored, fallback to keyword rules, pod lock without naming the client, per-tenant kill switch. |

## Answer-first stage order (FDE script, 8 min)

C-01 → C-12..C-14 (send the ready answer) → C-15 → back to C-02..C-09 (how it got there) → C-10/C-11 → C-18. Then S-01, S-03, S-04, S-08, S-11, S-14, S-15, S-18. The walk tables keep the build order above; the stage order only reorders them.
