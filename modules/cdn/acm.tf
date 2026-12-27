# ACM 인증서(us-east-1). 배포 3개가 함께 씀
# - domain_name·SAN·검증 방식·키 알고리즘이 실제와 다르면 교체됨. 교체가 plan에 나오면 멈춤
# - 검증용 CNAME은 관리 제외, aws_acm_certificate_validation도 쓰지 않음

resource "aws_acm_certificate" "main" {
  provider = aws.us_east_1

  domain_name               = "*.${var.domain_name}"
  subject_alternative_names = ["*.${var.domain_name}"]
  validation_method         = "DNS"
  key_algorithm             = "RSA_2048"

  options {
    certificate_transparency_logging_preference = "ENABLED"
    export                                      = "DISABLED"
  }

  lifecycle {
    prevent_destroy       = true
    create_before_destroy = true
  }
}
