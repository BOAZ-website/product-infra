# params 모듈
# 담당 명세서: IAM (docs/wbs/22-iam.md) · 이슈: #52 IAM-03
# 관리 자원: SSM 파라미터 `/boaz/infra/*` 12개(정확히 12개 검사). `/boaz/terraform/group-vars`는 관리하지 않음
#
# - resource·data는 이 폴더에 작성함. 자원이 많으면 역할별 파일로 나눔(예: vpc.tf, security_groups.tf)
# - 작성 규칙: docs/guides/import-procedure.md 1절 "모듈 작성 규칙"
# - 이 파일은 비워 두거나 자원을 직접 적어도 됨

locals {
  path = "/boaz/infra"
}

# 개수·타입 검사용으로 경로 아래 실제 파라미터 이름·타입만 씀(검사는 root output, envs/prod/params.tf)
# - values는 코드에서 참조하지 않음(state에는 sensitive로 저장됨). with_decryption 기본값이 true라 false로 명시함
# - recursive: 하위 경로에 생긴 파라미터도 개수에 넣음
data "aws_ssm_parameters_by_path" "infra" {
  path            = local.path
  recursive       = true
  with_decryption = false
}

# 값은 다른 그룹 output으로 받음(IAM-03-03). 시즌 전환 스크립트(scripts/season/)가 이 값을 읽으므로 형식을 바꾸지 않음
resource "aws_ssm_parameter" "infra" {
  for_each = var.names

  name  = "${local.path}/${each.key}"
  type  = "String"
  value = var.values[each.key]

  lifecycle {
    prevent_destroy = true

    # AWS에서 파라미터가 지워졌을 때 원인을 모른 채 새로 만드는 plan을 막음(prevent_destroy는 생성을 막지 않음)
    precondition {
      condition     = contains(data.aws_ssm_parameters_by_path.infra.names, "${local.path}/${each.key}")
      error_message = "파라미터가 AWS에 없습니다. 지워진 원인을 확인하도록 plan을 중단합니다."
    }
  }
}
