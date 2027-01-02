# 공개 저장소 규칙: 계정 ID와 팀원 IP는 코드에 적지 않고 gitignore된 terraform.tfvars로 넘김 (예시: terraform.tfvars.example)

variable "expected_account_id" {
  description = "plan·apply를 허용할 AWS 계정 ID. 다른 계정 자격 증명이면 plan 단계에서 실패함"
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.expected_account_id))
    error_message = "AWS 계정 ID는 12자리 숫자여야 합니다."
  }
}

# 기본값을 두지 않음: 값을 빠뜨렸을 때 의도하지 않은 범위로 열리지 않게 함
variable "https_allowed_cidrs" {
  description = "443 접속을 허용할 IPv4 CIDR 목록. 2027-01-08까지 팀원 IP만, 2027-01-09부터 전체 공개(0.0.0.0/0)"
  type        = set(string)
  nullable    = false

  # Lightsail은 허용 범위를 적지 않은 규칙을 모든 IP에 열기 때문에 빈 목록을 막음
  validation {
    condition     = length(var.https_allowed_cidrs) > 0
    error_message = "https_allowed_cidrs가 비어 있으면 443이 모든 IP에 열릴 수 있습니다. 허용할 CIDR을 1개 이상 적습니다."
  }

  # cidrnetmask는 IPv4만 받음. cidrsubnet 비교는 네트워크 주소가 아닌 값(예: 10.0.0.5/24)을 걸러냄
  validation {
    condition = alltrue([
      for cidr in var.https_allowed_cidrs : try(cidrnetmask(cidr) != "" && cidrsubnet(cidr, 0, 0) == cidr, false)
    ])
    error_message = "https_allowed_cidrs에는 IPv4 CIDR만 적습니다. IP 1개는 끝에 /32를 붙입니다."
  }
}
