#!/bin/sh
# Local CI in Docker: the same checks as scripts/ci-local.sh, for machines where the Python suite cannot run
# natively (Windows: symlinks need admin, cp1252 decoding, file locks; uv there picks Python 3.15, which has no
# onnxruntime wheel). The Python section (uv sync, ruff, pytest, shared_core, guard_eval) runs on Linux in a
# python3.12 + uv container against its own Postgres 16 container on its own Docker network; the web and ux
# sections run on the host exactly as ci-local.sh runs them. Every run uses a clean copy of the commit (git archive
# piped into the container; a git worktree for web/ux), so uncommitted edits in any checkout cannot change the
# result. It removes only the containers, network and worktree it created, also on Ctrl-C. No --promote here:
# promotion stays in ci-local.sh and needs the owner's yes. Everything runs with ATS_AI=mock; no API key is passed.
#
#   scripts/ci-docker.sh                     every check (python in Docker, web + ux on the host)
#   scripts/ci-docker.sh --py-only           python section only (ruff, pytest, shared-core, guard-eval)
#   scripts/ci-docker.sh --web-only          web + ux only (host)
#   scripts/ci-docker.sh --no-ux             skip the ux section (strict UI metrics); NOT a full gate
#   scripts/ci-docker.sh --ref origin/main   check another commit instead of HEAD
#
# Runs every selected section even after a failure; the last line is `== all checks passed on <sha>` (exit 0)
# or `== FAILED: <sections> on <sha>` (exit 1). Caches: Docker volume ats-ci-uv-cache (uv), host ~/.npm (npm).
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
PY=1 WEB=1 UX=1 REF=HEAD
while [ $# -gt 0 ]; do
  case "$1" in
    --py-only) WEB=0 UX=0 ;;
    --web-only) PY=0 ;;
    --no-ux) UX=0 ;;
    --ref) REF=$2; shift ;;
    --promote) echo "ci-docker: no --promote here; use scripts/ci-local.sh --promote with the owner's yes"; exit 2 ;;
    *) echo "usage: $0 [--py-only | --web-only] [--no-ux] [--ref <rev>]"; exit 2 ;;
  esac
  shift
done
SHA=$(git -C "$ROOT" rev-parse "$REF^{commit}")
TAG="$(echo "$SHA" | cut -c1-8)-$$"
NET="ats-cid-net-$TAG"
PG="ats-cid-pg-$TAG"
PYC="ats-cid-py-$TAG"
WT="${TMPDIR:-/tmp}/ats-cid-$TAG"
PYIMG=ghcr.io/astral-sh/uv:python3.12-bookworm
UVCACHE=ats-ci-uv-cache
WTMADE=0 VPID= FAILED=

# Git Bash rewrites /paths in arguments to Windows paths; docker must get them as written.
dk() { MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' docker "$@"; }

cleanup() {
  [ -z "$VPID" ] || kill "$VPID" >/dev/null 2>&1 || true
  dk rm -f "$PYC" "$PG" >/dev/null 2>&1 || true
  dk network rm "$NET" >/dev/null 2>&1 || true
  [ "$WTMADE" -eq 0 ] || git -C "$ROOT" worktree remove --force "$WT" >/dev/null 2>&1 || true
}
trap cleanup EXIT
trap 'exit 130' INT TERM

fail() { FAILED="$FAILED $1"; echo "== $1 FAILED"; }
took() { echo "-- $1 took $(( $(date +%s) - $2 ))s"; }

echo "== docker CI on $SHA ($REF)"

if [ "$PY" -eq 1 ]; then
  T0=$(date +%s)
  # Docker's default address pools run out when many stacks are up: then take an explicit small range.
  dk network create "$NET" >/dev/null 2>&1 || dk network create --subnet "10.241.$(( $$ % 250 + 1 )).0/24" "$NET" >/dev/null
  dk run -d --name "$PG" --network "$NET" -e POSTGRES_USER=ats -e POSTGRES_PASSWORD=ats -e POSTGRES_DB=ats postgres:16 >/dev/null
  # TCP check: the init-time server listens on the unix socket only, so this waits for the real one.
  n=0
  until dk exec "$PG" pg_isready -h 127.0.0.1 -U ats >/dev/null 2>&1; do
    n=$((n + 1)); [ "$n" -le 90 ] || { echo "postgres did not start"; exit 1; }; sleep 1
  done
  # The same python steps and env as ci-local.sh, in a Linux container. The tree is a git archive of the commit
  # (LF line endings forced), unpacked inside the container; the venv lives in the container, not on a mount.
  INNER='
    mkdir -p /work && cd /work && tar -x || exit 64
    rc=0
    echo "== python"; t=$(date +%s)
    if uv sync --frozen -q && uv run ruff check core adapters scripts \
       && ATS_AI=mock DATABASE_URL="$PGURL" uv run pytest -q; then :; else rc=$((rc | 1)); fi
    echo "-- python took $(( $(date +%s) - t ))s"
    echo "== shared-core"; t=$(date +%s)
    uv run python scripts/shared_core.py || rc=$((rc | 2))
    echo "-- shared-core took $(( $(date +%s) - t ))s"
    echo "== guard-eval"; t=$(date +%s)
    ATS_AI=mock uv run python scripts/guard_eval.py || rc=$((rc | 4))
    echo "-- guard-eval took $(( $(date +%s) - t ))s"
    exit $rc'
  set +e
  git -C "$ROOT" -c core.autocrlf=false -c core.eol=lf archive "$SHA" | dk run -i --rm --name "$PYC" --network "$NET" \
    -v "$UVCACHE:/uv-cache" -e UV_CACHE_DIR=/uv-cache -e UV_LINK_MODE=copy -e UV_PROJECT_ENVIRONMENT=/opt/venv \
    -e UV_PYTHON=3.12 -e UV_PYTHON_DOWNLOADS=never -e PYTHONUNBUFFERED=1 \
    -e PGURL="postgresql://ats:ats@$PG:5432/ats" \
    "$PYIMG" sh -c "$INNER"
  RC=$?
  set -e
  [ "$RC" -ne 130 ] && [ "$RC" -ne 143 ] || exit "$RC"
  case "$RC" in
    0) ;;
    [1-7]) [ $((RC & 1)) -eq 0 ] || fail python; [ $((RC & 2)) -eq 0 ] || fail shared-core
           [ $((RC & 4)) -eq 0 ] || fail guard-eval ;;
    *) echo "python container exited $RC"; fail python-container ;;
  esac
  dk rm -f "$PG" >/dev/null 2>&1 || true
  dk network rm "$NET" >/dev/null 2>&1 || true
  took "python section (docker, incl. postgres start)" "$T0"
fi

if [ "$WEB" -eq 1 ]; then
  git -C "$ROOT" -c core.autocrlf=false worktree add --detach "$WT" "$SHA" >/dev/null
  WTMADE=1
  cd "$WT"

  echo "== web"; T0=$(date +%s)
  (cd web && npm ci --silent && npx tsc --noEmit && npx vitest run && npm run build) || fail web
  took web "$T0"

  if [ "$UX" -eq 1 ]; then
    echo "== ux"; T0=$(date +%s)
    # Verbatim from ci-local.sh: contract before code (pilot rule U8), then the strict budgets on the mock UI.
    UXFAIL=0
    if git rev-parse --verify -q origin/main >/dev/null; then
      MISSING=
      for f in $(git diff --name-only --diff-filter=ACMR origin/main...HEAD -- web/src/core/screens/); do
        b=$(basename "$f"); b=${b%.*}
        grep -qw "$b" docs/ux/v2-contract.md || MISSING="$MISSING $b"
      done
      if [ -n "$MISSING" ]; then echo "ux: screens changed with no mention in docs/ux/v2-contract.md:$MISSING"; UXFAIL=1; fi
    else
      echo "ux: origin/main not found, contract-before-code check skipped"
    fi
    UXPORT=$(uv run --no-project python -c "import socket; s = socket.socket(); s.bind(('127.0.0.1', 0)); print(s.getsockname()[1])")
    VITE_MOCK=1 node web/node_modules/vite/bin/vite.js web --port "$UXPORT" --strictPort --mode mock >"$WT/ux-vite.log" 2>&1 &
    VPID=$!
    n=0
    until curl -sf "http://localhost:$UXPORT/" >/dev/null 2>&1; do
      n=$((n + 1))
      if [ "$n" -gt 60 ]; then echo "ux: vite did not answer on $UXPORT"; cat "$WT/ux-vite.log"; UXFAIL=1; break; fi
      sleep 1
    done
    [ "$UXFAIL" -ne 0 ] || uv run --no-project --with playwright python -I tests/ux/metrics.py --strict --base "http://localhost:$UXPORT" || UXFAIL=1
    kill "$VPID" >/dev/null 2>&1 || true; VPID=
    [ "$UXFAIL" -eq 0 ] || fail ux
    took ux "$T0"
  else
    echo "== ux SKIPPED (--no-ux): this run is not a full gate"
  fi
fi

if [ -n "$FAILED" ]; then echo "== FAILED:$FAILED on $SHA"; exit 1; fi
SCOPE=
[ "$PY" -eq 1 ] || SCOPE=" (python skipped)"
[ "$WEB" -eq 1 ] || SCOPE=" (web and ux skipped)"
[ "$WEB" -eq 0 ] || [ "$UX" -eq 1 ] || SCOPE="$SCOPE (ux skipped)"
echo "== all checks passed on $SHA$SCOPE"
