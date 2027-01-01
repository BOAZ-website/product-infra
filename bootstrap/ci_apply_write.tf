# 승인 후 apply 역할의 운영 자원 쓰기 권한 (STA-11). 역할과 거부 정책은 ci_apply_role.tf
#
# - 대상 그룹: network·params·storage·compute·cdn·deploy. envs/prod가 지금 관리하는 자원의 생성·수정에 필요한 동작만 허용함
# - database 그룹은 제외함. rds:ModifyDBInstance 하나로 비밀번호 변경, 외부 공개, 자동 백업 삭제가 모두 가능하고 IAM 조건으로 나눌 수 없음
# - iam·obs 그룹은 제외함. 두 그룹은 IAM 역할·정책을 바꾸므로, 허용하면 이 역할이 스스로 권한을 늘릴 수 있음.
#   obs는 Lambda 환경 변수 조회에 kms:Decrypt도 필요해 거부 정책과 맞지 않음. 제외한 세 그룹은 관리자가 scripts/apply-group.sh로 apply함
# - 자원 삭제 동작은 넣지 않음(plan_gate.py G1·G4와 같은 기준). 태그 제거와 DeleteNetworkAclEntry는 제자리 수정에 필요함
# - 시즌 ALB 생성·삭제 권한은 넣지 않음. 시즌 전환의 compute 그룹은 관리자가 apply-group.sh로 apply함(docs/guides/season-runbook.md)
# - 새 자원 종류나 이름을 envs/prod에 추가하면 이 파일도 함께 고침. 빠지면 apply가 AccessDenied로 실패함

locals {
  apply_ec2_arn = "arn:aws:ec2:ap-northeast-2:${var.expected_account_id}"
  apply_elb_arn = "arn:aws:elasticloadbalancing:ap-northeast-2:${var.expected_account_id}"
  apply_cf_arn  = "arn:aws:cloudfront::${var.expected_account_id}"

  # envs/prod/storage.tf가 관리하는 버킷. state 버킷은 넣지 않음
  apply_bucket_names = [
    "boaz-prod-frontend",
    "boaz-prod-frontend-admin",
    "boaz-recruitment",
    "boaz-codedeploy-bucket",
    "boaz-archiving",
    "aws-waf-logs-boaz-prod-api",
  ]
}

data "aws_iam_policy_document" "terraform_apply_write" {
  # network
  statement {
    sid    = "Network"
    effect = "Allow"
    actions = [
      "ec2:ModifyVpcAttribute",
      "ec2:ModifySubnetAttribute",
      "ec2:CreateRoute",
      "ec2:ReplaceRoute",
      "ec2:ReplaceRouteTableAssociation",
      "ec2:CreateNetworkAclEntry",
      "ec2:ReplaceNetworkAclEntry",
      "ec2:DeleteNetworkAclEntry",
      "ec2:ReplaceNetworkAclAssociation",
      "ec2:AuthorizeSecurityGroupIngress",
      "ec2:AuthorizeSecurityGroupEgress",
      "ec2:ModifySecurityGroupRules",
    ]
    resources = ["${local.apply_ec2_arn}:*"]
  }

  # compute. 인스턴스 생성·종료와 인스턴스 프로파일 교체는 허용하지 않음
  # ModifyInstanceAttribute도 넣지 않음. user_data를 바꿔 인스턴스 역할 권한으로 명령을 실행할 수 있음. 타입·보안 그룹 변경은 관리자가 apply함
  statement {
    sid    = "Compute"
    effect = "Allow"
    actions = [
      "ec2:ModifyInstanceMetadataOptions",
      "ec2:ModifyInstanceCreditSpecification",
      "ec2:ModifyVolume",
      "ec2:StartInstances",
      "ec2:StopInstances",
      "ec2:AssociateAddress",
      "ec2:CreateTags",
      "ec2:DeleteTags",
    ]
    resources = ["${local.apply_ec2_arn}:*"]
  }

  statement {
    sid    = "TargetGroup"
    effect = "Allow"
    actions = [
      "elasticloadbalancing:ModifyTargetGroup",
      "elasticloadbalancing:ModifyTargetGroupAttributes",
      "elasticloadbalancing:RegisterTargets",
      "elasticloadbalancing:DeregisterTargets",
      "elasticloadbalancing:AddTags",
      "elasticloadbalancing:RemoveTags",
    ]
    resources = ["${local.apply_elb_arn}:targetgroup/boaz-api-tg/*"]
  }

  # params. SecureString인 앱 시크릿 경로는 포함하지 않음
  statement {
    sid       = "InfraParameters"
    effect    = "Allow"
    actions   = ["ssm:PutParameter", "ssm:AddTagsToResource", "ssm:RemoveTagsFromResource"]
    resources = ["arn:aws:ssm:ap-northeast-2:${var.expected_account_id}:parameter/boaz/infra/*"]
  }

  # storage. 객체 쓰기는 허용하지 않음. 버킷마다 코드가 관리하는 설정만 허용함
  # 지원서 버킷(boaz-recruitment)은 정책·공개 차단·수명 주기를 바꾸지 못하게 함(공개나 일괄 만료로 이어질 수 있음)
  # WAF 로그 버킷은 접속자 IP가 들어 있어 정책과 공개 차단을 둘 다 바꿀 수 있으면 공개로 이어질 수 있으므로 공개 차단도 뺌
  # 출결 증빙 버킷은 지금 이 역할의 대상이 아니지만 개인정보가 있어 나중에 목록에 들어와도 공개 차단을 바꾸지 못하게 미리 제외함
  statement {
    sid       = "BucketEncryptionAndTags"
    effect    = "Allow"
    actions   = ["s3:PutEncryptionConfiguration", "s3:PutBucketTagging"]
    resources = [for name in local.apply_bucket_names : "arn:aws:s3:::${name}"]
  }

  statement {
    sid       = "BucketPublicAccessBlock"
    effect    = "Allow"
    actions   = ["s3:PutBucketPublicAccessBlock"]
    resources = [for name in local.apply_bucket_names : "arn:aws:s3:::${name}" if !contains(["boaz-recruitment", "boaz-prod-attendance", "aws-waf-logs-boaz-prod-api"], name)]
  }

  statement {
    sid     = "BucketPolicy"
    effect  = "Allow"
    actions = ["s3:PutBucketPolicy"]
    resources = [
      "arn:aws:s3:::boaz-prod-frontend",
      "arn:aws:s3:::boaz-prod-frontend-admin",
      "arn:aws:s3:::boaz-archiving",
      "arn:aws:s3:::aws-waf-logs-boaz-prod-api",
    ]
  }

  statement {
    sid       = "WafLogBucket"
    effect    = "Allow"
    actions   = ["s3:PutLifecycleConfiguration", "s3:PutBucketOwnershipControls"]
    resources = ["arn:aws:s3:::aws-waf-logs-boaz-prod-api"]
  }
}

data "aws_iam_policy_document" "terraform_apply_write_edge" {
  # cdn. 새 배포·함수·응답 헤더 정책 생성은 허용하지 않음(지금 함수 2개는 이미 있음). 새로 만들 때는 관리자가 apply-group.sh로 실행함
  statement {
    sid    = "CloudFront"
    effect = "Allow"
    actions = [
      "cloudfront:UpdateDistribution",
      "cloudfront:UpdateOriginAccessControl",
      "cloudfront:UpdateResponseHeadersPolicy",
      "cloudfront:UpdateFunction",
      "cloudfront:PublishFunction",
      "cloudfront:TagResource",
      "cloudfront:UntagResource",
    ]
    resources = [
      "${local.apply_cf_arn}:distribution/*",
      "${local.apply_cf_arn}:origin-access-control/*",
      "${local.apply_cf_arn}:response-headers-policy/*",
      "${local.apply_cf_arn}:function/boaz-prod-*",
    ]
  }

  # 배포 4개의 A 레코드만 허용함. 레코드 삭제(DELETE)와 메일·인증서 검증 레코드 변경은 허용하지 않음
  statement {
    sid       = "DnsRecords"
    effect    = "Allow"
    actions   = ["route53:ChangeResourceRecordSets"]
    resources = ["arn:aws:route53:::hostedzone/*"]

    condition {
      test     = "ForAllValues:StringEquals"
      variable = "route53:ChangeResourceRecordSetsActions"
      values   = ["CREATE", "UPSERT"]
    }

    condition {
      test     = "ForAllValues:StringEquals"
      variable = "route53:ChangeResourceRecordSetsNormalizedRecordNames"
      values   = ["api.bigdataboaz.com", "www.bigdataboaz.com", "admin.bigdataboaz.com", "static.bigdataboaz.com"]
    }

    condition {
      test     = "ForAllValues:StringEquals"
      variable = "route53:ChangeResourceRecordSetsRecordTypes"
      values   = ["A"]
    }
  }

  statement {
    sid       = "DnsZoneSettings"
    effect    = "Allow"
    actions   = ["route53:ChangeTagsForResource", "route53:UpdateHostedZoneComment"]
    resources = ["arn:aws:route53:::hostedzone/*"]
  }

  statement {
    sid       = "Certificate"
    effect    = "Allow"
    actions   = ["acm:UpdateCertificateOptions", "acm:AddTagsToCertificate", "acm:RemoveTagsFromCertificate"]
    resources = ["arn:aws:acm:us-east-1:${var.expected_account_id}:certificate/*"]
  }

  # deploy
  statement {
    sid     = "CodeDeploy"
    effect  = "Allow"
    actions = ["codedeploy:UpdateDeploymentGroup", "codedeploy:TagResource", "codedeploy:UntagResource"]
    resources = [
      "arn:aws:codedeploy:ap-northeast-2:${var.expected_account_id}:application:boaz-backend",
      "arn:aws:codedeploy:ap-northeast-2:${var.expected_account_id}:deploymentgroup:boaz-backend/codedeploy-prod",
    ]
  }

  # 배포 그룹 수정 요청에 서비스 역할이 함께 들어가므로 그 역할 하나만 CodeDeploy에 넘길 수 있게 함
  statement {
    sid       = "PassCodeDeployServiceRole"
    effect    = "Allow"
    actions   = ["iam:PassRole"]
    resources = ["arn:aws:iam::${var.expected_account_id}:role/role-prod-codedeploy"]

    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["codedeploy.amazonaws.com"]
    }
  }
}

# 관리형 정책 1개의 길이 제한(6,144자) 때문에 둘로 나눔
resource "aws_iam_policy" "terraform_apply_write" {
  name        = "terraform-apply-write-core"
  description = "Terraform apply write access: network, compute, params, storage (STA-11)"
  policy      = data.aws_iam_policy_document.terraform_apply_write.json
}

resource "aws_iam_policy" "terraform_apply_write_edge" {
  name        = "terraform-apply-write-edge"
  description = "Terraform apply write access: cdn, deploy (STA-11)"
  policy      = data.aws_iam_policy_document.terraform_apply_write_edge.json
}

resource "aws_iam_role_policy_attachment" "ci_apply_write" {
  role       = aws_iam_role.ci_apply.name
  policy_arn = aws_iam_policy.terraform_apply_write.arn
}

resource "aws_iam_role_policy_attachment" "ci_apply_write_edge" {
  role       = aws_iam_role.ci_apply.name
  policy_arn = aws_iam_policy.terraform_apply_write_edge.arn
}
