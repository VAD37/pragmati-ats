# Deploy

Two URLs, one image pair: `ats-carbon.vad37.com` and `ats-silico.vad37.com`. Cloudflare tunnel -> `proxy:80` (Caddy) -> `api-carbon` / `api-silico` by host.

## How it ships

1. Push to `main`. CI (`.github/workflows/ci.yml`) runs python, web, shared-core and guard-eval checks on every push.
2. Green: job `promote` fast-forwards branch `live` to the tested commit.
3. On rpi5, a systemd user timer (`ats-deployer.timer`, every 60 s) runs `deploy/deployer.sh`: `git fetch origin live`; if it moved, `reset --hard` and `docker compose -p ats -f deploy/compose.node.yml -f deploy/compose.telemetry.yml --env-file .env up -d --build`. Log: `~/pragmati-ats/deploy.log`.
4. Job `deploy-check` polls `/deploy-version` on both hosts until it shows the commit (20 min), then needs `/api/health` 200 on both.

Node: `~/pragmati-ats` (read-only deploy key `~/.ssh/ats_deploy`), `.env` (chmod 600, never in git; keys in `.env.example`). Reach it with `ssh -J vadpc vad@rpi5.local`.

## Reset demo data

From the Mac: `scripts/demo-reset.sh carbon|silico|all` (runs `python -m ats_core.reset` in the api container).

## Roll back

Move `live` to an older good commit, then wait up to 60 s:
`git push -f origin <good-sha>:refs/heads/live` (CI moves it forward again on the next green main push; fix main first).
Stop the timer to freeze: `systemctl --user stop ats-deployer.timer`.

## Handy

- Status: `ssh -J vadpc vad@rpi5.local 'docker compose -p ats ps'`
- Logs: `... 'docker compose -p ats logs --tail 50 api-carbon'`
- Never `docker * prune`: the Pi also runs other stacks.
