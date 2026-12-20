# 운영 대시보드 boaz-prod-ops(#174)
# - 2026-12-05 시즌 중 콘솔로 만든 대시보드를 import함(decisions.md "운영 대시보드 v1·요청 로그 지표 필터(시즌 중 콘솔)")
# - 정의는 운영 대시보드(get-dashboard, 2026-12-09·2026-12-20)를 옮긴 것. 2026-12-11 콘솔에서 더한 가용성 SLI·평가 저장 위젯 포함. 계정·배포·인스턴스 ID와 웹 ACL 이름은 템플릿 변수로 바꿈(공개 저장소 규칙)
# - season-down 뒤 모양을 기준으로 함: "6. ALB" 구역과 경보 상태 위젯의 시즌 경보 2개(ALB 정상 서버 수, EC2-B 에이전트 데이터 누락)를 뺌(런북 6-2)
# - 무료 범위(대시보드마다 수식을 뺀 지표 50개)를 넘지 않게 함. 위젯·지표를 더할 때 이 수를 확인함

# www 웹 ACL 이름을 찾으려고 조회만 함(api는 alarms.tf의 data.aws_cloudfront_distribution.api)
data "aws_cloudfront_distribution" "www" {
  provider = aws.us_east_1

  id = local.www_distribution_id
}

resource "aws_cloudwatch_dashboard" "ops" {
  dashboard_name = "${var.name_prefix}-ops"
  dashboard_body = templatefile("${path.module}/dashboards/boaz-prod-ops.json.tftpl", {
    account_id            = data.aws_caller_identity.current.account_id
    api_distribution_id   = local.api_distribution_id
    www_distribution_id   = local.www_distribution_id
    admin_distribution_id = var.dashboard_admin_distribution_id
    ec2_a_instance_id     = data.aws_instance.ec2["ec2_a"].id
    ec2_b_instance_id     = data.aws_instance.ec2["ec2_b"].id
    api_web_acl_name      = local.api_web_acl_name
    www_web_acl_name      = split("/", data.aws_cloudfront_distribution.www.web_acl_id)[2]
  })
}
