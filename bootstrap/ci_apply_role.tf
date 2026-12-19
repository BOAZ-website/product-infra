# 승인 후 apply CI 전용 IAM 역할 (STA-11, docs/wbs/11-sta.md)
#
# - plan용 읽기 역할(role-terraform-plan-ci)과 별도 역할로 분리함(STA-11-02)
# - OIDC 신뢰 조건(sub)을 이 저장소의 production environment 하나로 고정함(와일드카드 금지, STA-11-03)
# - decisions.md "Terraform 실행 세션의 SSM 복호화 거부" 기본안에 따라 kms:Decrypt·시크릿·로그 원문 읽기를 명시 거부함
# - 실제 bootstrap apply는 결정 대기 항목("apply 승인자", "Terraform 실행 세션의 SSM 복호화 거부") 확정 후 실행함

data "aws_iam_policy_document" "ci_apply_trust" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [data.aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    # production environment 승인 경로 토큰만 허용(다른 브랜치·PR·와일드카드 금지)
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["${local.github_oidc_sub_prefix}:environment:production"]
    }
  }
}

resource "aws_iam_role" "ci_apply" {
  name                 = "role-terraform-apply-ci"
  description          = "product-infra approved apply CI (production environment only). STA-11"
  assume_role_policy   = data.aws_iam_policy_document.ci_apply_trust.json
  max_session_duration = 3600
}

# state 본문·잠금 파일 읽기/쓰기 + 시크릿·데이터 영역 읽기 거부
# 주의: 운영 자원 쓰기 권한 범위는 Phase 3 착수 시 최소 권한으로 확정해 연결함
data "aws_iam_policy_document" "terraform_apply_guard" {
  statement {
    sid       = "StateBucketList"
    effect    = "Allow"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.state.arn]
  }

  statement {
    sid    = "StateReadWriteLock"
    effect = "Allow"
    actions = [
      "s3:GetObject",
      "s3:PutObject",
      "s3:DeleteObject",
    ]
    resources = [
      "${aws_s3_bucket.state.arn}/${local.prod_state_key}",
      "${aws_s3_bucket.state.arn}/${local.prod_state_key}.tflock",
    ]
  }

  # 시크릿 평문 복호화·데이터 영역 읽기 거부(decisions.md "Terraform 실행 세션의 SSM 복호화 거부")
  statement {
    sid    = "DenySecretAndDataPlaneReads"
    effect = "Deny"
    actions = [
      "kms:Decrypt",
      "secretsmanager:GetSecretValue",
      "ssm:GetParameterHistory",
      "logs:GetLogEvents",
      "logs:FilterLogEvents",
      "logs:GetLogRecord",
      "ec2:GetPasswordData",
      "rds:DownloadDBLogFilePortion",
      "rds:DownloadCompleteDBLogFile",
    ]
    resources = ["*"]
  }
}

resource "aws_iam_policy" "terraform_apply_guard" {
  name        = "terraform-apply-state-and-deny"
  description = "Terraform apply용 state 접근 + 시크릿·데이터 영역 읽기 거부(STA-11)"
  policy      = data.aws_iam_policy_document.terraform_apply_guard.json
}

resource "aws_iam_role_policy_attachment" "ci_apply_guard" {
  role       = aws_iam_role.ci_apply.name
  policy_arn = aws_iam_policy.terraform_apply_guard.arn
}

output "ci_apply_role_arn" {
  description = "승인 후 apply CI가 AssumeRole하는 역할 ARN. 저장소 environment secret AWS_APPLY_ROLE_ARN에 등록(계정 ID가 들어 있어 문서에 적지 않음)"
  value       = aws_iam_role.ci_apply.arn
}
