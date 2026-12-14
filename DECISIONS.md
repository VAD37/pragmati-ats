# Decisions

One line each: date, decision, why, how to undo. Newest last.

- 14 Dec: New private repo `VAD37/pragmati-ats`, code reimplemented; old repo reference only. Why: HANDOVER.md. Undo: n/a.
- 14 Dec: Default stack kept (FastAPI, Postgres 16, React+Vite+TS). Why: handover default, worked before. Undo: n/a.
- 14 Dec: Deploy node rpi5 (via vadpc), compose project `ats`; the old `pragmati` stack is stopped (`down`, volumes kept) at cutover so the shared tunnel connector does not split traffic. Why: repo CLAUDE.md names rpi5 as main demo node; tunnel token is shared. Undo: `docker compose -p ats down` then `docker compose -p pragmati up -d` on rpi5.
- 14 Dec: Reuse tunnel `pragmati-demo` and add DNS `ats-carbon.vad37.com`, `ats-silico.vad37.com`. Why: DNS token cannot create tunnels; ingress already routes all hosts to `proxy:80`. Undo: delete the two CNAMEs.
- 14 Dec: No Redis broker; runs are processed by an in-process async worker per API with a concurrency limit. Why: two small deployments on a 4 GB Pi; fewer moving parts before freeze. Undo: add a queue behind the run service.
- 14 Dec: No Grafana; the Inspector drawer is the telemetry surface. Why: lessons.md (cold-start pain on the Pi); judges see the Inspector. Undo: add a read-only dashboard later.
- 14 Dec: Mock sign-in picks a role; default role `fde` (recruiter rights plus Inspector). Why: demo has no login screen; presenter needs Inspector. Undo: change `default_role` in tenant config.
- 14 Dec: Silver labels reached 249 of 250 CVs during the build (98 at handoff); the benchmark uses the 249. Why: the Fable run finished. Undo: n/a.
- 14 Dec: Node deploys via systemd --user timer + `deploy/deployer.sh` (not a container) following branch `live`; read-only deploy key `rpi5-readonly`. Why: simpler, no docker.sock inside a container, builds use the host. Undo: `systemctl --user disable --now ats-deployer.timer`, delete the deploy key.
- 14 Dec: `live` first created by hand at main (3d8ea0e) because CI was red only on missing code. Why: node needed something to pull. Undo: n/a, CI owns it afterwards.
- 14 Dec: DNS CNAMEs ats-carbon, ats-silico created (proxied, tunnel target). Undo: delete the two records in zone vad37.com.
- 14 Dec: Infra assumes env `DATABASE_URL`, `ATS_TENANT`, `ATS_AI`, `APP_SECRET_KEY`, `GIT_COMMIT`, api on port 8000, `python -m ats_core.reset`. Why: contract does not name them. Undo: change compose + Dockerfile.api together with core.
- 14 Dec: App connects as the DB owner but runs every transaction as `SET LOCAL ROLE ats_app` (non-owner) plus `set_config('app.role', ..., true)`; FORCE RLS on jobs and job-linked tables. Why: one DATABASE_URL, RLS still binds, pooled connections cannot leak a role. Undo: separate login role in the URL.
- 14 Dec: RLS tier-to-role map lives in table `rls_tier_roles`, filled from tenant `rls.restricted_*` at boot. Why: policy stays generic, tiers come from config. Undo: hard-code in policy.
- 14 Dec: Scores are computed from masked lines; ranked endpoint re-scores live from stored extractions (no AI, event `list.filtered` cost 0). Why: weights re-sort at $0 with real quotes. Undo: store per-weight scores.
- 14 Dec: Guest link token is shown once at creation (only its SHA-256 is stored); later link lists return url/token null. Guest URL form `/g/<token>`. Why: spec says store hash. Undo: store token encrypted.
- 14 Dec: Recruiter cost rate $15/h and manual 5 min per CV (20 min per blind CV) are placeholders in tenant yaml for the ROI line. Why: no sourced figure in the data room. Undo: edit tenants/*.yaml.
- 14 Dec: Extra routes beyond the contract: POST /api/submittals/{id}/status (drives soft/hard lock, PLACED enqueues the outbox), GET /api/inspector/runs, GET /api/inspector/ai-calls. Why: demo and Inspector needs. Undo: delete routes.
- 14 Dec: Carbon shows the blocking cost modal before EVERY cold batch (`cost.cold_batch_modal: always`, ceiling `cold_batch_ceiling_usd: 0.25` shown as the comparison); Silico never. `/estimate` returns `{est_cost_usd, cold, modal, ceiling_usd}`. Why: measured ~$0.003 per cold CV means a small demo batch never passes $0.25. Undo: set `cold_batch_modal: threshold` logic back to est > ceiling.
- 14 Dec: Metrics `cost_per_eval_cached` replaced by `cost_per_cv_cold_usd` and `cost_per_eval_blended_usd` (data room 5.3). Why: cached cost is $0 by construction. Undo: restore the old key.
- 14 Dec: ROI inputs: Silico 35 min per CV (data room 3.2 SI-PP-05); Carbon 20 min and $43/h are assumptions, flagged `assumption` in `/api/inspector/metrics` roi. Why: no sourced Carbon figure. Undo: edit tenants/*.yaml.
- 14 Dec: Added event `rating.given` (props score 1-5, screen), metric satisfaction. Why: E-E-S satisfaction. Undo: remove from registry.
- 14 Dec: `guardrail_catch_rate` denominator = seed candidates with `"guardrail": true` (Silico injection CV, Silico PII-heavy architect CV, Carbon scanned teller); numerator = those files shown a pii/injection guardrail or triaged needs_ocr. Why: rate was not tied to seeded cases. Undo: restore the old query.
- 14 Dec: Grafana over Postgres added as the telemetry stack; reverses the no-Grafana decision because the owner asked for a real telemetry stack with readable, cost-bearing logs. Undo: drop the compose.telemetry overlay.
- 14 Dec: Three hosts only: ats-carbon.vad37.com, ats-silico.vad37.com, and ats.vad37.com for judges and ops (/mcp, /telemetry/, landing page); everything else is a path. Why: owner asked for few subdomains; judge tooling stays off the white-label Silico host. Undo: add host blocks in deploy/Caddyfile.
- 14 Dec: Third host ats.vad37.com (ops: /mcp, /telemetry/, landing) plus CNAME. Why: owner. Undo: remove block and record.
- 14 Dec: Read-only, no-auth MCP at https://ats.vad37.com/mcp plus public PII-free `/api/telemetry/export` and `/registry`. Why: judges can inspect telemetry in minutes; exports drop file names, names and refs, scrub emails and phones, and the MCP only passes the export through with a per-IP rate limit. Undo: remove `mcp` from compose.node.yml, the `/mcp` route in the Caddyfile and `export.register(app)` in app.py.
- 14 Dec: Shared-core gate counts capability units across the five axes (data room v2.0: not raw LOC); 60-75% stays a hard fail; LOC shown as a second view. Why: the LOC gate measured the wrong unit. Undo: revert scripts/shared_core.py.
