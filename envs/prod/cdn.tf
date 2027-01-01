# cdn 그룹: CloudFront·Route53·ACM
# 담당 명세서: CDN (docs/wbs/26-cdn.md)
#
# - 이 파일은 cdn 그룹 담당만 수정함. 공통 파일(versions.tf, providers.tf, backend.tf)은 STA 담당만 수정
# - module "cdn" 호출과 그룹 전용 variable·locals만 둠. resource·data는 modules/cdn/에 작성
# - import 블록은 imports_cdn.tf에 작성
# - 작업 절차: docs/guides/import-procedure.md

# 이름·태그·원본 ID 접미사는 실제 값과 같게 둠(2026-12-22 재조사, docs/records/inventory.md 7~9절)
locals {
  cdn_domain_name = "bigdataboaz.com" # imports_cdn.tf에서 영역·레코드·인증서를 찾을 때도 씀
}

module "cdn" {
  source = "../../modules/cdn"

  # 인증서는 us-east-1에만 있음
  providers = {
    aws           = aws
    aws.us_east_1 = aws.us_east_1
  }

  season     = local.season
  group_vars = local.group_vars.cdn

  domain_name = local.cdn_domain_name

  # 다른 그룹 output 참조(import-procedure.md 1-1-2절)
  bucket_regional_domain_names = module.storage.bucket_regional_domain_names
  ec2_a_public_dns             = module.compute.ec2_a_public_dns
  alb_dns_name                 = module.compute.alb_dns_name

  # 콘솔이 원본 ID 뒤에 붙인 문자열. www는 붙어 있지 않음
  origin_id_suffixes = {
    api   = "-mp846xt4kgm"
    www   = ""
    admin = "-mqpaesj801e"
  }

  distribution_tags = {
    api    = { Environment = "prod", Name = "boaz-prod-api" }
    www    = { Environment = "prod", Name = "boaz-prod-web" }
    admin  = { Name = "boaz-prod-web-admin" }
    static = { Environment = "prod", Name = "boaz-prod-static" }
  }

  origin_access_controls = {
    www    = { name = "oac-boaz-prod-frontend.s3.ap-northeast-2.amazonaws.com", description = "" }
    admin  = { name = "oac-boaz-prod-frontend-admin.s3.ap-northeast-2.amazo-mqpakz7qhg6", description = "Created by CloudFront" }
    static = { name = "oac-boaz-archiving", description = "" }
  }

  static_response_headers_policy_name = "boaz-prod-static-image-headers"

  www_spa_rewrite_function = {
    name    = "boaz-prod-www-spa-rewrite"
    comment = "www SPA rewrite (#160) + dot-path log (#191)"
  }

  admin_spa_rewrite_function = {
    name    = "boaz-prod-admin-spa-rewrite"
    comment = "admin SPA rewrite (#160)"
  }
}
