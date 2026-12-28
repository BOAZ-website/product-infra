# 월 비용 예산과 이상 비용 탐지(#243, 상위 #241·engineering-playbook#231)
# - 알림은 비용 전용 SNS 주제(us-east-1) → 기존 Discord 전달 Lambda. Budgets·Cost Explorer는 us-east-1 결제 서비스라 주제도 같은 리전에 둠
# - 경보 주제(alerts)는 import한 주제라 정책을 바꾸지 않으려고 따로 만듦
# - 예산 금액은 root에서 넘김(2026-12-22 PM 결정: 평시 80, 시즌 150달러). 기준은 budget_season이며 비우면 season_capacity를 따름(envs/prod/obs.tf)
# - 모두 새로 만드는 자원임

# 암호화하지 않음(Trivy AWS-0095 예외): 내용은 비용 금액·서비스 이름뿐이고, 서울·us-east-1 경보 주제도 같은 방식임
# 암호화하려면 Budgets·Cost Anomaly Detection이 쓸 고객 관리 KMS 키(월 1달러)와 키 정책이 필요해 이 PR 범위에서 뺌
#trivy:ignore:AWS-0095
resource "aws_sns_topic" "cost_alerts" {
  provider = aws.us_east_1

  name         = "${var.name_prefix}-cost-alerts"
  display_name = "${var.name_prefix}-cost-alerts"
}

# 정책은 jsonencode로 씀(mock provider 테스트에서 aws_iam_policy_document data가 JSON을 만들지 않음)
resource "aws_sns_topic_policy" "cost_alerts" {
  provider = aws.us_east_1

  arn = aws_sns_topic.cost_alerts.arn
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AccountOwnerFullAccess"
        Effect    = "Allow"
        Principal = { AWS = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:root" }
        # SNS 주제 정책은 와일드카드 action을 받지 않음(apply에서 실패). 아래는 AWS가 주제를 만들 때 붙이는 기본 정책과 같은 action임(#325)
        Action = [
          "SNS:AddPermission",
          "SNS:DeleteTopic",
          "SNS:GetTopicAttributes",
          "SNS:ListSubscriptionsByTopic",
          "SNS:Publish",
          "SNS:RemovePermission",
          "SNS:SetTopicAttributes",
          "SNS:Subscribe",
        ]
        Resource = aws_sns_topic.cost_alerts.arn
      },
      {
        Sid       = "AllowBudgetsAndCostAnomalyPublish"
        Effect    = "Allow"
        Principal = { Service = ["budgets.amazonaws.com", "costalerts.amazonaws.com"] }
        Action    = "SNS:Publish"
        Resource  = aws_sns_topic.cost_alerts.arn
        Condition = { StringEquals = { "aws:SourceAccount" = data.aws_caller_identity.current.account_id } }
      },
    ]
  })
}

resource "aws_budgets_budget" "monthly" {
  name         = "${var.name_prefix}-monthly-cost"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  # 실제 비용이 예산의 80%를 넘음
  notification {
    comparison_operator       = "GREATER_THAN"
    threshold                 = 80
    threshold_type            = "PERCENTAGE"
    notification_type         = "ACTUAL"
    subscriber_sns_topic_arns = [aws_sns_topic.cost_alerts.arn]
  }

  # 월말 예측 비용이 예산을 넘음
  notification {
    comparison_operator       = "GREATER_THAN"
    threshold                 = 100
    threshold_type            = "PERCENTAGE"
    notification_type         = "FORECASTED"
    subscriber_sns_topic_arns = [aws_sns_topic.cost_alerts.arn]
  }

  # 수신 구독(Discord)이 생긴 뒤에 발행을 시작함. 중간에 apply가 멈춰도 받을 곳 없는 알림이 생기지 않게 함
  depends_on = [aws_sns_topic_policy.cost_alerts, aws_sns_topic_subscription.discord_cost]
}

# 서비스별 비용을 학습해 평소와 다른 증가를 찾음. 계정당 서비스 모니터는 1개만 만들 수 있음(2026-12-22 조회 시 없음)
resource "aws_ce_anomaly_monitor" "services" {
  name              = "${var.name_prefix}-services"
  monitor_type      = "DIMENSIONAL"
  monitor_dimension = "SERVICE"
}

resource "aws_ce_anomaly_subscription" "services" {
  name             = "${var.name_prefix}-cost-anomaly"
  frequency        = "IMMEDIATE" # SNS 구독자는 IMMEDIATE만 가능
  monitor_arn_list = [aws_ce_anomaly_monitor.services.arn]

  subscriber {
    type    = "SNS"
    address = aws_sns_topic.cost_alerts.arn
  }

  # 이상 1건의 추정 영향 금액이 기준 이상일 때만 알림
  threshold_expression {
    dimension {
      key           = "ANOMALY_TOTAL_IMPACT_ABSOLUTE"
      match_options = ["GREATER_THAN_OR_EQUAL"]
      values        = [tostring(var.cost_anomaly_threshold_usd)]
    }
  }

  # 수신 구독(Discord)이 생긴 뒤에 발행을 시작함. 중간에 apply가 멈춰도 받을 곳 없는 알림이 생기지 않게 함
  depends_on = [aws_sns_topic_policy.cost_alerts, aws_sns_topic_subscription.discord_cost]
}

resource "aws_sns_topic_subscription" "discord_cost" {
  provider = aws.us_east_1

  topic_arn = aws_sns_topic.cost_alerts.arn
  protocol  = "lambda"
  endpoint  = aws_lambda_function.discord_notify.arn

  # 첫 apply에서 비동기 설정(재시도 0회, 실패 시 대상)보다 먼저 이벤트가 들어오지 않게 함
  depends_on = [aws_lambda_permission.discord_notify, aws_lambda_function_event_invoke_config.discord_notify]
}
