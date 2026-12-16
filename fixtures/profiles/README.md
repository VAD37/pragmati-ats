# Synthetic demo profiles

Run each tenant and profile in a fresh local demo database. Set the same `ATS_FIXTURE_PROFILE` for reset and the API process. Use a different database for each profile so a shared candidate pool or an imported application cannot carry over.

| Profile | After reset | Import sources for the demo job |
|---|---|---|
| `clean` | Two ranked CVs with recorded results for both checks | Three job-board applications, one agency CV and one mailbox CV. All five are distinct people, with recorded results for both checks. |
| `integrity` | Empty ranked list | Job board holds one benign comparison and six Silico or seven Carbon integrity cases. Agency and mailbox are empty. |
| `operational` | Carbon's recorded keyword fallback and restricted executive job, or Silico's failed coding assessment | Agency delivers a duplicate. Carbon's mailbox delivers an image-only scan. |
| `showcase` or unset | Existing showcase jobs, fixtures and progress | Existing showcase inboxes. |

The selected jobs keep their original criteria, so both checks can replay the existing recorded results. The replay exercises screening, ranking and shortlist checks with no provider requests. The demo jobs are Corporate Credit Manager (`cb-ccm`) and Senior Backend Engineer (`si-java`).

For example, from the repo root with a fresh local database named `ats_carbon_clean`:

```sh
export DATABASE_URL=postgresql://localhost/ats_carbon_clean
export ATS_TENANT=carbon ATS_FIXTURE_PROFILE=clean ATS_AI=mock ATS_AUTOMATED_AI=off
export PUBLIC_URL=http://localhost:5173
uv run python -m ats_core.reset
uv run uvicorn ats_core.app:app --port 8000
```

Start the local web app with `npm --prefix web run dev` after installing its dependencies. Open the demo job and use **Import CVs**. For the integrity run, switch the process to a fresh database with `ATS_FIXTURE_PROFILE=integrity`, reset it, then import from the job board and open the integrity report. A second pull has zero waiting items.
