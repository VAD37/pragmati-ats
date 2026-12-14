#!/bin/sh
# Reset demo data, then check every seeded CV made it in.
# Usage: scripts/demo-reset.sh <carbon|silico|all>   (runs from the Mac via the jump host)
set -eu
T="${1:?usage: demo-reset.sh carbon|silico|all}"
[ "$T" = all ] && T="carbon silico"
cd "$(dirname "$0")/.."
for t in $T; do
  case "$t" in carbon|silico) ;; *) echo "bad tenant $t" >&2; exit 2;; esac
  ssh -o BatchMode=yes -J "${JUMP:-vadpc}" "${NODE:-vad@rpi5.local}" \
    "cd ~/pragmati-ats && docker compose -p ats -f deploy/compose.node.yml --env-file .env exec -T api-$t python -m ats_core.reset"
  uv run --no-project python scripts/seed_check.py "https://ats-$t.vad37.com" "$t"
done
