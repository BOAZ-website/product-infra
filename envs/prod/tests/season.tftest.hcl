# 시즌 변수·상태 모델 검사 (SEA-01). AWS에 요청하지 않음(mock provider, backend 미사용)
#   terraform -chdir=envs/prod init -backend=false
#   terraform -chdir=envs/prod test

mock_provider "aws" {
  # 그룹 값 파라미터(locals.tf)를 가짜 JSON 객체로 대체함. 키 규칙·그룹별 키 표: docs/guides/import-procedure.md 1-1-1절
  # - 그룹 담당은 자기 그룹 키를 아래 jsonencode 안에 같은 PR에서 추가함. 값은 실제 ID 형식을 흉내 내지 않고 fake- 로 시작하는 문자열을 씀
  # - import 블록이 있는 그룹은 import 대상 자원마다 아래에 override_resource를 추가함(mock provider는 import를 지원하지 않음)
  override_data {
    target = data.aws_ssm_parameter.group_vars
    values = {
      type = "String"
      insecure_value = jsonencode({
        # <그룹> = { <키> = <값> }
        iam = { distribution_ids = { www = "fake-www", dev = "fake-dev", admin = "fake-admin" } }
        # 이메일 형식이 필요해 예약 도메인(example.invalid)을 씀
        obs = { alert_emails = { ops_1 = "fake-ops-1@example.invalid" }, alert_subscription_ids = { ops_1 = "fake-sub-1" }, distribution_ids = { api = "fake-api", www = "fake-www" } }
        network = {
          vpc_id                 = "fake-vpc"
          internet_gateway_id    = "fake-igw"
          default_network_acl_id = "fake-acl"
          public_subnet_ids      = { a = "fake-public-a", c = "fake-public-c" }
          private_subnet_ids     = { a = "fake-private-a", c = "fake-private-c" }
          route_table_ids        = { public = "fake-rtb-public", private = "fake-rtb-private" }
          security_group_ids = {
            alb = "fake-sg-alb", alb_to_ec2 = "fake-sg-alb-to-ec2", cf_to_ec2 = "fake-sg-cf-to-ec2",
            rds = "fake-sg-rds", ec2_to_rds = "fake-sg-ec2-to-rds", ssh = "fake-sg-ssh",
          }
          ingress_rule_ids = { alb = "fake-in-alb", alb_to_ec2 = "fake-in-alb-to-ec2", cf_to_ec2 = "fake-in-cf-to-ec2", rds = "fake-in-rds" }
          egress_rule_ids = {
            alb = "fake-out-alb", alb_to_ec2 = "fake-out-alb-to-ec2", cf_to_ec2 = "fake-out-cf-to-ec2",
            rds = "fake-out-rds", ec2_to_rds = "fake-out-ec2-to-rds", ssh = "fake-out-ssh",
          }
          ssh_rule_ids = { ops_1 = "fake-ssh-ops-1" }
          # CIDR 형식이 필요해 사설 대역 값을 씀(공인 IP 금지)
          ssh_allowed_cidrs = { ops_1 = "10.255.0.1/32" }
        }
        storage = { frontend_distribution_ids = { www = "fake-www", admin = "fake-admin" }, archive_distribution_id = "fake-archive" }
        compute = {
          instance_ids       = { ec2_a = "fake-ec2-a", ec2_b = "fake-ec2-b" }
          eip_allocation_id  = "fake-eip-alloc"
          eip_association_id = "fake-eip-assoc"
          target_group_arn   = "fake-tg"
        }
        # 배포의 web_acl_id가 ARN 형식을 검사하므로 가짜 ARN을 씀(계정 ID 자리는 aws)
        cdn = {
          distribution_ids = { api = "fake-api", www = "fake-www", admin = "fake-admin" }
          oac_ids          = { www = "fake-oac-www", admin = "fake-oac-admin" }
          web_acl_arns = {
            api   = "arn:aws:wafv2:us-east-1:aws:global/webacl/fake-api-acl/fake-id"
            www   = "arn:aws:wafv2:us-east-1:aws:global/webacl/fake-www-acl/fake-id"
            admin = "arn:aws:wafv2:us-east-1:aws:global/webacl/fake-admin-acl/fake-id"
          }
        }
      })
    }
  }

  # 그룹별 override_resource 구역(그룹마다 한 블록. target은 module.<그룹>.<자원 주소>)

  # network
  override_resource {
    target = module.network.aws_vpc.main
  }
  override_resource {
    target = module.network.aws_subnet.public
  }
  override_resource {
    target = module.network.aws_subnet.private
  }
  override_resource {
    target = module.network.aws_internet_gateway.main
  }
  override_resource {
    target = module.network.aws_default_route_table.main
  }
  override_resource {
    target = module.network.aws_route_table.public
  }
  override_resource {
    target = module.network.aws_route_table.private
  }
  override_resource {
    target = module.network.aws_route.public_internet
  }
  override_resource {
    target = module.network.aws_route_table_association.public
  }
  override_resource {
    target = module.network.aws_route_table_association.private
  }
  override_resource {
    target = module.network.aws_default_network_acl.main
  }
  override_resource {
    target = module.network.aws_security_group.main
  }
  override_resource {
    target = module.network.aws_vpc_security_group_ingress_rule.main
  }
  override_resource {
    target = module.network.aws_vpc_security_group_egress_rule.main
  }
  override_resource {
    target = module.network.aws_vpc_security_group_ingress_rule.ssh
  }

  # iam
  override_resource {
    target = module.iam.aws_iam_openid_connect_provider.github
  }
  override_resource {
    target = module.iam.aws_iam_role.this
    # deploy 배포 그룹 service_role_arn 형식 검사를 통과하는 가짜 ARN(계정 ID 없음)
    values = {
      arn = "arn:aws:iam::aws:role/fake-role"
    }
  }
  override_resource {
    target = module.iam.aws_iam_policy.this
    # 정책 연결의 policy_arn 형식 검사를 통과하는 가짜 ARN(계정 ID 없음)
    values = {
      arn = "arn:aws:iam::aws:policy/fake-policy"
    }
  }
  override_resource {
    target = module.iam.aws_iam_role_policy_attachment.this
  }
  override_resource {
    target = module.iam.aws_iam_role_policy.this
  }
  override_resource {
    target = module.iam.aws_iam_instance_profile.ec2
  }

  # deploy
  override_resource {
    target = module.deploy.aws_codedeploy_app.this
  }
  override_resource {
    target = module.deploy.aws_codedeploy_deployment_group.this
  }

  # obs: import 대상만(새로 만드는 us-east-1 주제·구독·CloudFront 경보는 제외)
  # 경보 alarm_actions가 ARN 형식을 검사하므로 가짜 ARN을 줌(계정 ID 자리는 aws)
  override_resource {
    target = module.obs.aws_sns_topic.alerts
    values = { arn = "arn:aws:sns:ap-northeast-2:aws:fake-alerts" }
  }
  override_resource {
    target = module.obs.aws_sns_topic_subscription.email
  }
  override_resource {
    target = module.obs.aws_cloudwatch_log_group.app
  }
  override_resource {
    target = module.obs.aws_cloudwatch_log_group.rds
  }
  override_resource {
    target = module.obs.aws_cloudwatch_metric_alarm.existing
  }
  override_resource {
    target = module.obs.aws_cloudwatch_log_metric_filter.api
  }
  override_resource {
    target = module.obs.aws_cloudwatch_metric_alarm.api_5xx_count
  }
  override_resource {
    target = module.obs.aws_cloudwatch_metric_alarm.ec2_a_agent_data_missing
  }
  override_resource {
    target = module.obs.aws_cloudwatch_metric_alarm.api_latency_p95_high
  }
  override_resource {
    target = module.obs.aws_cloudwatch_dashboard.ops
  }

  # storage
  override_resource {
    target = module.storage.aws_s3_bucket.this
  }
  override_resource {
    target = module.storage.aws_s3_bucket_server_side_encryption_configuration.this
  }
  override_resource {
    target = module.storage.aws_s3_bucket_public_access_block.this
  }
  override_resource {
    target = module.storage.aws_s3_bucket_policy.this
  }
  override_resource {
    target = module.storage.aws_s3_bucket_lifecycle_configuration.recruitment
  }

  # compute
  override_resource {
    target = module.compute.aws_instance.this
  }
  override_resource {
    target = module.compute.aws_ec2_instance_state.ec2_b
  }
  override_resource {
    target = module.compute.aws_eip.main
    values = { public_dns = "fake-origin.example.invalid" }
  }
  override_resource {
    target = module.compute.aws_eip_association.main
  }
  override_resource {
    target = module.compute.aws_lb_target_group.api
    # 등록·listener가 ARN 형식을 검사하므로 가짜 ARN을 줌(계정 ID 자리는 aws)
    values = { arn = "arn:aws:elasticloadbalancing:ap-northeast-2:aws:targetgroup/fake-tg/0", arn_suffix = "targetgroup/fake-tg/0" }
  }
  override_resource {
    target = module.compute.aws_lb_target_group_attachment.api
  }

  # cdn
  # 시즌 ALB는 plan에서 새로 만들어 주소가 미정값임. mock provider가 import 대상인 api 배포에 미정값을 받지 못해 plan 때 가짜 주소를 줌
  override_resource {
    target          = module.compute.aws_lb.api
    override_during = plan
    values          = { dns_name = "fake-alb.example.invalid", arn = "arn:aws:elasticloadbalancing:ap-northeast-2:aws:loadbalancer/app/fake-alb/0", arn_suffix = "app/fake-alb/0" }
  }
  override_resource {
    target = module.cdn.aws_cloudfront_distribution.api
  }
  override_resource {
    target = module.cdn.aws_cloudfront_distribution.www
  }
  override_resource {
    target = module.cdn.aws_cloudfront_distribution.admin
  }
  override_resource {
    target = module.cdn.aws_cloudfront_origin_access_control.frontend
  }
  override_resource {
    target = module.cdn.aws_cloudfront_distribution.static
  }
  override_resource {
    target = module.cdn.aws_cloudfront_response_headers_policy.static
  }
  override_resource {
    target = module.cdn.aws_cloudfront_function.www_spa_rewrite
    # 배포의 함수 연결이 ARN 형식을 검사하므로 가짜 ARN을 줌(계정 ID 자리는 aws)
    values = { arn = "arn:aws:cloudfront::aws:function/fake-function" }
  }
  override_resource {
    # 새로 만드는 함수라 plan 때 ARN이 없음. 가짜 배포가 미정 값을 받지 못하므로 plan부터 값을 줌
    target          = module.cdn.aws_cloudfront_function.admin_spa_rewrite
    override_during = plan
    values          = { arn = "arn:aws:cloudfront::aws:function/fake-admin-function" }
  }
  override_resource {
    target = module.cdn.aws_route53_zone.main
  }
  override_resource {
    target = module.cdn.aws_route53_record.distribution
  }

  # database: 이름 기반 import라 그룹 값 키 없음
  # 인스턴스의 kms_key_id가 ARN 형식을 검사하므로 가짜 ARN을 줌(계정 ID 자리는 aws)
  override_data {
    target = module.database.data.aws_kms_alias.rds
    values = { target_key_arn = "arn:aws:kms:ap-northeast-2:aws:key/fake-rds-key" }
  }
  override_resource {
    target = module.database.aws_db_subnet_group.main
  }
  override_resource {
    target = module.database.aws_db_parameter_group.main
  }
  override_resource {
    target = module.database.aws_db_instance.main
  }

  # params: 경로 조회 결과를 관리 대상 12개(모두 String)로 대체함. 이름 목록은 envs/prod/params.tf와 같게 유지
  override_data {
    target = module.params.data.aws_ssm_parameters_by_path.infra
    values = {
      names = [
        "/boaz/infra/ALB_PORT", "/boaz/infra/ALB_SG_ID", "/boaz/infra/ALB_SUBNETS", "/boaz/infra/CLOUDFRONT_DIST_ID",
        "/boaz/infra/CODEDEPLOY_APP", "/boaz/infra/CODEDEPLOY_GROUP", "/boaz/infra/EC2_A_DOMAIN", "/boaz/infra/EC2_A_PORT",
        "/boaz/infra/EC2_B_ID", "/boaz/infra/RDS_IDENTIFIER", "/boaz/infra/S3_BUCKET", "/boaz/infra/TARGET_GROUP_ARN",
      ]
      types = [for i in range(12) : "String"]
    }
  }
  override_resource {
    target = module.params.aws_ssm_parameter.infra
  }
}

mock_provider "aws" {
  alias = "us_east_1"

  # cdn: 배포의 인증서 연결이 ARN 형식을 검사하므로 가짜 ARN을 줌(계정 ID 자리는 aws)
  override_resource {
    target = module.cdn.aws_acm_certificate.main
    values = { arn = "arn:aws:acm:us-east-1:aws:certificate/fake-cert" }
  }

  # obs: api 배포에 연결된 웹 ACL 조회(WAF 차단 경보 차원). 웹 ACL ARN 형식이 필요함(계정 ID 자리는 aws)
  override_data {
    target = module.obs.data.aws_cloudfront_distribution.api
    values = { web_acl_id = "arn:aws:wafv2:us-east-1:aws:global/webacl/fake-api-acl/fake-id" }
  }

  # obs: www 배포에 연결된 웹 ACL 조회(운영 대시보드 WAF 위젯 차원, #174)
  override_data {
    target = module.obs.data.aws_cloudfront_distribution.www
    values = { web_acl_id = "arn:aws:wafv2:us-east-1:aws:global/webacl/fake-www-acl/fake-id" }
  }
}

variables {
  # 형식 검사만 통과하는 가짜 계정 ID(공개 저장소 규칙상 12자리 숫자를 직접 적지 않음)
  expected_account_id = format("%012d", 0)
}

run "off_ec2_is_offseason" {
  command = plan

  variables {
    season_capacity = "off"
    api_origin      = "ec2"
    budget_season   = null # 운영 budget_season 값과 분리해 season_capacity를 따르는지 봄
  }

  assert {
    condition     = local.season.alb_enabled == false && local.season.ec2_b_state == "stopped"
    error_message = "평시에는 ALB가 없고 EC2-B가 중지 상태여야 합니다."
  }
  assert {
    condition     = local.storage_buckets.www.block_public_access && local.storage_buckets.admin.block_public_access
    error_message = "홈페이지·관리자 프론트 버킷은 퍼블릭 액세스 차단을 켜야 합니다(#229)."
  }
  assert {
    condition     = module.compute.alb_dns_name == null
    error_message = "평시에는 ALB DNS가 없어야 합니다."
  }
  assert {
    condition     = nonsensitive(module.compute.ec2_a_public_dns) == "fake-origin.example.invalid"
    error_message = "EC2-A 원본 DNS는 Elastic IP의 DNS와 같아야 합니다."
  }
  assert {
    condition     = length(local.season.ec2_b_functional_tags) == 0
    error_message = "평시에는 EC2-B에 기능 태그가 없어야 합니다."
  }
  assert {
    condition     = local.season.target_keys == ["ec2_a"] && local.season.rds_multi_az == false
    error_message = "평시 Target Group 대상은 EC2-A뿐이고 RDS는 단일 AZ여야 합니다."
  }
  assert {
    condition     = local.season.api_origin.target == "ec2_a" && local.season.api_origin.port == 8080
    error_message = "api_origin = ec2이면 origin은 EC2-A:8080이어야 합니다."
  }
  assert {
    condition     = can(keys(local.group_vars))
    error_message = "그룹 값 파라미터의 JSON이 객체로 읽혀야 합니다."
  }
  assert {
    condition     = local.obs_monthly_budget_usd[local.obs_budget_season] == 80
    error_message = "평시 월 비용 예산은 80달러여야 합니다(#243)."
  }
  assert {
    condition = length(module.obs.season_alarms) == 0 && !anytrue([
      for t in ["6. ALB", "boaz-prod-alb-", "ec2-b-agent-data-missing"] : strcontains(nonsensitive(module.obs.dashboard_body), t)
    ])
    error_message = "평시에는 시즌 경보가 없고 대시보드에도 ALB 구역과 시즌 경보가 없어야 합니다."
  }
}

run "on_ec2_is_transition" {
  command = plan

  variables {
    season_capacity = "on"
    api_origin      = "ec2"
  }

  assert {
    condition     = local.season.alb_enabled && local.season.ec2_b_state == "running" && local.season.ec2_b_functional_tags == { app = "boaz-api" }
    error_message = "season_capacity = on이면 ALB가 있고 EC2-B가 app = boaz-api 태그로 기동돼야 합니다."
  }
  assert {
    condition     = local.season.target_keys == ["ec2_a", "ec2_b"] && local.season.rds_multi_az
    error_message = "season_capacity = on이면 Target Group 대상이 EC2-A·EC2-B이고 RDS는 Multi-AZ여야 합니다."
  }
  assert {
    condition     = local.season.api_origin.target == "ec2_a" && local.season.api_origin.port == 8080
    error_message = "전환 중(on + ec2)에는 origin이 아직 EC2-A:8080이어야 합니다."
  }
  assert {
    condition = { for k, v in module.obs.season_alarms : k => "${v.metric} ${v.condition}" } == {
      boaz-prod-alb-healthy-hosts-low    = "HealthyHostCount Minimum LessThanThreshold 2 60s 3/3 breaching"
      boaz-prod-alb-5xx-count            = "HTTPCode_ELB_5XX_Count Sum GreaterThanOrEqualToThreshold 1 300s 1/1 notBreaching"
      boaz-prod-ec2-b-agent-data-missing = "mem_used_percent SampleCount LessThanThreshold 1 300s 2/2 breaching"
    }
    error_message = "season_capacity = on이면 정해진 조건의 시즌 경보 3개가 있어야 합니다."
  }
  assert {
    condition = (
      module.obs.season_alarms["boaz-prod-alb-healthy-hosts-low"].dimensions == tomap({ TargetGroup = "targetgroup/fake-tg/0", LoadBalancer = "app/fake-alb/0" }) &&
      module.obs.season_alarms["boaz-prod-alb-5xx-count"].dimensions == tomap({ LoadBalancer = "app/fake-alb/0" })
    )
    error_message = "ALB 경보 차원에는 compute가 넘긴 ALB·대상 그룹 ARN 접미사가 각각 맞게 들어가야 합니다."
  }
  assert {
    condition = alltrue([
      for s in concat(["6. ALB", "app/fake-alb/0", "targetgroup/fake-tg/0"], [for n in keys(module.obs.season_alarms) : ":alarm:${n}\""]) :
      strcontains(nonsensitive(module.obs.dashboard_body), s)
    ])
    error_message = "시즌 대시보드에 ALB 구역, compute가 넘긴 ARN 접미사, 시즌 경보 3개가 모두 있어야 합니다."
  }
}

run "on_alb_is_season" {
  command = plan

  variables {
    season_capacity = "on"
    api_origin      = "alb"
    budget_season   = null # 운영 budget_season 값과 분리해 season_capacity를 따르는지 봄
  }

  assert {
    condition     = local.season.alb_enabled && local.season.rds_multi_az
    error_message = "모집 시즌에는 ALB가 있고 RDS가 Multi-AZ여야 합니다."
  }
  assert {
    condition     = local.season.api_origin.target == "alb" && local.season.api_origin.port == 80
    error_message = "api_origin = alb이면 origin은 ALB:80이어야 합니다."
  }
  assert {
    condition     = local.obs_monthly_budget_usd[local.obs_budget_season] == 150
    error_message = "모집 시즌 월 비용 예산은 150달러여야 합니다(#243)."
  }
}

# season-down한 달은 season_capacity가 off여도 그달 말까지 시즌 예산을 유지함(#243)
run "off_keeps_season_budget_until_month_end" {
  command = plan

  variables {
    season_capacity = "off"
    api_origin      = "ec2"
    budget_season   = "on"
  }

  assert {
    condition     = local.obs_monthly_budget_usd[local.obs_budget_season] == 150 && local.season.alb_enabled == false
    error_message = "budget_season = on이면 평시 자원이어도 월 비용 예산은 150달러여야 합니다(#243)."
  }
}

run "invalid_budget_season_is_rejected" {
  command = plan

  variables {
    season_capacity = "off"
    api_origin      = "ec2"
    budget_season   = "peak"
  }

  expect_failures = [var.budget_season]
}

run "off_alb_is_rejected" {
  command = plan

  variables {
    season_capacity = "off"
    api_origin      = "alb"
  }

  expect_failures = [var.api_origin]
}

run "invalid_capacity_is_rejected" {
  command = plan

  variables {
    season_capacity = "On"
    api_origin      = "ec2"
  }

  expect_failures = [var.season_capacity]
}

run "invalid_origin_is_rejected" {
  command = plan

  variables {
    season_capacity = "on"
    api_origin      = "cloudfront"
  }

  expect_failures = [var.api_origin]
}

run "params_extra_parameter_is_rejected" {
  command = plan

  variables {
    season_capacity = "off"
    api_origin      = "ec2"
  }

  override_data {
    target = module.params.data.aws_ssm_parameters_by_path.infra
    values = {
      names = [
        "/boaz/infra/ALB_PORT", "/boaz/infra/ALB_SG_ID", "/boaz/infra/ALB_SUBNETS", "/boaz/infra/CLOUDFRONT_DIST_ID",
        "/boaz/infra/CODEDEPLOY_APP", "/boaz/infra/CODEDEPLOY_GROUP", "/boaz/infra/EC2_A_DOMAIN", "/boaz/infra/EC2_A_PORT",
        "/boaz/infra/EC2_B_ID", "/boaz/infra/RDS_IDENTIFIER", "/boaz/infra/S3_BUCKET", "/boaz/infra/TARGET_GROUP_ARN",
        "/boaz/infra/EXTRA",
      ]
      types = [for i in range(13) : "String"]
    }
  }

  expect_failures = [output.params_infra_count]
}

run "params_secure_string_is_rejected" {
  command = plan

  variables {
    season_capacity = "off"
    api_origin      = "ec2"
  }

  override_data {
    target = module.params.data.aws_ssm_parameters_by_path.infra
    values = {
      names = [
        "/boaz/infra/ALB_PORT", "/boaz/infra/ALB_SG_ID", "/boaz/infra/ALB_SUBNETS", "/boaz/infra/CLOUDFRONT_DIST_ID",
        "/boaz/infra/CODEDEPLOY_APP", "/boaz/infra/CODEDEPLOY_GROUP", "/boaz/infra/EC2_A_DOMAIN", "/boaz/infra/EC2_A_PORT",
        "/boaz/infra/EC2_B_ID", "/boaz/infra/RDS_IDENTIFIER", "/boaz/infra/S3_BUCKET", "/boaz/infra/TARGET_GROUP_ARN",
      ]
      types = concat(["SecureString"], [for i in range(11) : "String"])
    }
  }

  expect_failures = [output.params_infra_count]
}

# network: 다른 그룹이 쓰는 output의 키 구성 검사(NET-01-07, 공통 절차 1-1-2절 output 계약)
run "network_outputs_match_contract" {
  command = plan

  variables {
    season_capacity = "off"
    api_origin      = "ec2"
  }

  assert {
    condition     = keys(module.network.security_group_ids) == ["alb", "alb_to_ec2", "cf_to_ec2", "ec2_to_rds", "rds", "ssh"]
    error_message = "security_group_ids의 키는 alb, alb_to_ec2, cf_to_ec2, ec2_to_rds, rds, ssh여야 합니다."
  }
  assert {
    condition     = keys(module.network.public_subnet_ids) == ["a", "c"] && keys(module.network.private_subnet_ids) == ["a", "c"]
    error_message = "public_subnet_ids·private_subnet_ids의 키는 a, c여야 합니다."
  }
}

# storage: 다른 그룹이 쓰는 output의 키 구성 검사(STO-01, 공통 절차 1-1-2절 output 계약)
run "storage_outputs_match_contract" {
  command = plan

  variables {
    season_capacity = "off"
    api_origin      = "ec2"
  }

  assert {
    condition     = keys(module.storage.bucket_regional_domain_names) == ["admin", "archiving", "www"]
    error_message = "bucket_regional_domain_names의 키는 admin, archiving, www여야 합니다."
  }
}
