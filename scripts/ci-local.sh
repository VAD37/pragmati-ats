#!/bin/sh
# Local CI: the same checks as .github/workflows/ci.yml, run on this machine.
# GitHub Actions minutes ran out on 14 Dec (owner commit 6fab919), so this is the gate now.
#
#   scripts/ci-local.sh             run every check on a clean copy of HEAD
#   scripts/ci-local.sh --promote   ...and, only if all pass, move `live` to HEAD and run the deploy check
#
# It checks a clean `git worktree` of HEAD, so other agents' uncommitted edits cannot make it pass or fail.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
SHA=$(git -C "$ROOT" rev-parse HEAD)
WT="${TMPDIR:-/tmp}/ats-ci-$SHA"
PG=ats-ci-pg
PORT=55499

cleanup() {
  docker rm -f "$PG" >/dev/null 2>&1 || true
  git -C "$ROOT" worktree remove --force "$WT" >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "== local CI on $SHA"
git -C "$ROOT" worktree add --detach "$WT" "$SHA" >/dev/null
cd "$WT"

docker rm -f "$PG" >/dev/null 2>&1 || true
docker run -d --name "$PG" -e POSTGRES_USER=ats -e POSTGRES_PASSWORD=ats -e POSTGRES_DB=ats -p "$PORT:5432" postgres:16 >/dev/null
until docker exec "$PG" pg_isready -U ats >/dev/null 2>&1; do sleep 1; done

echo "== python"
uv sync --frozen -q
uv run ruff check core adapters scripts
ATS_AI=mock DATABASE_URL="postgresql://ats:ats@localhost:$PORT/ats" uv run pytest -q

echo "== web"
(cd web && npm ci --silent && npx tsc --noEmit && npx vitest run && npm run build)

echo "== shared-core"
uv run python scripts/shared_core.py

echo "== guard-eval"
ATS_AI=mock uv run python scripts/guard_eval.py

echo "== all checks passed on $SHA"

if [ "${1:-}" = "--promote" ]; then
  git -C "$ROOT" push origin "$SHA:refs/heads/live"
  echo "== live -> $SHA; waiting for the node to deploy"
  uv run python scripts/deploy_check.py "$SHA" --timeout-min 25
fi
