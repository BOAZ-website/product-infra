# 운영 대시보드 boaz-prod-ops(#174)
# - 2026-12-05 시즌 중 콘솔로 만든 대시보드를 import함(decisions.md "운영 대시보드 v1·요청 로그 지표 필터(시즌 중 콘솔)")
# - 정의는 운영 대시보드(get-dashboard, 2026-12-09·2026-12-20)를 옮긴 것. 2026-12-11 콘솔에서 더한 가용성 SLI·평가 저장 위젯 포함. 계정·배포·인스턴스 ID와 웹 ACL 이름은 템플릿 변수로 바꿈(공개 저장소 규칙)
# - 시즌 상태(var.alb_enabled)를 따름. 시즌이 아니면 season-down 뒤 모양이고, 시즌이면 "6. ALB" 구역과 경보 상태 위젯의 시즌 경보 2개(ALB 정상 서버 수, EC2-B 에이전트 데이터 누락)를 더 그림
#   ALB·대상 그룹은 season-up.sh가 만들어 Terraform 자원이 아니므로 시즌일 때만 이름으로 조회해 ARN 접미사를 템플릿에 넘김(접미사는 ALB를 다시 만들 때마다 바뀜). 시즌 경보 2개는 콘솔로 만들고 지우며, 대시보드는 이름만 참조함(런북 6-2)
# - 무료 범위(대시보드마다 수식을 뺀 지표 50개)를 넘지 않게 함. 위젯·지표를 더할 때 이 수를 확인함
#   예외: 시즌 모양은 위젯별로 세면 53개(평시 50개). 시즌 동안만 허용함(decisions.md "응답 지연 경보·임시 SLO·평가 저장 지표", 2026-12-20 #174)

# www 웹 ACL 이름을 찾으려고 조회만 함(api는 alarms.tf의 data.aws_cloudfront_distribution.api)
data "aws_cloudfront_distribution" "www" {
  provider = aws.us_east_1

  id = local.www_distribution_id

  # 웹 ACL이 없으면 www_web_acl_name의 split(...)[2]가 인덱스 오류로 실패함. api 조회(alarms.tf)와 같이 원인을 바로 알 수 있게 먼저 검사함
  lifecycle {
    postcondition {
      condition     = can(regex("^arn:aws:wafv2:[^:]*:[^:]*:global/webacl/[^/]+/[^/]+$", self.web_acl_id))
      error_message = "www CloudFront 배포에 WAFv2 웹 ACL이 연결돼 있지 않습니다. 대시보드의 www WAF 위젯과 www 4xx 경보(www_cdn.tf)의 차원을 만들 수 없습니다. ACL을 뗐다면 대시보드 템플릿의 해당 위젯과 경보 수식의 blocked를 함께 빼야 합니다."
    }
  }
}

# 시즌일 때만 조회함. 이름은 season-up.sh가 만드는 값(ALB가 없는데 시즌이면 plan이 실패함)
# compute 그룹이 ALB를 만들게 되면(SEA-02, #212) 같은 apply에서 만들 ALB를 plan 단계에서 찾지 못하므로, 그때 이 조회 2개를 compute output(ALB·대상 그룹 ARN 접미사)으로 바꿈
data "aws_lb" "season" {
  count = var.alb_enabled ? 1 : 0

  name = "boaz-alb"
}

data "aws_lb_target_group" "season" {
  count = var.alb_enabled ? 1 : 0

  name = "boaz-api-tg"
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
    www_web_acl_name      = local.www_web_acl_name

    app_log_group_name = var.app_log_group_name

    alb_enabled                 = var.alb_enabled
    alb_arn_suffix              = one(data.aws_lb.season[*].arn_suffix)
    alb_target_group_arn_suffix = one(data.aws_lb_target_group.season[*].arn_suffix)
  })
}
