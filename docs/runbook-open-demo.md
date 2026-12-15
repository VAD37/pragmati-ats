# Runbook: the open demo (no login)

Any visitor can pick any role, the engineer (fde) role included. These are the facts to check and the levers to pull.

**Before a demo slot**
- `curl -s https://ats-carbon.vad37.com/api/health` (and `ats-silico`): want `"ai_on": true`, `"fault": null`, `"degraded": null`.
- In the app: Inspector, Controls tab. AI switch on, no fault injected. Fix either there (fde role) if a visitor changed it.

**When every page hangs (no error, just no reply)**
- What happened on 15 Dec 2026, 19:30-20:10 ICT: a tab left on the Shortlists page re-read every shortlist every 5 s; each read re-ranks a whole job (seconds of CPU on the Pi), so requests queued. Caddy (`ats-proxy-1`) filled its 64 MB cap holding them, had no swap, and the kernel re-read its pages non-stop (80% I/O wait). Every site on the Pi hung, the clinic stack included.
- Check, from VADPC: `ssh rpi5 'vmstat 1 3; docker stats --no-stream ats-proxy-1 ats-api-carbon-1 ats-api-silico-1'`. I/O wait (`wa`) over 50 with `ats-proxy-1` at its memory limit is this fault; an API at 100% CPU is the queue behind it.
- Relief without a deploy: `ssh rpi5 'docker update --memory 256m --memory-swap 256m ats-proxy-1'` (takes effect at once), then `docker restart ats-api-carbon-1` (or `-silico-1`) if its queue does not drain.
- Fixed in code since: the web never starts a poll while the last one runs and pauses in a hidden tab (`web/src/core/poll.ts`); the polled reads are answered once per role until a write (`core/ats_core/readcache.py`, `ATS_READ_CACHE_S`, default 20); proxy cap 256 MB, tunnel 128 MB (`deploy/compose.node.yml`).
- From VADPC use the ssh alias `rpi5` with Windows OpenSSH (`C:\Windows\System32\OpenSSH\ssh.exe rpi5`); Git Bash's ssh cannot run the config's LAN probe.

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
