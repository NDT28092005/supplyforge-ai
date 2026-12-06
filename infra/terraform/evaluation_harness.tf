/*
 * Private, disposable evaluation harness.
 *
 * It is deliberately not a production monitoring plane: Prometheus, the k6
 * generator and capture task have no public ingress and are created only for
 * an approved staging test. `scripts/down.sh` removes them because the input
 * variable defaults to false.
 */

locals {
  evaluation_namespace_name      = "sf-evaluation.internal"
  evaluation_api_hostname        = "api.${local.evaluation_namespace_name}"
  evaluation_prometheus_hostname = "prometheus.${local.evaluation_namespace_name}"
  evaluation_prometheus_config   = <<-YAML
    global:
      scrape_interval: 5s
      scrape_timeout: 4s
      evaluation_interval: 5s
      external_labels:
        environment: staging-evaluation
        test_scope: private-burst
    scrape_configs:
      - job_name: prometheus
        static_configs:
          - targets: ["localhost:9090"]
      - job_name: supplyforge-api-evaluation
        metrics_path: /metrics
        static_configs:
          - targets: ["${local.evaluation_api_hostname}:8080"]
  YAML

  evaluation_k6_script = <<-JAVASCRIPT
    import http from 'k6/http';
    import { check } from 'k6';

    const baseUrl = (__ENV.BASE_URL || '').replace(/\/$/, '');
    const profile = __ENV.EVALUATION_PROFILE || 'smoke';
    if (!baseUrl) {
      throw new Error('BASE_URL is required for the private evaluation harness.');
    }

    const stages = profile === 'burst'
      ? [
        { target: 5, duration: '30s' },
        { target: 20, duration: '1m' },
        { target: 50, duration: '90s' },
        { target: 80, duration: '1m' },
        { target: 0, duration: '30s' },
      ]
      : [
        { target: 2, duration: '30s' },
        { target: 5, duration: '1m' },
        { target: 0, duration: '30s' },
      ];

    export const options = {
      discardResponseBodies: true,
      summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
      scenarios: {
        private_api_health: {
          executor: 'ramping-arrival-rate',
          startRate: 1,
          timeUnit: '1s',
          preAllocatedVUs: 30,
          maxVUs: 160,
          gracefulStop: '30s',
          stages,
        },
      },
      thresholds: {
        http_req_failed: ['rate<0.02'],
        http_req_duration: ['p(95)<800', 'p(99)<1500'],
        checks: ['rate>0.98'],
      },
    };

    export default function () {
      const live = http.get(`$${baseUrl}/health/live`, { tags: { endpoint: 'health_live' } });
      check(live, { 'health_live returns 200': (response) => response.status === 200 });
      if (__ITER % 20 === 0) {
        const ready = http.get(`$${baseUrl}/health/ready`, { tags: { endpoint: 'health_ready' } });
        check(ready, { 'health_ready returns 200': (response) => response.status === 200 });
      }
    }
  JAVASCRIPT

  evaluation_capture_command = <<-COMMAND
    end="$(date -u +%s)"
    start="$((end - 600))"
    capture() {
      label="$1"
      query="$2"
      echo "=== $${label} ==="
      curl --fail --silent --show-error --get "$${PROMETHEUS_URL}/api/v1/query_range" \
        --data-urlencode "query=$${query}" \
        --data-urlencode "start=$${start}" \
        --data-urlencode "end=$${end}" \
        --data-urlencode "step=5"
      echo
    }
    echo "capture_window_start=$${start} capture_window_end=$${end}"
    capture target_up 'up{job="supplyforge-api-evaluation"}'
    capture request_rate 'sum(rate(django_http_requests_total_by_method_total[1m]))'
    capture server_error_rate 'sum(rate(django_http_requests_total_by_status_5xx_total[1m])) / clamp_min(sum(rate(django_http_requests_total_by_method_total[1m])), 0.000001)'
    capture latency_p95 'histogram_quantile(0.95, sum(rate(django_http_requests_latency_seconds_bucket[1m])) by (le))'
    capture latency_p99 'histogram_quantile(0.99, sum(rate(django_http_requests_latency_seconds_bucket[1m])) by (le))'
  COMMAND
}

resource "aws_service_discovery_private_dns_namespace" "evaluation" {
  count       = var.enable_evaluation_harness ? 1 : 0
  name        = local.evaluation_namespace_name
  description = "Private DNS for the temporary SupplyForge staging evaluation harness"
  vpc         = aws_vpc.main.id

  tags = merge(local.tags, {
    Name      = "sf-staging-evaluation-namespace"
    Lifecycle = "ephemeral-evaluation"
  })
}

resource "aws_service_discovery_service" "evaluation_api" {
  count = var.enable_evaluation_harness ? 1 : 0
  name  = "api"

  dns_config {
    namespace_id   = aws_service_discovery_private_dns_namespace.evaluation[0].id
    routing_policy = "MULTIVALUE"
    dns_records {
      ttl  = 5
      type = "A"
    }
  }

}

resource "aws_service_discovery_service" "evaluation_prometheus" {
  count = var.enable_evaluation_harness ? 1 : 0
  name  = "prometheus"

  dns_config {
    namespace_id   = aws_service_discovery_private_dns_namespace.evaluation[0].id
    routing_policy = "MULTIVALUE"
    dns_records {
      ttl  = 5
      type = "A"
    }
  }

}

resource "aws_cloudwatch_log_group" "evaluation_prometheus" {
  count             = var.enable_evaluation_harness ? 1 : 0
  name              = "/ecs/sf-staging/evaluation-prometheus"
  retention_in_days = 7
}

resource "aws_cloudwatch_log_group" "evaluation_k6" {
  count             = var.enable_evaluation_harness ? 1 : 0
  name              = "/ecs/sf-staging/evaluation-k6"
  retention_in_days = 7
}

resource "aws_cloudwatch_log_group" "evaluation_capture" {
  count             = var.enable_evaluation_harness ? 1 : 0
  name              = "/ecs/sf-staging/evaluation-capture"
  retention_in_days = 7
}

resource "aws_ecs_task_definition" "evaluation_prometheus" {
  count                    = var.enable_evaluation_harness ? 1 : 0
  family                   = "sf-staging-evaluation-prometheus"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = "256"
  memory                   = "512"
  execution_role_arn       = aws_iam_role.execution.arn

  container_definitions = jsonencode([{
    name       = "prometheus"
    image      = "prom/prometheus:v2.51.0"
    essential  = true
    entryPoint = ["/bin/sh", "-ec"]
    command = [
      "echo \"$PROMETHEUS_CONFIG_B64\" | base64 -d > /tmp/prometheus.yml; exec /bin/prometheus --config.file=/tmp/prometheus.yml --storage.tsdb.path=/prometheus --storage.tsdb.retention.time=2h --web.enable-lifecycle",
    ]
    environment = [{
      name  = "PROMETHEUS_CONFIG_B64"
      value = base64encode(local.evaluation_prometheus_config)
    }]
    portMappings = [{
      containerPort = 9090
      hostPort      = 9090
      protocol      = "tcp"
    }]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.evaluation_prometheus[0].name
        awslogs-region        = var.aws_region
        awslogs-stream-prefix = "prometheus"
      }
    }
  }])
}

resource "aws_ecs_service" "evaluation_prometheus" {
  count           = var.enable_evaluation_harness ? 1 : 0
  name            = "sf-staging-evaluation-prometheus"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.evaluation_prometheus[0].arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = values(aws_subnet.private_app)[*].id
    security_groups  = [aws_security_group.evaluation[0].id]
    assign_public_ip = false
  }

  service_registries {
    registry_arn = aws_service_discovery_service.evaluation_prometheus[0].arn
  }

  depends_on = [aws_ecs_service.api]
}

resource "aws_ecs_task_definition" "evaluation_k6" {
  count                    = var.enable_evaluation_harness ? 1 : 0
  family                   = "sf-staging-evaluation-k6"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = "512"
  memory                   = "1024"
  execution_role_arn       = aws_iam_role.execution.arn

  container_definitions = jsonencode([{
    name       = "k6"
    image      = "grafana/k6:0.49.0"
    essential  = true
    entryPoint = ["/bin/sh", "-ec"]
    command = [
      "echo \"$K6_SCRIPT_B64\" | base64 -d > /tmp/burst.js; set +e; k6 run --summary-export=/tmp/k6-summary.json /tmp/burst.js; rc=$?; cat /tmp/k6-summary.json; exit $rc",
    ]
    environment = [
      { name = "K6_SCRIPT_B64", value = base64encode(local.evaluation_k6_script) },
      { name = "BASE_URL", value = "http://${local.evaluation_api_hostname}:8080" },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.evaluation_k6[0].name
        awslogs-region        = var.aws_region
        awslogs-stream-prefix = "k6"
      }
    }
  }])
}

resource "aws_ecs_task_definition" "evaluation_capture" {
  count                    = var.enable_evaluation_harness ? 1 : 0
  family                   = "sf-staging-evaluation-capture"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = "256"
  memory                   = "512"
  execution_role_arn       = aws_iam_role.execution.arn

  container_definitions = jsonencode([{
    name       = "capture"
    image      = "curlimages/curl:8.6.0"
    essential  = true
    entryPoint = ["/bin/sh", "-ec"]
    command    = [local.evaluation_capture_command]
    environment = [{
      name  = "PROMETHEUS_URL"
      value = "http://${local.evaluation_prometheus_hostname}:9090"
    }]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.evaluation_capture[0].name
        awslogs-region        = var.aws_region
        awslogs-stream-prefix = "capture"
      }
    }
  }])
}
