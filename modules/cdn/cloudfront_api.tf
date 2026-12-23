# api CloudFront 배포(원본: 평시 EC2-A:8080, 모집 시즌 ALB:80)

locals {
  # 역할 키(season.api_origin.target) → 원본 도메인. 시즌 모델이 target을 하나만 넘기므로 원본은 항상 1개임
  api_origin_domains = {
    ec2_a = var.ec2_a_public_dns
    alb   = var.alb_dns_name
  }
  api_origin_domain = local.api_origin_domains[var.season.api_origin.target]

  # 원본 ID는 배포 안에서만 쓰는 이름. 시즌 전환 때 도메인·포트만 바뀌고 ID는 그대로임
  api_origin_id = "${var.ec2_a_public_dns}${var.origin_id_suffixes["api"]}"
}

resource "aws_cloudfront_distribution" "api" {
  aliases         = ["api.${var.domain_name}"]
  enabled         = true
  http_version    = "http2"
  is_ipv6_enabled = true
  price_class     = "PriceClass_All"
  web_acl_id      = var.group_vars.web_acl_arns["api"]
  tags            = var.distribution_tags["api"]

  origin {
    domain_name = local.api_origin_domain
    origin_id   = local.api_origin_id

    custom_origin_config {
      http_port                = var.season.api_origin.port
      https_port               = 443
      origin_protocol_policy   = "http-only"
      origin_ssl_protocols     = ["SSLv3", "TLSv1", "TLSv1.1", "TLSv1.2"] # 현행 값. http-only라 쓰이지 않음
      origin_read_timeout      = 30
      origin_keepalive_timeout = 5
    }
  }

  default_cache_behavior {
    target_origin_id           = local.api_origin_id
    viewer_protocol_policy     = "redirect-to-https"
    allowed_methods            = ["DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT"]
    cached_methods             = ["GET", "HEAD"]
    compress                   = true
    cache_policy_id            = data.aws_cloudfront_cache_policy.disabled.id
    origin_request_policy_id   = data.aws_cloudfront_origin_request_policy.all_viewer_and_cloudfront_headers.id
    response_headers_policy_id = data.aws_cloudfront_response_headers_policy.security_headers.id
  }

  # 응답 페이지 없이 오류 캐싱만 끔(CDN-02-03)
  dynamic "custom_error_response" {
    for_each = toset([403, 404, 500, 502, 503, 504])

    content {
      error_code            = custom_error_response.value
      error_caching_min_ttl = 0
    }
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    acm_certificate_arn      = aws_acm_certificate.main.arn
    minimum_protocol_version = "TLSv1.2_2021"
    ssl_support_method       = "sni-only"
  }

  lifecycle {
    prevent_destroy = true

    # 원본 주소가 비어 있으면 plan을 멈춤(CDN-01-02)
    # ALB를 같은 plan에서 새로 만들면 주소를 아직 몰라 검사가 apply로 미뤄짐. 이 경우는 plan 게이트 G5(scripts/plan_gate.py)가 막음. season_capacity = on apply와 api_origin = alb apply를 나눔
    precondition {
      condition     = local.api_origin_domain != null && local.api_origin_domain != ""
      error_message = "api 원본 주소가 비어 있습니다. api_origin = alb이면 ALB가 먼저 있어야 합니다(season_capacity = on을 먼저 apply)."
    }
  }
}
