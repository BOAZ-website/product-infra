# cdn 그룹 import 블록 전용 파일 (담당 명세서: CDN, docs/wbs/26-cdn.md)
#
# - import 블록은 root 모듈(envs/prod) 바로 아래 파일에만 둘 수 있으므로 하위 폴더를 쓰지 않음
# - 자원 ID는 코드에 직접 쓰지 않음(공개 저장소 규칙, README "보안 정보 공개 금지")
# - 작업 절차: docs/guides/import-procedure.md
# - 영역 ID와 인증서 ARN은 도메인으로 조회함(import-procedure.md 1-1절 2번). import에만 쓰므로 이 파일에 두고 import 블록을 지울 때 함께 지움

data "aws_route53_zone" "cdn_import" {
  name         = local.cdn_domain_name
  private_zone = false
}

data "aws_acm_certificate" "cdn_import" {
  provider = aws.us_east_1

  domain   = "*.${local.cdn_domain_name}"
  statuses = ["ISSUED"]
}

import {
  to = module.cdn.aws_cloudfront_distribution.api
  id = local.group_vars.cdn.distribution_ids["api"]
}

import {
  to = module.cdn.aws_cloudfront_distribution.www
  id = local.group_vars.cdn.distribution_ids["www"]
}

import {
  to = module.cdn.aws_cloudfront_distribution.admin
  id = local.group_vars.cdn.distribution_ids["admin"]
}

import {
  for_each = local.group_vars.cdn.oac_ids
  to       = module.cdn.aws_cloudfront_origin_access_control.frontend[each.key]
  id       = each.value
}

# 함수 import id는 이름
import {
  to = module.cdn.aws_cloudfront_function.www_spa_rewrite
  id = "boaz-prod-www-spa-rewrite"
}

import {
  to = module.cdn.aws_route53_zone.main
  id = data.aws_route53_zone.cdn_import.zone_id
}

# 레코드 import id는 <영역 ID>_<이름>_<유형>
import {
  for_each = toset(["api", "www", "admin"])
  to       = module.cdn.aws_route53_record.distribution[each.key]
  id       = "${data.aws_route53_zone.cdn_import.zone_id}_${each.key}.${local.cdn_domain_name}_A"
}

import {
  to = module.cdn.aws_acm_certificate.main
  id = data.aws_acm_certificate.cdn_import.arn
}
