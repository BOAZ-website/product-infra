# cdn 모듈 출력
# - 모든 output에 description 필수(tflint)
# - 이름·타입은 docs/guides/import-procedure.md 1-1-2절 output 계약 표를 따름
# - 이름을 바꿀 때는 사용하는 그룹 담당과 합의함

output "api_distribution_id" {
  description = "api CloudFront 배포 ID(params의 CLOUDFRONT_DIST_ID)"
  value       = aws_cloudfront_distribution.api.id
}
