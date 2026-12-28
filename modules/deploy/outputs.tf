# deploy 모듈 출력
# - 모든 output에 description 필수(tflint)
# - 제안 이름: 필요 시 추가
# - 이름을 바꿀 때는 사용하는 그룹 담당과 합의함

# backend workflow 배포 계약 검사(STA-10)용 output. 번들 버킷은 storage output을 이어 내보냄(DEP-02-03)

output "application_name" {
  description = "CodeDeploy 앱 이름"
  value       = aws_codedeploy_app.this.name
}

output "deployment_group_name" {
  description = "CodeDeploy 배포 그룹 이름"
  value       = aws_codedeploy_deployment_group.this.deployment_group_name
}

output "bundle_bucket_name" {
  description = "CodeDeploy 배포 번들 S3 버킷 이름(module.storage.bundle_bucket_name 연계)"
  value       = var.bundle_bucket_name
}
