# 사람 계정 MFA 등록 강제(#238, 2026-12-21 보안 사유 동결 예외. decisions.md "사람 계정 MFA 등록 필수")
# MFA 없이 로그인한 세션은 MFA 등록·비밀번호 변경·aws login 토큰 발급 말고 모두 거부함
# - 대상: 사람 계정이 속한 그룹 2개(terraform-readonly, Admin). 기계용 사용자는 콘솔 로그인과 활성 액세스 키가 없어 대상이 아님
# - aws login CLI 세션은 콘솔 MFA 로그인을 이어받아 MultiFactorAuthPresent가 true임(2026-12-21 CloudTrail 확인). CI는 IAM 역할이라 영향 없음
# - 장기 액세스 키 요청은 MFA 정보가 없어(BoolIfExists) 거부됨
# - 적용은 2단계: ① 정책과 읽기 전용 그룹 연결 ② Admin 연결. 되돌리기는 PR 본문·decisions.md 행의 detach 명령(MFA를 가진 관리자 또는 루트)

data "aws_iam_policy_document" "require_mfa" {
  statement {
    sid    = "DenyAllExceptMfaSetupWithoutMfa"
    effect = "Deny"
    not_actions = [
      "iam:CreateVirtualMFADevice",
      "iam:DeleteVirtualMFADevice",
      "iam:EnableMFADevice",
      "iam:ResyncMFADevice",
      "iam:GetMFADevice",
      "iam:ListMFADevices",
      "iam:ListVirtualMFADevices",
      "iam:GetUser",
      # 콘솔 IAM 사용자 목록 화면을 거쳐 본인 보안 자격 증명으로 갈 때 필요함(AWS 자가 관리 예시)
      "iam:ListUsers",
      "iam:ChangePassword",
      "iam:GetAccountPasswordPolicy",
      "sts:GetSessionToken",
      # aws login 토큰 발급. 여기서 막으면 MFA로 로그인한 사람의 CLI 로그인도 막힐 수 있음. MFA 없이 받은 CLI 자격 증명은 다음 호출에서 위 Deny에 걸림
      "signin:AuthorizeOAuth2Access",
      "signin:CreateOAuth2Token",
    ]
    resources = ["*"]

    condition {
      test     = "BoolIfExists"
      variable = "aws:MultiFactorAuthPresent"
      values   = ["false"]
    }
  }
}

resource "aws_iam_policy" "require_mfa" {
  name        = "require-mfa"
  description = "MFA 없이 로그인하면 MFA 등록·비밀번호 변경 말고 모두 거부"
  policy      = data.aws_iam_policy_document.require_mfa.json
}

resource "aws_iam_group_policy_attachment" "require_mfa_readonly" {
  group      = aws_iam_group.terraform_readonly.name
  policy_arn = aws_iam_policy.require_mfa.arn
}

# Admin 그룹 자체는 코드 밖(콘솔)에서 관리함. 이름이 바뀌거나 없어지면 plan 단계에서 멈추도록 먼저 조회함
data "aws_iam_group" "admin" {
  group_name = "Admin"
}

resource "aws_iam_group_policy_attachment" "require_mfa_admin" {
  group      = data.aws_iam_group.admin.group_name
  policy_arn = aws_iam_policy.require_mfa.arn
}
