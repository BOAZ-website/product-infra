# 계정 수준 보안 설정 import(#241, engineering-playbook#231)
# 2026-12-21~22 콘솔·CLI로 바꾼 설정을 state로 가져옴. 목표는 import만 나오는 plan(설정 변경 없음)
# - 계정 단위 설정이라 사람 계정 MFA 강제(human_mfa.tf)와 같이 bootstrap에 둠
# - 버킷 이름에 계정 ID가 들어가므로 이름은 var.expected_account_id로 조립함(공개 저장소 규칙)
# - 비용 예산·이상 비용 탐지는 envs/prod obs 그룹(#243)

locals {
  cloudtrail_name       = "boaz-prod-management"
  cloudtrail_arn        = "arn:aws:cloudtrail:ap-northeast-2:${var.expected_account_id}:trail/${local.cloudtrail_name}"
  cloudtrail_bucket     = "boaz-prod-cloudtrail-${var.expected_account_id}"
  archive_bucket        = "boaz-archive-${var.expected_account_id}"
  applicant_bucket_name = "boaz-recruitment" # 지원서 버킷. 객체 쓰기·삭제만 데이터 이벤트로 기록함
}

# --- 콘솔 비밀번호 정책(2026-12-21) ---
# 14자, 4종 문자, 최근 24개 재사용 금지, 만료 없음(MFA 필수와 함께 쓰므로 주기 변경을 강제하지 않음)

import {
  to = aws_iam_account_password_policy.this
  id = "iam-account-password-policy"
}

resource "aws_iam_account_password_policy" "this" {
  minimum_password_length        = 14
  require_lowercase_characters   = true
  require_uppercase_characters   = true
  require_numbers                = true
  require_symbols                = true
  allow_users_to_change_password = true
  password_reuse_prevention      = 24
}

# --- EBS 기본 암호화(2026-12-21, 서울 리전) ---
# 새로 만드는 볼륨·스냅샷만 AWS 관리형 키(aws/ebs)로 암호화됨. 기존 볼륨 2개·스냅샷·AMI는 암호화되지 않은 채로 남음(2027 season-up 때 교체)

# import ID는 리전(#262). provider 6.75.0부터 리전으로 읽어 "default"는 plan이 실패함. 6.66.0도 리전 ID로 성공함
import {
  to = aws_ebs_encryption_by_default.this
  id = "ap-northeast-2"
}

resource "aws_ebs_encryption_by_default" "this" {
  enabled = true
}

# --- CloudTrail(2026-12-21) ---
# 멀티 리전 추적 1개. 관리 이벤트 전체 + 지원서 버킷 객체 쓰기·삭제(조회는 건수가 많아 뺌). 로그 파일 무결성 검증 켬

import {
  to = aws_s3_bucket.cloudtrail
  id = local.cloudtrail_bucket
}

resource "aws_s3_bucket" "cloudtrail" {
  bucket        = local.cloudtrail_bucket
  force_destroy = false

  lifecycle {
    prevent_destroy = true
  }
}

import {
  to = aws_s3_bucket_ownership_controls.cloudtrail
  id = local.cloudtrail_bucket
}

resource "aws_s3_bucket_ownership_controls" "cloudtrail" {
  bucket = aws_s3_bucket.cloudtrail.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

import {
  to = aws_s3_bucket_public_access_block.cloudtrail
  id = local.cloudtrail_bucket
}

resource "aws_s3_bucket_public_access_block" "cloudtrail" {
  bucket = aws_s3_bucket.cloudtrail.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

import {
  to = aws_s3_bucket_versioning.cloudtrail
  id = local.cloudtrail_bucket
}

resource "aws_s3_bucket_versioning" "cloudtrail" {
  bucket = aws_s3_bucket.cloudtrail.id

  versioning_configuration {
    status = "Enabled"
  }
}

import {
  to = aws_s3_bucket_server_side_encryption_configuration.cloudtrail
  id = local.cloudtrail_bucket
}

resource "aws_s3_bucket_server_side_encryption_configuration" "cloudtrail" {
  bucket = aws_s3_bucket.cloudtrail.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# CloudTrail만 이 추적 이름으로 쓸 수 있음. HTTPS가 아닌 요청 거부
# 순서·Sid는 실제 정책(2026-12-22 get-bucket-policy)과 같음
import {
  to = aws_s3_bucket_policy.cloudtrail
  id = local.cloudtrail_bucket
}

resource "aws_s3_bucket_policy" "cloudtrail" {
  bucket = aws_s3_bucket.cloudtrail.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AWSCloudTrailAclCheck"
        Effect    = "Allow"
        Principal = { Service = "cloudtrail.amazonaws.com" }
        Action    = "s3:GetBucketAcl"
        Resource  = aws_s3_bucket.cloudtrail.arn
        Condition = { StringEquals = { "aws:SourceArn" = local.cloudtrail_arn } }
      },
      {
        Sid       = "AWSCloudTrailWrite"
        Effect    = "Allow"
        Principal = { Service = "cloudtrail.amazonaws.com" }
        Action    = "s3:PutObject"
        Resource  = "${aws_s3_bucket.cloudtrail.arn}/AWSLogs/${var.expected_account_id}/*"
        Condition = {
          StringEquals = {
            "s3:x-amz-acl"  = "bucket-owner-full-control"
            "aws:SourceArn" = local.cloudtrail_arn
          }
        }
      },
      {
        Sid       = "DenyInsecureTransport"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:*"
        Resource  = [aws_s3_bucket.cloudtrail.arn, "${aws_s3_bucket.cloudtrail.arn}/*"]
        Condition = { Bool = { "aws:SecureTransport" = "false" } }
      },
    ]
  })
}

import {
  to = aws_cloudtrail.this
  id = local.cloudtrail_arn
}

resource "aws_cloudtrail" "this" {
  name                          = local.cloudtrail_name
  s3_bucket_name                = aws_s3_bucket.cloudtrail.id
  is_multi_region_trail         = true
  include_global_service_events = true
  enable_log_file_validation    = true

  advanced_event_selector {
    name = "management"

    field_selector {
      field  = "eventCategory"
      equals = ["Management"]
    }
  }

  advanced_event_selector {
    name = "applicant-object-writes"

    field_selector {
      field  = "eventCategory"
      equals = ["Data"]
    }
    field_selector {
      field       = "resources.ARN"
      starts_with = ["arn:aws:s3:::${local.applicant_bucket_name}/"]
    }
    field_selector {
      field  = "readOnly"
      equals = ["false"]
    }
    field_selector {
      field  = "resources.type"
      equals = ["AWS::S3::Object"]
    }
  }

  depends_on = [aws_s3_bucket_policy.cloudtrail]

  lifecycle {
    prevent_destroy = true
  }
}

# --- 2023 사이트 원본 보관 버킷(2026-12-22) ---
# 2023 운영 빌드 tar.gz 1개를 Glacier Deep Archive로 보관(소스는 BOAZ-website/legacy-website-2023). 객체는 Terraform 관리 밖

import {
  to = aws_s3_bucket.archive
  id = local.archive_bucket
}

resource "aws_s3_bucket" "archive" {
  bucket        = local.archive_bucket
  force_destroy = false

  lifecycle {
    prevent_destroy = true
  }
}

import {
  to = aws_s3_bucket_ownership_controls.archive
  id = local.archive_bucket
}

resource "aws_s3_bucket_ownership_controls" "archive" {
  bucket = aws_s3_bucket.archive.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

import {
  to = aws_s3_bucket_public_access_block.archive
  id = local.archive_bucket
}

resource "aws_s3_bucket_public_access_block" "archive" {
  bucket = aws_s3_bucket.archive.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

import {
  to = aws_s3_bucket_versioning.archive
  id = local.archive_bucket
}

resource "aws_s3_bucket_versioning" "archive" {
  bucket = aws_s3_bucket.archive.id

  versioning_configuration {
    status = "Enabled"
  }
}

import {
  to = aws_s3_bucket_server_side_encryption_configuration.archive
  id = local.archive_bucket
}

resource "aws_s3_bucket_server_side_encryption_configuration" "archive" {
  bucket = aws_s3_bucket.archive.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# --- 계정 수준 S3 퍼블릭 액세스 차단(#282, 상위 #242) ---
# 계정 전체 버킷에 공개 정책·공개 ACL이 효력을 갖지 못하게 막음. 새로 만든 계정 단위 설정이라 import 없음
# 적용은 #283(boaz-archiving 공개 읽기 제거) 뒤에 함. 그 전에 apply하면 아카이브 이미지가 403이 됨
# 순서와 되돌리기: docs/records/archive-public-block.md

resource "aws_s3_account_public_access_block" "this" {
  account_id = var.expected_account_id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true

  lifecycle {
    prevent_destroy = true
  }
}
