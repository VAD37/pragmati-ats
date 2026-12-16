#!/bin/sh
# Local CI: the same checks as .github/workflows/ci.yml, run on this machine.
# GitHub Actions minutes ran out on 14 Dec (owner commit 6fab919), so this is the gate now.
#
#   scripts/ci-local.sh             run every check on a clean copy of HEAD
#   scripts/ci-local.sh --promote   ...and, only if all pass, move `live` to HEAD and run the deploy check
#
# It checks a clean archive of HEAD, so other agents' uncommitted edits cannot make it pass or fail.
#
# Windows: the Python suite fails here for platform reasons only (symlinks, cp1252, file locks, uv's Python 3.15).
# Use scripts/ci-docker.sh from Git Bash instead: the same checks, with Python on Linux in Docker.
# It has no --promote; promote with this script on the Mac.
# ATS_CI_PYTHON=docker runs the same backend, guard and shared-core gates with Linux Python 3.12.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
SHA=$(git -C "$ROOT" rev-parse HEAD)
WT=$(mktemp -d "${TMPDIR:-/tmp}/ats-ci.XXXXXXXX")
PG=
VPID=

cleanup() {
  [ -z "$VPID" ] || kill "$VPID" >/dev/null 2>&1 || true
  [ -z "$PG" ] || docker rm -f "$PG" >/dev/null 2>&1 || true
  rm -rf -- "$WT"
}
trap cleanup EXIT

echo "== local CI on $SHA"
git -C "$ROOT" archive --output="$WT/tree.tar" "$SHA"
tar -xf "$WT/tree.tar" -C "$WT"
rm "$WT/tree.tar"
cd "$WT"

if [ "${ATS_CI_PYTHON:-native}" = docker ]; then
  # ci-docker checks a git archive of the pinned SHA and uses a private Postgres network.
  git -C "$ROOT" diff --exit-code "$SHA" -- scripts/ci-docker.sh
  sh "$ROOT/scripts/ci-docker.sh" --py-only --ref "$SHA"
else
  PG=$(docker run -d -e POSTGRES_USER=ats -e POSTGRES_PASSWORD=ats -e POSTGRES_DB=ats -p 127.0.0.1::5432 postgres:16)
  PORT=$(docker port "$PG" 5432/tcp | cut -d: -f2)
  until docker exec "$PG" pg_isready -U ats >/dev/null 2>&1; do sleep 1; done

  echo "== python"
  uv sync --frozen -q
  uv run ruff check core adapters scripts
  ATS_AI=mock DATABASE_URL="postgresql://ats:ats@localhost:$PORT/ats" uv run pytest -q
fi

echo "== web"
(cd web && npm ci --silent && npx tsc --noEmit && npx vitest run && npm run build)

echo "== ux"
# Contract before code (pilot rule U8): every screen file changed since origin/main needs a section in the contract.
UXFAIL=0
if git -C "$ROOT" rev-parse --verify -q origin/main >/dev/null; then
  MISSING=
  for f in $(git -C "$ROOT" diff --name-only --diff-filter=ACMR "origin/main...$SHA" -- web/src/core/screens/); do
    b=$(basename "$f"); b=${b%.*}
    grep -qw "$b" docs/ux/v2-contract.md || MISSING="$MISSING $b"
  done
  if [ -n "$MISSING" ]; then echo "ux: screens changed with no mention in docs/ux/v2-contract.md:$MISSING"; UXFAIL=1; fi
else
  echo "ux: origin/main required to verify the screen contract"
  exit 1
fi
# Budgets from the contract (tests/ux/metrics.py): mock UI from this clean archive, killed by its own pid.
UXPORT=$(uv run --no-project python -c "import socket; s = socket.socket(); s.bind(('127.0.0.1', 0)); print(s.getsockname()[1])")
VITE_MOCK=1 node web/node_modules/vite/bin/vite.js web --port "$UXPORT" --strictPort --mode mock >"$WT/ux-vite.log" 2>&1 &
VPID=$!
n=0
until curl -sf "http://localhost:$UXPORT/" >/dev/null 2>&1; do
  n=$((n + 1))
  if [ "$n" -gt 60 ]; then echo "ux: vite did not answer on $UXPORT"; cat "$WT/ux-vite.log"; exit 1; fi
  sleep 1
done
uv run --no-project --with playwright python -I tests/ux/metrics.py --strict --base "http://localhost:$UXPORT" || UXFAIL=1
[ "$UXFAIL" -eq 0 ] || { echo "== ux FAILED"; exit 1; }

if [ "${ATS_CI_PYTHON:-native}" != docker ]; then
  echo "== shared-core"
  uv run python scripts/shared_core.py

  echo "== guard-eval"
  ATS_AI=mock uv run python scripts/guard_eval.py
fi

echo "== all checks passed on $SHA"

if [ "${1:-}" = "--promote" ]; then
  git -C "$ROOT" push origin "$SHA:refs/heads/live"
  echo "== live -> $SHA; waiting for the node to deploy"
  uv run --no-project python scripts/deploy_check.py "$SHA" --timeout-min 25
fi
