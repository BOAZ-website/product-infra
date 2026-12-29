# obs 그룹 import 블록 전용 파일 (담당 명세서: OBS, docs/wbs/20-obs.md)
# - 콘솔로 만든 기존 자원만 import함. CloudFront 5xx 경보와 us-east-1 SNS 주제·구독은 새로 만듦
# - 자원 ID는 코드에 직접 쓰지 않음(공개 저장소 규칙). 구독 ID는 그룹 값 obs.alert_subscription_ids
# - 작업 절차: docs/guides/import-procedure.md

locals {
  obs_alert_topic_arn = "arn:aws:sns:ap-northeast-2:${var.expected_account_id}:${local.obs_alert_topic_name}"
}

import {
  to = module.obs.aws_sns_topic.alerts
  id = local.obs_alert_topic_arn
}

# 구독 ARN = 주제 ARN + ":" + 구독 ID. 키는 alert_emails와 같음
import {
  for_each = local.group_vars.obs.alert_subscription_ids
  to       = module.obs.aws_sns_topic_subscription.email[each.key]
  id       = "${local.obs_alert_topic_arn}:${each.value}"
}

import {
  to = module.obs.aws_cloudwatch_log_group.app
  id = "/boaz/api/application"
}

# RDS 오류 로그 그룹(RDS 로그 내보내기가 만든 기존 그룹). slowquery는 없어서 새로 만듦
import {
  to = module.obs.aws_cloudwatch_log_group.rds["error"]
  id = "/aws/rds/instance/${local.database_instance.identifier}/error"
}

import {
  for_each = local.obs_existing_alarms
  to       = module.obs.aws_cloudwatch_metric_alarm.existing[each.key]
  id       = each.value.name
}

# 2026-12 시즌 중 콘솔로 만든 지표 필터·경보·대시보드(#174). import id: 필터는 "로그 그룹:필터 이름", 경보·대시보드는 이름
# 필터 이름은 modules/obs/request_metrics.tf의 local.api_metric_filters 키와 같아야 함
import {
  for_each = toset([
    "boaz-api-5xx", "boaz-api-requests", "boaz-api-routed-requests", "boaz-api-latency",
    "boaz-api-submit-requests", "boaz-api-submit-5xx", "boaz-api-draft-requests", "boaz-api-draft-5xx",
    "boaz-api-admin-login-requests", "boaz-api-admin-login-5xx", "boaz-api-eval-view-requests", "boaz-api-eval-view-5xx",
    "boaz-api-eval-write-requests", "boaz-api-eval-write-5xx",
  ])
  to = module.obs.aws_cloudwatch_log_metric_filter.api[each.key]
  id = "/boaz/api/application:${each.key}"
}

import {
  to = module.obs.aws_cloudwatch_metric_alarm.api_5xx_count
  id = "boaz-prod-api-5xx-count"
}

import {
  to = module.obs.aws_cloudwatch_metric_alarm.ec2_a_agent_data_missing
  id = "boaz-prod-ec2-a-agent-data-missing"
}

import {
  to = module.obs.aws_cloudwatch_dashboard.ops
  id = "boaz-prod-ops"
}

import {
  to = module.obs.aws_cloudwatch_metric_alarm.api_latency_p95_high
  id = "boaz-prod-api-latency-p95-high"
}
