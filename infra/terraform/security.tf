resource "aws_security_group" "alb" {
  name        = "sf-staging-alb-sg"
  description = "Public HTTPS entry point for SupplyForge staging"
  vpc_id      = aws_vpc.main.id

  ingress {
    description = "HTTPS from the internet"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "HTTP redirect to HTTPS"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_security_group" "api" {
  name        = "sf-staging-api-sg"
  description = "Fargate API tasks; traffic only from the staging ALB"
  vpc_id      = aws_vpc.main.id

  ingress {
    description     = "API traffic from ALB"
    from_port       = 8080
    to_port         = 8080
    protocol        = "tcp"
    security_groups = [aws_security_group.alb.id]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  # The disposable evaluation harness adds and removes its ingress through
  # aws_vpc_security_group_ingress_rule below. Keeping the base service's
  # inline rule state untouched prevents Terraform from racing that temporary
  # rule during teardown.
  lifecycle {
    ignore_changes = [ingress]
  }
}

resource "aws_security_group" "evaluation" {
  count       = var.enable_evaluation_harness ? 1 : 0
  name_prefix = "sf-staging-evaluation-"
  description = "Temporary private Prometheus and k6 evaluation harness"
  vpc_id      = aws_vpc.main.id

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = merge(local.tags, {
    Name      = "sf-staging-evaluation-sg"
    Lifecycle = "ephemeral-evaluation"
  })
}

# Model the temporary ingress as its own resource so Terraform revokes this
# reference before deleting the disposable evaluation security group.
resource "aws_vpc_security_group_ingress_rule" "evaluation_to_api" {
  count = var.enable_evaluation_harness ? 1 : 0

  description                  = "Private traffic from the time-bounded evaluation harness"
  security_group_id            = aws_security_group.api.id
  referenced_security_group_id = aws_security_group.evaluation[0].id
  ip_protocol                  = "tcp"
  from_port                    = 8080
  to_port                      = 8080
}

# Prometheus is queried by a short-lived capture task that uses the same
# evaluation security group. Allow only this private, intra-harness path;
# the monitoring endpoint remains inaccessible from outside the VPC.
resource "aws_vpc_security_group_ingress_rule" "evaluation_to_prometheus" {
  count = var.enable_evaluation_harness ? 1 : 0

  description                  = "Private Prometheus queries inside the evaluation harness"
  security_group_id            = aws_security_group.evaluation[0].id
  referenced_security_group_id = aws_security_group.evaluation[0].id
  ip_protocol                  = "tcp"
  from_port                    = 9090
  to_port                      = 9090
}

resource "aws_security_group" "worker" {
  name        = "sf-staging-worker-sg"
  description = "Fargate workers without inbound application traffic"
  vpc_id      = aws_vpc.main.id

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_security_group" "rds" {
  name        = "sf-staging-rds-sg"
  description = "MySQL access only from SupplyForge API and workers"
  vpc_id      = aws_vpc.main.id

  ingress {
    description     = "MySQL from API tasks"
    from_port       = 3306
    to_port         = 3306
    protocol        = "tcp"
    security_groups = [aws_security_group.api.id]
  }

  ingress {
    description     = "MySQL from worker tasks"
    from_port       = 3306
    to_port         = 3306
    protocol        = "tcp"
    security_groups = [aws_security_group.worker.id]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_security_group" "redis" {
  name        = "sf-staging-redis-sg"
  description = "Redis access only from SupplyForge API and workers"
  vpc_id      = aws_vpc.main.id

  ingress {
    description     = "Redis from API tasks"
    from_port       = 6379
    to_port         = 6379
    protocol        = "tcp"
    security_groups = [aws_security_group.api.id]
  }

  ingress {
    description     = "Redis from worker tasks"
    from_port       = 6379
    to_port         = 6379
    protocol        = "tcp"
    security_groups = [aws_security_group.worker.id]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
