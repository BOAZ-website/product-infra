# cdn 모듈 검사 (CDN-01, #60). AWS에 요청하지 않음(mock provider)
# - CI(ci.yml Terraform Validate)가 us-east-1 별칭 provider를 임시로 넣고 이 폴더의 테스트를 실행함
# - 로컬에서도 같은 provider 파일(zz_ci_alias_provider.tf)이 있어야 validate가 통과함. 이 파일은 커밋하지 않음

mock_provider "aws" {
  # 배포의 ARN 형식 검사를 통과하는 가짜 ARN(계정 ID 자리는 aws)
  override_resource {
    target = aws_cloudfront_function.www_spa_rewrite
    values = { arn = "arn:aws:cloudfront::aws:function/fake-function" }
  }
  override_resource {
    target = aws_cloudfront_function.admin_spa_rewrite
    values = { arn = "arn:aws:cloudfront::aws:function/fake-admin-function" }
  }
  # static 배포의 연결 대상을 plan에서 비교하려고 ID를 줌
  override_resource {
    target          = aws_cloudfront_origin_access_control.frontend["static"]
    override_during = plan
    values          = { id = "fake-oac-static" }
  }
  override_resource {
    target          = aws_cloudfront_response_headers_policy.static
    override_during = plan
    values          = { id = "fake-static-headers" }
  }
}

mock_provider "aws" {
  alias = "us_east_1"

  override_resource {
    target = aws_acm_certificate.main
    values = { arn = "arn:aws:acm:us-east-1:aws:certificate/fake-cert" }
  }
}

variables {

  season = { api_origin = { target = "ec2_a", port = 8080 } }
  group_vars = {
    web_acl_arns = {
      api   = "arn:aws:wafv2:us-east-1:aws:global/webacl/fake-api/fake-id"
      www   = "arn:aws:wafv2:us-east-1:aws:global/webacl/fake-www/fake-id"
      admin = "arn:aws:wafv2:us-east-1:aws:global/webacl/fake-admin/fake-id"
    }
  }
  domain_name                  = "example.invalid"
  bucket_regional_domain_names = { www = "fake-www.example.invalid", admin = "fake-admin.example.invalid", archiving = "fake-archiving.example.invalid" }
  ec2_a_public_dns             = "fake-ec2-a.example.invalid"
  alb_dns_name                 = null
  origin_id_suffixes           = { api = "-fake", www = "", admin = "-fake" }
  distribution_tags            = { api = {}, www = {}, admin = {}, static = {} }
  origin_access_controls = {
    www    = { name = "fake-www", description = "" }
    admin  = { name = "fake-admin", description = "" }
    static = { name = "fake-static", description = "" }
  }
  static_response_headers_policy_name = "fake-headers"
  www_spa_rewrite_function            = { name = "fake-function", comment = "" }
  admin_spa_rewrite_function          = { name = "fake-admin-function", comment = "" }
}

run "cdn_api_origin_is_ec2_a" {
  command = plan

  assert {
    condition = nonsensitive([
      for o in aws_cloudfront_distribution.api.origin : "${o.domain_name}:${o.custom_origin_config[0].http_port}"
    ]) == ["fake-ec2-a.example.invalid:8080"]
    error_message = "api_origin = ec2이면 원본은 EC2-A:8080 하나여야 합니다."
  }
  assert {
    condition = (
      aws_cloudfront_distribution.api.web_acl_id == var.group_vars.web_acl_arns["api"] &&
      aws_cloudfront_distribution.www.web_acl_id == var.group_vars.web_acl_arns["www"] &&
      aws_cloudfront_distribution.admin.web_acl_id == var.group_vars.web_acl_arns["admin"]
    )
    error_message = "배포마다 자기 웹 ACL이 연결돼야 합니다."
  }
  assert {
    condition = alltrue([
      for d in [aws_cloudfront_distribution.www, aws_cloudfront_distribution.admin] :
      length(d.custom_error_response) == 0 && length(d.default_cache_behavior[0].function_association) == 1
    ])
    error_message = "www·admin은 오류 응답 대체 없이 SPA 경로 함수를 써야 합니다(#160)."
  }
  assert {
    condition = (
      one(aws_cloudfront_distribution.static.origin).domain_name == "fake-archiving.example.invalid" &&
      one(aws_cloudfront_distribution.static.origin).origin_access_control_id == "fake-oac-static" &&
      aws_cloudfront_distribution.static.default_cache_behavior[0].response_headers_policy_id == "fake-static-headers"
    )
    error_message = "static은 archiving 원본을 OAC로 읽고 static 응답 헤더 정책을 써야 합니다(#245)."
  }
  assert {
    condition = (
      contains([
        for d in split(";", aws_cloudfront_response_headers_policy.static.security_headers_config[0].content_security_policy[0].content_security_policy) : trimspace(d)
      ], "sandbox") &&
      aws_cloudfront_response_headers_policy.static.security_headers_config[0].content_security_policy[0].override == true &&
      aws_cloudfront_response_headers_policy.static.security_headers_config[0].content_type_options[0].override == true
    )
    error_message = "static 응답 헤더 정책에 CSP sandbox와 nosniff가 있어야 합니다(#245)."
  }
}

run "cdn_api_origin_is_alb" {
  command = plan

  variables {
    season       = { api_origin = { target = "alb", port = 80 } }
    alb_dns_name = "fake-alb.example.invalid"
  }

  assert {
    condition = nonsensitive([
      for o in aws_cloudfront_distribution.api.origin : "${o.domain_name}:${o.custom_origin_config[0].http_port}"
    ]) == ["fake-alb.example.invalid:80"]
    error_message = "api_origin = alb이면 원본은 ALB:80 하나여야 합니다."
  }
}

run "cdn_alb_without_dns_is_rejected" {
  command = plan

  variables {
    season = { api_origin = { target = "alb", port = 80 } }
  }

  expect_failures = [aws_cloudfront_distribution.api]
}

run "cdn_unknown_origin_is_rejected" {
  command = plan

  variables {
    season = { api_origin = { target = "ec2_a,alb", port = 80 } }
  }

  expect_failures = [var.season]
}

run "cdn_wrong_origin_port_is_rejected" {
  command = plan

  variables {
    season       = { api_origin = { target = "alb", port = 8080 } }
    alb_dns_name = "fake-alb.example.invalid"
  }

  expect_failures = [var.season]
}

# 웹 ACL 검사는 run마다 한 키만 잘못 넣음. 한꺼번에 넣으면 일부 검사가 빠져도 통과함
run "cdn_empty_web_acl_is_rejected" {
  command = plan

  variables {
    group_vars = {
      web_acl_arns = {
        api   = ""
        www   = "arn:aws:wafv2:us-east-1:aws:global/webacl/fake-www/fake-id"
        admin = "arn:aws:wafv2:us-east-1:aws:global/webacl/fake-admin/fake-id"
      }
    }
  }

  expect_failures = [var.group_vars]
}

run "cdn_null_web_acl_is_rejected" {
  command = plan

  variables {
    group_vars = {
      web_acl_arns = {
        api   = "arn:aws:wafv2:us-east-1:aws:global/webacl/fake-api/fake-id"
        www   = null
        admin = "arn:aws:wafv2:us-east-1:aws:global/webacl/fake-admin/fake-id"
      }
    }
  }

  expect_failures = [var.group_vars]
}

run "cdn_missing_web_acl_is_rejected" {
  command = plan

  variables {
    group_vars = {
      web_acl_arns = {
        api = "arn:aws:wafv2:us-east-1:aws:global/webacl/fake-api/fake-id"
        www = "arn:aws:wafv2:us-east-1:aws:global/webacl/fake-www/fake-id"
      }
    }
  }

  expect_failures = [var.group_vars]
}

run "cdn_missing_inputs_are_rejected" {
  command = plan

  variables {
    bucket_regional_domain_names = { www = "fake-www.example.invalid" }
    ec2_a_public_dns             = ""
    origin_id_suffixes           = { www = "" }
    distribution_tags            = { api = {} }
    origin_access_controls       = { www = { name = "fake-www", description = "" } }
  }

  expect_failures = [
    var.bucket_regional_domain_names,
    var.ec2_a_public_dns,
    var.origin_id_suffixes,
    var.distribution_tags,
    var.origin_access_controls,
  ]
}
