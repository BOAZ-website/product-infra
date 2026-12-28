# 팀원 Terraform 작업용 읽기 전용 IAM 그룹 (#44 "팀원 AWS 접근")
#
# 결정(docs/records/decisions.md "팀원 접근 방식 / 권한 범위 / apply 실행 주체"):
# - 접근: IAM 사용자. CLI는 aws login. MFA 등록 필수(2026-12-21 변경, human_mfa.tf)
# - 권한: 읽기 전용(ReadOnlyAccess) + state 접근(plan용). 쓰기·apply 없음
# - apply: 관리자(Admin 그룹, 운영진 3명)만. 읽기 전용 팀원은 재조사·plan까지
#
# 그룹·정책만 코드로 관리함. 팀원 IAM 사용자는 이름이 공개 저장소에 들어갈 수 없어 코드 밖(CLI)에서 만들어 이 그룹에 넣음.
# 첫 로그인 시 비밀번호를 바꿀 수 있도록 IAMUserChangePassword를 그룹에 붙임.

resource "aws_iam_group" "terraform_readonly" {
  name = "terraform-readonly"
}

# 모든 AWS 서비스 조회(describe/list/get). import 재조사와 plan에 필요
resource "aws_iam_group_policy_attachment" "terraform_readonly_read_only" {
  group      = aws_iam_group.terraform_readonly.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

# CI 역할과 같은 state 접근 + 데이터 영역 읽기 거부(ci_plan_role.tf의 공용 정책)
resource "aws_iam_group_policy_attachment" "terraform_readonly_state" {
  group      = aws_iam_group.terraform_readonly.name
  policy_arn = aws_iam_policy.terraform_plan.arn
}

# 첫 로그인 시 본인 콘솔 비밀번호 변경 허용(AWS 관리형)
resource "aws_iam_group_policy_attachment" "terraform_readonly_change_password" {
  group      = aws_iam_group.terraform_readonly.name
  policy_arn = "arn:aws:iam::aws:policy/IAMUserChangePassword"
}

# aws login(브라우저 로그인 임시 세션)으로 CLI를 씀(AWS 관리형). 2026-12-19 보안 공지 때 콘솔에서 붙인 연결을 코드로 옮김(#238)
# MFA 등록 강제(human_mfa.tf) 뒤에는 MFA로 콘솔에 로그인한 세션에서 받은 CLI 자격 증명만 쓸 수 있음
import {
  to = aws_iam_group_policy_attachment.terraform_readonly_sign_in
  id = "terraform-readonly/arn:aws:iam::aws:policy/SignInLocalDevelopmentAccess"
}

resource "aws_iam_group_policy_attachment" "terraform_readonly_sign_in" {
  group      = aws_iam_group.terraform_readonly.name
  policy_arn = "arn:aws:iam::aws:policy/SignInLocalDevelopmentAccess"
}

# 본인 MFA만 등록·관리(#238). Admin 그룹은 AdministratorAccess로 이미 할 수 있어 읽기 전용 그룹에만 붙임
# - 가상 MFA 장치 생성·삭제는 이름이 본인 IAM 사용자 이름으로 시작하는 장치만(예: <사용자 이름>-phone). 다른 팀원이 등록 중인 미연결 장치를 지우지 못하게 함
# - 활성화·재동기화·조회는 본인 사용자만. 해제는 MFA로 로그인한 상태에서만 허용함(비밀번호만 탈취된 경우 MFA를 떼지 못하게)
data "aws_iam_policy_document" "self_manage_mfa" {
  statement {
    sid       = "ManageVirtualMfaDevice"
    actions   = ["iam:CreateVirtualMFADevice", "iam:DeleteVirtualMFADevice"]
    resources = ["arn:aws:iam::*:mfa/$${aws:username}*"]
  }

  statement {
    sid = "ManageOwnUserMfa"
    actions = [
      "iam:EnableMFADevice",
      "iam:ResyncMFADevice",
      "iam:GetMFADevice",
      "iam:ListMFADevices",
    ]
    resources = ["arn:aws:iam::*:user/$${aws:username}"]
  }

  statement {
    sid       = "DeactivateOwnMfaOnlyWithMfa"
    actions   = ["iam:DeactivateMFADevice"]
    resources = ["arn:aws:iam::*:user/$${aws:username}"]

    condition {
      test     = "Bool"
      variable = "aws:MultiFactorAuthPresent"
      values   = ["true"]
    }
  }
}

resource "aws_iam_policy" "self_manage_mfa" {
  name        = "self-manage-mfa"
  description = "본인 가상 MFA 등록·관리"
  policy      = data.aws_iam_policy_document.self_manage_mfa.json
}

resource "aws_iam_group_policy_attachment" "terraform_readonly_self_manage_mfa" {
  group      = aws_iam_group.terraform_readonly.name
  policy_arn = aws_iam_policy.self_manage_mfa.arn
}

output "terraform_readonly_group_name" {
  description = "팀원을 넣을 읽기 전용 그룹 이름. 사용자 생성 후 aws iam add-user-to-group으로 추가"
  value       = aws_iam_group.terraform_readonly.name
}
