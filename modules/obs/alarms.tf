# CloudWatch 경보(OBS-01-02, OBS-01-04)
# - EC2·RDS 경보 12개는 콘솔로 이미 만든 것을 import함. 현행 설정(회복 알림은 RDS 저장 공간·여유 메모리만) 그대로 둠
# - 평시에는 ALB가 없어 ALB·Target Group 경보는 만들지 않음. 헬스체크·5xx는 CloudFront 지표로 새로 만듦

# 경보 대상 조회(OBS-01-05: 조회만 하고 바꾸지 않음)
# EC2-B는 평시 중지 상태라 상태 조건 없이 Name 태그로만 찾음
data "aws_instance" "ec2" {
  for_each = var.ec2_names

  filter {
    name   = "tag:Name"
    values = [each.value]
  }
}

data "aws_db_instance" "main" {
  db_instance_identifier = var.db_instance_identifier
}

locals {
  alarm_actions    = [aws_sns_topic.alerts.arn]
  alarm_actions_us = [aws_sns_topic.alerts_us_east_1.arn]

  alarm_target_dimensions = merge(
    { for k, instance in data.aws_instance.ec2 : k => { InstanceId = instance.id } },
    { rds = { DBInstanceIdentifier = data.aws_db_instance.main.db_instance_identifier } },
  )

  # 새로 만드는 CloudFront 5xx 경보 임계값. 초기 제안값이며 구축 중 알림 빈도를 보고 조정함
  cloudfront_5xx_threshold_percent = 10
}

# --- 기존 경보 12개(EC2·RDS, import) ---
# 정의는 root(envs/prod/obs.tf의 local.obs_existing_alarms)에 있음. 현행 값 그대로라 이름·조건을 바꾸면 plan에 변경이 생김

resource "aws_cloudwatch_metric_alarm" "existing" {
  for_each = var.existing_alarms

  alarm_name          = each.value.name
  alarm_description   = each.value.description
  namespace           = each.value.namespace
  metric_name         = each.value.metric
  dimensions          = merge(local.alarm_target_dimensions[each.value.target], each.value.extra_dimensions)
  statistic           = each.value.statistic
  period              = each.value.period
  evaluation_periods  = each.value.evaluation_periods
  datapoints_to_alarm = each.value.datapoints_to_alarm
  comparison_operator = each.value.operator
  threshold           = each.value.threshold
  treat_missing_data  = each.value.treat_missing_data
  alarm_actions       = local.alarm_actions
  ok_actions          = each.value.ok_actions ? local.alarm_actions : []
}

# --- CloudFront (us-east-1) ---
# 헬스체크 대용: api 배포의 5xx 비율. origin(EC2-A)이 응답하지 않으면 502·504로 잡힘
# 요청이 없는 구간은 데이터 없음 → 정상으로 봄(notBreaching)

resource "aws_cloudwatch_metric_alarm" "cloudfront_5xx" {
  provider = aws.us_east_1
  # www 키(#162 www 4xx 경보용)가 들어와도 www 5xx 경보가 새로 생기지 않게 api만 둠
  for_each = { api = local.api_distribution_id }

  alarm_name = "${var.name_prefix}-cloudfront-${each.key}-5xx-rate-high"
  # 5xx 비율이 10분간 임계값 초과(OBS-01-04). 헬스체크 대용 경보
  alarm_description = join("\n", [
    "장애 · API 응답 오류 비율 높음 (영향 확인 필요, 심각도 높음)",
    "브라우저 시크릿 창(기록이 남지 않는 창)에서 홈페이지의 지원·조회 화면을 열어 실제로 오류가 나는지 확인하고 인프라 담당에게 바로 공유",
    "인프라 담당: API 헬스체크 경보가 함께 울렸는지 확인. 정상이고 일부 경로만 실패하면 심각도를 중간으로 낮춤. 5분 요청이 10건 미만인 구간의 일시 실패는 사용자 영향 없음을 확인한 뒤 낮출 수 있음",
    "인프라 담당: 앱 로그 그룹(/boaz/api/application)과 대시보드 boaz-prod-ops에서 같은 시각의 5xx 경로와 오류 확인",
  ])
  namespace           = "AWS/CloudFront"
  metric_name         = "5xxErrorRate"
  dimensions          = { DistributionId = each.value, Region = "Global" }
  statistic           = "Average"
  period              = 300
  evaluation_periods  = 2
  comparison_operator = "GreaterThanThreshold"
  threshold           = local.cloudfront_5xx_threshold_percent
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alarm_actions_us
  ok_actions          = local.alarm_actions_us
}

# --- api CloudFront 추가 지표와 502·504·WAF 차단 경보(OBS-01-09, 이슈 #118) ---
# - 추가 지표는 obs에서만 관리함. cdn 코드에는 선언하지 않음(같은 자원을 두 번 선언하면 충돌). 배포 자원은 바꾸지 않음
# - 추가 지표는 켠 시점부터만 수집됨. 지표 8개 × 월 $0.30
# - 새 경보는 데이터가 쌓이기 전에 만들고 요청이 없는 구간도 있어 데이터 없음은 정상으로 봄(notBreaching)
# - 기존 5xx 비율 경보(위)는 시즌 뒤까지 유지함(decisions.md "api 5xx 경보 교체 방식")

locals {
  api_distribution_id = var.group_vars.distribution_ids["api"]
  # web_acl_id는 WAFv2 웹 ACL ARN(arn:aws:wafv2:us-east-1:<계정>:global/webacl/<이름>/<ID>). 지표 차원에는 이름을 씀
  # WAF 지표 차원 WebACL·Rule은 각각의 지표 이름(VisibilityConfig.MetricName)임. api 웹 ACL은 지표 이름이 웹 ACL 이름과 같고,
  # RateLimitPerIP 규칙도 지표 이름이 규칙 이름과 같으며 둘 다 지표 발행이 켜져 있음(2026-11-25 get-web-acl로 확인)
  api_web_acl_name = split("/", data.aws_cloudfront_distribution.api.web_acl_id)[2]
}

resource "aws_cloudfront_monitoring_subscription" "api" {
  provider = aws.us_east_1

  distribution_id = local.api_distribution_id

  monitoring_subscription {
    realtime_metrics_subscription_config {
      realtime_metrics_subscription_status = "Enabled"
    }
  }
}

# 연결된 웹 ACL을 찾으려고 조회만 함. 자원 ID를 코드에 적지 않음
data "aws_cloudfront_distribution" "api" {
  provider = aws.us_east_1

  id = local.api_distribution_id

  # 웹 ACL이 없으면 아래 split(...)[2]가 인덱스 오류로 실패함. 원인을 바로 알 수 있게 먼저 검사함
  lifecycle {
    postcondition {
      condition     = can(regex("^arn:aws:wafv2:[^:]*:[^:]*:global/webacl/[^/]+/[^/]+$", self.web_acl_id))
      error_message = "api CloudFront 배포에 WAFv2 웹 ACL이 연결돼 있지 않습니다. WAF 차단 경보의 WebACL 차원을 만들 수 없습니다."
    }
  }
}

# 건수 = (502 비율 + 504 비율) ÷ 100 × 요청 수. 근사값이라 실제 1건이 0.97처럼 나올 수 있어 기준은 0.5 이상
# 1분 단위로 같은 분의 비율과 요청 수를 곱함. 5분 단위로 하면 분별 비율의 단순 평균에 5분 요청 수를 곱하게 되어
# 요청이 몰린 1분의 1건이 0.5 아래로 계산될 수 있음. 최근 5분 중 1번이라도 넘으면 울림
resource "aws_cloudwatch_metric_alarm" "cloudfront_api_502_504" {
  provider = aws.us_east_1

  alarm_name = "${var.name_prefix}-cloudfront-api-502-504-count"
  # OBS-01-09
  alarm_description = join("\n", [
    "확인 필요 · API 서버가 502·504로 응답함 (영향 확인 필요, 심각도 중간)",
    "모집 기간이면 지원서 제출·임시저장·결과 조회가 되는지 바로 확인. 하나라도 실패하면 장애로 올리고 인프라 담당에게 공유",
    "배포나 서버 재시작 직후라면 재시작 중 일시 오류일 수 있음. API 헬스체크 경보가 함께 울렸는지 확인(함께 울렸거나 10분 넘게 이어지면 장애)",
    "인프라 담당: 앱 로그 그룹(/boaz/api/application)에서 같은 시각의 오류·재시작 기록 확인",
    "인프라 담당: API 서버 A 상태 검사·CPU·메모리 경보가 함께 울렸는지 확인(시즌에는 로드밸런서 대상 상태도 확인)",
  ])
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 0.5
  evaluation_periods  = 5
  datapoints_to_alarm = 1
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alarm_actions_us
  ok_actions          = local.alarm_actions_us

  metric_query {
    id          = "count"
    expression  = "(rate502 + rate504) / 100 * requests"
    label       = "502·504 건수"
    return_data = true
  }

  dynamic "metric_query" {
    for_each = { rate502 = "502ErrorRate", rate504 = "504ErrorRate" }
    content {
      id = metric_query.key
      metric {
        namespace   = "AWS/CloudFront"
        metric_name = metric_query.value
        dimensions  = { DistributionId = local.api_distribution_id, Region = "Global" }
        stat        = "Average"
        period      = 60
      }
    }
  }

  metric_query {
    id = "requests"
    metric {
      namespace   = "AWS/CloudFront"
      metric_name = "Requests"
      dimensions  = { DistributionId = local.api_distribution_id, Region = "Global" }
      stat        = "Sum"
      period      = 60
    }
  }

  depends_on = [aws_cloudfront_monitoring_subscription.api]
}

# WAF 요청 수 제한 규칙(IP당 5분 750건, docs/records/decisions.md "api WAF 요청 수 제한 상향") 차단: 5분 10건 이상(PR #119 리뷰). 웹 ACL은 Terraform 밖 자원이라 한도를 바꾸면 이 주석과 설명도 함께 고침. 정상 사용자가 막혔는지는 WAF 샘플 요청·로그로 확인함
# - 1건 기준이면 접수 기간에 봇 차단만으로 경보·복구가 반복될 수 있음
# - 정상 사용자 차단(2026-06-28 사례)은 같은 IP의 요청이 여러 건 함께 막히므로 10건 기준으로도 잡힘
resource "aws_cloudwatch_metric_alarm" "waf_api_rate_limit" {
  provider = aws.us_east_1

  alarm_name = "${var.name_prefix}-waf-api-rate-limit-blocked"
  # OBS-01-09. 정상 사용자 차단 사례: 2026-06-28, 2026-12-21(서류 평가 중 운영진 1명의 CORS 사전 확인 OPTIONS 요청 차단)
  alarm_description = join("\n", [
    "참고 · 방화벽이 요청 수 제한으로 차단함 (영향 확인 필요, 심각도 낮음)",
    "운영진이나 관리자 화면을 쓰는 사람이 막혔다는 제보가 있는지 확인. 있으면 정상 사용자 차단이므로 인프라 담당에게 바로 공유(심각도 중간)",
    "인프라 담당: WAF 콘솔의 api 웹 ACL 샘플 요청에서 막힌 IP·경로 확인(IP당 5분 750건 규칙 RateLimitPerIP이 5분에 10건 이상 차단)",
    "인프라 담당: 관리자·평가 화면 경로이고 운영진 IP로 보이면 정상 사용자 차단임. 프론트엔드 재조회 여부와 기준 상향 검토",
    "인프라 담당: 취약점 탐색·봇 요청이면 조치 없음",
  ])
  namespace           = "AWS/WAFV2"
  metric_name         = "BlockedRequests"
  dimensions          = { WebACL = local.api_web_acl_name, Rule = "RateLimitPerIP" }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 10
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alarm_actions_us
  ok_actions          = local.alarm_actions_us
}
