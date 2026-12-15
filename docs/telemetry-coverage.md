# Telemetry coverage (Grafana, 15 Dec)

Dashboard: `deploy/telemetry/dashboards/ats.json`, built by `deploy/telemetry/build_dashboard.py` (do not hand-edit the JSON). Grafana reads each tenant's Postgres through the `tv_*` views (`db/migrations/103_grafana_views.sql`, extended in `117_ai_call_billed.sql`).

Every event appears in the **Event log** table (row 2), filtered by level. The table below lists which events also feed a dedicated panel.

- Events in the registry: 65.
- With a dedicated panel: 12 before this change, 50 after.
- Left out on purpose: UI navigation (opened, viewed, toggled), admin resets, and per-CV events that the runs and AI calls tables already show from their own tables.

## Real cost, by stored fact

A call is **billed** when `ai_calls.billed` is true. It is a generated column (migration 117):

`provider IN ('anthropic','unrecorded') AND NOT cache_hit AND (cost_usd > 0 OR tokens_in > 0 OR tokens_out > 0)`

- `provider` is written by the app on every insert: `anthropic` for the real client, `mock` for MockAI, NULL when no client ran (AI off, fault, budget).
- MockAI prices its fake tokens, so `cost_usd > 0` alone is not proof of spend. Mock rows are never billed.
- Rows written before 117 did not store the client. The migration backfills a priced, non-cache old row as `unrecorded` (billed). Live nodes run `ATS_AI=anthropic`, so these were real calls. The Grafana tile `Unrecorded $` and the metric `unrecorded_cost_usd` show this part apart.
- `purpose` is set at insert by a trigger, from `screened_by` and the run's `kind`: first-pass scoring, second check, job draft, pool ranking, re-score, other. A demo reset clears `run_id`; the purpose stays.

## Metrics in `/api/metrics` (and `export?what=metrics`)

| Metric | Panel |
|---|---|
| `real_cost_usd_total`, `billed_calls`, `billed_tokens_in`, `billed_tokens_out`, `cost_per_billed_call_usd` | Row 1: Real spend, Billed calls, Tokens in / out, $ per billed call (added) |
| `cost_by_purpose` | Row 1: Real spend over time, by purpose; Real spend by model and purpose (added) |
| `unrecorded_cost_usd` | Row 1: Unrecorded $ (added) |
| `budget` | Row 1: Allowance this month, Left this month (was a % bar gauge) |
| `time_to_shortlist_s` | Metrics row (now starts at job.created or intake.pulled too, as the API does) |
| `time_to_decision_s` | Jobs and reviewer flow: time_to_decision (added) |
| `cache_hit_rate` | Demoted: `$ not spent (stored facts)` in row 1 |
| `cost_per_run_usd` | Real $ per run (billed only); Runs table |
| `cost_per_cv_cold_usd` | Real $ per AI read (billed only) |
| `cost_per_eval_blended_usd` | Real $ per scored CV vs gates 0.08 / 0.12, and its time series |
| `guardrail_catch_rate`, `override_rate` | Metrics row |
| `second_pass` | Purpose `second check` in the spend panels |
| `fallback_share`, `keyword_sent_share`, `degraded_minutes` | Fallback windows opened tile and the guardrail events table; the shares themselves stay in the API (Grafana cannot read `degraded_windows`) |
| `roi`, `shortlists_sent`, `guardrail_seeded` | API only (not time-series facts) |

## Events

| Event | Metric | Dedicated panel | Status |
|---|---|---|---|
| `cvs.uploaded` | time_to_shortlist | time_to_shortlist (E-E-S efficiency, HEART task success) | covered before |
| `file.triaged` |  | Event log only | left out: per-CV noise; counted inside runs |
| `run.started` |  | Event log only | left out: Runs table shows every run |
| `run.finished` | cost_per_run | Event log only | left out: Runs table and Real $ per run read runs and ai_calls directly |
| `ai.call` | cost_per_run | Event log only | left out: AI calls table reads ai_calls (same facts, plus billed) |
| `extraction.cached` | cache_hit_rate | Event log only | left out: `$ not spent (stored facts)` reads ai_calls.cache_hit |
| `pii.masked` | guardrail_catch_rate | guardrail_catch_rate (E-E-S effectiveness); PII details masked; Guardrail, kill switch, fault and fallback-window events | covered before |
| `cv.instruction_flagged` | guardrail_catch_rate | guardrail_catch_rate (E-E-S effectiveness); Injection flags; Guardrail, kill switch, fault and fallback-window events | covered before |
| `guardrail.shown` | guardrail_catch_rate | guardrail_catch_rate (E-E-S effectiveness); Guardrail, kill switch, fault and fallback-window events | covered before |
| `ai.fallback` |  | AI fallbacks to rules; Guardrail, kill switch, fault and fallback-window events | covered before |
| `ai.quota` |  | Fallback windows opened; Guardrail, kill switch, fault and fallback-window events | added in this change |
| `ai.off` |  | Kill switch changes; Guardrail, kill switch, fault and fallback-window events | covered before |
| `ai.on` |  | Kill switch changes; Guardrail, kill switch, fault and fallback-window events | covered before |
| `fault.set` |  | Faults injected; Guardrail, kill switch, fault and fallback-window events | covered before |
| `budget.held` | budget | Budget holds; Guardrail, kill switch, fault and fallback-window events | covered before |
| `budget.warned` | budget | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `candidate.erased` |  | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `band.viewed` |  | Event log only | left out: UI navigation |
| `list.filtered` | cost_per_eval_cached | Event log only | left out: free re-sort, $0; Event log only |
| `cv.opened` | override_rate | override_rate (HEART happiness, trust) | covered before |
| `reason.opened` |  | Event log only | left out: UI navigation |
| `span.opened` |  | Event log only | left out: UI navigation |
| `ai_input.opened` |  | Event log only | left out: UI navigation |
| `band.overridden` | override_rate | override_rate (HEART happiness, trust) | covered before |
| `shortlist.added` |  | Jobs and reviewer events | added in this change |
| `identity.hidden` |  | Jobs and reviewer events | added in this change |
| `guest.link_sent` | time_to_shortlist | time_to_decision (HEART task success); Jobs and reviewer events; time_to_shortlist (E-E-S efficiency, HEART task success) | covered before |
| `guest.opened` |  | Jobs and reviewer events | added in this change |
| `guest.answered` |  | Jobs and reviewer events | added in this change |
| `link.revoked` |  | Jobs and reviewer events | added in this change |
| `link.delivered` | time_to_shortlist | Links delivered; Jobs and reviewer events | added in this change |
| `decision.logged` | time_to_decision | Decisions logged; time_to_decision (HEART task success); Jobs and reviewer events | added in this change |
| `submittal.moved` |  | Submittal moves; Jobs and reviewer events | added in this change |
| `inspector.toggled` |  | Event log only | left out: UI navigation |
| `core.viewed` |  | Event log only | left out: UI navigation |
| `outbox.sent` |  | Event log only | left out: delivery is shown by link.delivered |
| `outbox.retry` |  | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `pod.lock_warned` |  | Jobs and reviewer events | added in this change |
| `demo.reset` |  | Event log only | left out: admin action |
| `error.shown` |  | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `rating.given` | satisfaction | satisfaction (HEART happiness) | added in this change |
| `incident.opened` | degraded_minutes | Fallback windows opened; Guardrail, kill switch, fault and fallback-window events | added in this change |
| `incident.resolved` | degraded_minutes | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `support.ticket_opened` |  | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `support.ticket_updated` |  | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `allowance.requested` | budget | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `allowance.approved` | budget | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `allowance.declined` | budget | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `ai.rescored` | fallback_share | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `link.rescored_note` |  | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `shortlist.keyword_confirm` | keyword_sent_share | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `run.degraded` | fallback_share | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `fixture.cache_stale` | fallback_share | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `intake.pulled` | time_to_shortlist | Jobs and reviewer events; time_to_shortlist (E-E-S efficiency, HEART task success) | added in this change |
| `intake.reset` |  | Event log only | left out: admin action |
| `cv.integrity_flagged` | guardrail_catch_rate | Possible manipulation; Guardrail, kill switch, fault and fallback-window events | added in this change |
| `cv.integrity_reviewed` |  | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `second_pass.started` |  | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `second_pass.finished` | second_pass_cost | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `shortlist.check_failed` | guardrail_catch_rate | Possible manipulation; Guardrail, kill switch, fault and fallback-window events | added in this change |
| `shortlist.check_passed` |  | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `shortlist.sent_unchecked` |  | Guardrail, kill switch, fault and fallback-window events | added in this change |
| `job.drafted` |  | Job drafts (AI or keywords); Jobs and reviewer events | added in this change |
| `job.created` | time_to_shortlist | Jobs created; Jobs and reviewer events; time_to_shortlist (E-E-S efficiency, HEART task success) | added in this change |
| `job.pool_scored` |  | Pool rankings; Jobs and reviewer events | added in this change |
