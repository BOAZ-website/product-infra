# obs 모듈 출력
# - 모든 output에 description 필수(tflint)
# - 소비 그룹은 없음(import-procedure.md 1-1-2절 "params, obs: 없음"). 아래 둘은 envs/prod/tests/season.tftest.hcl이 시즌 상태를 검사하는 데만 씀
# - 이름을 바꿀 때는 사용하는 그룹 담당과 합의함

output "season_alarms" {
  description = "시즌 전용 경보 설정(테스트용). 시즌이 아니면 빈 map"
  value = {
    for a in concat(
      aws_cloudwatch_metric_alarm.alb_healthy_hosts_low,
      aws_cloudwatch_metric_alarm.alb_5xx_count,
      aws_cloudwatch_metric_alarm.ec2_b_agent_data_missing,
      ) : a.alarm_name => {
      metric     = a.metric_name
      dimensions = a.dimensions
      condition  = "${a.statistic} ${a.comparison_operator} ${a.threshold} ${a.period}s ${a.datapoints_to_alarm}/${a.evaluation_periods} ${a.treat_missing_data}"
    }
  }
}

# 계정·배포 ID가 들어 있어 sensitive로 둠
output "dashboard_body" {
  description = "운영 대시보드 정의(테스트용)"
  value       = aws_cloudwatch_dashboard.ops.dashboard_body
  sensitive   = true
}
