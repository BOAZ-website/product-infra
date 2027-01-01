# storage 모듈 검사: 아카이브 버킷 정책(#246). AWS에 요청하지 않음(mock provider)

mock_provider "aws" {
  override_during = plan

  override_resource {
    target = aws_s3_bucket.this
    values = { arn = "arn:aws:s3:::fake-bucket" }
  }
  override_data {
    target = data.aws_cloudfront_distribution.archive
    values = { arn = "arn:aws:cloudfront::aws:distribution/fake-archive" }
  }
}

variables {
  buckets = {
    www         = { name = "fake-www", block_public_access = false }
    admin       = { name = "fake-admin", block_public_access = true }
    recruitment = { name = "fake-recruitment", block_public_access = true }
    bundle      = { name = "fake-bundle", block_public_access = true }
    archiving   = { name = "fake-archiving", block_public_access = false }
  }
  waf_log_bucket_name    = "aws-waf-logs-fake"
  waf_log_retention_days = 1
  waf_log_bucket_tags    = {}
  # 출결 버킷(#351) 변수. #351 머지 순서와 관계없이 테스트가 통과하도록 미리 둠
  attendance_bucket_name = "fake-attendance"
  attendance_bucket_tags = {}
  group_vars = {
    frontend_distribution_ids = { www = "fake-www", admin = "fake-admin" }
    archive_distribution_id   = "fake-archive"
  }
}

run "archive_policy_keeps_public_read_and_allows_one_distribution" {
  command = plan

  assert {
    condition     = [for s in jsondecode(aws_s3_bucket_policy.this["archiving"].policy).Statement : s.Sid] == ["Statement1", "AllowCloudFrontServicePrincipal"]
    error_message = "archiving 정책은 공개 읽기(Statement1)와 CloudFront 읽기 두 문이어야 합니다."
  }

  assert {
    condition     = jsondecode(aws_s3_bucket_policy.this["archiving"].policy).Statement[0].Principal == "*"
    error_message = "이 단계에서는 공개 읽기를 유지해야 합니다(제거는 #283)."
  }

  assert {
    condition     = jsondecode(aws_s3_bucket_policy.this["archiving"].policy).Statement[1].Condition.StringEquals["AWS:SourceArn"] == "arn:aws:cloudfront::aws:distribution/fake-archive"
    error_message = "CloudFront 읽기의 AWS:SourceArn은 이미지 전용 배포 ARN 하나여야 합니다."
  }
}
