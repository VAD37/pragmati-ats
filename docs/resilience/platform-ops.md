# Resilience review: platform, integrations, demo operations

Reviewed 14 Dec 2026 15:10 ICT, adversarial, read-only. Live at review time: `3c90049` on all three hosts. Node checks ran on rpi5 over `ssh -o BatchMode=yes -J vadpc vad@rpi5.local`. URL checks were GETs only. No AI calls were made.
Dates: URLs live by 15 Dec 20:00 ICT, then freeze. Rehearsal 17–18 Dec. Showcase 19 Dec.

## Summary

| # | Scenario | Likelihood | Impact | Grade | Fix | Before freeze |
|---|---|---|---|---|---|---|
| 1 | Pi power loss or reboot during the showcase | low | high | PARTIAL | S | drill only |
| 2 | Memory pressure / OOM next to the clinic stack | low | high | PARTIAL | S | yes |
| 3 | Disk full | very low | high | HANDLED | – | – |
| 4 | Cloudflare tunnel, DNS or Pi uplink down | low | total | PARTIAL | M | standby doc |
| 5 | Bad commit deploys minutes before the demo | medium | high | PARTIAL | S | yes |
| 6 | CI not running at freeze (gate drift) | **happening now** | high | **PARTIAL** (main; NONE live) | S | **yes** |
| 7 | Demo reset fails or is slow mid-rehearsal | medium | medium | PARTIAL | S | measure |
| 8 | Cold-start latency on first request after deploy/boot | medium | low | PARTIAL | S | yes |
| 9 | Clock / timezone errors (ICT vs UTC) | low | medium | HANDLED | – | – |
| 10 | Bench ERP lock 423 / 409 repeats / retry storm / DLQ | medium | medium | PARTIAL | S | yes |
| 11 | PeopleCore down / PaySync locked during a send | medium | medium | PARTIAL | S | yes |
| 12 | Grafana OOM takes memory from the APIs | low | low | HANDLED | – | – |
| 13 | Venue Wi-Fi fails (no offline backup) | medium | total | **NONE** | M | **yes** |
| 14 | Every deploy is a short full outage | certain on deploy | medium | PARTIAL | S | freeze covers it |
| 15 | Anyone with the URL can reset data, inject faults, flip mock locks | medium | high | **NONE** | S | **yes** |
| 16 | Health check stays green with the DB gone; no autoheal | low | medium | PARTIAL | S | yes |
| 17 | Ops access lost (vadpc / Tailscale down) | low | medium | PARTIAL | S | runbook |

Counts: HANDLED 3, PARTIAL 11, NONE 3.

## Node baseline (measured 14 Dec 15:06 ICT)

```
$ free -h            Mem 4.0Gi total, 2.1Gi used, 148Mi free, 1.9Gi available; Swap 6.0Gi, 888Mi used
$ df -h /            220G, 102G used, 109G free (49%)
$ docker system df   Images 58.2GB (17.6GB reclaimable), Build Cache 40.6GB (36.4GB reclaimable)
$ docker stats       ats total ~697 MiB of 1,512 MiB caps: api-silico 192/300, api-carbon 145/300, grafana 132/256,
                     proxy 46/64 (72%), cloudflared 44/64 (68%), mcp 46/128, db-carbon 48/200, db-silico 45/200
                     clinic_*: 12 containers, ~750 MiB, most uncapped (db_prod, minio, api, redis); adguard 405 MiB uncapped
$ uptime             up 10 days (last reboot predates the ats stack: a cold boot of this stack has never been timed)
$ timedatectl        Asia/Ho_Chi_Minh, NTP synchronized; containers run UTC
restarts=0 oom=false on all 8 ats containers; policy unless-stopped; Linger=yes; docker enabled; vcgencmd throttled=0x0
```

## 1. Pi power loss or reboot (PARTIAL)
- Trigger: power cut at the venue host site, kernel update, someone reboots for the clinic. Likelihood low, impact high (all three URLs).
- Today: docker is `enabled`, every ats service has `restart: unless-stopped` (deploy/compose.node.yml:7,28,71,86,93). Data is on named volumes (compose.node.yml:106-108) on an SSD (`/dev/sda2`). Postgres replays WAL on start. The APIs wait on the psycopg pool (db.py:29) and crash-loop until the DB is up, and Docker restarts them. The deployer timer is a user unit with `Linger=yes`, so it comes back too.
- Gaps: the cold boot has never been timed. Grafana needs up to 240 s (compose.telemetry.yml:71). Boot race: if the timer fires before Docker restarts `proxy`, `RUNNING` is empty (deployer.sh:16-17) and it runs a full `up -d --build` during boot. The node has no UPS, and a reboot also takes down the production clinic.
- Fix (S): time a stack restart (drill below) and write the number into the runbook. Do not reboot the Pi as a drill.
- Drill: in a quiet window agreed with the clinic owner, run `docker compose -p ats stop` and then `start` (never `down -v`). Time it to `/api/health` 200 on both hosts and `/telemetry/api/health` ok, then run `scripts/demo-reset.sh all`. Pass: under 5 min and seed_check prints all `ok`.

## 2. Memory pressure / OOM next to the clinic stack (PARTIAL)
- Today: every ats container has `mem_limit` equal to `memswap_limit` (compose.node.yml:8-9,29-30,72-73,87-88,95-96), so a runaway ats process is killed inside its own cgroup and Docker restarts it. Headroom is 1.9 GiB available plus 5.1 GiB of free swap. If every ats container grew to its cap, that would add about 815 MiB and leave about 1.1 GiB.
- Gaps: (a) `proxy` sits at 72% of a 64 MiB cap. It is the single front door for all three hosts and the tightest container on the box. Caddy with zstd under a burst from judges could hit the cap, and every URL then drops until the restart. (b) `cloudflared` sits at 68% of 64 MiB. (c) Most clinic containers are uncapped, so a clinic spike pushes the host into swap and slows the APIs, which are already 888 MiB into swap. (d) A deploy runs `npm ci && npm run build` on the Pi (Dockerfile.web:6), the biggest memory spike the node sees.
- Fix (S, before freeze): raise `proxy` and `cloudflared` to 128m. There is room for it. No builds after freeze (see 5).
- Drill: at the rehearsal, run `docker stats --no-stream` every 5 min during the full demo with 3 browsers open. Pass: no ats container above 85% of its cap and `restarts=0`.

## 3. Disk full (HANDLED for this window)
- Today: 109 GB free. Each deploy adds image and build-cache layers on the order of hundreds of MB. `deploy.log` is 190 KB. There is no `/etc/docker/daemon.json`, so container logs use json-file with no rotation, but the event volume is small.
- Gap: no disk alert. `docker * prune` is banned on this shared node (deploy/README.md:28).
- Drill: `df -h /` in the T-24h check. Pass: more than 20 GB free.

## 4. Cloudflare tunnel, DNS or Pi uplink down (PARTIAL)
- Today: one connector, `ats-cloudflared-1` (compose.node.yml:91-100). It reconnects by itself and holds several edge connections. DNS is proxied CNAMEs that resolve to Cloudflare (`dig` gives 172.67.133.20 and 104.21.13.193). If GitHub is unreachable the deployer logs `fetch failed` and keeps the running stack (deployer.sh:13). The log has no `fetch failed` lines so far.
- Gaps: the Pi and its home uplink are a single point of failure. No warm standby exists. The tunnel token is shared with the old `pragmati` stack (DECISIONS.md:7). A second connector running its own stack would split traffic between two different databases, so a standby must stay stopped until the moment of failover.
- Fix (M): write a failover note: on vadpc, `docker compose -p ats ... up -d` with the same `.env`, then `scripts/demo-reset.sh`. Only do it after rpi5's cloudflared is stopped. The rehearsal decides whether this is worth doing. The cheaper fallback is 13.
- Drill: from a phone on mobile data, open all three URLs (this tests the edge path, not your LAN). Pass: all load in under 3 s.

## 5. Bad commit deploys minutes before the demo (PARTIAL)
- Today: the node follows branch `live` only (deployer.sh:6) and polls every 60 s. Rollback is `git push -f origin <good-sha>:refs/heads/live` (deploy/README.md:20-21) and needs no SSH. Measured deploy time from `deploy.log` is 10–44 s after `deploying` (for example 06:33:03 to 06:33:34). Rollback total is therefore about 2 min plus a 60 s API health start window.
- Gaps: (a) Freeze switch: README:22 says `systemctl --user stop ats-deployer.timer`, but the timer is `enabled`, so a plain `stop` is undone by a reboot. Use `disable --now`. (b) CLAUDE.md lets agents push, and now any push to `live` deploys with no gate (see 6). (c) Nothing records the known-good commit.
- Fix (S, at freeze 15 Dec 20:00): tag `showcase-good` at the live commit, then `systemctl --user disable --now ats-deployer.timer` on rpi5, then announce "no pushes to live" in STATUS.md. To thaw: `enable --now`.
- Drill: on 17 Dec, push a harmless known commit to `live` with the timer enabled, time it to `/deploy-version`, roll back to `showcase-good`, and time that too. Then disable the timer again.

## 6. CI not running at freeze (NONE: happening now)
- Re-checked by synthesizer 14 Dec (docs/resilience/README.md §2): upgraded to PARTIAL on main: bf72f97 adds `scripts/ci-local.sh --promote`; it is voluntary (`live` unprotected, no `deploy` branch on origin, live 18 commits behind).
- Today: `ci.yml:3-4` triggers on `push: branches: [deploy]` (commit 6fab919, "Actions limit reached"). `promote` requires `refs/heads/main` (ci.yml:65), so it can never run. Branch `deploy` does not exist on origin (`git branch -r` shows only `main` and `live`). The last CI run was 06:30:59Z. **`live` is 7 commits behind `main`** (`git rev-list --count origin/live..origin/main` = 7), and one of those is `2327dfa`, the ai_quota circuit-breaker fix for the real incident. That fix is **not live**. `deploy-check` no longer runs either. No local CI script exists in scripts/.
- Gap: deploys can now happen only by hand-pushing `live`, with nothing gating them and nothing checking afterwards. This is the CI gate drift from handover/lessons.md:18 in a new form.
- Fix (S, before freeze): add `scripts/ci-local.sh`, which runs the same four jobs: `uv run ruff check core adapters scripts && uv run pytest -q`, the web `tsc/vitest/build`, `python scripts/shared_core.py`, and `uv run python scripts/guard_eval.py`. Rule: green ci-local, then push `<sha>:live`, then `python scripts/deploy_check.py <sha> --timeout-min 10`. The owner decides whether `2327dfa`+ goes live before 20:00 on 15 Dec.
- Drill: run ci-local on the freeze candidate, push it, and run deploy_check. Pass: exit 0, and `/api/health.commit` equals the sha.

## 7. Demo reset fails or is slow mid-rehearsal (PARTIAL)
- Today: `scripts/demo-reset.sh` resets over SSH and then runs `seed_check.py`. seed_check exits 1 if any job has fewer CVs than its seed preloads (seed_check.py:22-28). The UI also has a reset (`POST /api/admin/reset`, 202 plus polling, app.py:516-538). Reset truncates and then re-scores the preloaded CVs, 13 for Carbon and 12 for Silico (reset.py:71-75), and runs the Silico bench roll-offs through ingest.
- Gaps: (a) Reset time on the Pi has never been measured. If the E2 port changed the cache key (DECISIONS.md:38), the preloaded CVs are cache-cold, so a reset makes AI calls, or falls back to keyword rules while the provider limit lasts. (b) The reset rebuilds the DB but not adapter state held in process memory: the PaySync lock, the Bench ERP `seen` set and clock override (`now_override`), and matrix approvals (vn_paysync:7, bench_erp:27-30, matrix_approval:6). A stale lock or clock survives a reset. (c) `demo-reset.sh` needs the vadpc jump host.
- Fix (S): have `reset()` also call an optional `reset()` on each adapter, and time a reset in the drill.
- Drill: run `time scripts/demo-reset.sh all` twice. Pass: under 60 s per tenant and all seed_check lines `ok`. Set the PaySync lock, reset, and confirm `GET /mock/vn-paysync/lock` shows `locked:false`. Today it will stay `true`.

## 8. Cold-start latency on first request (PARTIAL)
- Today: warm latency measured with curl is 0.22–0.29 s for `/`, `/api/health` and `/deploy-version` on both hosts, and 0.49 s for `/telemetry/api/health`. After a deploy the API health start period is 60 s (Dockerfile.api HEALTHCHECK), and migrations run at boot (app.py:56). deploy_check.py:51-61 polls health instead of checking it once.
- Gap: the first cold batch after a reset calls the AI by design (DECISIONS.md:37). That is expected latency, but it is not warmed before the audience arrives.
- Fix (S): at T-30 min, open both hosts, the Inspector and `/telemetry/` once, so caches and Grafana are warm.

## 9. Clock / timezone errors (HANDLED)
- Today: the Bench ERP lock is computed in explicit ICT (`ICT = timezone(timedelta(hours=7))`, bench_erp:16,37-39), independent of the container TZ (UTC). Guest-link expiry compares tz-aware UTC values (guest.py:36). Outbox backoff uses DB `now()` (outbox.py:51,80). The node runs NTP-synced Asia/Ho_Chi_Minh. Grafana shows ICT (dashboards/ats.json:7).
- Residual: the `_control` clock override is sticky and is not cleared by a reset (see 7b). If a presenter sets 01:10 for the lock demo and forgets, every later placement fails.
- Drill: after the lock demo, POST `{"now":null,"reset_seen":true}` (README.md:124) and confirm a placement delivers.

## 10. Bench ERP lock 423, 409 repeats, retry storm, DLQ (PARTIAL)
- Today: a 409 counts as delivered, flagged duplicate (outbox.py:66-67), so 409s cannot cause a storm. Retries are bounded: 20 rows per tick, a 1 s loop, backoff `2·2^n` capped at 300 s, and 6 attempts (outbox.py:14,40-42,51,91). Each failure emits `outbox.retry` (warn). The last one says "gave up after 6 tries" (events.py:178-182), and the Inspector and Grafana both show it.
- Gap: the retry schedule is 4+8+16+32+64 s, so a row goes `dead` about 2 min after the first 423. The ERP lock lasts 30 min, so **every placement made during the lock is dropped for good**. No requeue endpoint exists, and no DLQ count appears in health.
- Fix (S): treat 423 as "held". Do not increment attempts, and use `next_at = now() + 5 min`, or retry until the end of the lock window. Add `POST /api/inspector/outbox/{id}/requeue` (fde) and a dead-row count in `/api/health`.
- Drill: set the ERP clock to 01:10 ICT, mark a submittal PLACED, wait 3 min, and read the Inspector. Today: dead. Pass after the fix: pending, then delivered once the clock is cleared.

## 11. PeopleCore down / PaySync locked during a send (PARTIAL)
- Today: creating a review link asks the ports and returns `notices` (budget over band or no free slot, `sync_locked`) for the modal (app.py:345-355,375).
- Gaps: (a) the port calls are not wrapped. If `budget.check()` or `held()` raised (a real PeopleCore timeout), `make_link` would return 500 and the link would roll back, because the call sits inside the same `tx` (app.py:364-375). (b) PaySync answers 423 while locked (vn_paysync:26-27). The outbox treats that as a failure, and the placement is dead after about 2 min, while the module docstring says events are "held". A 48 h lock can never be outlasted.
- Fix (S): wrap the port calls in try/except and return the notice `{"kind":"port_unavailable"}`. Reuse the 423-as-held fix from 10.
- Drill: lock PaySync, PLACE a Carbon submittal, and check the Inspector after 3 min. Then unlock and check again.

## 12. Grafana OOM takes memory from the APIs (HANDLED)
- Today: Grafana has 256m with no extra swap and `GOMEMLIMIT 200MiB` (compose.telemetry.yml:41-42,63), so an OOM kills only Grafana. Docker limits are caps, not reservations, so the APIs lose nothing. Grafana currently uses 132/256 MiB. The app does not depend on Grafana (telemetry.md:10). `proxy depends_on grafana` only matters at `up` time.
- Residual: `/telemetry/` shows an error for up to 4 min while Grafana restarts. Show the Inspector drawer instead.

## 13. Venue Wi-Fi fails (NONE)
- Today: no offline plan, no backup recording and no local demo procedure was found (`grep -ril "offline|recording|wifi"` in docs/ and deploy/ finds nothing). `compose.yml` is single-tenant with mock AI and no web proxy. `scripts/e2e.sh local <tenant>` with `E2E_KEEP=1` does bring up a full throwaway stack with the web build (e2e.sh:22-36,48), but nobody has tried it as a fallback.
- Fix (M, before freeze): (1) record a 5–7 min screen video of the full demo on both tenants from the live URLs, after a reset, and keep it on the presenting laptop and a USB stick. (2) Bring a phone hotspot as the second uplink. (3) Use `E2E_KEEP=1 scripts/e2e.sh local carbon` (and silico) as the laptop-only stack: mock AI, ports 18081/18082. Rehearse it once.
- Drill: on 18 Dec, turn Wi-Fi off and present from the local stack for 3 min, then switch to the video. Pass: both start within 60 s.

## 14. Every deploy is a short full outage (PARTIAL)
- Today: `GIT_COMMIT` is a build arg of `proxy` (compose.node.yml:85), so every commit rebuilds and recreates the front door. The cloudflared log shows `lookup proxy ... no such host` at 06:15:14Z and 06:21:23Z, during deploys, and every host returned an error for those seconds.
- Fix: the freeze removes the risk for the showcase. Later: serve `/deploy-version` from the API so the proxy image changes only when web changes.

## 15. Anyone with the URL can reset data, inject faults, flip mock locks (NONE)
- Today: with no cookie, the role is `fde` (app.py:81-83). Verified live: `GET https://ats-carbon.vad37.com/api/session` returns `{"role":"fde",...}`, and `GET /api/admin/reset` returns 200 `{"running":false}` with no cookie. `POST /api/admin/reset` and `/api/inspector/fault` require only `fde`. Caddy sends `/mock/*` to the API (Caddyfile:23-25), so `POST /mock/vn-paysync/lock` and `/mock/bench-erp/_control` are public. `GET /mock/vn-paysync/lock` returned 200 live. Also, `scripts/e2e.sh live` ends by **resetting the live tenant** (e2e.sh:42-46).
- Impact: a judge who explores the Inspector, or an agent running the live e2e walk, wipes or degrades the demo while it is being presented. Every visitor shares one database per tenant.
- Fix (S, before freeze): add a Caddy matcher that rejects `POST /api/admin/*`, `POST /api/inspector/fault` and `POST /mock/*` unless the header `X-Ops-Key` equals `{$OPS_KEY}` from `.env`. The presenter browser sets the header with a small extension, or uses a cookie set from a secret path. Ban `e2e.sh live` from freeze until after the showcase (write it in STATUS.md).
- Drill: from a fresh incognito window, try the Inspector reset. Pass: refused. The presenter's reset works.

## 16. Health check stays green with the DB gone; no autoheal (PARTIAL)
- Today: `/api/health` suppresses DB errors and always returns `ok:true` (app.py:100-106). The Docker healthcheck and deploy_check.py therefore pass with the DB down. `clinic_autoheal` only restarts containers labelled `autoheal` (`AUTOHEAL_CONTAINER_LABEL=autoheal`, read by `docker inspect`), and no ats container carries that label, so a hung but still running API stays unhealthy and is never restarted.
- Fix (S): add `db: true|false` to health, have the compose healthcheck fail on `db:false`, and add the label `autoheal: "true"` to api-carbon, api-silico and proxy. Their start periods are 60 s, and autoheal waits 300 s.
- Drill: none on the node. Check in local compose with `docker compose stop db`, then curl health.

## 17. Ops access lost (vadpc / Tailscale down) (PARTIAL)
- Today: every node action goes through the `vadpc` jump host (demo-reset.sh:10, README:12). Rollback works without SSH (push to `live`), and reset works without SSH (UI or `POST /api/admin/reset`). The freeze switch and log reading need SSH.
- Fix (S): make sure vadpc does not sleep from 17 to 19 Dec, and test the direct Tailscale path `ssh vad@rpi5` as a second route.

## Showcase day runbook (19 Dec, times ICT)

**Freeze (15 Dec 20:00)**: tag `showcase-good` at the live sha. On rpi5: `systemctl --user disable --now ats-deployer.timer`. Record the sha and "no pushes to live, no `e2e.sh live`" in STATUS.md.

**T-24 h (18 Dec)**
1. `ssh -J vadpc vad@rpi5.local 'free -h; df -h /; docker compose -p ats ps; docker stats --no-stream'`. Need: 8 containers up, available above 1.2 GiB, disk above 20 GB free.
2. `curl -s https://ats-{carbon,silico}.vad37.com/api/health`. Need: `commit` equals `showcase-good` and `ai_on:true`. Note `ai_mode`.
3. Backup video on the laptop and USB. Local stack rehearsed (`E2E_KEEP=1 scripts/e2e.sh local carbon`). Phone hotspot charged.

**T-2 h**
1. `time scripts/demo-reset.sh all`. Every seed_check line must say `ok`.
2. Clear mock state: `POST /mock/bench-erp/_control {"now":null,"reset_seen":true}` and `POST /mock/vn-paysync/lock {"locked":false}` (X-Ops-Key if added).
3. Check the AI provider state in the Inspector. If the limit is still hit, the demo shows Keyword Match: say so up front.

**T-30 min**: from the venue network and from the phone hotspot, open all three URLs, the Inspector and `/telemetry/` to warm them. Start the local stack in the background on the laptop.

**During**: one presenter browser holds the ops key. Nobody else resets. No pushes to `live` and no agents running against live.

**If X happens**
| Symptom | Action | Time |
|---|---|---|
| A URL shows a Cloudflare 502/1033 | Check `docker compose -p ats ps` over SSH. If containers are fine, it is the tunnel or uplink: switch to the local stack, then the video | 1 min |
| Page loads, data looks wrong | Inspector reset (202, about 1 min), then seed_check | 1–2 min |
| Placement shows "gave up after 6 tries" | Say "the ERP is in its lock window; the event is in the dead-letter list". Clear the clock override and PLACE again | 30 s |
| AI fallback banner | Expected under the provider limit: explain the keyword fallback and the $0 cost line | 0 |
| A bad deploy somehow landed | `git push -f origin showcase-good:refs/heads/live`, re-enable the timer for 2 min, then disable it | 2–3 min |
| Pi unreachable | Video now. Do not reboot the Pi mid-demo, because the clinic shares it | 0 |

**After**: `systemctl --user enable --now ats-deployer.timer`, update STATUS.md, run e2e live.
