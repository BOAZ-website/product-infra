# 홈페이지(www) CloudFront 접근 로그와 옛 chunk 로딩 실패 경보(이슈 #162)
# - 2026-11-29 장애: 없는 /assets/ 파일 요청이 오류 응답 대체(index.html, 200)로 나가 4xx 지표·경보로 잡히지 않음
# - 접근 로그는 표준 로깅 v2(CloudWatch Logs 전달)로 받음. CloudFront 배포 설정은 바꾸지 않음
# - 개인정보를 줄이려고 IP·쿠키·Referer·User-Agent·쿼리 문자열은 받지 않음
# - 전달을 만들 때 CloudWatch Logs가 로그 그룹 쓰기용 리소스 정책을 자동으로 추가함(Terraform 관리 밖)
# - 비용: 수집 GB당 $0.50(vended logs). 하루 요청 수가 적어 월 $1 미만 예상. 보관 30일

locals {
  www_distribution_id = var.group_vars.distribution_ids["www"]
}

# 배포 ARN을 얻으려고 조회만 함. 자원 ID를 코드에 적지 않음
data "aws_cloudfront_distribution" "www" {
  provider = aws.us_east_1

  id = local.www_distribution_id
}

resource "aws_cloudwatch_log_group" "www_cloudfront_access" {
  provider = aws.us_east_1

  name              = "/boaz/www/cloudfront-access"
  retention_in_days = 30
}

resource "aws_cloudwatch_log_delivery_source" "www_cloudfront_access" {
  provider = aws.us_east_1

  name         = "${var.name_prefix}-www-cf-access"
  log_type     = "ACCESS_LOGS"
  resource_arn = data.aws_cloudfront_distribution.www.arn
}

resource "aws_cloudwatch_log_delivery_destination" "www_cloudfront_access" {
  provider = aws.us_east_1

  name          = "${var.name_prefix}-www-cf-access-cwl"
  output_format = "json"

  delivery_destination_configuration {
    destination_resource_arn = aws_cloudwatch_log_group.www_cloudfront_access.arn
  }
}

resource "aws_cloudwatch_log_delivery" "www_cloudfront_access" {
  provider = aws.us_east_1

  delivery_source_name     = aws_cloudwatch_log_delivery_source.www_cloudfront_access.name
  delivery_destination_arn = aws_cloudwatch_log_delivery_destination.www_cloudfront_access.arn

  record_fields = [
    "date", "time", "x-edge-location", "cs-method", "cs-uri-stem", "sc-status",
    "x-edge-result-type", "x-edge-detailed-result-type", "x-edge-response-result-type",
    "sc-content-type", "sc-bytes", "time-taken", "x-edge-request-id",
  ]
}

# 없는 /assets/ 파일 요청: 오류 응답 대체로 상태가 200으로 바뀌어도 x-edge-result-type은 Error로 남음
resource "aws_cloudwatch_log_metric_filter" "www_assets_error" {
  provider = aws.us_east_1

  name           = "${var.name_prefix}-www-assets-error"
  log_group_name = aws_cloudwatch_log_group.www_cloudfront_access.name
  pattern        = "{ $.cs-uri-stem = \"/assets/*\" && $.x-edge-result-type = \"Error\" }"

  metric_transformation {
    namespace = "BOAZ/Www"
    name      = "AssetsErrorCount"
    value     = "1"
    unit      = "Count"
  }
}

# 배포 직후 옛 탭 몇 개가 옛 chunk를 요청하는 정도는 흔하므로 5분 3건 이상으로 둠. 알림 빈도를 보고 조정함
resource "aws_cloudwatch_metric_alarm" "www_assets_error" {
  provider = aws.us_east_1

  alarm_name = "${var.name_prefix}-www-assets-error-count"
  alarm_description = join("\n", [
    "홈페이지 CloudFront에서 /assets/ 파일 요청이 5분 동안 3건 이상 오류로 끝남 (#162)",
    "없는 chunk를 요청한 브라우저가 index.html을 받아 화면이 깨졌을 수 있음(2026-11-29 장애)",
    "로그 그룹 /boaz/www/cloudfront-access(us-east-1)에서 cs-uri-stem·x-edge-detailed-result-type 확인",
    "최근 www 배포에서 옛 해시 파일을 지웠는지, 배포 직후 점검(Post-deploy check)이 통과했는지 확인",
  ])
  namespace           = "BOAZ/Www"
  metric_name         = "AssetsErrorCount"
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 3
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alarm_actions_us
  ok_actions          = local.alarm_actions_us

  depends_on = [aws_cloudwatch_log_metric_filter.www_assets_error]
}
