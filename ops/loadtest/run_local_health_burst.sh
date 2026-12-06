#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BACKEND_DIR="${ROOT_DIR}/backend"
RUN_ID="local-wsl2-$(date -u +%Y%m%dT%H%M%SZ)"
ARTIFACT_DIR="${ROOT_DIR}/ops/loadtest/artifacts/${RUN_ID}"
BACKEND_PORT="${BACKEND_PORT:-8080}"
BURST_TARGET_RPS="${BURST_TARGET_RPS:-800}"
CAPACITY_RPS="${CAPACITY_RPS:-80}"
CAPACITY_HOLD_SECONDS="${CAPACITY_HOLD_SECONDS:-90}"
PROFILES="${PROFILES:-smoke,burst}"
BACKEND_PID=""
SAMPLER_PID=""

mkdir -p "${ARTIFACT_DIR}"

cleanup() {
  local code=$?
  if [[ -n "${SAMPLER_PID}" ]] && kill -0 "${SAMPLER_PID}" 2>/dev/null; then
    kill "${SAMPLER_PID}" 2>/dev/null || true
    wait "${SAMPLER_PID}" 2>/dev/null || true
  fi
  if [[ -n "${BACKEND_PID}" ]] && kill -0 "${BACKEND_PID}" 2>/dev/null; then
    kill "${BACKEND_PID}" 2>/dev/null || true
    wait "${BACKEND_PID}" 2>/dev/null || true
  fi
  exit "${code}"
}
trap cleanup EXIT INT TERM

if ! "${BACKEND_DIR}/.venv/bin/gunicorn" --version >/dev/null 2>&1; then
  echo "Gunicorn is unavailable at ${BACKEND_DIR}/.venv/bin/gunicorn" >&2
  exit 1
fi
if ! docker info >/dev/null 2>&1; then
  echo "Docker daemon is unavailable." >&2
  exit 1
fi
if ss -ltn "( sport = :${BACKEND_PORT} )" | grep -q ":${BACKEND_PORT}"; then
  echo "Port ${BACKEND_PORT} is already in use." >&2
  exit 1
fi

node -e '
  const fs = require("fs");
  const os = require("os");
  const cpu = os.cpus()[0] || {};
  fs.writeFileSync(process.argv[1], JSON.stringify({
    hostname: os.hostname(), platform: `${os.type()} ${os.release()}`,
    cpuModel: cpu.model || "unknown", logicalCpuCount: os.cpus().length,
    totalMemoryBytes: os.totalmem(), availableMemoryBytes: os.freemem(),
  }, null, 2));
' "${ARTIFACT_DIR}/host.json"
{
  uname -a
  lscpu
  free -h
  docker version --format '{{json .Server}}'
} > "${ARTIFACT_DIR}/host-infrastructure.txt"
date -u +%FT%TZ > "${ARTIFACT_DIR}/started-at-utc.txt"

(
  cd "${BACKEND_DIR}"
  export APP_ENV=development
  export USE_SQLITE=1
  export SQLITE_PATH="${BACKEND_DIR}/db.sqlite3"
  export USE_LOCMEM_CACHE=1
  # k6 reaches the local server through Docker's host gateway. Scope this
  # host allowlist to the disposable test process; do not alter .env files.
  export ALLOWED_HOSTS="localhost,127.0.0.1,host.docker.internal"
  exec "${BACKEND_DIR}/.venv/bin/gunicorn" config.wsgi:application \
    --bind "0.0.0.0:${BACKEND_PORT}" \
    --workers 3 \
    --graceful-timeout 30 \
    --timeout 120 \
    --keep-alive 5 \
    --max-requests 1000 \
    --max-requests-jitter 50 \
    --access-logfile - \
    --error-logfile -
) > "${ARTIFACT_DIR}/gunicorn.log" 2>&1 &
BACKEND_PID=$!

for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${BACKEND_PORT}/health/live" > "${ARTIFACT_DIR}/health-before.json"; then
    break
  fi
  sleep 1
done
if ! test -s "${ARTIFACT_DIR}/health-before.json"; then
  echo "Local backend did not become ready. Review ${ARTIFACT_DIR}/gunicorn.log" >&2
  exit 1
fi

curl -fsS "http://127.0.0.1:${BACKEND_PORT}/metrics" > "${ARTIFACT_DIR}/metrics-before.prom"

(
  printf 'timestamp_utc\tload1\tmem_available_kib\tgunicorn_cpu_pct\tgunicorn_rss_kib\tgunicorn_processes\thost_total_kib\n'
  while kill -0 "${BACKEND_PID}" 2>/dev/null; do
    ts="$(date -u +%FT%TZ)"
    load1="$(awk '{print $1}' /proc/loadavg)"
    mem_available="$(awk '/MemAvailable:/ {print $2}' /proc/meminfo)"
    mem_total="$(awk '/MemTotal:/ {print $2}' /proc/meminfo)"
    read -r g_cpu g_rss g_count < <(ps -C gunicorn -o %cpu= -o rss= 2>/dev/null | awk '
      {cpu += $1; rss += $2; count += 1}
      END {printf "%.2f %.0f %d\n", cpu + 0, rss + 0, count + 0}
    ')
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "${ts}" "${load1}" "${mem_available}" "${g_cpu}" "${g_rss}" "${g_count}" "${mem_total}"
    sleep 1
  done
) > "${ARTIFACT_DIR}/resource-samples.tsv" &
SAMPLER_PID=$!

run_profile() {
  local profile="$1"
  local name="sf_local_k6_${profile}_${RUN_ID//[^a-zA-Z0-9]/}"
  set +e
  docker run --rm --name "${name}" --user "$(id -u):$(id -g)" \
    --add-host=host.docker.internal:host-gateway \
    -v "${ROOT_DIR}/ops/loadtest:/scripts:ro" \
    -v "${ARTIFACT_DIR}:/results" \
    grafana/k6:0.49.0 run \
      --summary-export "/results/k6-${profile}-summary.json" \
      -e "BASE_URL=http://host.docker.internal:${BACKEND_PORT}" \
      -e "PROFILE=${profile}" \
      -e "BURST_TARGET_RPS=${BURST_TARGET_RPS}" \
      -e "CAPACITY_RPS=${CAPACITY_RPS}" \
      -e "CAPACITY_HOLD_SECONDS=${CAPACITY_HOLD_SECONDS}" \
      /scripts/k6_local_health_burst.js \
      > "${ARTIFACT_DIR}/k6-${profile}.log" 2>&1
  local status=$?
  set -e
  printf '%s\n' "${status}" > "${ARTIFACT_DIR}/k6-${profile}-exit-code.txt"
  if [[ ! -f "${ARTIFACT_DIR}/k6-${profile}-summary.json" ]]; then
    echo "k6 did not create a summary for ${profile}." >&2
    return 1
  fi
}

IFS=',' read -r -a profile_list <<< "${PROFILES}"
for profile in "${profile_list[@]}"; do
  case "${profile}" in
    smoke|burst|capacity) run_profile "${profile}" ;;
    *) echo "Unknown profile: ${profile}" >&2; exit 2 ;;
  esac
done
sleep 20

curl -fsS "http://127.0.0.1:${BACKEND_PORT}/metrics" > "${ARTIFACT_DIR}/metrics-after.prom"
curl -fsS 'http://127.0.0.1:9090/api/v1/targets?state=active' > "${ARTIFACT_DIR}/prometheus-targets.json" || true
curl -fsS -G 'http://127.0.0.1:9090/api/v1/query_range' \
  --data-urlencode 'query=up{job="django-backend-local"}' \
  --data-urlencode "start=$(date -u -d '10 minutes ago' +%s)" \
  --data-urlencode "end=$(date -u +%s)" \
  --data-urlencode 'step=5' > "${ARTIFACT_DIR}/prometheus-backend-up.json" || true

date -u +%FT%TZ > "${ARTIFACT_DIR}/completed-at-utc.txt"
if [[ "${PROFILES}" == "smoke,burst" ]]; then
  node "${ROOT_DIR}/ops/loadtest/summarize_local_health_burst.mjs" "${ARTIFACT_DIR}"
fi
printf '%s\n' "${ARTIFACT_DIR}"
