# cdn 모듈 입력
# - 모든 variable에 type과 description 필수(tflint)
# - 자원 ID·IP·계정 ID·환경 이름을 default로 넣지 않음. 값은 root(envs/prod/cdn.tf)에서 넘김

variable "season" {
  description = "시즌 상태(local.season). api 원본의 역할 키(ec2_a, alb)와 포트만 씀"
  type = object({
    api_origin = object({
      target = string
      port   = number
    })
  })
  nullable = false

  validation {
    condition     = try(contains(["ec2_a:8080", "alb:80"], "${var.season.api_origin.target}:${var.season.api_origin.port}"), false)
    error_message = "api 원본은 ec2_a:8080 또는 alb:80 하나여야 합니다."
  }
}

variable "group_vars" {
  description = "cdn 그룹 값(local.group_vars.cdn). web_acl_arns: 배포에 연결된 웹 ACL ARN(키 api, www, admin)"
  type = object({
    web_acl_arns = map(string)
  })

  validation {
    condition     = alltrue([for k in ["api", "www", "admin"] : try(trimspace(var.group_vars.web_acl_arns[k]) != "", false)])
    error_message = "group_vars.web_acl_arns에 api, www, admin 웹 ACL ARN이 모두 있어야 합니다(빠지면 WAF 연결이 해제됨)."
  }
}

variable "domain_name" {
  description = "Route53 영역 도메인. 배포 별칭은 <역할 키>.<도메인>, 인증서는 *.<도메인>"
  type        = string
}

variable "bucket_regional_domain_names" {
  description = "S3 원본 버킷 리전 도메인. 역할 키(www, admin, archiving) → 도메인(module.storage.bucket_regional_domain_names)"
  type        = map(string)

  validation {
    condition     = alltrue([for k in ["www", "admin", "archiving"] : try(trimspace(var.bucket_regional_domain_names[k]) != "", false)])
    error_message = "bucket_regional_domain_names에 www, admin, archiving 버킷 도메인이 모두 있어야 합니다."
  }
}

variable "ec2_a_public_dns" {
  description = "EC2-A 퍼블릭 DNS(module.compute.ec2_a_public_dns). 공인 IP가 들어 있어 sensitive로 받음"
  type        = string
  sensitive   = true
  nullable    = false

  validation {
    condition     = trimspace(var.ec2_a_public_dns) != ""
    error_message = "ec2_a_public_dns가 비어 있습니다. compute 그룹의 EIP를 확인합니다."
  }
}

variable "alb_dns_name" {
  description = "ALB DNS 이름(module.compute.alb_dns_name). 시즌 off면 null"
  type        = string
}

variable "origin_id_suffixes" {
  description = "원본 ID에서 원본 도메인 뒤에 붙는 문자열. 역할 키(api, www, admin) → 접미사(없으면 빈 문자열)"
  type        = map(string)

  validation {
    condition     = alltrue([for k in ["api", "www", "admin"] : try(var.origin_id_suffixes[k] != null, false)])
    error_message = "origin_id_suffixes에 api, www, admin 키가 모두 있어야 합니다(접미사가 없으면 빈 문자열)."
  }
}

variable "distribution_tags" {
  description = "배포 태그. 역할 키(api, www, admin, static) → 태그"
  type        = map(map(string))

  validation {
    condition     = alltrue([for k in ["api", "www", "admin", "static"] : try(var.distribution_tags[k] != null, false)])
    error_message = "distribution_tags에 api, www, admin, static 키가 모두 있어야 합니다."
  }
}

variable "origin_access_controls" {
  description = "S3 원본 접근 제어(OAC). 역할 키(www, admin, static) → 이름·설명"
  type = map(object({
    name        = string
    description = string
  }))

  validation {
    condition     = alltrue([for k in ["www", "admin", "static"] : try(trimspace(var.origin_access_controls[k].name) != "", false)])
    error_message = "origin_access_controls에 www, admin, static 키와 이름이 모두 있어야 합니다."
  }
}

variable "static_response_headers_policy_name" {
  description = "static 배포 응답 헤더 정책 이름"
  type        = string
}

variable "www_spa_rewrite_function" {
  description = "www SPA 경로 처리 CloudFront Function의 이름·설명"
  type = object({
    name    = string
    comment = string
  })
}

variable "admin_spa_rewrite_function" {
  description = "admin SPA 경로 처리 CloudFront Function의 이름·설명"
  type = object({
    name    = string
    comment = string
  })
}
