# Route53 영역과 배포 별칭 레코드
# - 관리 레코드는 api·www·admin·static 4개. dev·dev-back, 인증서 검증 CNAME, TXT는 관리 제외(decisions.md "관리 대상 버킷·레코드")

resource "aws_route53_zone" "main" {
  name    = var.domain_name
  comment = ""

  lifecycle {
    prevent_destroy = true
  }
}

locals {
  distributions = {
    api    = aws_cloudfront_distribution.api
    www    = aws_cloudfront_distribution.www
    admin  = aws_cloudfront_distribution.admin
    static = aws_cloudfront_distribution.static
  }
}

resource "aws_route53_record" "distribution" {
  for_each = local.distributions

  zone_id = aws_route53_zone.main.zone_id
  name    = "${each.key}.${var.domain_name}"
  type    = "A"

  alias {
    name                   = each.value.domain_name
    zone_id                = each.value.hosted_zone_id
    evaluate_target_health = false
  }

  lifecycle {
    prevent_destroy = true
  }
}
