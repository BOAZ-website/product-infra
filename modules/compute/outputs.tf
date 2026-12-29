# compute 모듈 출력
# - 모든 output에 description 필수(tflint)
# - 제안 이름: `ec2_a_id`, `ec2_b_id`, `ec2_names`, `ec2_a_public_dns`, `target_group_arn`, `alb_dns_name`(off일 때 null)
# - 이름을 바꿀 때는 사용하는 그룹 담당과 합의함

output "ec2_a_id" {
  description = "EC2-A 인스턴스 ID(obs 상태 검사 경보)"
  value       = aws_instance.this["ec2_a"].id
}

output "ec2_b_id" {
  description = "EC2-B 인스턴스 ID(obs 상태 검사 경보)"
  value       = aws_instance.this["ec2_b"].id
}

# 자원 속성이 아니라 입력 값에서 만듦. 자원을 참조하면 obs plan(-target=module.obs)에 EC2가 함께 들어와 apply-group.sh가 멈춤
output "ec2_names" {
  description = "EC2 Name 태그 값. 역할 키(ec2_a, ec2_b) → 이름(obs 경보 대상 조회용)"
  value       = { for k, v in var.instances : k => v.name }
}

# EIP에서 나온 퍼블릭 DNS라 공인 IP가 들어 있음. PR CI plan 코멘트가 공개되므로 sensitive로 둠
output "ec2_a_public_dns" {
  description = "EC2-A 퍼블릭 DNS(cdn api origin, CDN-02). EIP 연결 기준"
  value       = aws_eip.main.public_dns
  sensitive   = true
}

# Target Group ARN은 소비 그룹이 없어 output을 만들지 않음(import-procedure.md 1-1-2절)
output "alb_dns_name" {
  description = "ALB DNS 이름(cdn api origin, 시즌 on). 시즌 off면 null"
  value       = one(aws_lb.api[*].dns_name)
}

output "target_group_arn" {
  description = "api Target Group ARN(params의 TARGET_GROUP_ARN)"
  value       = aws_lb_target_group.api.arn
}

# obs 시즌 경보·대시보드의 지표 차원. ALB는 만들 때마다 접미사가 바뀜(SEA-02)
output "alb_arn_suffix" {
  description = "ALB ARN 접미사(obs 시즌 경보·대시보드). 시즌 off면 null"
  value       = one(aws_lb.api[*].arn_suffix)
}

output "target_group_arn_suffix" {
  description = "api Target Group ARN 접미사(obs 시즌 경보·대시보드)"
  value       = aws_lb_target_group.api.arn_suffix
}
