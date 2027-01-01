# 시즌 off 최종 상태 검사(SEA-03-02). AWS에 요청하지 않음(mock provider)
# off 시즌 값이면 EC2-B는 stopped이고 app 태그가 없으며, EC2-A만 등록하고 ALB·listener가 없음을 확인함
# season 값은 envs/prod/locals.tf의 off 정의와 같게 둠(그 정의는 tests/integration/test_season_off_gate.py가 확인)

mock_provider "aws" {}

variables {
  season = {
    ec2_b_state           = "stopped"
    ec2_b_functional_tags = {}
    alb_enabled           = false
    target_keys           = ["ec2_a"]
  }
  instances = {
    ec2_a = { name = "fake-a", subnet_key = "a", tags = { app = "boaz-api" }, ami = { owner = "amazon", name = "fake-ami-a" } }
    ec2_b = { name = "fake-b", subnet_key = "c", tags = {}, ami = { owner = "self", name = "fake-ami-b" } }
  }
  instance_type         = "t3.micro"
  key_name              = "fake-key"
  root_volume           = { type = "gp3", size = 20, iops = 3000, throughput = 125 }
  subnet_ids            = { a = "fake-public-a", c = "fake-public-c" }
  security_group_ids    = { ec2 = "fake-ec2" }
  instance_profile_name = "fake-profile"
  vpc_id                = "fake-vpc"
  target_group          = { name = "fake-tg", port = 8080, health_check_path = "/actuator/health", tags = {} }
  alb_name              = "fake-alb"
  alb_security_group_id = "fake-alb-sg"
}

run "offseason_final_state" {
  command = plan

  assert {
    condition     = aws_ec2_instance_state.ec2_b.state == "stopped"
    error_message = "평시에는 EC2-B가 stopped여야 합니다."
  }
  assert {
    condition     = !contains(keys(aws_instance.this["ec2_b"].tags), "app")
    error_message = "평시에는 EC2-B에 app 태그가 없어야 합니다."
  }
  assert {
    condition     = join(",", keys(aws_lb_target_group_attachment.api)) == "ec2_a"
    error_message = "평시에는 EC2-A만 Target Group에 등록해야 합니다."
  }
  assert {
    condition     = length(aws_lb.api) == 0 && length(aws_lb_listener.http) == 0
    error_message = "평시에는 ALB와 listener가 없어야 합니다."
  }
}
