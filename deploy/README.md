# Deploy

Two URLs, one image pair: `ats-carbon.vad37.com` and `ats-silico.vad37.com`. Cloudflare tunnel -> `proxy:80` (Caddy) -> `api-carbon` / `api-silico` by host.

## How it ships

1. Push to `main`. CI (`.github/workflows/ci.yml`) runs python, web, shared-core and guard-eval checks on every push.
2. Green: job `promote` fast-forwards branch `live` to the tested commit.
3. A Windows scheduled task runs a trusted copy of `deploy/deploy-pc.ps1` every minute under the Docker Desktop account. It pulls only fast-forward changes from the public release branch. Keep the checkout clean. The PC uses project `ats-pc`, its own primary.env under LocalAppData/PragmatiATS and its existing dedicated tunnel on `ats-pc_edge`.
4. GitHub checks both public tenant web and API revisions. Local health checks also cover Grafana and MCP. A failed rollout restores the previous app images. Database migrations must remain backward compatible.

The official address is https://ats.vad37.com on the PC. The Pi serves https://ats2.vad37.com and its own two tenants. Its deploy timer is disabled. Update it explicitly after a stable PC release. Keep its database volumes, tunnel, reviewer origins and Grafana root URL independent. With ATS_AI_PROVIDER_ONLY=on both tenants charge the configured provider directly without an app spending ceiling or batch confirmation. Keep the provider account limit appropriate for public use.

## Roll back

Revert the offending change on main and let the checks promote the new commit. For an emergency freeze disable the Windows Pragmati ATS Primary Deploy task. The Pi stays pinned. Neither deployment copies or resets tenant data.
