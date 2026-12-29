# 홈페이지(www) CloudFront 4xx 비율 경보(이슈 #162, 조건 변경 #192)
# - 2026-11-29 장애: 없는 /assets/ 파일 요청이 오류 응답 대체(index.html, 200)로 나가 4xx 지표·경보로 잡히지 않음
# - 2026-12-07 #160 적용으로 오류 응답 대체를 지우고 SPA 경로는 CloudFront Function으로 index.html을 줌. 이제 없는 파일은 S3 403으로 나가 4xxErrorRate에 잡힘
# - 접근 로그(표준 로깅 v2)는 쓰지 않음. 배포가 정액 요금제 Free 플랜이라 로깅을 쓸 수 없음(Pro 이상만 지원)
# - 기본 지표만 씀(추가 비용 없음). 경로를 구분하지 못하므로 봇의 없는 경로 요청도 함께 셈

locals {
  www_distribution_id = var.group_vars.distribution_ids["www"]
  # WAF 지표 차원에 쓰는 www 웹 ACL 이름. 조회와 웹 ACL 연결 검사는 dashboard.tf의 data.aws_cloudfront_distribution.www
  www_web_acl_name = split("/", data.aws_cloudfront_distribution.www.web_acl_id)[2]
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
#   달랐고(:00·:05 정렬과 2분 어긋남), 경계를 걸친 2분 반 몰림에 경보·복구가 4번 번갈아 옴(#204). 기본 평가 구간(sliding)이 1분마다 밀리기 때문이며, 아래 시계 경계 고정(#240)으로 줄임
# - datapoints_to_alarm을 3으로 올리지 않음. #204 재생(2026-11-29~12-14, 위 #192 재생과 기간이 달라 현재 조건 전면 장애
#   감지가 76%가 아니라 72%로 나옴)에서 짧은 몰림 경보는 0회가 되지만 전면 장애 감지가 72% → 47%로 크게 떨어짐
# - 1분 구간(period 60, 30분 중 3분, 건수 기준 5)은 경계 어긋남이 없고 짧은 몰림 경보도 0회지만 전면 장애 감지가
#   72% → 64%로 떨어져 채택하지 않음. 재생 방법과 모델 한계는 #204 댓글
# 웹 ACL 차단 제외(#240): 웹 ACL이 막은 요청도 CloudFront 4xx(403)로 집계돼, 새벽처럼 요청이 적을 때 봇 차단 몇 건만으로 울림
# - 요청 수와 4xx 건수에서 웹 ACL 차단 수(blocked)를 뺀 값으로 두 조건을 판정함. "요청 2건 이상"은 전체 요청으로 세고, 차단을 뺀 요청이 1건 이상이어야 함
#   차단을 뺀 요청을 2건 이상으로 하면 경보 횟수는 같고 전면 장애 감지만 더 낮아짐(81.4% → 78.3%)
# - 차단이 없는 구간에는 blocked 지표가 없으므로 FILL(blocked, 0)이 필요함. 빼면 그 구간의 수식 값이 없어져 실제 장애에도 울리지 않음
# - 2026-12-09~12-24 1분 지표 재생(5분 경계 5가지 합): 경보 27회 → 12회. 30분 안 감지: 전면 81.4% → 80.7%, 절반 40.7% → 39.4%, 30% 28.3% → 26.9%
#   남은 경보는 웹 ACL을 통과해 없는 파일을 찾는 스캐너(#228에서 다룸)
# - 한계: 웹 ACL이 정상 방문자를 모두 막으면 차단분이 전부 빠져 울리지 않음. 점검 요청까지 막히면 홈페이지 가용성 점검(#271)이 잡으므로 #271과 함께 apply함.
#   일부 방문자나 브라우저 요청만 막히고 점검은 통과하면 두 경보 모두 울리지 않음. 차단 수 경보는 봇 때문에 다시 반복해서 울리므로 두지 않음
# - #271 점검이 5분마다 정상 요청을 약 20건 더함. 일부만 실패할 때는 비율 조건(①)이 거의 성립하지 않고 건수 조건(②)이 잡음.
#   위 재생 수치는 이 요청이 없던 기간의 값임
# 시계 경계 고정(evaluation_window, #240): 5분 구간을 :00·:05에 맞춰 같은 몰림을 평가 때마다 다시 세는 반복 알림을 줄임
# - 2026-12-09~12-24 재생: 경보 33회(기본 구간, 차단 제외 전) → 12회(차단 제외) → 3회(시계 경계 고정까지)
# - 구간이 끝나야 판정하므로 감지가 최대 5분쯤 늦어질 수 있음
# - 경보 이름의 count는 그대로 둠(이름을 바꾸면 경보가 새로 만들어지고 알림 기록이 끊김)
resource "aws_cloudwatch_metric_alarm" "www_4xx" {
  provider = aws.us_east_1

  alarm_name = "${var.name_prefix}-cloudfront-www-4xx-count"
  alarm_description = join("\n", [
    "참고 · 홈페이지 4xx 오류 응답 증가 (영향 확인 필요, 심각도 낮음)",
    "방화벽이 차단한 요청을 제외하고 집계한 4xx 증가임. 먼저 홈페이지 첫 화면과 주소 직접 진입(예: /apply)을 열어 확인. 열리지 않거나 화면이 깨지면 전체 장애일 수 있으니 바로 인프라 담당에게 공유(장애가 이어져도 다음 알림은 오지 않음)",
    "두 화면이 정상이면 최근 홈페이지 배포나 파일 정리가 있었는지 인프라 담당에게 확인 요청. 있었다면 일부 방문자의 화면만 깨질 수 있음. 최근 배포·파일 정리 뒤 일부 화면이 깨지면 심각도를 중간으로 올림",
    "배포나 정리가 없었고 두 화면이 정상이면 봇 요청일 수 있으므로 확인만 하고 종료. 경보와 복구 알림이 몇 번 되풀이될 수 있고, 복구 알림이 와도 화면을 확인하기 전에는 끝난 것으로 보지 않음",
  ])
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 1
  evaluation_periods  = 6
  datapoints_to_alarm = 2
  treat_missing_data  = "notBreaching"

  evaluation_window {
    wall_clock_window {
      timezone = "UTC" # 기본값이지만 적어 둠. 비워 두면 AWS가 채운 값과 달라 plan에 차이가 반복될 수 있음
    }
  }

  alarm_actions = local.alarm_actions_us
  ok_actions    = local.alarm_actions_us

  # 4xxErrorRate 5분 평균은 요청 수로 가중된 값이라 rate4xx / 100 * requests가 5분 4xx 건수가 됨
  metric_query {
    id          = "breach"
    expression  = "(requests >= 2 AND requests - FILL(blocked, 0) >= 1 AND rate4xx / 100 * requests - FILL(blocked, 0) >= 0.9 * (requests - FILL(blocked, 0))) OR (rate4xx / 100 * requests - FILL(blocked, 0) >= 10)"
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

  metric_query {
    id = "blocked"
    metric {
      namespace   = "AWS/WAFV2"
      metric_name = "BlockedRequests"
      dimensions  = { WebACL = local.www_web_acl_name, Rule = "ALL" }
      stat        = "Sum"
      period      = 300
    }
  }
}
