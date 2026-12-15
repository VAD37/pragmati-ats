#!/bin/sh
# Reset demo data, check every seeded CV made it in, and prove the reset cost $0.00 of AI spend.
# Usage: scripts/demo-reset.sh <carbon|silico|all>   (needs NODE=user@host, optional JUMP; both can sit in .env.ops)
set -eu
T="${1:?usage: demo-reset.sh carbon|silico|all}"
[ "$T" = all ] && T="carbon silico"
cd "$(dirname "$0")/.."
[ -f .env.ops ] && { set -a; . ./.env.ops; set +a; }  # optional local overrides (JUMP, NODE)
RC=0
for t in $T; do
  case "$t" in carbon|silico) ;; *) echo "bad tenant $t" >&2; exit 2;; esac
  run() {
    ssh -o BatchMode=yes ${JUMP:+-J "$JUMP"} "${NODE:?set NODE=user@host, here or in .env.ops}" \
      "cd ~/pragmati-ats && docker compose -p ats -f deploy/compose.node.yml --env-file .env exec -T api-$t python -m ats_core.reset ${1:-}"
  }
  before=$(run --spend | tail -1 | sed 's/.*"spent_usd": *\([0-9.eE+-]*\).*/\1/')
  run
  after=$(run --spend | tail -1 | sed 's/.*"spent_usd": *\([0-9.eE+-]*\).*/\1/')
  delta=$(awk -v a="$after" -v b="$before" 'BEGIN{printf "%.4f", a-b}')
  echo "$t AI spend before \$$before, after \$$after, delta \$$delta"
  if [ "$(awk -v d="$delta" 'BEGIN{print (d > 0.00005 || d < -0.00005) ? 1 : 0}')" = 1 ]; then
    echo "FAIL $t: the reset cost money (delta \$$delta, must be \$0.00). Is ATS_AUTOMATED_AI=off on the node?" >&2
    RC=1
  else
    echo "ok   $t: reset AI spend delta \$0.00"
  fi
  uv run --no-project python scripts/seed_check.py "https://ats-$t.vad37.com" "$t" || RC=1
done
exit $RC
