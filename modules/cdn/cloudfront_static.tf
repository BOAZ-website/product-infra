# static CloudFront 배포(원본: 아카이브 이미지 버킷, #245)

# 백엔드가 업로드 Content-Type을 그대로 저장해, 이미지로 위장한 HTML이 우리 도메인에서 실행될 수 있음
# style-src는 브라우저가 이미지를 직접 열 때 쓰는 인라인 스타일용
resource "aws_cloudfront_response_headers_policy" "static" {
  name = var.static_response_headers_policy_name

  security_headers_config {
    content_type_options {
      override = true
    }

    content_security_policy {
      content_security_policy = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
      override                = true
    }
  }
}

# web_acl_id 없음: 종량제 정적 이미지 전용 배포
resource "aws_cloudfront_distribution" "static" {
  aliases         = ["static.${var.domain_name}"]
  enabled         = true
  http_version    = "http2"
  is_ipv6_enabled = true
  price_class     = "PriceClass_All"
  tags            = var.distribution_tags["static"]

  origin {
    domain_name              = var.bucket_regional_domain_names["archiving"]
    origin_id                = var.bucket_regional_domain_names["archiving"]
    origin_access_control_id = aws_cloudfront_origin_access_control.frontend["static"].id
  }

  default_cache_behavior {
    target_origin_id           = var.bucket_regional_domain_names["archiving"]
    viewer_protocol_policy     = "redirect-to-https"
    allowed_methods            = ["GET", "HEAD"]
    cached_methods             = ["GET", "HEAD"]
    compress                   = true
    cache_policy_id            = data.aws_cloudfront_cache_policy.optimized.id
    response_headers_policy_id = aws_cloudfront_response_headers_policy.static.id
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
