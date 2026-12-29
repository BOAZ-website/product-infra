# database 그룹: RDS
# 담당 명세서: RDB (docs/wbs/25-rdb.md)
#
# - 이 파일은 database 그룹 담당만 수정함. 공통 파일(versions.tf, providers.tf, backend.tf)은 STA 담당만 수정
# - module "database" 호출과 그룹 전용 variable·locals만 둠. resource·data는 modules/database/에 작성
# - import 블록은 imports_database.tf에 작성
# - 작업 절차: docs/guides/import-procedure.md

# 값은 모두 현행 값(2026-12-27 조회, inventory.md 5절). 이름은 공개 가능한 값이라 그룹 값 키 없이 적고 import id로도 씀(imports_database.tf)
locals {
  database_subnet_group = {
    name        = "boaz-prod-rds-subnet-group"
    description = "for prod rds"
  }

  # 기본값과 다른 파라미터만 적음. time_zone은 현행 적용 방식이 pending-reboot
  # 느린 쿼리 로그 3개는 2026-11-25 콘솔로 켠 값(decisions.md "RDS 느린 쿼리 로그 켜기(시즌 전)")
  database_parameter_group = {
    name        = "boaz-prod-mysql84"
    family      = "mysql8.4"
    description = "boaz mysql prod db parameter group"
    parameters = {
      time_zone       = { value = "Asia/Seoul", apply_method = "pending-reboot" }
      slow_query_log  = { value = "1", apply_method = "immediate" }
      long_query_time = { value = "1", apply_method = "immediate" }
      log_output      = { value = "FILE", apply_method = "immediate" }
    }
  }

  # - instance_class 변경은 별도 승인(25-rdb.md "범위 밖")
  # - 백업·유지보수 창은 UTC. 유지보수 창은 한국시간 금 05:00~05:30
  database_instance = {
    identifier                      = "boaz-prod-db"
    engine                          = "mysql"
    engine_version                  = "8.4"
    instance_class                  = "db.t3.micro"
    storage_type                    = "gp3"
    allocated_storage               = 20
    max_allocated_storage           = 100
    backup_retention_period         = 7
    backup_window                   = "19:00-19:30"
    maintenance_window              = "thu:20:00-thu:20:30"
    ca_cert_identifier              = "rds-ca-rsa2048-g1"
    enabled_cloudwatch_logs_exports = ["error", "slowquery"]
    tags                            = { app = "boaz-api", Environment = "prod" }
  }
}

module "database" {
  source = "../../modules/database"

  season = local.season

  # network output 참조. ID를 코드나 그룹 값에 다시 적지 않음
  subnet_ids        = module.network.private_subnet_ids
  security_group_id = module.network.security_group_ids["rds"]

  subnet_group    = local.database_subnet_group
  parameter_group = local.database_parameter_group
  instance        = local.database_instance
}
