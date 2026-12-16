# Authenticated pilot

Use a dedicated tenant, hostname, [Cloudflare Access application](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/validating-json/) and fresh database. Protect the whole site, including review links. Keep assertions and link URLs out of proxy logs and caches. The public deployments stay in demo mode.

## Isolated synthetic trial

[The separate Compose stack](../deploy/pilot/compose.yml) starts its own database, API and web server. Only the web port is bound to loopback. Point the host's Access-protected tunnel at that port and preserve the Access assertion and browser Origin. Keep the demo's dashboards, MCP, fixture loaders and reset tools disconnected. AI, mail and downstream adapters remain simulations.

Supply the following in a private environment file **outside the repository**.

| Variable | Value |
| --- | --- |
| `ATS_PILOT_TENANT` | `carbon` or `silico` |
| `ATS_ACCESS_TEAM` | Team slug from the Access issuer, e.g. `team-name` |
| `ATS_ACCESS_AUD` | The pilot application's audience tag |
| `PUBLIC_URL` | HTTPS origin without trailing slash, e.g. `https://pilot.example` |
| `ATS_PILOT_GRANTS_FILE` | Absolute path to the external JSON directory file, readable by container UID 1000 |
| `PILOT_DB_PASSWORD`, `PILOT_APP_SECRET_KEY` | Independent deployment-specific values |
| `PILOT_HTTP_PORT` | Loopback port, default 5812 |

The stack fixes `ATS_AUTH_MODE=pilot`, `ATS_AI=mock` and `ATS_AUTOMATED_AI=off`. From the repository root, validate the chosen file with `docker compose --env-file /path/to/pilot.env -f deploy/pilot/compose.yml config --quiet`. The same command with `up --build --wait` instead of `config --quiet` starts the stack. Each deployment needs its own Compose project, volume and port.

## Staff and reviewers

Start with the [bank](../deploy/pilot/bank.example.json) or [standalone](../deploy/pilot/standalone.example.json) example. Each person needs a unique [Access subject and verified email](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/application-token/). Grant one staff role or one guest audience per person.

- The bank requires separate Branch Manager and Risk Committee reviewers.
- Standalone requires one Client lead per pod. Recruiters and pod leads belong to one pod. Only they can send or reissue that pod's links. Admin and FDE roles retain cross-pod oversight.
- Startup provisions declared pods without seeding jobs or people. A conflicting directory, incomplete grants or a recorded demo reset stops startup. Revoke old invitations before reassigning reviewers and restart all workers after grant changes.

[PyJWT](https://pyjwt.readthedocs.io/en/stable/usage.html) verifies RS256 application assertions against the team's rotating public keys, issuer, audience and time claims before cached reads. Opening or answering a link requires its assigned recipient. Migration 134 adds the initiating account's `actor_subject` to `events` and `link_access` separately from public telemetry. Retain grant history with the restricted audit records.

The only anonymous API response is minimal liveness. Pilot disables role changes, demo resets, HTTP mock controls, fault injection, public telemetry exports, allowance changes, AI probes, rescore and AI reactivation. Authorized operators can still pause AI. Run `python deploy/pilot/test_compose.py` for offline configuration checks. The synthetic product tests in `core/tests/test_pilot_identity.py` use local PostgreSQL and no live provider.
