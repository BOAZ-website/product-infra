# 홈페이지(www) CloudFront 4xx 비율 경보(이슈 #162, 조건 변경 #192)
# - 2026-11-29 장애: 없는 /assets/ 파일 요청이 오류 응답 대체(index.html, 200)로 나가 4xx 지표·경보로 잡히지 않음
# - 2026-12-07 #160 적용으로 오류 응답 대체를 지우고 SPA 경로는 CloudFront Function으로 index.html을 줌. 이제 없는 파일은 S3 403으로 나가 4xxErrorRate에 잡힘
# - 접근 로그(표준 로깅 v2)는 쓰지 않음. 배포가 정액 요금제 Free 플랜이라 로깅을 쓸 수 없음(Pro 이상만 지원)
# - 기본 지표만 씀(추가 비용 없음). 경로를 구분하지 못하므로 봇의 없는 경로 요청도 함께 셈

locals {
  www_distribution_id = var.group_vars.distribution_ids["www"]
}

# 조건 변경(#192, engineering-playbook#192 사후 조치): 1분 건수 ≥ 10에서 5분 구간 두 조건 OR로 바꿈
# - 건수 기준은 봇·크롤러의 1분짜리 몰림(없는 파일 403)에 울림. 2026-11-28~12-13 15일 동안 5회 울렸고 모두 단발 몰림
# - 5분 구간이 아래 둘 중 하나면 위반, 30분(6구간) 안 2구간 이상이면 경보
#   ① 전면 장애: 4xx 비율 ≥ 90%(요청 2건 이상인 구간만)
#   ② 부분 장애(옛 chunk 누락처럼 일부 브라우저만 깨짐): 4xx 건수 ≥ 10. ①만 두면 정상 응답에 묻혀 부분 장애를 못 잡음
# - 같은 15일 재생: 울림 0회(1분 데이터, 5분 실제 통계 모두). 30분 안 감지: 전면 장애 66% → 76%,
#   요청 절반 실패 63% → 34%, 30% 실패 42% → 24%. 1분짜리 몰림은 5분 구간 1개만 넘어 울리지 않음
# - 대신 감지가 늦어지고 부분 장애 감지가 줄어듦. 배포 직후 자산 누락은 frontend 배포 후 점검(www-postcheck.sh)이 먼저 잡음
# - 몰림이 30분 안에 두 번 오거나 5분 경계를 걸치면 울릴 수 있음. 2026-12-14 경보 이력에서는 평가마다 5분 구간 경계가
#   달랐고(:00·:05 정렬과 2분 어긋남), 경계를 걸친 2분 반 몰림에 경보·복구가 4번 번갈아 옴(#204). 경계를 정하는 방식은 미확인
# - datapoints_to_alarm을 3으로 올리지 않음. #204 재생(2026-11-29~12-14, 위 #192 재생과 기간이 달라 현재 조건 전면 장애
#   감지가 76%가 아니라 72%로 나옴)에서 짧은 몰림 경보는 0회가 되지만 전면 장애 감지가 72% → 47%로 크게 떨어짐
# - 1분 구간(period 60, 30분 중 3분, 건수 기준 5)은 경계 어긋남이 없고 짧은 몰림 경보도 0회지만 전면 장애 감지가
#   72% → 64%로 떨어져 채택하지 않음. 재생 방법과 모델 한계는 #204 댓글
# - 경보 이름의 count는 그대로 둠(이름을 바꾸면 경보가 새로 만들어지고 알림 기록이 끊김)
resource "aws_cloudwatch_metric_alarm" "www_4xx" {
  provider = aws.us_east_1

  alarm_name = "${var.name_prefix}-cloudfront-www-4xx-count"
  alarm_description = join("\n", [
    "홈페이지 CloudFront 5분 구간이 4xx 비율 90% 이상(요청 2건 이상) 또는 4xx 10건 이상인 경우가 30분 안에 2번 이상 나옴 (#162, #192)",
    "먼저 홈페이지 첫 화면과 주소 직접 진입(예: /apply)을 열어 확인. 열리지 않거나 화면이 깨지면 전체 장애일 수 있으니 바로 인프라 담당에게 공유(장애가 이어져도 다음 알림은 오지 않음)",
    "두 화면이 정상이고 www 배포나 예전 해시 파일 정리 직후라면 없는 /assets/ 파일을 요청한 브라우저일 수 있음. 배포 후 점검(Post-deploy check) 결과와 정리 여부 확인",
    "배포와 관계없는 시각이면 봇의 없는 경로 요청일 수 있음. 짧은 몰림이 5분 경계를 걸치면 경보·복구 알림이 번갈아 여러 번 올 수 있음(#204). 두 화면이 정상이면 확인만 하고 종료",
  ])
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 1
  evaluation_periods  = 6
  datapoints_to_alarm = 2
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alarm_actions_us
  ok_actions          = local.alarm_actions_us

  # 4xxErrorRate 5분 평균은 요청 수로 가중된 값이라 rate4xx / 100 * requests가 5분 4xx 건수가 됨
  metric_query {
    id          = "breach"
    expression  = "(requests >= 2 AND rate4xx >= 90) OR (rate4xx / 100 * requests >= 10)"
    label       = "위반 구간(1: 전면 또는 부분 4xx)"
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
