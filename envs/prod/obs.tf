# obs 그룹: 모니터링·경보(SNS, CloudWatch 경보, Discord 알림 Lambda)
# 담당 명세서: OBS (docs/wbs/20-obs.md)
#
# - 이 파일은 obs 그룹 담당만 수정함. 공통 파일(versions.tf, providers.tf, backend.tf)은 STA 담당만 수정
# - module "obs" 호출과 그룹 전용 variable·locals만 둠. resource·data는 modules/obs/에 작성
# - 콘솔로 이미 만든 로그 그룹·SNS 주제·구독·경보, 요청 로그 지표 필터, 운영 대시보드는 import함(imports_obs.tf). CloudFront 5xx 경보와 그 SNS 주제(us-east-1)만 새로 만듦
# - 경보 수신 이메일은 코드에 적지 않고 SSM 그룹 값(local.group_vars.obs.<키>)으로 받음(docs/guides/import-procedure.md 1-1절)
# - Discord 웹훅 URL은 시크릿이라 그룹 값에 넣지 않음. 수동 등록한 SecureString을 Lambda가 실행 시 읽음(OBS-01-06)
# - 작업 절차: docs/guides/import-procedure.md

locals {
  # 기존 SNS 주제 이름(import id 조립에도 씀)
  obs_alert_topic_name = "boaz-alerts"

  # 경보 설명 25개 중 기존 경보 12개분(형식 검사는 tests/static/test_alarm_descriptions.py)
  # - 첫 줄: <구분> · <신호> (<사용자 영향>, 심각도 <높음|중간|낮음>). 심각도는 engineering-playbook process/incident.md "경보별 기본 심각도" 표 그대로
  # - 둘째 줄부터 "먼저 볼 것": 누구나 할 확인을 앞에, 인프라 담당 확인을 뒤에
  # - EC2-B 경보도 표대로(상태 검사 높음, 자원 낮음). 평시 정지 상태라 울려도 무시하고, 예비 서버 투입 중이면 장애로 취급
  # - 표에 없는 신호(서버 메모리·디스크 등)는 "서버 자원" 행, DB 연결 수는 "DB CPU·연결 수" 행을 씀
  obs_alarm_descriptions = {
    ec2_a_status = join("\n", [
      "장애 · API 서버 A 상태 검사 실패 (영향 확인 필요, 심각도 높음)",
      "홈페이지 첫 화면과 /apply를 열어 보고, API 헬스체크 경보나 앱 5xx 경보가 함께 울렸는지 확인. 함께 울렸으면 사용자 영향이 있으므로 바로 인프라 담당에게 공유",
      "인프라 담당: EC2 콘솔에서 API 서버 A의 시스템·인스턴스 상태 검사 결과를 확인. 계속 실패하면 재부팅 여부를 판단",
    ])
    ec2_b_status = join("\n", [
      "장애 · 예비 서버 B 상태 검사 실패 (영향 확인 필요, 심각도 높음)",
      "예비 서버 B는 평시 정지 상태라 울려도 무시. 예비 서버를 투입 중이면 장애로 취급(운영 문서 docs/guides/operations.md 9절)",
      "투입 중이면 홈페이지 첫 화면과 /apply를 열어 보고 인프라 담당에게 공유",
      "인프라 담당: EC2 콘솔에서 예비 서버 B의 시스템·인스턴스 상태 검사 결과를 확인",
    ])
    ec2_a_cpu = join("\n", [
      "참고 · API 서버 A CPU 사용률 높음 (영향 확인 필요, 심각도 낮음)",
      "API 응답 지연 경보나 헬스체크 경보가 함께 울렸는지 확인. 함께 울렸으면 사용자 영향이 있을 수 있으므로 인프라 담당에게 공유",
      "인프라 담당: 대시보드 boaz-prod-ops의 EC2 구역에서 CPU 추이와 CPU 크레딧 잔량 확인",
    ])
    ec2_b_cpu = join("\n", [
      "참고 · 예비 서버 B CPU 사용률 높음 (영향 확인 필요, 심각도 낮음)",
      "예비 서버 B는 평시 정지 상태라 울려도 무시. 예비 서버를 투입 중이면 장애로 취급(운영 문서 docs/guides/operations.md 9절)",
      "인프라 담당: 대시보드 boaz-prod-ops의 EC2 구역에서 예비 서버 B CPU 추이 확인",
    ])
    ec2_a_memory = join("\n", [
      "참고 · API 서버 A 메모리 사용률 높음 (영향 확인 필요, 심각도 낮음)",
      "API 응답 지연 경보나 앱 5xx 경보가 함께 울렸는지 확인. 함께 울렸으면 인프라 담당에게 공유",
      "인프라 담당: 대시보드 boaz-prod-ops의 EC2 구역에서 메모리 추이 확인. 계속 오르면 앱 재시작이나 서버 증설을 검토",
    ])
    ec2_b_memory = join("\n", [
      "참고 · 예비 서버 B 메모리 사용률 높음 (영향 확인 필요, 심각도 낮음)",
      "예비 서버 B는 평시 정지 상태라 울려도 무시. 예비 서버를 투입 중이면 장애로 취급(운영 문서 docs/guides/operations.md 9절)",
      "인프라 담당: 대시보드 boaz-prod-ops의 EC2 구역에서 예비 서버 B 메모리 추이 확인",
    ])
    ec2_a_disk = join("\n", [
      "참고 · API 서버 A 디스크 사용률 높음 (영향 확인 필요, 심각도 낮음)",
      "API 헬스체크 경보나 앱 5xx 경보가 함께 울렸는지 확인. 함께 울렸으면 인프라 담당에게 공유",
      "인프라 담당: 대시보드 boaz-prod-ops의 EC2 구역에서 디스크 추이 확인. 로그나 배포 파일이 쌓였는지 확인하고 정리",
    ])
    ec2_b_disk = join("\n", [
      "참고 · 예비 서버 B 디스크 사용률 높음 (영향 확인 필요, 심각도 낮음)",
      "예비 서버 B는 평시 정지 상태라 울려도 무시. 예비 서버를 투입 중이면 장애로 취급(운영 문서 docs/guides/operations.md 9절)",
      "인프라 담당: 대시보드 boaz-prod-ops의 EC2 구역에서 예비 서버 B 디스크 추이 확인",
    ])
    rds_cpu = join("\n", [
      "참고 · DB CPU 사용률 높음 (영향 확인 필요, 심각도 낮음)",
      "앱 5xx 경보나 API 응답 지연 경보가 함께 울렸는지 확인. 함께 울렸으면 중간 이상으로 보고 인프라 담당에게 공유",
      "인프라 담당: 대시보드 boaz-prod-ops에서 DB CPU·연결 수와 느린 쿼리 로그 확인",
    ])
    rds_connections = join("\n", [
      "참고 · DB 연결 수 많음 (영향 확인 필요, 심각도 낮음)",
      "앱 5xx 경보나 API 응답 지연 경보가 함께 울렸는지 확인. 함께 울렸으면 중간 이상으로 보고 인프라 담당에게 공유",
      "인프라 담당: 대시보드 boaz-prod-ops에서 DB 연결 수 추이와 느린 쿼리 로그 확인. 앱 서버 대수(시즌에는 2대)도 함께 봄",
    ])
    rds_free_storage = join("\n", [
      "확인 필요 · DB 남은 저장 공간 부족 (영향 확인 필요, 심각도 중간)",
      "지원서 제출·임시저장이 실패하는지 확인. 쓰기 실패가 나오면 장애로 올리고 인프라 담당에게 바로 공유",
      "인프라 담당: DB 남은 저장 공간(할당 20GB의 20% 미만)과 로그·테이블 증가 추이 확인. 저장 공간 증설을 검토",
    ])
    rds_freeable_memory = join("\n", [
      "참고 · DB 여유 메모리 부족 (영향 확인 필요, 심각도 낮음)",
      "앱 5xx 경보나 헬스체크 경보가 함께 울렸는지 확인. 함께 울렸으면 장애로 올리고 인프라 담당에게 공유",
      "인프라 담당: 운영 문서(docs/guides/operations.md) 7절의 판단표를 따름(연결 수·스왑 추이 확인, 지속되면 DB 클래스 변경 검토)",
    ])
  }

  # 기존 경보 12개. 이름·조건은 현행 값 그대로(describe-alarms, 2026-11-15). 설명만 위 형식으로 다시 씀(#206)
  # - 이름은 import id라 바꾸면 교체가 됨. 공백·한글도 현행 그대로 둠
  # - target: 지표 차원 대상. ec2_a·ec2_b는 InstanceId(Name 태그로 조회), rds는 DBInstanceIdentifier
  # - 생략한 값: datapoints_to_alarm null, treat_missing_data "missing"
  # - 정상 복구 알림(ok_actions)은 모든 경보에 켬(2026-11-25, #115). 콘솔 현행은 RDS 경보 2개만 켜져 있었음
  #   모듈 기본값은 false라 경보마다 직접 적음. 나중에 import하는 경보는 현행 값대로 따로 정함
  obs_existing_alarms = {
    ec2_a_status    = { name = "EC2-A-StatusCheckFailed", description = local.obs_alarm_descriptions.ec2_a_status, target = "ec2_a", namespace = "AWS/EC2", metric = "StatusCheckFailed", statistic = "Average", period = 300, evaluation_periods = 1, datapoints_to_alarm = 1, operator = "GreaterThanOrEqualToThreshold", threshold = 1, ok_actions = true }
    ec2_b_status    = { name = "EC2 - B -  StatusCheckFailed", description = local.obs_alarm_descriptions.ec2_b_status, target = "ec2_b", namespace = "AWS/EC2", metric = "StatusCheckFailed", statistic = "Average", period = 300, evaluation_periods = 1, datapoints_to_alarm = 1, operator = "GreaterThanOrEqualToThreshold", threshold = 1, ok_actions = true }
    ec2_a_cpu       = { name = "EC2-A-CPU 과부하", description = local.obs_alarm_descriptions.ec2_a_cpu, target = "ec2_a", namespace = "AWS/EC2", metric = "CPUUtilization", statistic = "Average", period = 300, evaluation_periods = 1, datapoints_to_alarm = 1, operator = "GreaterThanOrEqualToThreshold", threshold = 80, ok_actions = true }
    ec2_b_cpu       = { name = "EC2 - B - CPU 과부하", description = local.obs_alarm_descriptions.ec2_b_cpu, target = "ec2_b", namespace = "AWS/EC2", metric = "CPUUtilization", statistic = "Average", period = 600, evaluation_periods = 1, datapoints_to_alarm = 1, operator = "GreaterThanOrEqualToThreshold", threshold = 80, ok_actions = true }
    ec2_a_memory    = { name = "EC2-A-Memory-80 초과", description = local.obs_alarm_descriptions.ec2_a_memory, target = "ec2_a", namespace = "BOAZ/Backend", metric = "mem_used_percent", statistic = "Average", period = 600, evaluation_periods = 1, datapoints_to_alarm = 1, operator = "GreaterThanOrEqualToThreshold", threshold = 80, ok_actions = true }
    ec2_b_memory    = { name = "EC2-B-메모리 과부하", description = local.obs_alarm_descriptions.ec2_b_memory, target = "ec2_b", namespace = "BOAZ/Backend", metric = "mem_used_percent", statistic = "Average", period = 600, evaluation_periods = 1, datapoints_to_alarm = 1, operator = "GreaterThanThreshold", threshold = 80, ok_actions = true }
    ec2_a_disk      = { name = "EC2-A-디스크 과부하", description = local.obs_alarm_descriptions.ec2_a_disk, target = "ec2_a", namespace = "BOAZ/Backend", metric = "disk_used_percent", statistic = "Average", period = 600, evaluation_periods = 1, datapoints_to_alarm = 1, operator = "GreaterThanThreshold", threshold = 80, extra_dimensions = { path = "/", device = "nvme0n1p1", fstype = "ext4" }, ok_actions = true }
    ec2_b_disk      = { name = "EC2-B-디스크 과부하", description = local.obs_alarm_descriptions.ec2_b_disk, target = "ec2_b", namespace = "BOAZ/Backend", metric = "disk_used_percent", statistic = "Average", period = 600, evaluation_periods = 1, datapoints_to_alarm = 1, operator = "GreaterThanThreshold", threshold = 80, extra_dimensions = { path = "/", device = "nvme0n1p1", fstype = "ext4" }, ok_actions = true }
    rds_cpu         = { name = "boaz-prod-db-High-CPUUtilization", description = local.obs_alarm_descriptions.rds_cpu, target = "rds", namespace = "AWS/RDS", metric = "CPUUtilization", statistic = "Average", period = 300, evaluation_periods = 1, operator = "GreaterThanThreshold", threshold = 80, ok_actions = true }
    rds_connections = { name = "boaz-prod-db-High-DatabaseConnections", description = local.obs_alarm_descriptions.rds_connections, target = "rds", namespace = "AWS/RDS", metric = "DatabaseConnections", statistic = "Average", period = 300, evaluation_periods = 1, operator = "GreaterThanThreshold", threshold = 50, ok_actions = true }
    # 할당 20GB의 20%(4GiB)
    rds_free_storage = { name = "boaz-prod-db-Low-FreeStorageSpace", description = local.obs_alarm_descriptions.rds_free_storage, target = "rds", namespace = "AWS/RDS", metric = "FreeStorageSpace", statistic = "Minimum", period = 300, evaluation_periods = 1, operator = "LessThanThreshold", threshold = 4 * 1024 * 1024 * 1024, treat_missing_data = "notBreaching", ok_actions = true }
    # 60MiB, 지표 누락은 위반으로 봄(breaching). 근거: decisions.md "2026-12 RDS 여유 메모리 재발 대응" 행(#230)
    rds_freeable_memory = { name = "boaz-prod-db-Low-FreeableMemory", description = local.obs_alarm_descriptions.rds_freeable_memory, target = "rds", namespace = "AWS/RDS", metric = "FreeableMemory", statistic = "Average", period = 300, evaluation_periods = 3, datapoints_to_alarm = 3, operator = "LessThanThreshold", threshold = 60 * 1024 * 1024, treat_missing_data = "breaching", ok_actions = true }
  }
}

# 시즌 상태별 월 비용 예산(USD, #243)
# 예산은 한 달 전체 비용을 보므로, 시즌이 있었던 달은 season-down 뒤에도 그달 말까지 시즌 예산(150)을 유지해야 함
# budget_season을 따로 두고 비우면 season_capacity를 따름. season-down PR에서 budget_season = "on"을 넣고 다음 달 초 PR로 지움
variable "budget_season" {
  description = "월 비용 예산에 쓸 시즌 상태(off/on). null이면 season_capacity를 따름. season-down한 달에는 그달 말까지 on으로 둠"
  type        = string
  default     = null

  validation {
    condition     = contains(["off", "on"], coalesce(var.budget_season, "off"))
    error_message = "budget_season은 off, on 또는 null만 허용합니다."
  }
}

locals {
  obs_monthly_budget_usd = { off = 80, on = 150 }
  obs_budget_season      = coalesce(var.budget_season, var.season_capacity)
}

module "obs" {
  source = "../../modules/obs"

  providers = {
    aws           = aws
    aws.us_east_1 = aws.us_east_1
  }

  name_prefix      = "boaz-prod"
  alert_topic_name = local.obs_alert_topic_name

  # 경보 대상 이름. compute·database output 참조
  ec2_names              = module.compute.ec2_names
  db_instance_identifier = module.database.db_instance_identifier

  # CloudWatch Agent가 쓰는 기존 로그 그룹(2026-05-16 생성). 2026-11-24 30일에서 90일로 변경(OBS-01-03, 사후 원인 조사용)
  app_log_group_name = "/boaz/api/application"
  log_retention_days = 90

  # RDS 로그 그룹(OBS-01-07). error는 import, slowquery는 새로 만듦(2026-11-25 조회 시 없음)
  rds_log_types          = ["error", "slowquery"]
  rds_log_retention_days = 90

  # Discord 경보 전달 Lambda(OBS-01-06). 웹훅 파라미터는 수동 등록한 SecureString
  discord_webhook_parameter_name = "/boaz/obs/discord-webhook-url"
  lambda_log_retention_days      = 30

  # api 헬스체크(OBS-01-08). 사용자와 같은 경로(api CloudFront)로 부름
  health_check_url = "https://api.${local.cdn_domain_name}/actuator/health"
  # 홈페이지 점검(#271). 같은 Lambda가 방문자와 같은 경로(www CloudFront·웹 ACL)로 부름
  www_base_url = "https://www.${local.cdn_domain_name}"

  # 운영 대시보드의 admin 5xx 비율 위젯용. storage 그룹 값의 admin 배포 ID를 같이 씀(#174)
  dashboard_admin_distribution_id = local.group_vars.storage.frontend_distribution_ids["admin"]

  # 시즌 상태에 따라 시즌 경보와 운영 대시보드의 ALB 구역을 넣고 뺌(#174, SEA-02)
  # compute 자원을 참조하므로 시즌을 켜고 끌 때 compute를 먼저 apply해야 함. 순서가 바뀌면 obs plan에 ALB 생성·삭제가 섞여 apply-group.sh가 멈춤
  # 평시에도 compute에 apply하지 않은 변경이 남아 있으면 obs apply가 같은 이유로 멈출 수 있음
  alb_enabled                 = local.season.alb_enabled
  alb_arn_suffix              = module.compute.alb_arn_suffix
  alb_target_group_arn_suffix = module.compute.target_group_arn_suffix

  # 월 비용 예산(#243). 평시 월 53~55달러, 시즌 달 약 110~130달러(2026-06~12 비용 탐색기) 기준으로 2026-12-22 PM 결정
  monthly_budget_usd         = local.obs_monthly_budget_usd[local.obs_budget_season]
  cost_anomaly_threshold_usd = 10

  existing_alarms = local.obs_existing_alarms
  group_vars      = local.group_vars.obs
}
