# Runbook: the open demo (no login)

Any visitor can pick any role, the engineer (fde) role included. These are the facts to check and the levers to pull.

**Before a demo slot**
- `curl -s https://ats-carbon.vad37.com/api/health` (and `ats-silico`): want `"ai_on": true`, `"fault": null`, `"degraded": null`.
- In the app: Inspector, Controls tab. AI switch on, no fault injected. Fix either there (fde role) if a visitor changed it.

**Reset when the in-app reset says "too many requests"**
- From the Mac: `scripts/demo-reset.sh all` (or `carbon` / `silico`). It runs `python -m ats_core.reset` in the API container over ssh (jump host `vadpc`, node `vad@rpi5.local`), checks the seed and proves the reset cost $0.00.

**When the AI cap is reached**
- New CVs are scored by keyword rules ("Keyword match only") until the month rolls over (ICT), or the cap is raised.
- To raise it: set `AI_BUDGET_USD` in `~/pragmati-ats/.env` on the node, then `docker compose -p ats -f deploy/compose.node.yml --env-file .env up -d api-carbon api-silico`.
- Approved allowance requests never lift spend above `AI_BUDGET_USD` (or `AI_HARD_CAP_USD` when set in the same `.env`).

**Limits (per visitor IP unless marked, in memory, cleared on API restart)**
- CV upload: 10 per 10 min; at most 25 files per upload (413 above; tenant yaml `uploads.max_files` overrides).
- Demo batch: 5 per 10 min. Intake pull: 5 per 10 min. Review links (mail): 20 per 10 min.
- Demo reset: 10 per 10 min per IP, and 120 per hour site-wide (one IP can reach 60 at most, so it cannot lock the presenter out).
- Ops routes (kill, fault, probe, allowance, re-score, erase, mock controls): 30 per minute. Role switch: 30 per minute.
- Mock mail list (`/mock/mail/messages`): addresses shown as `r***@domain`, newest 200 kept.
