#!/bin/sh
# Pull-based deploy. Run every 60 s by a systemd --user timer (see deploy/README.md).
# Follows branch `live` (moved by CI only after every check passes).
set -u
REPO_DIR="${REPO_DIR:-$HOME/pragmati-ats}"
BRANCH="${DEPLOY_BRANCH:-live}"
LOG="$REPO_DIR/deploy.log"
cd "$REPO_DIR" || exit 1
exec 9>"$REPO_DIR/.deploy.lock"
flock -n 9 || exit 0
log() { echo "$(date -u +%FT%TZ) $*" >> "$LOG"; }
export GIT_SSH_COMMAND="ssh -i $HOME/.ssh/ats_deploy -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new"
git fetch -q origin "$BRANCH" 2>>"$LOG" || { log "fetch failed"; exit 0; }
NEW=$(git rev-parse "origin/$BRANCH")
OLD=$(cat .deployed 2>/dev/null || echo none)
RUNNING=$(docker compose -p ats ps -q proxy 2>/dev/null | head -1)
if [ "$NEW" = "$OLD" ] && [ -n "$RUNNING" ]; then exit 0; fi
git reset -q --hard "$NEW"
export GIT_COMMIT="$NEW"
log "deploying $NEW (was $OLD)"
if docker compose -p ats -f deploy/compose.node.yml -f deploy/compose.telemetry.yml --env-file .env up -d --build --remove-orphans >>"$LOG" 2>&1; then
  echo "$NEW" > .deployed
  log "deployed $NEW"
else
  log "deploy FAILED $NEW"
fi
