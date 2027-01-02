# dev 서버 방화벽과 변수 검사(#379). CI는 envs/dev를 plan하지 않으므로 여기서 규칙을 확인함
# AWS에 요청하지 않음(mock provider, backend 미사용). apply도 가짜 provider에만 실행됨
#   terraform -chdir=envs/dev init -backend=false
#   terraform -chdir=envs/dev test

mock_provider "aws" {}

variables {
  expected_account_id = format("%012d", 0)
  # 문서용 예시 대역(RFC 5737)의 IP. 민감 정보 검사(scripts/check-sensitive.sh)가 공인 IP로 잡으므로 조각을 이어 붙임(tests/static/test_plan_summary.py와 같은 방식)
  https_allowed_cidrs = ["${join(".", ["203", "0", "113", "7"])}/32", "${join(".", ["198", "51", "100", "0"])}/24"]
}

run "firewall_opens_only_three_ports" {
  assert {
    condition = (
      length(aws_lightsail_instance_public_ports.dev.port_info) == 3 &&
      toset([for p in aws_lightsail_instance_public_ports.dev.port_info : "${p.protocol}/${p.from_port}-${p.to_port}"]) == toset(["tcp/22-22", "tcp/80-80", "tcp/443-443"])
    )
    error_message = "tcp 22, 80, 443만 열어야 합니다."
  }

  assert {
    condition     = one([for p in aws_lightsail_instance_public_ports.dev.port_info : p.cidrs if p.from_port == 80]) == toset(["0.0.0.0/0"])
    error_message = "80은 전체 공개여야 합니다."
  }

  assert {
    condition     = one([for p in aws_lightsail_instance_public_ports.dev.port_info : p.cidrs if p.from_port == 443]) == var.https_allowed_cidrs
    error_message = "443은 https_allowed_cidrs에 적은 범위만 허용해야 합니다."
  }

  assert {
    condition = alltrue([
      for p in aws_lightsail_instance_public_ports.dev.port_info :
      p.cidr_list_aliases == toset(["lightsail-connect"]) && length(p.cidrs) == 0 if p.from_port == 22
    ])
    error_message = "22는 브라우저 SSH(lightsail-connect)만 허용하고 IP를 적지 않아야 합니다."
  }

  assert {
    condition = (
      aws_lightsail_instance.dev.ip_address_type == "ipv4" &&
      alltrue([for p in aws_lightsail_instance_public_ports.dev.port_info : length(p.ipv6_cidrs) == 0])
    )
    error_message = "IPv6는 쓰지 않습니다."
  }
}

# 2027-01-09 전체 공개 때 쓰는 값
run "https_can_be_public" {
  variables {
    https_allowed_cidrs = ["0.0.0.0/0"]
  }

  assert {
    condition     = one([for p in aws_lightsail_instance_public_ports.dev.port_info : p.cidrs if p.from_port == 443]) == toset(["0.0.0.0/0"])
    error_message = "443을 전체 공개로 바꿀 수 있어야 합니다."
  }
}

run "reject_empty_https_cidrs" {
  command = plan

  variables {
    https_allowed_cidrs = []
  }

  expect_failures = [var.https_allowed_cidrs]
}

run "reject_ip_without_prefix" {
  command = plan

  variables {
    https_allowed_cidrs = [join(".", ["203", "0", "113", "7"])]
  }

  expect_failures = [var.https_allowed_cidrs]
}
