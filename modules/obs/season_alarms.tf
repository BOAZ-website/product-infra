# 시즌 전용 경보(SEA-02, #212). season_capacity = on일 때만 있음
# - ALB 정상 서버 수·EC2-B 에이전트 데이터 누락은 2026-12 시즌에 콘솔로 만들던 경보와 이름·조건이 같음(docs/guides/season-runbook.md 6-2)
# - 비정상 서버 수(UnHealthyHostCount) 경보는 따로 두지 않음. 정상 서버 수 2대 미만이 같은 상황을 잡고, 서버가 대상 그룹에서 빠진 경우도 잡음
# - TargetResponseTime은 api 응답 지연 경보와 겹쳐 두지 않음

# 1분 최솟값 2대 미만이 3번 연속. ALB가 사라지면 울려야 하므로 breaching
# 새 ALB의 대상이 healthy가 되기 전까지, 시즌을 끌 때는 compute apply 뒤 obs apply 전까지 울릴 수 있음
resource "aws_cloudwatch_metric_alarm" "alb_healthy_hosts_low" {
  count = var.alb_enabled ? 1 : 0

  alarm_name = "${var.name_prefix}-alb-healthy-hosts-low"
  alarm_description = join("\n", [
    "확인 필요 · 로드밸런서 정상 서버 수 부족 (영향 확인 필요, 심각도 중간)",
    "홈페이지 첫 화면과 /apply를 열어 보고 API 헬스체크 경보가 함께 울렸는지 확인. 함께 울렸으면 장애로 올리고 인프라 담당에게 바로 공유",
    "배포나 시즌 전환 중이면 서버가 재시작하는 동안 울릴 수 있음. 끝난 뒤에도 복구 알림이 오지 않으면 인프라 담당에게 공유",
    "인프라 담당: 대상 그룹에서 빠지거나 비정상인 서버를 찾고, 그 서버의 상태 검사 경보와 앱 로그 그룹(/boaz/api/application) 확인",
  ])
  namespace           = "AWS/ApplicationELB"
  metric_name         = "HealthyHostCount"
  dimensions          = { TargetGroup = var.alb_target_group_arn_suffix, LoadBalancer = var.alb_arn_suffix }
  statistic           = "Minimum"
  period              = 60
  evaluation_periods  = 3
  datapoints_to_alarm = 3
  comparison_operator = "LessThanThreshold"
  threshold           = 2
  treat_missing_data  = "breaching"
  alarm_actions       = local.alarm_actions
  ok_actions          = local.alarm_actions
}

# ALB가 직접 만든 5xx(서버 연결 실패·시간 초과 등) 5분 합계 1건 이상. 앱이 응답한 5xx는 앱 5xx 경보가 잡음
# 오류가 없으면 지표가 나오지 않으므로 notBreaching. 기준값은 초기값이며 첫 시즌 뒤 조정함
resource "aws_cloudwatch_metric_alarm" "alb_5xx_count" {
  count = var.alb_enabled ? 1 : 0

  alarm_name = "${var.name_prefix}-alb-5xx-count"
  alarm_description = join("\n", [
    "확인 필요 · 로드밸런서가 5xx로 응답함 (영향 확인 필요, 심각도 중간)",
    "모집 기간이면 지원서 제출·임시저장·결과 조회가 되는지 바로 확인. 하나라도 실패하면 장애로 올리고 인프라 담당에게 공유",
    "배포나 서버 재시작 직후라면 일시 오류일 수 있음. API 헬스체크 경보가 함께 울렸거나 10분 넘게 이어지면 장애",
    "인프라 담당: 대시보드 boaz-prod-ops의 ALB 구역에서 정상 서버 수와 5xx 추이를 보고, 같은 시각의 앱 재시작 기록 확인",
  ])
  namespace           = "AWS/ApplicationELB"
  metric_name         = "HTTPCode_ELB_5XX_Count"
  dimensions          = { LoadBalancer = var.alb_arn_suffix }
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

# EC2-A 경보(request_metrics.tf)와 같은 조건. 평시에는 EC2-B가 중지 상태라 두지 않음
resource "aws_cloudwatch_metric_alarm" "ec2_b_agent_data_missing" {
  count = var.alb_enabled ? 1 : 0

  alarm_name = "${var.name_prefix}-ec2-b-agent-data-missing"
  alarm_description = join("\n", [
    "참고 · 예비 서버 B 지표 수집이 끊김 (영향 확인 필요, 심각도 낮음)",
    "예비 서버 B 상태 검사 경보와 로드밸런서 정상 서버 수 경보가 함께 울렸는지 확인. 함께 울렸으면 서버 자체 장애이므로 장애로 올리고 인프라 담당에게 공유",
    "인프라 담당: SSM으로 접속해 amazon-cloudwatch-agent 서비스 상태 확인, 멈췄으면 재시작",
    "인프라 담당: 앱 로그 그룹(/boaz/api/application)에 예비 서버 B 로그 스트림이 같은 시각부터 끊겼는지 확인",
  ])
  namespace           = "BOAZ/Backend"
  metric_name         = "mem_used_percent"
  dimensions          = local.alarm_target_dimensions["ec2_b"]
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
