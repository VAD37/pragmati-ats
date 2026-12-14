#!/usr/bin/env bash
# End-to-end walks. Usage:
#   scripts/e2e.sh local <carbon|silico|all>   build + run a throwaway stack (project ats-e2e-<tenant>), mock AI
#   scripts/e2e.sh live  <carbon|silico|all>   READ-ONLY smoke (GETs only) of ATS_CARBON_URL / ATS_SILICO_URL: no uploads, resets, toggles or AI
# Results: tests/e2e/out/<tenant>/*.png and results.json. Exit 1 if any step failed.
set -uo pipefail
MODE="${1:?usage: e2e.sh local|live carbon|silico|all}"
WHICH="${2:-all}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
E2E="$ROOT/tests/e2e"
[ -s "$HOME/.nvm/nvm.sh" ] && . "$HOME/.nvm/nvm.sh" >/dev/null 2>&1
[ "$WHICH" = all ] && WHICH="carbon silico"
# Zero AI cost on live: `live` is a read-only smoke (GETs only, scripts/live_smoke.py). Full walks run only locally with mock AI.
if [ "$MODE" = live ]; then
  RC=0
  for T in $WHICH; do
    case "$T" in carbon|silico) ;; *) echo "bad tenant $T" >&2; exit 2;; esac
    if [ "$T" = carbon ]; then BASE="${ATS_CARBON_URL:-https://ats-carbon.vad37.com}"; else BASE="${ATS_SILICO_URL:-https://ats-silico.vad37.com}"; fi
    echo "== live smoke $T against $BASE (GET only) =="
    uv run --no-project python "$ROOT/scripts/live_smoke.py" "$BASE" "$T" || RC=1
  done
  exit $RC
fi

cd "$E2E"
[ -d node_modules ] || npm install --no-audit --no-fund >/dev/null
npx playwright install chromium >/dev/null 2>&1 || true
FAIL=0

for T in $WHICH; do
  case "$T" in carbon|silico) ;; *) echo "bad tenant $T" >&2; exit 2;; esac
  rm -rf "$E2E/out/$T"
  if [ "$MODE" = local ]; then
    PORT=$([ "$T" = carbon ] && echo "${E2E_PORT_CARBON:-18081}" || echo "${E2E_PORT_SILICO:-18082}")
    PROJ="ats-e2e-$T"
    if [ -z "${WEB_DIST:-}" ]; then
      (cd "$ROOT/web" && { [ -d node_modules ] || npm ci --no-audit --no-fund >/dev/null; } && npx vite build >/dev/null) || { echo "web build failed" >&2; exit 1; }
    fi
    export WEB_DIST="${WEB_DIST:-$ROOT/web/dist}" E2E_PORT="$PORT" E2E_TENANT="$T" E2E_OPS_CODE="${E2E_OPS_CODE:-e2e-ops}"
    DC=(docker compose -p "$PROJ" -f "$E2E/compose.e2e.yml")
    cleanup() { "${DC[@]}" down -v --remove-orphans >/dev/null 2>&1; }   # by project name only, never prune
    trap cleanup EXIT
    "${DC[@]}" up -d --build || { echo "stack failed to start" >&2; "${DC[@]}" logs --tail 40 api >&2; FAIL=1; cleanup; trap - EXIT; continue; }
    BASE="http://localhost:$PORT"
    for i in $(seq 1 90); do curl -fsS "$BASE/api/health" >/dev/null 2>&1 && break; sleep 2; done
    curl -fsS "$BASE/api/health" >/dev/null 2>&1 || { echo "api never became healthy" >&2; "${DC[@]}" logs --tail 60 api >&2; FAIL=1; cleanup; trap - EXIT; continue; }
    "${DC[@]}" exec -T api python -m ats_core.reset >/dev/null 2>&1 || true   # also reset via CLI; the walk resets via API too
  fi
  echo "== walk $T against $BASE ($MODE) =="
  E2E_TENANT="$T" E2E_MODE="$MODE" E2E_BASE_URL="$BASE" npx playwright test || FAIL=1
  if [ "$MODE" = local ]; then
    if [ -n "${E2E_KEEP:-}" ]; then echo "E2E_KEEP set: stack $PROJ left up at $BASE (remove: docker compose -p $PROJ down -v)"; trap - EXIT; else cleanup; trap - EXIT; fi
  fi
done
exit $FAIL
