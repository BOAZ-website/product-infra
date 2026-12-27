# database 모듈 입력
# - 모든 variable에 type과 description 필수(tflint)
# - 자원 ID·IP·계정 ID·환경 이름을 default로 넣지 않음. 값은 root(envs/prod/database.tf)에서 넘김
# - 시즌 입력은 `season` 하나(= local.season)로 받음
# - 그룹 값은 `group_vars`(= local.group_vars.<그룹>, 자기 그룹 부분만)로 받음
# - 쓰지 않는 variable은 선언하지 않음(tflint 미사용 경고)

variable "season" {
  description = "시즌 상태(local.season)"
  type = object({
    rds_multi_az = bool
  })
}

variable "subnet_ids" {
  description = "DB 서브넷 그룹에 넣을 서브넷 ID. 가용 영역 키 → ID(module.network.private_subnet_ids)"
  type        = map(string)
}

variable "security_group_id" {
  description = "RDS 보안 그룹 ID(module.network.security_group_ids[\"rds\"])"
  type        = string
}

variable "subnet_group" {
  description = "DB 서브넷 그룹의 이름과 설명. 이름을 바꾸면 교체가 일어나므로 실제 값과 같게 넘김. 설명 변경은 교체 없이 반영됨"
  type = object({
    name        = string
    description = string
  })
}

variable "parameter_group" {
  description = "파라미터 그룹. parameters는 기본값과 다른 값만 적음(파라미터 이름 → 값·적용 방식)"
  type = object({
    name        = string
    family      = string
    description = string
    parameters = map(object({
      value        = string
      apply_method = string
    }))
  })
}

variable "instance" {
  description = "RDS 인스턴스 설정. import 대상이라 실제 값과 같게 넘김"
  type = object({
    identifier                      = string
    engine                          = string
    engine_version                  = string
    instance_class                  = string
    storage_type                    = string
    allocated_storage               = number
    max_allocated_storage           = number
    backup_retention_period         = number
    backup_window                   = string
    maintenance_window              = string
    ca_cert_identifier              = string
    enabled_cloudwatch_logs_exports = list(string)
    tags                            = map(string)
  })
}
