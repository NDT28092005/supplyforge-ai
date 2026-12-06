#!/usr/bin/env bash
set -euo pipefail

# Starts a private-only staging runtime, captures a small smoke run and a
# bounded burst run, then always invokes down.sh. It must only be used for an
# approved disposable staging window; it is not a production load test.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_DIR="$(cd "${ROOT_DIR}/../.." && pwd)"
REGION="ap-southeast-1"
PROFILE="supplyforge-dev"
CLUSTER="sf-staging"
ARTIFACT_DIR="${REPO_DIR}/ops/loadtest/artifacts/aws-private-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "${ARTIFACT_DIR}"

cd "${ROOT_DIR}"

cleanup_done=0
k6_threshold_failed=0
cleanup() {
  local exit_code=$?
  if [[ "${cleanup_done}" == "1" ]]; then
    return
  fi
  cleanup_done=1
  trap - EXIT INT TERM
  echo "Cleaning up disposable evaluation runtime (exit=${exit_code})..." >&2
  bash "${ROOT_DIR}/scripts/down.sh" || echo "Cleanup failed; run infra/terraform/scripts/down.sh immediately." >&2
  exit "${exit_code}"
}
trap cleanup EXIT INT TERM

terraform apply -auto-approve \
  -var='enable_nat_gateways=true' \
  -var='database_enabled=true' \
  -var='redis_enabled=true' \
  -var='enable_evaluation_harness=false' \
  -var='api_desired_count=0' \
  -var='worker_desired_count=0'

aws rds wait db-instance-available \
  --profile "${PROFILE}" --region "${REGION}" \
  --db-instance-identifier sf-staging-mysql

bash "${ROOT_DIR}/scripts/migrate.sh"

terraform apply -auto-approve \
  -var='enable_nat_gateways=true' \
  -var='database_enabled=true' \
  -var='redis_enabled=true' \
  -var='enable_evaluation_harness=true' \
  -var='enable_autoscaling=true' \
  -var='api_max_count=2' \
  -var='api_desired_count=1' \
  -var='worker_desired_count=1'

mapfile -t harness_context < <(terraform output -json | node -e '
  let input = "";
  process.stdin.on("data", (chunk) => { input += chunk; });
  process.stdin.on("end", () => {
    const result = JSON.parse(input).evaluation_harness.value;
    console.log(result.security_group_id);
    console.log(result.k6_task_definition_arn);
    console.log(result.capture_task_definition_arn);
  });
')

evaluation_security_group="${harness_context[0]}"
k6_task_definition="${harness_context[1]}"
capture_task_definition="${harness_context[2]}"
subnets="$(terraform output -json | node -e '
  let input = "";
  process.stdin.on("data", (chunk) => { input += chunk; });
  process.stdin.on("end", () => console.log(JSON.parse(input).private_app_subnet_ids.value.join(",")));
')"

aws ecs wait services-stable --profile "${PROFILE}" --region "${REGION}" \
  --cluster "${CLUSTER}" \
  --services sf-staging-api sf-staging-worker sf-staging-evaluation-prometheus

capture_service_state() {
  aws ecs describe-services --profile "${PROFILE}" --region "${REGION}" \
    --cluster "${CLUSTER}" --services sf-staging-api sf-staging-worker sf-staging-evaluation-prometheus \
    --query 'services[].{service:serviceName,desired:desiredCount,running:runningCount,pending:pendingCount,deployments:deployments[0].rolloutState}' \
    --output json
}

task_status() {
  node -e '
    const task = JSON.parse(require("fs").readFileSync(process.argv[1], "utf8"));
    process.stdout.write(`${task.tasks[0].lastStatus}\n`);
  ' "$1"
}

task_container_field() {
  node -e '
    const task = JSON.parse(require("fs").readFileSync(process.argv[1], "utf8"));
    const container = task.tasks[0].containers.find((value) => value.name === process.argv[2]);
    process.stdout.write(`${container?.[process.argv[3]] ?? ""}\n`);
  ' "$1" "$2" "$3"
}

# ECS DescribeTasks does not consistently return container.logStreamName for
# Fargate tasks. With the awslogs stream prefix configured in Terraform, the
# stream name is deterministic: <prefix>/<container>/<task-id>. Deriving it
# avoids treating a successful test task as a failed run merely because that
# optional DescribeTasks field is absent.
task_log_stream() {
  local stream_prefix="$1"
  local container_name="$2"
  local task_arn="$3"
  printf '%s/%s/%s\n' "${stream_prefix}" "${container_name}" "${task_arn##*/}"
}

fetch_task_logs() {
  local log_group="$1"
  local stream_prefix="$2"
  local container_name="$3"
  local task_arn="$4"
  local destination="$5"
  local log_stream
  log_stream="$(task_log_stream "${stream_prefix}" "${container_name}" "${task_arn}")"

  # CloudWatch Logs can lag ECS task completion briefly. Retry the bounded,
  # deterministic stream rather than querying an unbounded group.
  for _attempt in {1..10}; do
    if aws logs get-log-events --profile "${PROFILE}" --region "${REGION}" \
      --log-group-name "${log_group}" --log-stream-name "${log_stream}" \
      --start-from-head --output json > "${destination}"; then
      return 0
    fi
    sleep 3
  done

  echo "Unable to retrieve CloudWatch stream ${log_stream}." >&2
  return 1
}

capacity_snapshot() {
  capture_service_state | node -e '
    let input = "";
    process.stdin.on("data", (chunk) => { input += chunk; });
    process.stdin.on("end", () => {
      console.log(JSON.stringify({ timestamp: process.argv[1], services: JSON.parse(input) }));
    });
  ' "$(date -u +%FT%TZ)"
}

capture_service_state > "${ARTIFACT_DIR}/baseline-ecs-services.json"
aws sts get-caller-identity --profile "${PROFILE}" --region "${REGION}" --output json > "${ARTIFACT_DIR}/aws-identity.json"
terraform output -json > "${ARTIFACT_DIR}/terraform-outputs.json"
git -C "${REPO_DIR}" rev-parse HEAD > "${ARTIFACT_DIR}/git-commit.txt"
date -u +%FT%TZ > "${ARTIFACT_DIR}/started-at-utc.txt"

run_k6_profile() {
  local profile_name="$1"
  local task_json="${ARTIFACT_DIR}/k6-${profile_name}-task.json"
  local capacity_jsonl="${ARTIFACT_DIR}/ecs-capacity-${profile_name}.jsonl"
  local task_arn

  task_arn="$(aws ecs run-task --profile "${PROFILE}" --region "${REGION}" \
    --cluster "${CLUSTER}" --launch-type FARGATE --task-definition "${k6_task_definition}" \
    --network-configuration "awsvpcConfiguration={subnets=[${subnets}],securityGroups=[${evaluation_security_group}],assignPublicIp=DISABLED}" \
    --overrides "{\"containerOverrides\":[{\"name\":\"k6\",\"environment\":[{\"name\":\"EVALUATION_PROFILE\",\"value\":\"${profile_name}\"}]}]}" \
    --query 'tasks[0].taskArn' --output text)"

  if [[ -z "${task_arn}" || "${task_arn}" == "None" ]]; then
    echo "Unable to start k6 ${profile_name} task." >&2
    return 1
  fi
  printf '%s\n' "${task_arn}" > "${ARTIFACT_DIR}/k6-${profile_name}-task-arn.txt"

  while :; do
    aws ecs describe-tasks --profile "${PROFILE}" --region "${REGION}" --cluster "${CLUSTER}" --tasks "${task_arn}" --output json > "${task_json}"
    capacity_snapshot >> "${capacity_jsonl}"
    last_status="$(task_status "${task_json}")"
    if [[ "${last_status}" == "STOPPED" ]]; then
      break
    fi
    sleep 15
  done

  fetch_task_logs \
    /ecs/sf-staging/evaluation-k6 k6 k6 "${task_arn}" \
    "${ARTIFACT_DIR}/k6-${profile_name}-logs.json"

  exit_code="$(task_container_field "${task_json}" k6 exitCode)"
  printf '%s\n' "${exit_code}" > "${ARTIFACT_DIR}/k6-${profile_name}-exit-code.txt"
  if [[ "${exit_code}" != "0" ]]; then
    # A k6 threshold failure is a measurement outcome, not a collection
    # failure. Continue to capture Prometheus and post-run ECS state so the
    # report can explain the outcome with the same run's evidence.
    k6_threshold_failed=1
    echo "k6 ${profile_name} exited with ${exit_code}; continuing to capture Prometheus evidence." >&2
  fi
}

run_capture() {
  local task_json="${ARTIFACT_DIR}/prometheus-capture-task.json"
  local task_arn
  task_arn="$(aws ecs run-task --profile "${PROFILE}" --region "${REGION}" \
    --cluster "${CLUSTER}" --launch-type FARGATE --task-definition "${capture_task_definition}" \
    --network-configuration "awsvpcConfiguration={subnets=[${subnets}],securityGroups=[${evaluation_security_group}],assignPublicIp=DISABLED}" \
    --query 'tasks[0].taskArn' --output text)"
  [[ -n "${task_arn}" && "${task_arn}" != "None" ]] || { echo "Unable to start Prometheus capture task." >&2; return 1; }
  aws ecs wait tasks-stopped --profile "${PROFILE}" --region "${REGION}" --cluster "${CLUSTER}" --tasks "${task_arn}"
  aws ecs describe-tasks --profile "${PROFILE}" --region "${REGION}" --cluster "${CLUSTER}" --tasks "${task_arn}" --output json > "${task_json}"
  fetch_task_logs \
    /ecs/sf-staging/evaluation-capture capture capture "${task_arn}" \
    "${ARTIFACT_DIR}/prometheus-capture-logs.json"

  exit_code="$(task_container_field "${task_json}" capture exitCode)"
  printf '%s\n' "${exit_code}" > "${ARTIFACT_DIR}/prometheus-capture-exit-code.txt"
  if [[ "${exit_code}" != "0" ]]; then
    echo "Prometheus capture exited with ${exit_code}." >&2
    return 1
  fi
}

run_k6_profile smoke
run_k6_profile burst
run_capture
capture_service_state > "${ARTIFACT_DIR}/post-burst-ecs-services.json"
date -u +%FT%TZ > "${ARTIFACT_DIR}/completed-at-utc.txt"
printf 'Evidence saved at %s\n' "${ARTIFACT_DIR}"

if [[ "${k6_threshold_failed}" != "0" ]]; then
  echo "One or more k6 profiles exceeded a configured threshold; evidence was saved before teardown." >&2
  exit 1
fi
