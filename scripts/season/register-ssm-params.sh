#!/bin/bash
# =====================================================
# register-ssm-params.sh — SSM Parameter Store 등록
# 최초 1회 실행. 이미 있는 값을 바꿀 때는 OVERWRITE=1을 함께 지정(1일 때만 덮어씀). 프로필은 AWS_PROFILE(기본 tf)
# 실행: scripts/season/register-ssm-params.sh (Git Bash 또는 Linux/Mac 터미널)
#
# 자원 식별자는 공개 저장소에 두지 않으므로 환경 변수로 받음. 현재 값은 SSM /boaz/infra/*에서 조회하고(맨 아래 확인 명령과 같음),
# SSM을 처음부터 다시 만들 때는 docs/records/inventory.md와 AWS 콘솔에서 확인함
#   EC2_B_ID            EC2-B 인스턴스 ID
#   CLOUDFRONT_DIST_ID  api CloudFront 배포 ID
#   EC2_A_DOMAIN        EC2-A 퍼블릭 DNS
#   TARGET_GROUP_ARN    boaz-api-tg 대상 그룹 ARN
#   ALB_SG_ID           시즌 ALB 보안 그룹 ID
#   ALB_SUBNETS         시즌 ALB 서브넷 ID 2개(쉼표 구분)
# 예: EC2_B_ID=... CLOUDFRONT_DIST_ID=... EC2_A_DOMAIN=... TARGET_GROUP_ARN=... ALB_SG_ID=... ALB_SUBNETS=... scripts/season/register-ssm-params.sh
#
# 주의: Windows Git Bash에서 실행 시 경로 자동 변환 방지
# =====================================================

# 값이 하나라도 비면 AWS를 호출하기 전에 끝냄
: "${EC2_B_ID:?EC2_B_ID를 지정하세요}"
: "${CLOUDFRONT_DIST_ID:?CLOUDFRONT_DIST_ID를 지정하세요}"
: "${EC2_A_DOMAIN:?EC2_A_DOMAIN을 지정하세요}"
: "${TARGET_GROUP_ARN:?TARGET_GROUP_ARN을 지정하세요}"
: "${ALB_SG_ID:?ALB_SG_ID를 지정하세요}"
: "${ALB_SUBNETS:?ALB_SUBNETS를 지정하세요}"

# Windows Git Bash(MSYS)가 /boaz/... 경로를 Windows 경로로 변환하는 것 방지
export MSYS_NO_PATHCONV=1
export MSYS2_ARG_CONV_EXCL="*"

AWS_REGION="ap-northeast-2"
AWS_PROFILE="${AWS_PROFILE:-tf}"

# put-parameter가 하나라도 실패하면 바로 멈춤. 앞에서 성공한 값은 되돌리지 않으므로 원인을 고친 뒤 OVERWRITE=1로 다시 실행
set -Eeo pipefail
trap 'echo "SSM 등록 중 실패함. 앞에서 성공한 값은 이미 바뀌었으니 원인을 고친 뒤 OVERWRITE=1로 다시 실행하세요" >&2' ERR

OVERWRITE_FLAG=()
[ "${OVERWRITE:-}" = "1" ] && OVERWRITE_FLAG=(--overwrite)

put() {
  aws ssm put-parameter \
    --name "/boaz/infra/$1" \
    --value "$2" \
    --type String \
    "${OVERWRITE_FLAG[@]}" \
    --region "$AWS_REGION" \
    --profile "$AWS_PROFILE"
}

put EC2_B_ID "$EC2_B_ID"
put CLOUDFRONT_DIST_ID "$CLOUDFRONT_DIST_ID"
put EC2_A_DOMAIN "$EC2_A_DOMAIN"
put RDS_IDENTIFIER "boaz-prod-db"
put CODEDEPLOY_APP "boaz-backend"
put CODEDEPLOY_GROUP "codedeploy-prod"
put S3_BUCKET "boaz-codedeploy-bucket"

# ===== ALB / Target Group (시즌 전환용) =====
put TARGET_GROUP_ARN "$TARGET_GROUP_ARN"
put ALB_SG_ID "$ALB_SG_ID"
put ALB_SUBNETS "$ALB_SUBNETS"
put EC2_A_PORT "8080"
put ALB_PORT "80"

echo ""
echo "등록 완료. 확인:"
aws ssm get-parameters-by-path \
  --path "/boaz/infra/" \
  --region "$AWS_REGION" \
  --query "Parameters[*].{Name:Name,Value:Value}" \
  --output table \
  --profile "$AWS_PROFILE"
