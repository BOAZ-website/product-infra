# 요청 로그 지표 필터와 그 지표를 쓰는 경보(#174)
# - 2026-12 시즌 중 콘솔로 만든 자원을 import함(decisions.md "운영 대시보드 v1·요청 로그 지표 필터(시즌 중 콘솔)",
#   "앱 5xx·에이전트 데이터 누락 경보(시즌 중 콘솔)"). 현행 값(2026-12-09 describe 조회, 평가 저장 필터 2개는 2026-12-20 조회) 그대로 적어 plan에 import만 나와야 함
# - 이름은 import id라 바꾸면 교체가 됨. 필터는 `boaz-api-*`(prod 없음), 경보는 `boaz-prod-*` 그대로 둠
# - EC2-B 에이전트 데이터 누락 경보는 시즌 전용이라 season-down 때 지우므로 코드로 옮기지 않음

locals {
  api_metric_namespace = "BOAZ/Api"

  submit_path      = "/api/v1/recruitment/{recruitmentId}/applications"
  draft_path       = "/api/v1/recruitment/{recruitmentId}/applications/draft"
  admin_login_path = "/api/v1/auth/admin/login"
  eval_view_match  = "(($.path = \"/api/v1/admin/recruitment/{recruitmentId}/applicants/evaluations\") || ($.path = \"/api/v1/admin/recruitment/applicants/{applicantId}/answers\"))"
  eval_write_match = "((($.method = \"PUT\") && ($.path = \"/api/v1/admin/recruitment/applicants/{applicantId}/evaluations/me\")) || (($.method = \"PATCH\") && ($.path = \"/api/v1/admin/recruitment/applicants/{applicantId}/final-decision\")))"
  failed_match     = "(($.status >= 500) || ($.failed IS TRUE))"

  # 필터 이름 → 지표 이름·패턴. 건수 지표는 값 1, 기본값 0, 단위 Count
  # 처리 시간은 값 $.durationMs, 단위 Milliseconds, 기본값 없음(0을 채우면 백분위가 낮게 나옴)
  # 패턴은 콘솔 원문과 글자 하나까지 같아야 함. 다르면 import 뒤 plan에 변경이 나옴
  api_metric_filters = {
    "boaz-api-5xx"                  = { metric = "Api5xx", pattern = "{ ($.status >= 500) || ($.failed IS TRUE) }" } # 바깥 괄호 없음(콘솔 원문)
    "boaz-api-requests"             = { metric = "ApiRequests", pattern = "{ $.durationMs = * }" }
    "boaz-api-routed-requests"      = { metric = "ApiRoutedRequests", pattern = "{ $.path = \"/*\" }" }
    "boaz-api-latency"              = { metric = "ApiLatencyMs", pattern = "{ $.path = \"/*\" }", value = "$.durationMs", default_value = null, unit = "Milliseconds" }
    "boaz-api-submit-requests"      = { metric = "SubmitRequests", pattern = "{ ($.method = \"POST\") && ($.path = \"${local.submit_path}\") }" }
    "boaz-api-submit-5xx"           = { metric = "Submit5xx", pattern = "{ ($.method = \"POST\") && ($.path = \"${local.submit_path}\") && ${local.failed_match} }" }
    "boaz-api-draft-requests"       = { metric = "DraftRequests", pattern = "{ ($.method = \"PUT\") && ($.path = \"${local.draft_path}\") }" }
    "boaz-api-draft-5xx"            = { metric = "Draft5xx", pattern = "{ ($.method = \"PUT\") && ($.path = \"${local.draft_path}\") && ${local.failed_match} }" }
    "boaz-api-admin-login-requests" = { metric = "AdminLoginRequests", pattern = "{ ($.method = \"POST\") && ($.path = \"${local.admin_login_path}\") }" }
    "boaz-api-admin-login-5xx"      = { metric = "AdminLogin5xx", pattern = "{ ($.method = \"POST\") && ($.path = \"${local.admin_login_path}\") && ${local.failed_match} }" }
    "boaz-api-eval-view-requests"   = { metric = "EvalViewRequests", pattern = "{ ($.method = \"GET\") && ${local.eval_view_match} }" }
    "boaz-api-eval-view-5xx"        = { metric = "EvalView5xx", pattern = "{ ($.method = \"GET\") && ${local.eval_view_match} && ${local.failed_match} }" }
    "boaz-api-eval-write-requests"  = { metric = "EvalWriteRequests", pattern = "{ ${local.eval_write_match} }" } # 2026-12-11 콘솔 추가
    "boaz-api-eval-write-5xx"       = { metric = "EvalWrite5xx", pattern = "{ ${local.eval_write_match} && ${local.failed_match} }" }
  }
}

resource "aws_cloudwatch_log_metric_filter" "api" {
  for_each = local.api_metric_filters

  name           = each.key
  log_group_name = aws_cloudwatch_log_group.app.name
  pattern        = each.value.pattern

  metric_transformation {
    name          = each.value.metric
    namespace     = local.api_metric_namespace
    value         = lookup(each.value, "value", "1")
    default_value = lookup(each.value, "default_value", "0")
    unit          = lookup(each.value, "unit", "Count")
  }
}

# 앱 5xx 건수: 5분 합계 1건 이상, 1/1. 요청이 없는 시간은 로그가 없는 게 정상이라 notBreaching
# 앱 전체가 멈추면 로그가 쌓이지 않아 이 경보는 울리지 않음. 그 경우는 헬스체크 경보와 CloudFront 502·504 경보가 잡음
resource "aws_cloudwatch_metric_alarm" "api_5xx_count" {
  alarm_name = "${var.name_prefix}-api-5xx-count"
  # 조건: 요청 로그 기준 5분 1건 이상. 헬스체크가 정상이어도 특정 API가 실패하는 경우를 잡음
  alarm_description = join("\n", [
    "확인 필요 · 앱에서 5xx 오류 발생 (영향 확인 필요, 심각도 중간)",
    "API 헬스체크 경보가 함께 울렸으면 장애로 올리고 인프라 담당에게 바로 공유",
    "인프라 담당: 같은 사용자 요청이 1초 안에 몰리고 한 건이 성공했으면(낙관적 잠금 충돌) 사용자 영향이 없을 수 있음. 1~2건이고 재현되지 않으며 영향 없음을 확인하면 심각도를 낮음으로 내림",
    "인프라 담당: Logs Insights(/boaz/api/application)에서 status >= 500 또는 failed 인 요청의 path, message, requestId 확인",
    "인프라 담당: 같은 시각 ERROR 로그와 스택 트레이스로 원인 확인. DB 잠금 대기나 연결 풀 고갈이면 RDS 연결 수와 느린 쿼리 로그 확인",
    "인프라 담당: path가 null이면 보안 필터(인증)에서 난 오류. 502·504 경보가 함께 울렸으면 앱 재시작이나 배포 중인지 확인",
  ])
  namespace           = local.api_metric_namespace
  metric_name         = aws_cloudwatch_log_metric_filter.api["boaz-api-5xx"].metric_transformation[0].name
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  datapoints_to_alarm = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 1
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alarm_actions
  ok_actions          = local.alarm_actions
}

# EC2-A CloudWatch Agent 데이터 누락: 메모리 지표 5분 샘플 수 1개 미만, 2/2. 데이터가 없으면 울려야 하므로 breaching
# 차원 InstanceId는 기존 경보처럼 Name 태그 조회로 채움(인스턴스 ID를 코드에 적지 않음)
resource "aws_cloudwatch_metric_alarm" "ec2_a_agent_data_missing" {
  alarm_name = "${var.name_prefix}-ec2-a-agent-data-missing"
  # 조건: 메모리 지표가 10분 이상 없음
  alarm_description = join("\n", [
    "참고 · API 서버 A 지표 수집이 끊김 (영향 확인 필요, 심각도 낮음)",
    "API 서버 A 상태 검사 경보와 API 헬스체크 경보가 함께 울렸는지 확인. 함께 울렸으면 서버 자체 장애이므로 장애로 올리고 인프라 담당에게 공유",
    "인프라 담당: 에이전트가 멈추면 메모리·디스크 경보와 앱 로그 수집이 함께 멈춤. SSM으로 접속해 amazon-cloudwatch-agent 서비스 상태 확인, 멈췄으면 재시작",
    "인프라 담당: 앱 로그 그룹(/boaz/api/application)에 API 서버 A 로그 스트림이 같은 시각부터 끊겼는지 확인",
  ])
  namespace           = "BOAZ/Backend"
  metric_name         = "mem_used_percent"
  dimensions          = local.alarm_target_dimensions["ec2_a"]
  statistic           = "SampleCount"
  period              = 300
  evaluation_periods  = 2
  datapoints_to_alarm = 2
  comparison_operator = "LessThanThreshold"
  threshold           = 1
  treat_missing_data  = "breaching"
  alarm_actions       = local.alarm_actions
  ok_actions          = local.alarm_actions
}

# 앱 로그 전달 중단: 로그 그룹 수집 건수가 1시간 합계 1건 미만인 구간이 6번 연속(#233, import 아닌 신규 생성)
# 로그가 없으면 AWS/Logs가 지표를 보내지 않으므로 breaching
# 누락 데이터 처리는 평가 횟수보다 넓은 범위에 실제 값이 남지 않아야 적용되어 6시간보다 늦게 울릴 수 있음. 지연을 줄이려고 6시간 1번이 아니라 1시간 6번으로 나눔
resource "aws_cloudwatch_metric_alarm" "app_log_missing" {
  alarm_name = "${var.name_prefix}-app-log-missing"
  # 조건: 앱 로그가 6시간 동안 한 줄도 없음
  alarm_description = join("\n", [
    "참고 · 앱 로그가 6시간 동안 들어오지 않음 (영향 확인 필요, 심각도 낮음)",
    "API 헬스체크 경보가 함께 울렸으면 그 경보를 먼저 처리",
    "인프라 담당: 에이전트 데이터 누락 경보가 울렸는지 확인",
    "인프라 담당: 서버의 앱 로그 파일이 갱신되는지 확인",
    "인프라 담당: 파일은 갱신되는데 로그 그룹(/boaz/api/application)에 없으면 amazon-cloudwatch-agent 로그 확인",
  ])
  namespace           = "AWS/Logs"
  metric_name         = "IncomingLogEvents"
  dimensions          = { LogGroupName = aws_cloudwatch_log_group.app.name }
  statistic           = "Sum"
  period              = 3600
  evaluation_periods  = 6
  datapoints_to_alarm = 6
  comparison_operator = "LessThanThreshold"
  threshold           = 1
  treat_missing_data  = "breaching"
  alarm_actions       = local.alarm_actions
  ok_actions          = local.alarm_actions
}

# api 처리 시간 p95: 5분 p95 > 1000ms, 3/2. 5분 요청이 10건 미만이면 몇 건으로 p95가 튀므로 0으로 보아 판정하지 않음
# 2026-12-11 시즌 중 콘솔로 만든 경보(decisions.md "응답 지연 경보·임시 SLO·평가 저장 지표(시즌 중 콘솔, #173 2차 조정)")
resource "aws_cloudwatch_metric_alarm" "api_latency_p95_high" {
  alarm_name = "${var.name_prefix}-api-latency-p95-high"
  # 조건: 5분 p95가 1초 초과인 구간이 15분 중 2번(요청 10건 이상인 구간만 판정). 2026-12 시즌 데이터로 검토해 유지함(2027-01-01, #232)
  alarm_description = join("\n", [
    "확인 필요 · API 응답이 느림 (영향 확인 필요, 심각도 중간)",
    "브라우저 시크릿 창(기록이 남지 않는 창)에서 홈페이지의 지원·조회 화면이 눈에 띄게 느린지 확인. 모집 기간이면 제출·임시저장도 확인",
    "인프라 담당: 대시보드 'api 처리 시간'과 '느린 API 상위 10'에서 느린 경로 확인",
    "인프라 담당: 같은 시각 RDS CPU·연결 수·느린 쿼리 로그 확인. 한 경로만 느리면 그 기능의 쿼리, 전체가 느리면 서버 CPU 크레딧·메모리 확인",
    "인프라 담당: 일시적이고 사용자 영향이 없음을 확인하면 심각도를 낮음으로 내림(제보가 없는 것만으로는 부족함)",
  ])
  evaluation_periods  = 3
  datapoints_to_alarm = 2
  comparison_operator = "GreaterThanThreshold"
  threshold           = 1000
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alarm_actions
  ok_actions          = local.alarm_actions

  metric_query {
    id          = "p95"
    return_data = false
    metric {
      namespace   = local.api_metric_namespace
      metric_name = aws_cloudwatch_log_metric_filter.api["boaz-api-latency"].metric_transformation[0].name
      period      = 300
      stat        = "p95"
    }
  }

  metric_query {
    id          = "cnt"
    return_data = false
    metric {
      namespace   = local.api_metric_namespace
      metric_name = aws_cloudwatch_log_metric_filter.api["boaz-api-latency"].metric_transformation[0].name
      period      = 300
      stat        = "SampleCount"
    }
  }

  metric_query {
    id          = "e1"
    expression  = "IF(cnt >= 10, p95, 0)"
    label       = "p95 (5분 10건 이상일 때만)"
    return_data = true
  }
}
