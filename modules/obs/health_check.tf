# api 헬스체크(OBS-01-08, 이슈 #118)
# - EventBridge 규칙(서울, 1분 주기) → Lambda가 api CloudFront 도메인의 /actuator/health를 부름 → 사용자 지정 지표(성공 1, 실패 0) → 경보
# - 경보는 1분 단위 3번 연속 실패면 울림. 배포 때 약 50초 중단과 일정 실행 시각의 흔들림이 겹쳐 2번 연속 실패가 나는 것을 피함
# - 점검이 멈춰 지표가 비는 것도 실패로 봄(treat_missing_data = "breaching"). 단, 데이터가 끊긴 경우 CloudWatch는 더 이전 값까지 보고
#   판단하므로 연속 실패(값 0)와 울리는 시간이 다를 수 있음. 경보 요약도 "연속 실패 또는 점검 데이터 끊김"으로 씀
# - 같은 Lambda가 홈페이지(www)도 점검함(#271). /와 /apply, HTML이 참조하는 /assets/ JS·CSS를 확인하고 지표 WwwHealthy와 경보를 따로 둠
#   한 달 요청은 약 17만 건(1분에 4건)으로 www CloudFront Free 요금제 허용량 100만 건의 약 17%임
# - EventBridge Scheduler는 쓰지 않음(IAM 역할이 하나 더 필요함)
# - 모두 새로 만드는 자원임. 이름을 바꾸면 교체가 되어 G4에 막히므로 처음부터 확정함
# - 되돌리기: 두 경보(api, www)의 동작을 먼저 끈 뒤 EventBridge 규칙을 끔(규칙만 끄면 데이터 누락으로 두 경보가 울림).
#   #271을 revert하면 www 경보 삭제가 되어 G4에 막힘. 경보는 남기고 alarm_actions를 비우는 PR로 되돌리며, #240(4xx 경보의 차단 제외)도 함께 되돌릴지 정함. 당일 기록(20-obs.md "되돌리기")

locals {
  health_check_function_name  = "${var.name_prefix}-api-health-check"
  health_check_log_group_name = "/aws/lambda/${local.health_check_function_name}"
  health_check_namespace      = "BOAZ/HealthCheck"
  health_check_metric_name    = "ApiHealthy"
  www_health_metric_name      = "WwwHealthy"
}

data "archive_file" "health_check" {
  type             = "zip"
  source_file      = "${path.module}/lambda/health_check/handler.py"
  output_path      = "${path.root}/.terraform/archive/health_check.zip"
  output_file_mode = "0644"
}

# 함수보다 먼저 만듦. Lambda가 자동으로 만들면 무기한 보관이 됨
resource "aws_cloudwatch_log_group" "health_check" {
  name              = local.health_check_log_group_name
  retention_in_days = var.lambda_log_retention_days
}

# --- 실행 역할 ---

resource "aws_iam_role" "health_check" {
  name = "${local.health_check_function_name}-role"
  # IAM 역할 설명은 라틴 문자만 허용됨(한글 불가)
  description = "Execution role for the api health check Lambda (OBS-01-08)"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy" "health_check" {
  name = "health-check"
  role = aws_iam_role.health_check.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "WriteOwnLogs"
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.health_check.arn}:*"
      },
      {
        # PutMetricData는 자원 단위로 제한할 수 없어 이름공간 조건으로 좁힘
        Sid       = "PutHealthMetric"
        Effect    = "Allow"
        Action    = "cloudwatch:PutMetricData"
        Resource  = "*"
        Condition = { StringEquals = { "cloudwatch:namespace" = local.health_check_namespace } }
      },
    ]
  })
}

# --- 함수 ---

resource "aws_lambda_function" "health_check" {
  function_name    = local.health_check_function_name
  description      = "api /actuator/health와 홈페이지 1분 점검(OBS-01-08, #271)"
  role             = aws_iam_role.health_check.arn
  runtime          = "python3.12"
  handler          = "handler.lambda_handler"
  filename         = data.archive_file.health_check.output_path
  source_code_hash = data.archive_file.health_check.output_base64sha256
  timeout          = 40 # HTTP 제한 5초 × 요청 5번(api 1, 홈페이지 4) + 지표 쓰기보다 크게, 1분 주기보다 작게. 넘기면 홈페이지 지표가 비어 실패로 셈
  memory_size      = 128

  environment {
    variables = {
      HEALTH_CHECK_URL = var.health_check_url
      METRIC_NAMESPACE = local.health_check_namespace
      METRIC_NAME      = local.health_check_metric_name
      WWW_BASE_URL     = var.www_base_url
      WWW_METRIC_NAME  = local.www_health_metric_name
    }
  }

  depends_on = [aws_cloudwatch_log_group.health_check, aws_iam_role_policy.health_check]
}

# 비동기 재시도 0회. 재시도하면 다음 1분 점검과 겹쳐 지표가 두 번 쌓일 수 있음. 실패한 회차는 지표가 비어 경보에서 실패로 셈
resource "aws_lambda_function_event_invoke_config" "health_check" {
  function_name          = aws_lambda_function.health_check.function_name
  maximum_retry_attempts = 0
}

# --- 1분 일정 ---

resource "aws_cloudwatch_event_rule" "health_check" {
  name                = local.health_check_function_name
  description         = "api health check every minute (OBS-01-08)"
  schedule_expression = "rate(1 minute)"
}

resource "aws_cloudwatch_event_target" "health_check" {
  rule = aws_cloudwatch_event_rule.health_check.name
  arn  = aws_lambda_function.health_check.arn

  # 첫 apply에서 호출 권한·비동기 설정(재시도 0회)보다 먼저 호출이 들어오지 않게 함
  depends_on = [aws_lambda_permission.health_check, aws_lambda_function_event_invoke_config.health_check]
}

resource "aws_lambda_permission" "health_check" {
  statement_id  = "AllowEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.health_check.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.health_check.arn
}

# --- 경보 ---

# apply 직후 지표가 쌓이기 전 1~2분은 "데이터 없음 = 실패"로 경보가 한 번 울렸다가 복구될 수 있음
resource "aws_cloudwatch_metric_alarm" "api_health" {
  alarm_name = "${var.name_prefix}-api-health-check-failed"
  # 첫 줄은 Discord 메시지의 요약, 둘째 줄부터는 "먼저 볼 것"으로 표시됨(Discord Lambda handler.py)
  # OBS-01-08. 조건: 1분 점검 3번 연속 실패 또는 점검 데이터 끊김
  alarm_description = join("\n", [
    "장애 · API가 응답하지 않음 (영향 확인 필요, 심각도 높음)",
    "브라우저 시크릿 창(기록이 남지 않는 창)에서 홈페이지의 지원·조회 화면을 열어 실제로 되는지 확인하고, 안 되면 인프라 담당에게 바로 공유",
    "인프라 담당: 헬스체크 Lambda 로그(/aws/lambda/${local.health_check_function_name})에서 실패 사유(HTTP 코드, 연결 실패) 확인",
    "인프라 담당: 502·504 경보가 함께 울렸으면 API 서버 A 앱 상태(서비스, CodeDeploy 배포 중인지) 확인",
    "인프라 담당: WAF 차단 경보가 함께 울렸으면 헬스체크 요청이 막혔는지 WAF 샘플 요청 확인",
    "인프라 담당: 점검만 멈춘 경우(Lambda 오류, 지표 없음)는 앱 장애가 아니므로 심각도를 낮음으로 내림. 경보 기록과 Lambda 오류 확인",
  ])
  namespace           = local.health_check_namespace
  metric_name         = local.health_check_metric_name
  statistic           = "Minimum"
  period              = 60
  evaluation_periods  = 3
  datapoints_to_alarm = 3
  comparison_operator = "LessThanThreshold"
  threshold           = 1
  treat_missing_data  = "breaching"
  alarm_actions       = local.alarm_actions
  ok_actions          = local.alarm_actions

  depends_on = [aws_cloudwatch_event_target.health_check]
}

# 홈페이지 가용성 경보(#271). 4xx 경보(www_cdn.tf)와 달리 방문자가 없는 시간의 장애와 웹 ACL이 점검 요청까지 막는 장애도 잡음
# - apply 직후 지표가 쌓이기 전에는 "데이터 없음 = 실패"로 경보가 한 번 울렸다가 복구될 수 있음(api 경보와 같음)
# - 잡지 못하는 것: 웹 ACL이 일부 방문자나 브라우저 요청만 막고 점검 요청은 통과시키는 경우(4xx 경보도 차단분을 빼므로 울리지 않음), 지연 로딩 chunk 누락, JS 실행 오류
resource "aws_cloudwatch_metric_alarm" "www_health" {
  alarm_name = "${var.name_prefix}-www-health-check-failed"
  # 조건: 1분 점검 3번 연속 실패 또는 점검 데이터 끊김
  alarm_description = join("\n", [
    "장애 · 홈페이지가 열리지 않음 (영향 확인 필요, 심각도 높음)",
    "브라우저 시크릿 창(기록이 남지 않는 창)에서 홈페이지 첫 화면과 /apply를 열어 보고, 열리는지와 화면이 깨지는지를 바로 인프라 담당에게 공유(장애가 이어져도 다음 알림은 오지 않음)",
    "두 화면이 정상이면 홈페이지가 아니라 점검이 멈춘 것일 수 있음. 이때도 인프라 담당에게 공유",
    "인프라 담당: www 배포 직후면 배포 후 점검(Post-deploy check) 결과를 확인하고 필요하면 Rollback WWW 실행",
    "인프라 담당: 헬스체크 Lambda 로그(/aws/lambda/${local.health_check_function_name})에서 실패 사유 확인. HTTP 403이면 웹 ACL이 점검이나 방문자를 막았는지 확인. 로그가 없으면 점검이 멈춘 것임",
  ])
  namespace           = local.health_check_namespace
  metric_name         = local.www_health_metric_name
  statistic           = "Minimum"
  period              = 60
  evaluation_periods  = 3
  datapoints_to_alarm = 3
  comparison_operator = "LessThanThreshold"
  threshold           = 1
  treat_missing_data  = "breaching"
  alarm_actions       = local.alarm_actions
  ok_actions          = local.alarm_actions

  depends_on = [aws_cloudwatch_event_target.health_check]
}
