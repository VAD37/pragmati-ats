# Silico local pilot

The local pilot uses 120 masked candidate-authored Djinni engineering profiles from the same dataset revision as [the silver benchmark](dataset.md). It excludes benchmark IDs and profiles with near-identical text. The PDFs preserve the profiles' prose and self-reported experience after redaction. Neutral engineer aliases replace personal names.

## Open, stop and resume

Open [Silico on the loopback gateway](http://127.0.0.1:5817/). Sign in as `owner` with the password from `$HOME/.local/share/pragmati-ats/private-pilot/owner-password`. Retain the Recruiter role and open **Backend Engineer · Private Pilot**.

```sh
pilot_dir="$HOME/.local/share/pragmati-ats/private-pilot"
docker compose --env-file "$pilot_dir/stack.env" -f "$pilot_dir/compose.yml" up --pull never --wait
docker compose --env-file "$pilot_dir/stack.env" -f "$pilot_dir/compose.yml" stop
```

Run `up` to start or resume. The dedicated Postgres volume survives `stop` and `up`. The manifest, PDFs, credentials, web bundle and aggregate results are under the owner-only state directory.

## Reproduce the pilot

From an ATS checkout, use a Python environment with PyMuPDF and httpx. Build an API image and the web bundle from the same revision. Keep the build context free of private state. The Docker configuration also expects local `postgres:16` and `caddy:2` images.

```sh
pilot_dir="$HOME/.local/share/pragmati-ats/private-pilot"
build_id=local-private-pilot
api_image="ats-private-pilot:$build_id"

docker build --build-arg "GIT_COMMIT=$build_id" -t "$api_image" -f Dockerfile.api .
npm --prefix web ci
VITE_MOCK=0 npm --prefix web run build

python silver/private_pilot_stack.py --state "$pilot_dir" \
  --api-image "$api_image" --build-id "$build_id"
cp -R web/dist "$pilot_dir/dist"
python silver/private_pilot.py prepare --state "$pilot_dir" \
  --source .agents/local/silver
docker compose --env-file "$pilot_dir/stack.env" -f "$pilot_dir/compose.yml" up --pull never --wait
python silver/private_pilot.py import --state "$pilot_dir"
python silver/private_pilot.py verify --state "$pilot_dir"
```

Use `--port` and `--project` at configuration time for a second separate local stack. For an existing one, `--update` applies a new image and build ID while preserving its project, database and credentials. Build and replace its `dist` bundle from the matching revision and run `up` again.

The API and database have their own internal Docker network. The owner-authenticated Caddy gateway publishes only the selected loopback port. First screens and manual second checks use mock AI. The gateway limits page assets and API connections to the local origin and allows the original PDF viewer to display a local browser blob.

Preparation applies the ATS scrubber, the benchmark's contact scrubber and additional contact checks before rendering. It holds back rows with residual contact matches or unreadable PDFs. It checks source IDs, selected-row IDs, exact masked text and near-duplicate overlap against the pool. Near-duplicate detection uses 78% containment of five-word shingles where the smaller text has at least 40 shingles. The ATS reads each PDF back and checks that its text survived formatting. These checks establish distinct source records and ATS candidates. Identity uniqueness across unrelated anonymous source records remains unknown.

The import exercises demand creation, PDF upload, screening-run progress, ranked rows, band filters, evidence and cost-free reweighting. The results describe the local workflow under deterministic mock screening on a sample of historical applicant profiles.
