# Degraded mode: every AI-unavailable state

Owner: UX owner. Builders of the engine, the shell banners, the ranked list, the shortlist, the guest page, the Inspector and the adapters follow this file. It extends [screens.md](screens.md) (Shell banners, row flags, Inspector) and [logs.md](logs.md) (templates). If they disagree on a degraded state, this file wins. Sources: DS §2.2 (lock tokens), §4.4 (banners), §5.2 (Level 1 banner + degraded table), §5.3.4 (`FinOps-CostGuardPill`); SIL §3 "Recruiter FinOps Silence Rule"; `handover/requirements.md` B4; `handover/scoring.md` "Fallback"; `reports/scorer-review.md`; `docs/architecture.md` §2.

Why now: on 14 Dec the provider account hit its usage limit. Every CV fell back to keyword rules (`ai_quota`, commit 2327dfa: in-process 10 min circuit breaker). Nobody was told: no banner, no ticket, no admin notice, and the rows looked like normal scores. That must never happen in front of a client.

## 0. How strongly to warn (measured, test split, 81 CVs × 10 jobs)

| | Keyword rules (E0) | AI (E2) | What the user is told |
|---|---|---|---|
| Rank agreement (Spearman) | 0.51 | 0.76 | "rougher order" |
| Band agreement with reference labels | 63% | 83% | "about 1 in 3 bands may be off (AI: 1 in 6)" |
| Wrong-role CVs caught | 45% | 80% | "may rank people from another role too high" |
| Top-5 overlap with reference | 1.7 of 5 | 2.6 of 5 | (FDE only) |

Calibration: keyword scores are usable for triage, not for a decision. So: show the band, hide the number, never block work, add one confirm before anything leaves the building. Do not call keyword scores "unreliable" or "wrong"; call them "keyword-only" and "rougher". Quote these figures only from this table (update it when the scorer review reruns).

## 1. Causes

| Id | Cause (`fallback_reason`) | Caused by | Who must act | Expected duration | Scope | Banner |
|---|---|---|---|---|---|---|
| K | Kill switch (`ai_off`) | FDE or admin, deliberately, with a logged reason | the same person turns it back on | until turned on (demo: seconds) | one deployment | B-KILL |
| F | Fault injection (`ai_timeout`, `low_confidence`, new `provider_limit`) | FDE, for the demo | FDE clicks `Clear fault` | seconds to minutes | one deployment, new CVs | row flags only; B-PROV when the fault is `provider_limit` |
| T | Provider timeout / 5xx / 529 (`ai_timeout`, `ai_error`) | provider, transient | nobody; auto-retry once (ff5b0c7) | seconds; if 3 CVs fail inside 2 min, a window opens | per CV | none; B-SLOW only while a window is open |
| L | Low confidence (`low_confidence`) | the CV (thin, partial parse) | the recruiter reads the CV | permanent for that CV; re-score will not fix it | per CV | none, row flag only |
| B | Tenant monthly AI allowance reached (`budget`, `budget.held`) | Pragmati's own per-tenant cap (`ai.default_budget_usd`) | tenant admin requests more; Pragmati approves | hours (target: same business day, 4 business h) | one deployment | B-BUDGET |
| P | Provider usage limit (`ai_quota`) | Pragmati's provider account: a Pragmati-side incident | Pragmati support / FDE: raise the cap or switch key | minutes to hours (target response 15 min, update every 30 min) | every deployment on that key | B-PROV |

One banner at a time, highest wins: K > P > B > SLOW. Rows always carry their own reason. A "degraded window" is the time from the first fallback of a cause to its end; it is stored (§5) and drives every count below.

## 2. What each person sees

### 2.1 Banners (DS Level 1: full-width 40 px, pinned under the top bar, not dismissible, lock tokens `--prg-lock-*` for K/P/B, `--prg-band-b-*` amber for SLOW; ≤ 16 words; times ICT)

| Banner | Carbon recruiter (P-CR) | Silico recruiter (P-SR) | Tenant admin (both; Silico without "Pragmati") | FDE (P-FDE) |
|---|---|---|---|---|
| B-KILL | `AI Scoring Paused — Deterministic Keyword Triage Active · since {14:02} ICT` | same | same + link `Turn AI on` | same + link `Turn AI on` |
| B-PROV | `AI scoring paused — keyword triage active · Pragmati support is restoring it · since {14:02}` | `AI scoring paused — keyword triage active · support is restoring it · since {14:02}` | `AI provider limit reached — {support_name} is on it · ticket {SUP-0412}, opened {14:02}` + link `View status` | `Provider usage limit (HTTP 400 usage limits) · since {14:02} · {37} CVs on keywords · {SUP-0412}` + link `Open runbook` |
| B-BUDGET | `AI scoring paused — your admin has been asked to approve more` (before the request: `… — ask your admin to approve more`) | `AI scoring paused — keyword triage active` | `Monthly AI allowance used: ${5.00} of ${5.00} · new CVs use keyword rules` + button `Request more allowance` (after: `Request {SUP-0413} sent {14:10} · reply within 4 business hours`) | admin text + `Approve request` (mock Pragmati) |
| B-SLOW | `AI is slow right now — new CVs use keyword rules · retrying` | same | same | `AI errors: {3} in 2 min ({timeout}) · keyword fallback on` |
| B-BACK (info, `--prg-info-*`, dismissible, after any window) | `AI scoring is back · {37} CVs still have keyword scores` + `Re-score with AI` | same | same, button shows `· est. ${0.02}` | same as admin |

- `{support_name}` comes from `ui.terminology.support_name` (Carbon `Pragmati support`, Silico `Support`). Never branch on tenant id.
- Words banned per audience: Silico recruiter: any $, quota, allowance, budget, limit, provider, Pragmati. Carbon recruiter: any $, quota, provider, model names. Admin: model names, HTTP codes. Guests: everything in this table (no banner at all).
- Admin also gets the 80% warning before B: pill `AI Quota: {84}% Used — Request more` (DS pill amber state; the DS suffix "Tier-1 Pre-Filter Active" is not used because we do no pre-filter).

### 2.2 Rows and evidence (any CV with `screened_by = rules_only`, every cause)

- Band cell: band letter + label, outline only (band colour on the 1 px border, text `--prg-text-muted`, no fill): the DS "AI confidence columns visibly muted". **No score number in the row.** Never `0`, never a precise-looking figure.
- Flag under the name: pill `Keyword Match · lower confidence` (screens.md flag extended). Suffix per reason for recruiters: ` · AI paused` (K, P, B), ` · AI timeout` (T, F), ` · AI unsure` (L). Never ` · AI limit` or `quota` to recruiters (fix today's `ai_quota: 'AI limit'` string).
- Tooltip (≤ 20 words): `Scored by keyword rules, not AI. Bands match our reference 63% of the time (AI: 83%). Check the quotes.`
- Evidence pane top line: `Scored by keyword rules: AI is paused. About {60} of 100 keyword points, rounded: treat the band as rough.` (score rounded to 5 and only here). Chip per card `Keyword Match`. Quotes stay (they are real CV lines).
- Pre-tick: keyword-only rows are never pre-ticked. Line: `Band A ticked by default ({n}). {k} keyword-only rows left for you to check.` All keyword: `Keyword scores only: nothing ticked. Check the quotes, then tick.`
- Filter chip `Keyword Match {k}` appears when k > 0. One sort by score for all rows (same rule).
- Batch drawer: guard line keeps `{k} keyword fallback`; Carbon cost line reads `{k} keyword-scored ($0.00)`; Silico `{k} keyword-scored`. The Carbon cold-batch modal does not open when every new CV will fall back (nothing to spend).

### 2.3 Actions per state

| Action | Allowed? | Treatment |
|---|---|---|
| Upload, re-sort, weights, filters, evidence, band change | yes | drop zone adds Level 3 line `AI scoring is paused. New CVs get keyword scores now; re-score them later.` |
| Send shortlist containing ≥ 1 keyword-only person | yes, with confirm | 440 modal (Level 2, Escape closes): title `Scores are keyword-only`; body `{k} of {n} were scored by keyword rules, which are rougher and may rank people from another role too high. Send anyway, or wait for AI?`; buttons `Wait for AI` (secondary: keeps the ticks, adds a B-BACK reminder) and `Send anyway` (primary). Fires `shortlist.keyword_confirm` |
| Re-score with AI | blocked until AI is back | button hidden during the window; after: bulk on B-BACK and per row |
| Turn AI on | K: fde, admin. P, B: nobody in the app (FDE runbook / approval) | admin sees why: `Turned off by {role} at {14:02}: "{reason}"` |
| Cost modal, quota pill | unchanged rules (Silico never, Carbon recruiter never sees the pill) | |

### 2.4 Guests (P-RC, P-VP): the packet is frozen at send time

- Carbon Risk Committee: line under the header, info tokens: `{k} of {n} candidates were ranked by keyword rules while AI scoring was paused. Quotes are from the CV.` Card: band (outline), no score, chip `Keyword Match`.
- Silico client VP: `{k} of {n} engineers were screened by keyword match. Evidence quotes are from the profile.` No "AI paused", no vendor words. Card as Carbon.
- No banner, no live AI state on guest pages; the disclosure comes from the items' `screened_by` at send time.

### 2.5 Next step per person

Recruiter: keep working; check quotes on keyword rows; re-score when B-BACK shows. Admin: B → request allowance; P → watch ticket status; K → turn on when ready. FDE: P → runbook §3.3; B → approve; T → watch; nothing for L. Guest: answer as usual.

## 3. Escalation

### 3.1 SupportPort (new, `core/ats_core/ports.py`)

`SupportPort.open_ticket(kind, severity, summary) -> Ticket{id, received_at, target_response_min, status}`, `.post_update(ticket_id, note)`, `.close(ticket_id, note)`. Adapter `support_mock` (shared infra, both tenants' `adapters:` list, counts like the AI vendor adapter): ids `SUP-{0412}` sequential, `received_at` = now, target 15 min for `provider_limit` (P1), 240 min business for `allowance` (P3). Calls go through the outbox (`kind: support.ticket`, idempotency key `incident-{window_id}`), so a second 429 never opens a second ticket. Until the id returns, banners read `opening a support ticket…`.

### 3.2 Provider usage limit (P), automatic

1. First `AIQuota` → persist `provider_hold {since, window_id}` in settings (the in-process `_quota_until` is not enough: both APIs and restarts must see it). Stop calling the AI for every CV; no per-CV error storm.
2. Emit `incident.opened`; open the ticket (P1); B-PROV for everyone; tenant admin also gets an outbox `incident.notice` (mock email).
3. Probe: one real call every 5 min (and `Probe now` for FDE). Success → step 6.
4. FDE posts updates (`Post update` in Inspector Health, ≤ 120 chars): `incident.updated`; admin banner link shows `Last update {14:30}: {note}. Next by {15:00}.` A missed 30 min update shows `Update overdue` to the FDE only.
5. Re-scores of CVs from a P window are credited: ledger rows `credited = true`, not counted against the tenant allowance (it was our fault).
6. `incident.resolved` → ticket closed → B-BACK.

### 3.3 FDE runbook (provider limit), linked from B-PROV

1. Inspector › Health: confirm cause `Provider usage limit`, since, CVs affected. 2. Provider console: raise the monthly spend limit, or switch to the backup key: set it in the node `.env`, restart only `api-carbon` and `api-silico` by name. 3. `Probe now` → expect `incident.resolved`. 4. If not fixed in 30 min: `Post update` with the plan and the next time. 5. After: one line in DECISIONS.md if the key or cap changed.

### 3.4 Tenant allowance reached (B)

1. `budget.held` (exists) opens a B window. Allowance = month to date (`ts >= date_trunc('month', now())`, excluding credited rows); today's `spent()` sums all time: fix.
2. Admin clicks `Request more allowance` → 560 modal `Request more AI allowance`: chips `+$5` `+$10` `+$25` or amount; reason (≥ 20 chars); helper `At today's cost, $5 scores about 9,600 new CVs.` (from $0.00052 per CV). Button `Send request`. → `allowance.requested`, ticket P3, admin banner shows the request.
3. Pragmati approves (mock: FDE `Approve request` in Inspector Health) → `allowance.approved {old_cap, new_cap}` → hold lifts → B-BACK. Decline (mock) → `allowance.declined`, admin banner `Request {SUP-0413} declined: "{note}"`.

## 4. Recovery

- B-BACK shows on every role once a window ends: the AI is reachable and no K/P/B hold remains. Dismissing hides it for the session; it returns while keyword rows remain.
- `Re-score with AI` runs a normal run with `kind: rescore` over the job's keyword rows (bulk) or one row. Recruiters see no $ and no modal (Carbon cold-batch modal does not fire for re-scores). Admin/FDE see `est. ${x}`. If the estimate exceeds what is left of the allowance, recruiters get `Ask admin to re-score` instead.
- After re-score, a row whose band changed shows `Was {C} by keywords` for 24 h; `rescore.finished` counts changes.
- Shortlists already sent with keyword-only people: the sender gets a note on `/shortlist` and a toast: `{k} people on the {job} link were keyword-scored. AI changed {d} bands. Review`. The guest link is never changed silently; the sender may `Send updated link` (revokes and resends). → `shortlist.rescore_notice`.

## 5. Telemetry and Inspector

New table `degraded_windows(id, cause, started_at, ended_at, ticket_id, cvs_affected, actor, reason)`. Inspector gets a third tab `Health` (fde, admin):
- Top: `AI on · real calls` or the active window (`Provider usage limit since 14:02 · 23 min · 37 CVs on keywords · SUP-0412`). Buttons (fde): `Probe now`, `Post update`, `Approve request`.
- Timeline, newest first: window opened → ticket received → updates → resolved, with durations.
- Tiles today: `Degraded {23 min}` · `Fallback share {31}%` · `CVs affected {37}` · `Time to restore {41 min}`. Admin sees the same without provider details.

New registry events (template ≤ 90 chars, logs.md rules; metric in brackets):

| Event | Template | Level | Metric |
|---|---|---|---|
| `incident.opened` | `AI provider limit reached: new CVs use keyword rules. Ticket {SUP-0412} opened` | warn + lock | degraded_minutes |
| `incident.updated` | `Support update on {SUP-0412}: {note≤40}` | info | time_to_ack |
| `incident.resolved` | `AI is back after {41 min}: {37} CVs were scored by keyword rules` | info | degraded_minutes, time_to_restore |
| `ai.degraded` / `ai.recovered` | `AI failing: {3} errors in 2 min. New CVs use keyword rules` / `AI answering again after {4 min}` | warn / info | degraded_minutes |
| `allowance.requested` | `Admin asked for ${10.00} more AI allowance: "{reason≤30}"` | guard | budget |
| `allowance.approved` / `.declined` | `Pragmati approved ${10.00} more AI allowance; cap now ${15.00}` / `… declined …` | info | budget |
| `shortlist.keyword_confirm` | `{actor} chose {Send anyway / Wait for AI} with {k} keyword-only of {n}` | guard | keyword_sent_share |
| `rescore.finished` | `Re-score done: {37} CVs, {6} bands changed, {$0.0190}` | cost | fallback_share |
| `shortlist.rescore_notice` | `{actor} told {d} of {k} people on link {4} changed band after re-score` | info | |

Existing: `ai.off`/`ai.on` open and close K windows; `budget.held` opens B; `fault.set` opens and clears F; `ai.fallback` adds `window_id`. Enum words to add in logs.md: `ai_quota` → `AI provider limit reached`; fault `provider_limit` → `provider limit`. New metrics: `degraded_minutes` (sum of window durations, per cause), `fallback_share` (rules_only CVs / all scored CVs, per run and per day), `cvs_affected`, `time_to_ack`, `time_to_restore`, `keyword_sent_share` (keyword-only people sent / people sent). Register each with a DECISIONS line.

API: `GET /api/ai/health` (fields filtered by role: $ only for `permissions.show_cost`, provider details only for fde), `POST /api/ai/probe` (fde), `POST /api/ai/incidents/{id}/updates` (fde), `POST /api/ai/allowance-requests` (admin), `POST /api/ai/allowance-requests/{id}/approve|decline` (fde, mock Pragmati), `POST /api/runs/rescore {job_id, cv_ids?}`.

## 6. Demo: B4 in under 60 s (Silico tab off, Carbon tab on)

| t | Do | The jury sees |
|---|---|---|
| 0–8 s | Silico, Inspector › Controls › `Turn AI off`, reason `kill switch demo` | B-KILL on Silico; Carbon tab still `AI on` (per tenant) |
| 8–22 s | `Load demo batch` (3 CVs) | rows: outline band, no number, `Keyword Match · lower confidence`; Inspector `$0.00 (no AI)` lines |
| 22–32 s | tick 2, `Send blind shortlist (2)` | modal `Scores are keyword-only` → `Wait for AI` |
| 32–48 s | `Turn AI on` → B-BACK → `Re-score with AI` | numbers return, one row shows `Was C by keywords` |
| 48–60 s | Inspector › Health | `Degraded 0 min 40 s · Fallback share · CVs affected 3` and the cost of the re-score |

Optional +30 s (Carbon, admin view): `Inject provider limit` → B-PROV with `SUP-…` ticket and the FDE runbook link → `Clear fault` → `incident.resolved`. Uses `support_mock` only.

## 7. e2e steps (Playwright; ids stable; setup per walks.md)

| Id | Role · tenant | Do | Pass |
|---|---|---|---|
| D-01 | fde · Silico | `Turn AI off` with reason | B-KILL exact text; `ai.off`; Carbon `/api/ai/health` still ok |
| D-02 | recruiter · Silico | upload 1 unique TXT | row: outline band, no digits in band cell, `Keyword Match · lower confidence · AI paused`; tooltip has `63%` and `83%` |
| D-03 | recruiter · Silico | screenshot whole page | no `$`, `quota`, `allowance`, `limit`, `Pragmati`, `provider` |
| D-04 | recruiter · Silico | tick the keyword row, send | modal `Scores are keyword-only`; `Wait for AI` keeps the tick; `shortlist.keyword_confirm` |
| D-05 | recruiter · Silico | send again, `Send anyway`, create link | guest page shows `{k} of {n} engineers were screened by keyword match`; card has no score |
| D-06 | fde · Silico | `Turn AI on` | B-BACK with count; `ai.on`; window closed with duration |
| D-07 | recruiter · Silico | `Re-score with AI` | row shows a number; no $ anywhere; `rescore.finished`; sender note on `/shortlist` |
| D-08 | fde · Carbon | `Inject provider limit`, upload 1 CV | `incident.opened`; one ticket `SUP-…` even after 3 uploads; B-PROV recruiter text has no `$`, `provider` |
| D-09 | admin · Carbon | view banner, `View status` | ticket id, opened time, target 15 min; last update after FDE `Post update` |
| D-10 | fde · Carbon | `Clear fault`, `Probe now` | `incident.resolved`; Health tiles show degraded minutes and CVs affected; re-score ledger `credited` |
| D-11 | admin · Carbon | set cap below spend (test hook), upload | B-BUDGET admin text with $; recruiter text `… ask your admin to approve more`; Silico same setup → recruiter sees `AI scoring paused — keyword triage active` only |
| D-12 | admin · Carbon | `Request more allowance` +$5, reason | `allowance.requested`; banner `Request SUP-… sent` |
| D-13 | fde · Carbon | `Approve request` | `allowance.approved`; B-BACK; new uploads AI-scored |
| D-14 | guest · Carbon | open a link sent during a window | disclosure line; `Keyword Match` chip; no banner |

## Defaults taken (log in DECISIONS.md when built)

- Keyword rows hide the number in rows and guest cards (owner: "never a fake precise score"); the rounded figure lives only in the evidence pane.
- Re-scores after a provider incident are credited to the tenant; re-scores never trigger the Carbon cold-batch modal.
- Support target times (15 min P1, 4 business h P3) and the 30 min update cadence are placeholders, not contracted SLAs.
- Silico admin sees $ (SIL: quota meters for Admin / Delivery Director) but never the word Pragmati.
