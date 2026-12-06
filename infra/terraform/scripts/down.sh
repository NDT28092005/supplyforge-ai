#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

frontend_hosting_enabled=false
if terraform state list | grep -Fxq 'aws_cloudfront_distribution.frontend[0]'; then
  frontend_hosting_enabled=true
fi

# Stop every service that may hold an ENI or Cloud Map registration before
# Terraform removes its private DNS and security-group resources. AWS CLI is
# used for this first, narrowly-scoped step because the evaluation service is
# intentionally absent from the cost-safe Terraform configuration below.
region="ap-southeast-1"
profile="supplyforge-dev"
cluster="sf-staging"
services_to_wait=()

for service in sf-staging-api sf-staging-worker sf-staging-evaluation-prometheus; do
  status="$(aws ecs describe-services \
    --profile "$profile" --region "$region" --cluster "$cluster" \
    --services "$service" --query 'services[0].status' --output text 2>/dev/null || true)"
  if [[ "$status" == "ACTIVE" ]]; then
    aws ecs update-service \
      --profile "$profile" --region "$region" --cluster "$cluster" \
      --service "$service" --desired-count 0 >/dev/null
    services_to_wait+=("$service")
  fi
done

if (( ${#services_to_wait[@]} > 0 )); then
  aws ecs wait services-stable \
    --profile "$profile" --region "$region" --cluster "$cluster" \
    --services "${services_to_wait[@]}"
fi

# Cost-safe defaults remove NAT, Redis, and disposable RDS storage after all
# task writers stop. No final RDS snapshot is retained in staging.
terraform apply -auto-approve \
  -var='enable_nat_gateways=false' \
  -var='database_enabled=false' \
  -var='redis_enabled=false' \
  -var='enable_autoscaling=false' \
  -var='enable_evaluation_harness=false' \
  -var="enable_frontend_hosting=$frontend_hosting_enabled" \
  -var='api_desired_count=0' \
  -var='worker_desired_count=0'

printf '%s\n' 'Runtime removed: ECS is zero; RDS, Redis, and NAT were deleted.'
printf '%s\n' 'S3, ECR, Terraform state, and frontend hosting are preserved.'
