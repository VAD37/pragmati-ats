# Authenticated pilot

Use a dedicated tenant, hostname, [Cloudflare Access application](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/validating-json/) and fresh database. Keep the origin private. Apply the same Access policy to the whole site, including review links and the API. Forward the Access assertion and browser Origin header. Keep assertions and link URLs out of proxy logs and caches. The existing public deployments stay in demo mode.

Set the following **only in the pilot API environment**.

| Variable | Value |
| --- | --- |
| `ATS_AUTH_MODE` | `pilot` |
| `ATS_ACCESS_TEAM` | Team slug from the Access issuer, e.g. `team-name` |
| `ATS_ACCESS_AUD` | The pilot application's audience tag |
| `PUBLIC_URL` | HTTPS origin with no trailing slash, e.g. `https://pilot.example` |
| `ATS_PILOT_GRANTS_FILE` | Absolute path to a read-only JSON file mounted outside the repository |
| `ATS_AI`, `ATS_AUTOMATED_AI` | Use `mock` and `off` for synthetic trials |

The file below illustrates a synthetic bank assignment. Each person needs a unique [Access subject and verified email](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/application-token/). Grant one staff role from the tenant configuration or one guest audience. Assign a single existing `pod` ID only to pod-scoped staff. Assign one reviewer per configured audience.

```json
[
  {"subject":"00000000-0000-0000-0000-000000000001","email":"staff@pilot.example","role":"recruiter"},
  {"subject":"00000000-0000-0000-0000-000000000002","email":"branch@pilot.example","role":"guest","audience":"Branch Manager"},
  {"subject":"00000000-0000-0000-0000-000000000003","email":"risk@pilot.example","role":"guest","audience":"Risk Committee"}
]
```

The API reads grants at startup. Revoke old invitations before reassigning a reviewer and restart all workers after grant changes. Keep the grant history with the restricted audit records. Migration 134 adds `actor_subject` to `events` and `link_access`. It records the initiating account separately from the event role. Unattended and demo activity have no subject.

[PyJWT](https://pyjwt.readthedocs.io/en/stable/usage.html) validates RS256 application assertions against the team's rotating public keys, issuer, application audience and time claims before cached reads. Sign-in and assignment are required to open or answer a review link. The only anonymous API response is the container's minimal liveness check. The pilot disables role switching, demo resets, mock HTTP routes, fault injection and public telemetry exports.

This switch covers the web API. Keep the demo's separate dashboards, MCP service, reset tools and fixture loaders disconnected from pilot data. Mail and downstream adapters remain simulations. The offline tests use synthetic identities and local PostgreSQL. No live provider, bank data or mail delivery was exercised.
