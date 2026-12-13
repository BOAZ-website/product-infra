# 홈페이지(www) CloudFront 4xx 비율 경보(이슈 #162, 조건 변경 #192)
# - 2026-11-29 장애: 없는 /assets/ 파일 요청이 오류 응답 대체(index.html, 200)로 나가 4xx 지표·경보로 잡히지 않음
# - 2026-12-07 #160 적용으로 오류 응답 대체를 지우고 SPA 경로는 CloudFront Function으로 index.html을 줌. 이제 없는 파일은 S3 403으로 나가 4xxErrorRate에 잡힘
# - 접근 로그(표준 로깅 v2)는 쓰지 않음. 배포가 정액 요금제 Free 플랜이라 로깅을 쓸 수 없음(Pro 이상만 지원)
# - 기본 지표만 씀(추가 비용 없음). 경로를 구분하지 못하므로 봇의 없는 경로 요청도 함께 셈

locals {
  www_distribution_id = var.group_vars.distribution_ids["www"]
}

# 조건 변경(#192, engineering-playbook#192 사후 조치): 1분 건수 ≥ 10에서 5분 비율로 바꿈
# - 건수 기준은 봇·크롤러의 1분짜리 몰림(없는 파일 403)에 울림. 2026-11-28~12-13 15일 동안 5회 울렸고 모두 단발 몰림
# - 5분 4xx 비율 ≥ 90%(요청 2건 이상인 구간만), 30분(6구간) 안 2구간 이상. 같은 기간 재생에서 울림 0회,
#   30분 전면 4xx 장애 감지 66% → 72%(트래픽이 적어 요청이 없는 시간대는 어느 조건으로도 못 잡음)
# - 대신 감지가 늦어짐(15분 안 감지 50% → 32%). 배포 직후 자산 누락은 frontend 배포 후 점검(www-postcheck.sh)이 먼저 잡음
# - 봇이 30분 안에 두 번 몰리면 울릴 수 있음(지난 15일 최소 간격 30분). 반복되면 datapoints_to_alarm을 3으로 올림
# - 경보 이름의 count는 그대로 둠(이름을 바꾸면 경보가 새로 만들어지고 알림 기록이 끊김)
resource "aws_cloudwatch_metric_alarm" "www_4xx" {
  provider = aws.us_east_1

  alarm_name = "${var.name_prefix}-cloudfront-www-4xx-count"
  alarm_description = join("\n", [
    "홈페이지 CloudFront 응답의 90% 이상이 4xx인 5분 구간이 30분 안에 2번 이상 나옴 (#162, #192)",
    "www 배포나 예전 해시 파일 정리 직후라면 없는 /assets/ 파일을 요청한 브라우저일 수 있음. 배포 후 점검(Post-deploy check) 결과와 정리 여부 확인",
    "배포와 관계없는 시각이면 봇의 없는 경로 요청이 이어진 것일 수 있음. 화면 이상 제보가 없으면 확인만 하고 종료하며, 반복되면 #192 기준으로 조정",
  ])
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 90
  evaluation_periods  = 6
  datapoints_to_alarm = 2
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alarm_actions_us
  ok_actions          = local.alarm_actions_us

  # 요청이 2건 미만인 구간은 0으로 둬서 1건짜리 403이 100%로 잡히지 않게 함
  metric_query {
    id          = "rate"
    expression  = "IF(requests >= 2, rate4xx, 0)"
    label       = "4xx 비율(요청 2건 이상)"
    return_data = true
  }

  metric_query {
    id = "rate4xx"
    metric {
      namespace   = "AWS/CloudFront"
      metric_name = "4xxErrorRate"
      dimensions  = { DistributionId = local.www_distribution_id, Region = "Global" }
      stat        = "Average"
      period      = 300
    }
  }

  metric_query {
    id = "requests"
    metric {
      namespace   = "AWS/CloudFront"
      metric_name = "Requests"
      dimensions  = { DistributionId = local.www_distribution_id, Region = "Global" }
      stat        = "Sum"
      period      = 300
    }
  }
}
