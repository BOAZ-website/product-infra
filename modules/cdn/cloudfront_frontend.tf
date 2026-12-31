# www·admin CloudFront 배포(원본: 프론트 S3 버킷)와 S3 원본 OAC(static 배포 것 포함)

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
# - 점 있는 경로의 로그(#191)는 정식 설정으로 유지함(decisions.md "홈페이지 CDN 함수 로그 유지(#191)"). 로그 그룹의 보관 기간 7일은 Terraform 밖에서 설정함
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

# admin SPA 경로 처리(#160). 정액 요금제 배포는 함수를 다른 배포와 같이 쓸 수 없어 www와 따로 둠
resource "aws_cloudfront_function" "admin_spa_rewrite" {
  name    = var.admin_spa_rewrite_function.name
  comment = var.admin_spa_rewrite_function.comment
  runtime = "cloudfront-js-2.0"
  publish = true
  code    = file("${path.module}/functions/admin-spa-rewrite.js")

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

    # SPA 경로 처리(CDN-03-03). 오류 응답 대체는 없는 정적 파일에도 200 HTML을 주므로 쓰지 않음(#160)
    function_association {
      event_type   = "viewer-request"
      function_arn = aws_cloudfront_function.admin_spa_rewrite.arn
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
