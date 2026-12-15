# Telemetry for judges

Read-only. No login. No candidate names, emails or phone numbers: events carry short refs such as `cv-12`, and file names are never exported. Landing page: https://ats.vad37.com/

## Ask Claude (MCP)

URL: `https://ats.vad37.com/mcp` (streamable HTTP, 60 requests per minute per IP).

- Claude Desktop or claude.ai: Settings, Connectors, Add custom connector, paste the URL.
- Claude Code: `claude mcp add --transport http ats https://ats.vad37.com/mcp`

| Tool | Example question |
|---|---|
| `list_deployments` | "Which deployments are live, and is AI on in each?" |
| `get_metrics(deployment)` | "What is Carbon's cache hit rate and cost per cold CV?" |
| `list_events(deployment, since?, name?, level?, limit=50)` | "Show the last guardrail events on Silico." Lines read `time (ICT) · level · sentence · cost · metric`. |
| `list_runs(deployment)` | "List Carbon's scoring runs and their cost." |
| `get_run(deployment, run_id)` | "Break down run 3: AI calls, tokens, cost." |
| `get_event_registry()` | "Which events feed the guardrail catch rate?" |
| `get_shared_core(deployment)` | "How much of the code is shared between clients?" |
| `compare_deployments()` | "Compare the two: AI on or off, cost per run, cache hit rate." (Silico runs with AI off while Carbon runs with AI on.) |

## Export URLs

`GET /api/telemetry/export?what=events|runs|ai_calls|metrics|all&format=jsonl|csv|json&since=ISO` on `https://ats-carbon.vad37.com` or `https://ats-silico.vad37.com`. The download name is `ats-<theme>-<what>-<date>.<format>`. `what=all` takes jsonl or json. Up to 5000 newest rows.

- `https://ats-carbon.vad37.com/api/telemetry/export?what=events&format=jsonl`
- `https://ats-silico.vad37.com/api/telemetry/export?what=metrics&format=json`
- `https://ats-carbon.vad37.com/api/telemetry/registry`: every event name with its metric, level, sentence template and description.

## Grafana

https://ats.vad37.com/telemetry/ (anonymous viewer; pick the tenant top left; times are ICT). The first row is real AI spend: only calls the provider billed. Long sentences wrap; the eye icon on a cell shows the whole value. Coverage per event: `docs/telemetry-coverage.md`.

## What the metrics mean

| Metric | Meaning |
|---|---|
| `real_cost_usd_total` | Dollars the AI provider actually billed, all time. Only calls that reached the provider: no cache hits, no mock calls, no keyword rules. |
| `billed_calls` | How many calls were billed. `billed_tokens_in` and `billed_tokens_out` are their tokens. |
| `cost_per_billed_call_usd` | Real spend divided by billed calls. |
| `cost_by_purpose` | Real spend and billed calls per purpose: first-pass scoring, second check, job draft, pool ranking, re-score, other. |
| `unrecorded_cost_usd` | The part of real spend from calls stored before the app recorded which client made them. |
| `time_to_shortlist_s` | Seconds from a job's start (created, first upload or job-board pull) to the first guest link for it. |
| `time_to_decision_s` | Seconds from a shortlist's guest link to the decision on a person (every reviewer answered), averaged. |
| `cache_hit_rate` | Share of AI-screened CVs answered from stored facts, with no new AI call. Grafana shows it as money not spent. |
| `cost_per_run_usd` | AI cost of the latest scoring run. |
| `cost_per_cv_cold_usd` | Average AI cost of a CV read for the first time. |
| `cost_per_eval_blended_usd` | All AI spend divided by all evaluations, including free re-sorts. |
| `guardrail_catch_rate` | Seeded risky files (injection, heavy personal data, scanned) that a guardrail caught. |
| `override_rate` | Band changes by recruiters divided by CVs opened. |
| `budget` | AI spend so far against the cap. |
| `roi` | Minutes and dollars saved against the manual time per CV. `assumption: true` marks inputs with no sourced figure. |
| `ai_on` | Whether the kill switch has AI on. Off means keyword rules only. |
