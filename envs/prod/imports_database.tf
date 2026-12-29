# database 그룹 import 블록 전용 파일 (담당 명세서: RDB, docs/wbs/25-rdb.md)
#
# - import 블록은 root 모듈(envs/prod) 바로 아래 파일에만 둘 수 있으므로 하위 폴더를 쓰지 않음
# - 자원 ID는 코드에 직접 쓰지 않음(공개 저장소 규칙, README "보안 정보 공개 금지")
# - 작업 절차: docs/guides/import-procedure.md
# - 이름 기반 import. 세 자원 모두 import id는 자원 이름(database.tf의 locals)
# - RDS 보안 그룹은 network 그룹이 import함(imports_network.tf)

import {
  to = module.database.aws_db_subnet_group.main
  id = local.database_subnet_group.name
}

import {
  to = module.database.aws_db_parameter_group.main
  id = local.database_parameter_group.name
}

import {
  to = module.database.aws_db_instance.main
  id = local.database_instance.identifier
}
