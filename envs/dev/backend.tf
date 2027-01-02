# dev state는 운영과 같은 state 버킷에 다른 key로 저장함. 운영 state(envs/prod/terraform.tfstate)와 섞이지 않음
# 잠금은 S3 자체 잠금(use_lockfile)만 사용함
# bucket 값만 gitignore된 backend.hcl로 넘김 (예시: backend.hcl.example)
#
#   terraform init -input=false -lockfile=readonly -backend-config=backend.hcl
#
# CI 역할과 읽기 전용 팀원은 이 key를 읽을 수 없음(bootstrap/ci_plan_role.tf). plan과 apply는 관리자가 로컬에서 실행함

terraform {
  backend "s3" {
    key          = "envs/dev/terraform.tfstate"
    region       = "ap-northeast-2"
    encrypt      = true
    use_lockfile = true
  }
}
