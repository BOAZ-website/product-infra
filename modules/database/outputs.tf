# database 모듈 출력
# - 모든 output에 description 필수(tflint)
# - 제안 이름: `db_instance_identifier`
# - 이름을 바꿀 때는 사용하는 그룹 담당과 합의함

output "db_instance_identifier" {
  description = "RDS 인스턴스 식별자(obs의 RDS 경보 대상)"
  value       = aws_db_instance.main.identifier
}
