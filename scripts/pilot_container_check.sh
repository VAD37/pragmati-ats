#!/usr/bin/env bash
# Run the mock import benchmark with the API and DB memory ceilings in compose.node.yml.
# Provide a locally built Dockerfile.api image tag. Nothing is published or connected to a live database.
set -euo pipefail
image=${1:?provide a local API image tag}
case ${2:-both} in
  both) tenants=(carbon silico) ;;
  carbon|silico) tenants=("$2") ;;
  *) echo "Expected carbon, silico or both" >&2; exit 2 ;;
esac
root=$(cd "$(dirname "$0")/.." && pwd)
docker image inspect "$image" --format 'Local test image {{.Id}} {{.Architecture}}'
docker image inspect postgres:16 --format 'Database image {{.Id}} {{.Architecture}}'
db=''
client=''
cleanup() {
  if [[ -n $client ]]; then docker container rm -f "$client" >/dev/null; fi
  if [[ -n $db ]]; then docker container rm -fv "$db" >/dev/null; fi
}
trap cleanup EXIT
db=$(docker run --pull=never -d --network none --memory 200m --memory-swap 200m \
  -e POSTGRES_USER=ats -e POSTGRES_PASSWORD=synthetic -e POSTGRES_DB=trials \
  postgres:16 postgres -c shared_buffers=32MB -c max_connections=40 -c work_mem=4MB)
for attempt in {1..45}; do
  if docker exec "$db" pg_isready -q -h 127.0.0.1 -U ats -d trials; then break; fi
  sleep 1
done
result=0
for tenant in "${tenants[@]}"; do
  docker exec "$db" createdb -U ats "ats_pilot_$tenant"
  client=$(docker create --pull=never --network "container:$db" --memory 300m --memory-swap 300m \
    --no-healthcheck -e APP_SECRET_KEY=synthetic -e "PILOT_DB=postgresql://ats:synthetic@127.0.0.1:5432/ats_pilot_$tenant" \
    -v "$root/scripts/pilot_capacity.py:/app/scripts/pilot_capacity.py:ro" "$image" \
    sh -c 'python scripts/pilot_capacity.py "$1"; rc=$?; if test -r /sys/fs/cgroup/memory.peak; then echo "API peak bytes $(cat /sys/fs/cgroup/memory.peak)"; fi; exit $rc' trial "$tenant")
  docker start -a "$client" || result=1
  docker inspect --format 'Exit {{.State.ExitCode}} OOMKilled {{.State.OOMKilled}}' "$client"
  docker container rm "$client" >/dev/null
  client=''
done
docker exec "$db" sh -c 'if test -r /sys/fs/cgroup/memory.peak; then echo "Database peak bytes $(cat /sys/fs/cgroup/memory.peak)"; fi'
exit "$result"
