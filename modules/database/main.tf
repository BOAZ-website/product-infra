# database 모듈
# 담당 명세서: RDB (docs/wbs/25-rdb.md) · 이슈: #59 RDB-01
# 관리 자원: RDS 인스턴스, DB 서브넷 그룹, 파라미터 그룹(RDS 보안 그룹은 network가 관리)
#
# - resource·data는 이 폴더에 작성함. 자원이 많으면 역할별 파일로 나눔(예: vpc.tf, security_groups.tf)
# - 작성 규칙: docs/guides/import-procedure.md 1절 "모듈 작성 규칙"
# - 이 파일은 비워 두거나 자원을 직접 적어도 됨

# 암호화 키는 AWS 관리형 기본 RDS 키(RDB-01-03). ARN을 코드에 적지 않고 별칭으로 조회함
data "aws_kms_alias" "rds" {
  name = "alias/aws/rds"
}

resource "aws_db_subnet_group" "main" {
  name        = var.subnet_group.name
  description = var.subnet_group.description
  subnet_ids  = values(var.subnet_ids)
}

resource "aws_db_parameter_group" "main" {
  name        = var.parameter_group.name
  family      = var.parameter_group.family
  description = var.parameter_group.description

  dynamic "parameter" {
    for_each = var.parameter_group.parameters
    content {
      name         = parameter.key
      value        = parameter.value.value
      apply_method = parameter.value.apply_method
    }
  }
}

# - username·db_name·port·availability_zone·option_group_name은 적지 않음. 적지 않으면 실제 값을 그대로 따름
# - iops·storage_throughput은 적지 않음(gp3 20GB에서는 기본값 고정이라 적으면 오류)
# - password 인자는 쓰지 않음. 비밀번호는 Terraform이 관리하지 않음(RDB-01-02)
# - apply_immediately = true: 시즌 전환의 Multi-AZ 변경이 유지보수 창까지 미뤄지지 않게 함
#   영향: 인스턴스 사양 등 다른 RDS 변경도 apply 즉시 적용됨. 재시작이 필요한 변경은 바로 중단이 생길 수 있음
#   RDS에 대기 중인 변경은 plan에 나오지 않지만 함께 적용됨. apply 전에 PendingModifiedValues가 비어 있는지 확인함(season-runbook.md 4절)
# - IAM 데이터베이스 인증은 켜지 않음(Trivy AWS-0176 예외): 현행 값이 꺼짐이고, 켜는 것은 import 범위 밖의 설정 변경임
#trivy:ignore:AWS-0176
resource "aws_db_instance" "main" {
  identifier     = var.instance.identifier
  engine         = var.instance.engine
  engine_version = var.instance.engine_version # 메이저.마이너만 적음. 실제 마이너 버전은 자동 업그레이드가 정하므로 변경 무시 목록에 넣음
  instance_class = var.instance.instance_class

  storage_type          = var.instance.storage_type
  allocated_storage     = var.instance.allocated_storage
  max_allocated_storage = var.instance.max_allocated_storage
  storage_encrypted     = true # 실제 값과 다르면 교체가 일어남(RDB-01-03)
  kms_key_id            = data.aws_kms_alias.rds.target_key_arn

  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [var.security_group_id]
  parameter_group_name   = aws_db_parameter_group.main.name
  multi_az               = var.season.rds_multi_az
  publicly_accessible    = false
  ca_cert_identifier     = var.instance.ca_cert_identifier

  backup_retention_period    = var.instance.backup_retention_period
  backup_window              = var.instance.backup_window
  maintenance_window         = var.instance.maintenance_window
  copy_tags_to_snapshot      = true
  auto_minor_version_upgrade = true
  apply_immediately          = true

  # 로그 그룹은 obs 그룹이 관리함(OBS-01-07). 목록이 실제 값과 다르면 내보내기가 바뀜(RDB-01-06)
  enabled_cloudwatch_logs_exports = var.instance.enabled_cloudwatch_logs_exports

  # 삭제 방지와 삭제 시 최종 스냅샷(RDB-01-02). 스냅샷 설정 둘은 AWS에 저장되지 않는 Terraform 전용 속성
  deletion_protection       = true
  skip_final_snapshot       = false
  final_snapshot_identifier = "${var.instance.identifier}-final"

  tags = var.instance.tags

  lifecycle {
    prevent_destroy = true
    # 메이저 업그레이드 때는 engine_version을 이 목록에서 빼고 진행함(목록에 있으면 plan에 나오지 않음)
    ignore_changes = [password, engine_version]
  }
}
