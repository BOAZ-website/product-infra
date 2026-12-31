# 출결 증빙 버킷(STO-01-07, 이슈 #350)
# - 백엔드가 회원이 낸 증빙(사진·PDF)을 올리고, 볼 때는 5분짜리 조회 주소(presigned URL)를 발급함. 공개 읽기는 필요 없음
# - 새로 만드는 버킷이라 관리 대상 버킷 5개(var.buckets)와 따로 둠(waf_logs.tf와 같은 방식)
# - EC2 롤 권한은 modules/iam/policies.tf의 ec2_s3_attendance. 버킷 이름을 바꾸면 함께 고침(버킷은 교체됨)
# - 버전 관리·수명 주기는 두지 않음. 보관 기간을 정할 때 함께 정함(decisions.md "출결 증빙 보관 기간")
# - 다른 버킷과 같이 버킷과 하위 리소스 전부에 prevent_destroy를 둠

resource "aws_s3_bucket" "attendance" {
  bucket = var.attendance_bucket_name
  tags   = var.attendance_bucket_tags

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_ownership_controls" "attendance" {
  bucket = aws_s3_bucket.attendance.id

  # ACL을 쓰지 않음
  rule {
    object_ownership = "BucketOwnerEnforced"
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_public_access_block" "attendance" {
  bucket = aws_s3_bucket.attendance.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true

  lifecycle {
    prevent_destroy = true
  }
}

# 다른 버킷과 같은 SSE-S3. 백엔드가 암호화 헤더를 보내지 않아도 기본 암호화가 적용됨
resource "aws_s3_bucket_server_side_encryption_configuration" "attendance" {
  bucket = aws_s3_bucket.attendance.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
    bucket_key_enabled = true
  }

  lifecycle {
    prevent_destroy = true
  }
}

# HTTPS가 아닌 요청 거부. 접근 허용은 이 정책이 아니라 EC2 롤의 IAM 정책으로 함
resource "aws_s3_bucket_policy" "attendance" {
  bucket = aws_s3_bucket.attendance.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "DenyInsecureTransport"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [aws_s3_bucket.attendance.arn, "${aws_s3_bucket.attendance.arn}/*"]
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })

  # 퍼블릭 차단을 먼저 걸어 둠
  depends_on = [aws_s3_bucket_public_access_block.attendance]

  lifecycle {
    prevent_destroy = true
  }
}
