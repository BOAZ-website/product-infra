# storage 그룹: S3 버킷
# 담당 명세서: STO (docs/wbs/23-sto.md)
#
# - 이 파일은 storage 그룹 담당만 수정함. 공통 파일(versions.tf, providers.tf, backend.tf)은 STA 담당만 수정
# - module "storage" 호출과 그룹 전용 variable·locals만 둠. resource·data는 modules/storage/에 작성
# - import 블록은 imports_storage.tf에 작성
# - 작업 절차: docs/guides/import-procedure.md

# 관리 대상 버킷 5개(decisions.md "관리 대상 버킷·레코드"). 그 밖의 버킷은 관리 제외(STO-02)
# - 버킷 이름은 공개 가능한 값이라 그룹 값 키 없이 적음. import id 조립에도 씀(imports_storage.tf)
# - tags는 www만 현행 값(get-bucket-tagging, 2026-11-15)이고 admin은 추가함(#391). 나머지 3개는 태그가 없음
# - block_public_access는 버킷의 목표 값. www는 true(STO-01-04, #229). www·admin 정책은 CloudFront(OAC)만 허용해 차단해도 읽기가 유지됨
locals {
  storage_buckets = {
    www         = { name = "boaz-prod-frontend", block_public_access = true, tags = { Environment = "prod" } }
    admin       = { name = "boaz-prod-frontend-admin", block_public_access = true, tags = { Environment = "prod" } }
    recruitment = { name = "boaz-recruitment", block_public_access = true }
    bundle      = { name = "boaz-codedeploy-bucket", block_public_access = true }
    archiving   = { name = "boaz-archiving", block_public_access = false }
  }

  # 정책이 있는 버킷 키(modules/storage/policies.tf의 aws_s3_bucket_policy 키와 같음)
  storage_policy_keys = ["www", "admin", "archiving"]
}

module "storage" {
  source = "../../modules/storage"

  buckets    = local.storage_buckets
  group_vars = local.group_vars.storage

  # api 웹 ACL의 WAF 로그 버킷(STO-01-06, 서울). 로깅 설정은 콘솔(20-obs.md "WAF 로그 설정")
  waf_log_bucket_name    = "aws-waf-logs-boaz-prod-api"
  waf_log_retention_days = 90
  waf_log_bucket_tags    = { Environment = "prod" } # www 버킷과 같은 태그

  # 출결 증빙 버킷(STO-01-07, 서울). 백엔드는 SSM S3_ATTENDANCE_BUCKET_NAME(수동 등록)으로 이름을 읽음
  attendance_bucket_name = "boaz-prod-attendance"
  attendance_bucket_tags = { Environment = "prod" }
}
