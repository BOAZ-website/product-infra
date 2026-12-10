# 홈페이지(www) CloudFront 4xx 건수 경보(이슈 #162)
# - 2026-11-29 장애: 없는 /assets/ 파일 요청이 오류 응답 대체(index.html, 200)로 나가 4xx 지표·경보로 잡히지 않음
# - 2026-12-07 #160 적용으로 오류 응답 대체를 지우고 SPA 경로는 CloudFront Function으로 index.html을 줌. 이제 없는 파일은 S3 403으로 나가 4xxErrorRate에 잡힘
# - 접근 로그(표준 로깅 v2)는 쓰지 않음. 배포가 정액 요금제 Free 플랜이라 로깅을 쓸 수 없음(Pro 이상만 지원)
# - 기본 지표만 씀(추가 비용 없음). 경로를 구분하지 못하므로 봇의 없는 경로 요청도 함께 셈

locals {
  www_distribution_id = var.group_vars.distribution_ids["www"]
}

# 건수 = 4xx 비율 ÷ 100 × 요청 수(1분 단위로 곱함, api 502·504 경보와 같은 방식)
# 기준은 5분 동안 1분이라도 10건 이상. 옛 chunk 장애는 화면 하나를 열 때마다 여러 건이 함께 나므로 이 기준으로 잡힘
# 초기 제안값이며 첫 1~2주 알림 빈도(봇 요청)를 보고 조정함
resource "aws_cloudwatch_metric_alarm" "www_4xx" {
  provider = aws.us_east_1

  alarm_name = "${var.name_prefix}-cloudfront-www-4xx-count"
  alarm_description = join("\n", [
    "홈페이지 CloudFront가 1분 동안 4xx를 10건 이상 응답함 (#162)",
    "최근 www 배포 직후라면 옛 chunk(없는 /assets/ 파일)를 요청한 브라우저일 수 있음(2026-11-29 장애). 배포 직후 점검(Post-deploy check) 결과와 옛 해시 파일 삭제 여부 확인",
    "배포와 관계없는 시각이면 봇의 없는 경로 요청일 수 있음. 반복되면 기준 상향 검토",
  ])
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 10
  evaluation_periods  = 5
  datapoints_to_alarm = 1
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alarm_actions_us
  ok_actions          = local.alarm_actions_us

  metric_query {
    id          = "count"
    expression  = "rate4xx / 100 * requests"
    label       = "4xx 건수"
    return_data = true
  }

  metric_query {
    id = "rate4xx"
    metric {
      namespace   = "AWS/CloudFront"
      metric_name = "4xxErrorRate"
      dimensions  = { DistributionId = local.www_distribution_id, Region = "Global" }
      stat        = "Average"
      period      = 60
    }
  }

  metric_query {
    id = "requests"
    metric {
      namespace   = "AWS/CloudFront"
      metric_name = "Requests"
      dimensions  = { DistributionId = local.www_distribution_id, Region = "Global" }
      stat        = "Sum"
      period      = 60
    }
  }
}
