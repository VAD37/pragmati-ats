#!/usr/bin/env bash
# Both demo tenants on this PC against real backends, seeded, mock AI (no key, $0).
#   scripts/local-demo.sh          build if needed, start, seed once, print the URLs (idempotent)
#   scripts/local-demo.sh --reset  also reseed both tenants (the app's own `Reset demo data` does the same)
#   scripts/local-demo.sh --down   stop and remove the containers, network and volumes
# Carbon http://localhost:5301 · Silico http://localhost:5302. Compose project `ats-local` (deploy/local/compose.yml).
# PowerShell: & "C:\Program Files\Git\bin\bash.exe" scripts/local-demo.sh
set -euo pipefail
cd "$(dirname "$0")/.."
DC=(docker compose -p ats-local -f deploy/local/compose.yml)
if [ "${1:-}" = "--down" ]; then "${DC[@]}" down -v --remove-orphans; exit 0; fi
export GIT_COMMIT="$(git rev-parse --short HEAD 2>/dev/null || echo local)"
"${DC[@]}" up -d --build
for t in carbon silico; do
  printf 'waiting for api-%s' "$t"
  for _ in $(seq 1 90); do
    if "${DC[@]}" exec -T "api-$t" python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=3)" >/dev/null 2>&1; then break; fi
    printf '.'; sleep 2
  done
  echo
  # seed when the tenant has no jobs yet (first start, or after --down), or on --reset
  n=$("${DC[@]}" exec -T "api-$t" python -c "
from ats_core.db import DB
with DB().tx(None) as c:
    c.execute('SELECT count(*) AS n FROM jobs'); print(c.fetchone()['n'])" 2>/dev/null | tail -1 || echo 0)
  if [ "${1:-}" = "--reset" ] || [ "${n:-0}" = 0 ]; then
    echo "seeding $t"; "${DC[@]}" exec -T "api-$t" python -m ats_core.reset | tail -1
  fi
done
for p in 5301 5302; do
  for _ in $(seq 1 30); do curl -fsS "http://localhost:$p/api/health" >/dev/null 2>&1 && break; sleep 1; done
done
echo
echo "Carbon Bank: http://localhost:5301"
echo "Silico:      http://localhost:5302"
