#!/usr/bin/env bash
# Usage: stress_container.sh TRUSTED_LOCAL_API_IMAGE carbon|silico smoke|matrix|endurance|demo OUTPUT_DIR [driver args]
# Allocates private loopback-only containers. Never passes through provider credentials or a shared DB.
set -euo pipefail

image=${1:?local API image}
tenant=${2:?tenant}
mode=${3:?mode}
out=${4:?new evidence directory}
shift 4
case $tenant in carbon|silico) ;; *) exit 2 ;; esac
case $mode in smoke|matrix|endurance|demo) ;; *) exit 2 ;; esac
root=$(cd "$(dirname "$0")" && pwd)
mkdir "$out"
out=$(cd "$out" && pwd)
run="ats-stress-${tenant}-${mode}-$$"
db="$run-db"
api="$run-api"
client="$run-driver"
cache=${STRESS_CACHE_SECONDS:-20}
showcase_pool=${STRESS_SHOWCASE_POOL:-off}
case $showcase_pool in on|off) ;; *) echo "STRESS_SHOWCASE_POOL must be on or off" >&2; exit 2 ;; esac
api_cpu=${STRESS_API_CPU:-1.2}
db_cpu=${STRESS_DB_CPU:-0.65}
driver_cpu=${STRESS_DRIVER_CPU:-0.35}
api_mem=${STRESS_API_MEMORY:-300m}
db_mem=${STRESS_DB_MEMORY:-200m}
db_image=${STRESS_DB_IMAGE:-postgres:16}
allow_rpi=${STRESS_PI_GUARD:-auto}
temp_path=/sys/class/thermal/thermal_zone0/temp
monitor_pid=''
containers_started=0
owned="ats.stress.owner=$run"

snapshot() {
  {
    for service in "$api" "$db" "$client"; do
      docker inspect --format '{{.Name}} running={{.State.Running}} exit={{.State.ExitCode}} oom={{.State.OOMKilled}} restarts={{.RestartCount}}' "$service" 2>/dev/null || true
      docker exec "$service" sh -c '
        for p in memory.current memory.peak memory.max memory.events cpu.stat; do
          if [ -r /sys/fs/cgroup/$p ]; then printf "%s " "$p"; tr "\n" ";" </sys/fs/cgroup/$p; echo; fi
        done
        for p in memory.usage_in_bytes memory.max_usage_in_bytes memory.failcnt memory.oom_control; do
          if [ -r /sys/fs/cgroup/memory/$p ]; then printf "%s " "$p"; tr "\n" ";" </sys/fs/cgroup/memory/$p; echo; fi
        done
      ' 2>/dev/null || true
    done
  }
}

cleanup() {
  local rc=$?
  trap - EXIT
  set +e
  if [[ -n $monitor_pid ]]; then
    kill "$monitor_pid" 2>/dev/null
    wait "$monitor_pid" 2>/dev/null
  fi
  if ((containers_started)); then
    snapshot > "$out/containers-final.txt"
    docker logs --tail 80 "$api" > "$out/api-tail.log" 2>&1
    docker logs --tail 60 "$db" > "$out/db-tail.log" 2>&1
    ids=$(docker ps -aq --filter "label=$owned")
    if [[ -n $ids ]]; then
      # Docker IDs are newline-delimited and cannot contain shell metacharacters.
      docker rm -fv $ids >/dev/null
    fi
  fi
  trap - INT TERM HUP
  printf '%s\n' "$rc" > "$out/exit-code.txt"
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

for filename in stress_capacity.py stress_documents.py; do
  test -r "$root/$filename"
done

if [[ $allow_rpi == auto ]]; then
  if [[ -r $temp_path && -r /proc/meminfo ]] && command -v vcgencmd >/dev/null; then
    allow_rpi=yes
  else
    allow_rpi=no
  fi
fi
case $allow_rpi in yes|no) ;; *) exit 2 ;; esac

host_sample() {
  local mem swap_out load temp throttling cpu
  mem=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)
  swap_out=$(awk '/^pswpout / {print $2}' /proc/vmstat)
  load=$(awk '{print $1}' /proc/loadavg)
  temp=$(cat "$temp_path")
  throttling=$(vcgencmd get_throttled 2>/dev/null || true)
  cpu=$(awk '/^cpu / { printf "%.0f %s %s\n", $2 + $3 + $4 + $5 + $6 + $7 + $8 + $9, $5, $6; exit }' /proc/stat)
  printf '%s %s %s %s %s %s\n' "$mem" "$swap_out" "$load" "$temp" "${throttling:-unknown}" "$cpu"
}

{
  date -u '+%FT%TZ'
  hostname
  uname -sm
  docker info --format 'Docker host architecture={{.Architecture}} CPUs={{.NCPU}} memory_bytes={{.MemTotal}} cgroup={{.CgroupVersion}}'
  docker image inspect "$image" "$db_image" --format 'Image {{.Id}} platform={{.Os}}/{{.Architecture}} tags={{.RepoTags}}'
  printf 'tenant=%s mode=%s api_cpu=%s db_cpu=%s driver_cpu=%s api_mem=%s db_mem=%s response_cache_s=%s showcase_pool=%s pi_guard=%s\n' \
    "$tenant" "$mode" "$api_cpu" "$db_cpu" "$driver_cpu" "$api_mem" "$db_mem" "$cache" "$showcase_pool" "$allow_rpi"
} | tee "$out/environment.txt"

if [[ $allow_rpi == yes ]]; then
  printf 'timestamp MemAvailable_kib swap_out_pages load1 temperature_millicelsius throttle_flags interval_idle_pct interval_iowait_pct\n' > "$out/host-resources.txt"
  read -r mem swap0 load temp throttle cpu0 idle0 wait0 < <(host_sample)
  printf '%s %s %s %s %s %s NA NA\n' "$(date -u '+%FT%TZ')" "$mem" "$swap0" "$load" "$temp" "$throttle" >> "$out/host-resources.txt"
  initial_throttle=${throttle#throttled=}
  if [[ ! $initial_throttle =~ ^0x[[:xdigit:]]+$ ]] || ((mem < 1100000 || temp >= 70000 || (initial_throttle & 0xF))); then
    echo "Insufficient shared-host headroom at startup" | tee "$out/guard-abort.txt" >&2
    exit 2
  fi
elif command -v pmset >/dev/null; then
  { pmset -g therm; memory_pressure -Q; } > "$out/mac-thermal.txt" 2>&1 || true
fi

containers_started=1
docker run --pull=never -d --name "$db" --label "$owned" --network none \
  --cpus "$db_cpu" --memory "$db_mem" --memory-swap "$db_mem" \
  -e POSTGRES_USER=ats -e POSTGRES_PASSWORD=synthetic -e POSTGRES_DB=ats_stress \
  "$db_image" postgres -c shared_buffers=32MB -c max_connections=40 -c work_mem=4MB > /dev/null
for i in {1..60}; do
  if docker exec "$db" pg_isready -q -h 127.0.0.1 -U ats -d ats_stress; then break; fi
  sleep 1
done
docker exec "$db" pg_isready -q -h 127.0.0.1 -U ats -d ats_stress

docker run --pull=never -d --name "$api" --label "$owned" --network "container:$db" \
  --cpus "$api_cpu" --memory "$api_mem" --memory-swap "$api_mem" \
  --no-healthcheck -e ATS_TENANT="$tenant" -e ATS_AI=mock -e ANTHROPIC_API_KEY= \
  -e APP_SECRET_KEY=synthetic -e PORT=8000 -e ATS_PROBE_LOOP=0 -e ATS_OUTBOX_LOOP=1 \
  -e ATS_AUTOMATED_AI=off -e ATS_READ_CACHE_S="$cache" -e ATS_SHOWCASE_POOL="$showcase_pool" \
  -e DATABASE_URL=postgresql://ats:synthetic@127.0.0.1:5432/ats_stress \
  "$image" >/dev/null
for i in {1..120}; do
  if docker exec "$api" python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2)" >/dev/null 2>&1; then break; fi
  if [[ $(docker inspect --format '{{.State.Running}}' "$api") != true ]]; then
    echo "Mock API exited before health check" >&2
    exit 1
  fi
  sleep 1
done

docker create --pull=never --name "$client" --label "$owned" --network "container:$db" \
  --cpus "$driver_cpu" --memory 160m --memory-swap 160m --no-healthcheck \
  -v "$root/stress_capacity.py:/stress/stress_capacity.py:ro" \
  -v "$root/stress_documents.py:/stress/stress_documents.py:ro" \
  "$image" python -u /stress/stress_capacity.py "$mode" "$@" >/dev/null

monitor() {
  local n=0 old_swap=${swap0:-0} old_cpu=${cpu0:-0} old_idle=${idle0:-0} old_wait=${wait0:-0}
  local mem swap_out load temp throttling flags cpu idle wait delta idle_pct=100 wait_pct=0 pressure_intervals=0
  while true; do
    if [[ $allow_rpi == yes ]]; then
      read -r mem swap_out load temp throttling cpu idle wait < <(host_sample)
      delta=$((cpu - old_cpu))
      if ((delta > 0)); then
        idle_pct=$((100 * (idle - old_idle) / delta))
        wait_pct=$((100 * (wait - old_wait) / delta))
      fi
      if ((wait_pct >= 30 || idle_pct < 10)); then
        pressure_intervals=$((pressure_intervals + 1))
      else
        pressure_intervals=0
      fi
      printf '%s %s %s %s %s %s %s %s\n' "$(date -u '+%FT%TZ')" \
        "$mem" "$swap_out" "$load" "$temp" "$throttling" "$idle_pct" "$wait_pct" >> "$out/host-resources.txt"
      old_cpu=$cpu
      old_idle=$idle
      old_wait=$wait
      flags=${throttling#throttled=}
      if [[ ! $flags =~ ^0x[[:xdigit:]]+$ ]] ||
         ((mem < 620000 || temp >= 75000 || swap_out - old_swap >= 8192 || pressure_intervals >= 2 || (flags & 0xF) || flags != initial_throttle)); then
        printf 'host pressure mem_kib=%s temp_millicelsius=%s swap_out_delta=%s throttle=%s idle_pct=%s iowait_pct=%s\n' \
          "$mem" "$temp" "$((swap_out - old_swap))" "$throttling" "$idle_pct" "$wait_pct" > "$out/guard-abort.txt"
        docker stop --time 1 "$client" "$api" "$db" >/dev/null || true
        return
      fi
      old_swap=$swap_out
    fi
    if ((n % 3 == 0)); then
      {
        date -u '+%FT%TZ'
        snapshot
      } >> "$out/cgroups.txt"
    fi
    if [[ $allow_rpi == no ]] && ((n % 6 == 0)) && command -v pmset >/dev/null; then
      { date -u '+%FT%TZ'; pmset -g therm; memory_pressure -Q; } >> "$out/mac-thermal.txt" 2>&1 || true
    fi
    n=$((n + 1))
    sleep 5
  done
}
monitor &
monitor_pid=$!
set +e
docker start -a "$client" 2> >(tee "$out/driver-errors.log" >&2) | tee "$out/driver.jsonl"
attach_status=${PIPESTATUS[0]}
set -e
read -r client_state driver_status < <(docker inspect --format '{{.State.Status}} {{.State.ExitCode}}' "$client")
if [[ $client_state != exited ]]; then
  echo "Driver did not exit after its attached Docker command (CLI status $attach_status)" >&2
  exit 1
fi
if [[ -e $out/guard-abort.txt ]]; then
  cat "$out/guard-abort.txt" >&2
  exit 2
fi
docker exec "$db" psql -qAtX -U ats -d ats_stress -c \
  "select 'provider_calls=' || count(*) filter (where provider = 'anthropic' and not cache_hit), 'billed_cost_usd=' || coalesce(sum(cost_usd) filter (where provider = 'anthropic' and not cache_hit),0), 'mock_cost_usd=' || coalesce(sum(cost_usd) filter (where provider = 'mock'),0) from ai_calls" \
  | tee "$out/provider-audit.txt"
if ! grep -qxE 'provider_calls=0\|billed_cost_usd=0(\.0+)?\|mock_cost_usd=[0-9.]+' "$out/provider-audit.txt"; then
  echo "Unexpected recorded AI spend" >&2
  exit 1
fi
exit "$driver_status"
