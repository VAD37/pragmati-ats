# Review workflow tests

The Playwright tests drive the v2 browser UI against the real API, seeded Postgres and mock AI.

- Carbon sends one candidate to the Branch Manager and Risk Committee. Each reviewer answers in a fresh browser context. The recruiter sees the remaining reviewer after the first approval and can set an interview after the second.
- Silico sends a blind profile to the client lead. The test checks the guest API response and browser profile for the candidate's identity. The recruiter books the final interview, then withdraws the submission and releases the reservation. The guest link stops showing the profile.

Run both tenants from the repo root with `scripts/e2e.sh local all`. The script builds the app and starts a disposable stack per tenant. Use `carbon` or `silico` in place of `all` to run one tenant.

To use an already running, disposable seeded stack, run this in `tests/e2e` with its local port and tenant name:

```sh
E2E_TENANT=carbon E2E_BASE_URL=http://localhost:18081 npm run walk
```

The walks create shortlists and review decisions. They require a loopback address and the mock AI and mail adapters. Browser requests to other origins are blocked. Reseed the disposable database before repeating a walk so it starts with the same open submissions.

Set `E2E_SCREENSHOTS=1` to save viewport images of the same synthetic submission through recruiter and reviewer states under the Playwright output directory. The two workspaces use 1366×768 and 1440×900. Keep traces off so URLs stay out of artifacts.
