# www·admin CloudFront 배포(원본: 프론트 S3 버킷)

resource "aws_cloudfront_origin_access_control" "frontend" {
  for_each = var.origin_access_controls

  name                              = each.value.name
  description                       = each.value.description
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"

  lifecycle {
    prevent_destroy = true
  }
}

# www SPA 경로 처리(#160). 오류 응답 대체 대신 씀. 없는 정적 파일은 S3 403이 그대로 나가 4xx 경보에 잡힘
# - 코드 파일은 운영(LIVE) 코드와 바이트까지 같아야 plan에 변경이 없음
# - 2026-12-23 기준 운영 함수에는 임시 로그(#191)가 남아 있고 이 코드에는 없음(decisions.md "함수 임시 로그(#191)": import는 #160 코드로 함)
#   이 상태로 apply하면 운영의 로그가 지워짐. frontend#225의 예전 파일 정리 뒤 3일 확인이 이 로그를 쓰므로 apply 전에 #191 상태를 확인함
resource "aws_cloudfront_function" "www_spa_rewrite" {
  name    = var.www_spa_rewrite_function.name
  comment = var.www_spa_rewrite_function.comment
  runtime = "cloudfront-js-2.0"
  publish = true
  code    = file("${path.module}/functions/www-spa-rewrite.js")

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_cloudfront_distribution" "www" {
  aliases             = ["www.${var.domain_name}"]
  default_root_object = "index.html"
  enabled             = true
  http_version        = "http2"
  is_ipv6_enabled     = true
  price_class         = "PriceClass_All"
  web_acl_id          = var.group_vars.web_acl_arns["www"]
  tags                = var.distribution_tags["www"]

  origin {
    domain_name              = var.bucket_regional_domain_names["www"]
    origin_id                = "${var.bucket_regional_domain_names["www"]}${var.origin_id_suffixes["www"]}"
    origin_access_control_id = aws_cloudfront_origin_access_control.frontend["www"].id
  }

  default_cache_behavior {
    target_origin_id       = "${var.bucket_regional_domain_names["www"]}${var.origin_id_suffixes["www"]}"
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD"]
    cached_methods         = ["GET", "HEAD"]
    compress               = true
    cache_policy_id        = data.aws_cloudfront_cache_policy.optimized.id

    function_association {
      event_type   = "viewer-request"
      function_arn = aws_cloudfront_function.www_spa_rewrite.arn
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
  }
}

resource "aws_cloudfront_distribution" "admin" {
  aliases             = ["admin.${var.domain_name}"]
  default_root_object = "index.html"
  enabled             = true
  http_version        = "http2"
  is_ipv6_enabled     = true
  price_class         = "PriceClass_All"
  web_acl_id          = var.group_vars.web_acl_arns["admin"]
  tags                = var.distribution_tags["admin"]

  origin {
    domain_name              = var.bucket_regional_domain_names["admin"]
    origin_id                = "${var.bucket_regional_domain_names["admin"]}${var.origin_id_suffixes["admin"]}"
    origin_access_control_id = aws_cloudfront_origin_access_control.frontend["admin"].id
  }

  default_cache_behavior {
    target_origin_id           = "${var.bucket_regional_domain_names["admin"]}${var.origin_id_suffixes["admin"]}"
    viewer_protocol_policy     = "redirect-to-https"
    allowed_methods            = ["GET", "HEAD"]
    cached_methods             = ["GET", "HEAD"]
    compress                   = true
    cache_policy_id            = data.aws_cloudfront_cache_policy.optimized.id
    response_headers_policy_id = data.aws_cloudfront_response_headers_policy.security_headers.id # CDN-03-02
  }

  # SPA 오류 응답(CDN-03-03). 정적 파일 경로를 빼는 변경은 #160에서 함
  dynamic "custom_error_response" {
    for_each = toset([403, 404])

    content {
      error_code            = custom_error_response.value
      response_code         = 200
      response_page_path    = "/index.html"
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
  }
}
