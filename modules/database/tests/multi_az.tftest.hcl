# database 모듈 검사(#312)와 즉시 적용 검사. AWS에 요청하지 않음(mock provider)
# 인스턴스의 Multi-AZ가 시즌 값(season.rds_multi_az)을 그대로 따르는지 확인함

mock_provider "aws" {
  # KMS 키 ARN 형식 검사를 통과하는 가짜 값(계정 ID 자리는 aws)
  override_data {
    target = data.aws_kms_alias.rds
    values = { target_key_arn = "arn:aws:kms:ap-northeast-2:aws:key/fake-key" }
  }
}

variables {
  season            = { rds_multi_az = false }
  subnet_ids        = { a = "fake-private-a", c = "fake-private-c" }
  security_group_id = "fake-rds"
  subnet_group      = { name = "fake-subnet-group", description = "fake" }
  parameter_group   = { name = "fake-parameter-group", family = "mysql8.4", description = "fake", parameters = {} }
  instance = {
    identifier                      = "fake-db"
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
    enabled_cloudwatch_logs_exports = ["error"]
    tags                            = {}
  }
}

run "offseason_is_single_az" {
  command = plan

  assert {
    condition     = aws_db_instance.main.multi_az == false
    error_message = "평시(rds_multi_az = false)에는 Multi-AZ가 꺼져 있어야 합니다."
  }
  assert {
    condition     = aws_db_instance.main.apply_immediately == true
    error_message = "RDS 변경은 유지보수 창을 기다리지 않고 바로 적용해야 합니다(SEA-02)."
  }
}

run "season_is_multi_az" {
  command = plan

  variables {
    season = { rds_multi_az = true }
  }

  assert {
    condition     = aws_db_instance.main.multi_az == true
    error_message = "시즌(rds_multi_az = true)에는 Multi-AZ가 켜져 있어야 합니다."
  }
}
