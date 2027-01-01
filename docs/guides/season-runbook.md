# 시즌 전환 런북

기준일 2026-11-19, 작성: 컴퓨팅 담당, 관련 티켓: CMP-03-01, CMP-02-03, SEA-02-04, DOC-09

## 이 문서의 범위

- 시즌 시작 중 "EC2-B 기동 → 최신 번들 재배포 성공 → Target Group 등록" 순서와, origin 교체 전 대상 상태 확인(CMP-02-03)을 다룹니다
- 시즌 종료는 7절에서 다룹니다. 배포 그룹 기본값과 실제 배포 방식 차이 등 나머지 내용은 DOC-09(Phase 5)에서 이 파일에 보탭니다
- 실행 주체: 관리자. 1, 2, 4단계는 AWS 쓰기 권한이 필요합니다. 3단계 게이트와 5단계 확인은 읽기 전용 조회만 합니다
- 시즌 전체의 단계·확인 항목(공고 준비부터 회고·개인정보 파기까지)과 배포 금지 기간은 engineering-playbook `process/recruiting-season.md`(모집 시즌 체크리스트)와 `process/release.md`가 기준. 이 문서는 그중 인프라 항목(INF, TF)의 실행 절차를 다룹니다. 시즌별 증빙은 `docs/records/YYYY-MM-season-readiness.md`

## 적용 시점

| 시즌 | 전환 방법 | 이 런북과의 관계 |
| --- | --- | --- |
| 2026-12 | `scripts/season/season-up.sh`(OPS-01-02. 2026-12 backend 저장소에서 이관, #266) | 스크립트가 1, 2단계(태그 부착, 기동, 재배포 성공 대기)를 끝낸 뒤에만 등록합니다(`set -eo pipefail`, `aws deploy wait deployment-successful`). 이 런북의 3·5단계 게이트는 Terraform 전환 이후에 사용합니다. 이번 시즌의 인스턴스별 배포 결과 확인은 이슈 #58의 운영 체크리스트를 따릅니다 |
| Terraform 전환 이후(SEA-02, Phase 4) | 1, 2단계는 CLI, 4단계는 `season_capacity = on` apply | 1~5단계를 이 순서로 실행합니다. 사람이 2단계와 4단계 사이에 apply를 하므로 3단계 게이트로 순서를 확인합니다 |

Terraform 전환 이후에는 이 런북이 기본 절차입니다. `scripts/season/`의 스크립트는 백업용으로 남겨 두며, Terraform으로 전환할 수 없을 때만 씁니다. 스크립트로 전환하면 ALB 등이 Terraform 상태 밖에 생기므로, 다음 `envs/prod` apply 전에 plan을 확인합니다(`scripts/season/README.md` 첫머리)

## 0. 사전 조건

- 전환 중 backend `main` 머지와 수동 배포 금지. `cd.yml`이 `main` CI 완료 시 자동 배포하므로, 전환 중 새 배포가 끼면 3단계 게이트가 실패합니다. 금지 방법은 백엔드 리드와 확정해야 합니다. [결정 기록](../records/decisions.md)의 「EC2-B 기동·재배포 연동」 참조
- 전환 전 이 런북과 `docs/guides/operations.md`가 현재 코드·설정과 맞는지 확인합니다. 어긋나면 전환 전에 문서만 담은 PR로 고칩니다(README "문서 반영 시점")
- **전환 중 `envs/prod` apply 금지**(SEA-02-04). 1~3단계 동안 Terraform 목표값은 `season_capacity = off`입니다. compute 그룹 import 뒤에 이 사이 apply를 하면 EC2-B `app` 태그가 지워지고 EC2-B가 다시 중지됩니다
- 시즌 전환과 시즌 종료(7절)를 시작하기 전에 `operations.md` 2절 "콘솔·런북으로 먼저 바꿀 때"에 따라 `APPLY_AUTO_START`를 끄고, 진행 중이거나 승인을 기다리는 apply가 없는지 확인합니다. 켜 두면 전환 중 다른 인프라 PR을 머지했을 때 EC2-B를 중지하는 변경이 승인 요청에 들어갑니다. 모든 단계를 마치고 전체 plan에 변경이 없으면 원래 값으로 되돌립니다
- 설정 값 불러오기. `/boaz/infra/*`는 String 파라미터라 복호화하지 않습니다(`season-up.sh` 0단계와 같음)

```bash
# Windows Git Bash가 /boaz/... 를 Windows 경로로 바꾸는 것을 막음(다른 환경에서는 영향 없음)
export MSYS_NO_PATHCONV=1
export AWS_PROFILE='<관리자 프로필>' AWS_REGION=ap-northeast-2

ssm_get() {
  aws ssm get-parameter --name "/boaz/infra/$1" --query "Parameter.Value" --output text
}
EC2_B_ID=$(ssm_get "EC2_B_ID")
CODEDEPLOY_APP=$(ssm_get "CODEDEPLOY_APP")
CODEDEPLOY_GROUP=$(ssm_get "CODEDEPLOY_GROUP")
```

## 1. EC2-B 태그 부착과 기동

`season-up.sh` 1단계와 같습니다. 기동 전에 CodeDeploy 대상 태그(`app=boaz-api`)를 먼저 붙여야 2단계 재배포 대상에 EC2-B가 들어갑니다. 태그는 중지 상태 인스턴스에도 붙일 수 있습니다

```bash
aws ec2 create-tags --resources "$EC2_B_ID" --tags "Key=app,Value=boaz-api"
aws ec2 start-instances --instance-ids "$EC2_B_ID" > /dev/null
aws ec2 wait instance-running --instance-ids "$EC2_B_ID"
```

## 2. 최신 번들 재배포

배포 그룹의 마지막 성공 배포 번들을 다시 배포해 EC2-A와 EC2-B에 같은 번들을 반영합니다. 배포 방식은 항상 `OneAtATime`(decisions.md "CodeDeploy 배포 방식")

```bash
redeploy_last_success() {
  local last_deploy_id bundle_bucket bundle_key
  DEPLOYMENT_ID=""
  last_deploy_id=$(aws deploy get-deployment-group \
    --application-name "$CODEDEPLOY_APP" --deployment-group-name "$CODEDEPLOY_GROUP" \
    --query 'deploymentGroupInfo.lastSuccessfulDeployment.deploymentId' --output text) || return 1
  if [[ -z "$last_deploy_id" || "$last_deploy_id" == None ]]; then
    echo "배포 그룹에 마지막 성공 배포가 없음. 재배포 중단" >&2
    return 1
  fi

  bundle_bucket=$(aws deploy get-deployment --deployment-id "$last_deploy_id" \
    --query 'deploymentInfo.revision.s3Location.bucket' --output text) || return 1
  bundle_key=$(aws deploy get-deployment --deployment-id "$last_deploy_id" \
    --query 'deploymentInfo.revision.s3Location.key' --output text) || return 1
  if [[ -z "$bundle_bucket" || "$bundle_bucket" == None || -z "$bundle_key" || "$bundle_key" == None ]]; then
    echo "마지막 성공 배포의 S3 번들을 찾지 못함. 재배포 중단" >&2
    return 1
  fi

  DEPLOYMENT_ID=$(aws deploy create-deployment \
    --application-name "$CODEDEPLOY_APP" --deployment-group-name "$CODEDEPLOY_GROUP" \
    --deployment-config-name CodeDeployDefault.OneAtATime \
    --s3-location "bucket=$bundle_bucket,key=$bundle_key,bundleType=zip" \
    --query 'deploymentId' --output text) || return 1

  aws deploy wait deployment-successful --deployment-id "$DEPLOYMENT_ID"
}
redeploy_last_success
```

- 재배포 성공 판정은 CodeDeploy ValidateService 훅(`/actuator/health` 200 확인)을 그대로 씁니다(decisions.md "EC2-B 기동·재배포 연동")
- 재배포 명령이나 성공 대기가 실패하면 등록 단계로 이동하지 않습니다
- 함수는 시작할 때 이전 `DEPLOYMENT_ID`를 비웁니다. 실행 뒤에도 비어 있으면 이번 배포가 만들어지지 않은 것입니다. 2-1로 가지 않고 오류 원인을 확인합니다

### 2-1. 인스턴스별 배포 결과 확인

인스턴스가 두 대이면 마지막 인스턴스 배포가 실패해도 전체 배포가 성공으로 끝날 수 있습니다(decisions.md "CodeDeploy 배포 방식"). EC2-A·B가 모두 대상에 포함되고 두 대 모두 `Succeeded`인지 확인합니다. 한 대라도 빠졌거나 실패하면 등록 단계로 이동하지 않습니다

```bash
aws deploy batch-get-deployment-targets --deployment-id "$DEPLOYMENT_ID" \
  --target-ids $(aws deploy list-deployment-targets --deployment-id "$DEPLOYMENT_ID" --query 'targetIds' --output text) \
  --query 'deploymentTargets[].instanceTarget.[targetId,status]' --output text
```

### 2-2. CodeDeploy 에이전트 상태 확인

EC2-B에서 `systemctl is-active codedeploy-agent` 결과가 `active`인지 한 번 확인합니다(decisions.md "EC2-B 기동·재배포 연동")

## 3. 재배포 순서 게이트

Target Group 등록 전에 실행합니다. 통과(exit 0)한 경우에만 4단계로 갑니다. `/boaz/infra/*`와 Terraform 그룹 값에서 예상 대상과 Target Group을 읽고, 출력에는 자원 ID를 쓰지 않습니다

```bash
python3 scripts/check_ec2b_redeploy.py
```

| 규칙 | 확인 내용 | 실패하면 |
| --- | --- | --- |
| R1 | EC2-B가 running | 1단계 다시 실행 |
| R2 | EC2-B에 `app=boaz-api` 태그 있음 | 태그를 붙인 뒤 2단계부터 다시 실행 |
| R3 | EC2-B를 켠 뒤 만든 배포가 있음 | 2단계 실행 |
| R4 | 진행·대기 중인 배포가 없고 검증 중 배포 목록이 바뀌지 않음 | 배포가 끝나면 결과를 확인하고 다시 실행 |
| R5 | 가장 최근 배포가 성공 | 실패 원인 확인 뒤 2단계 다시 실행 |
| R6 | 가장 최근 배포에서 EC2-A·B 대상이 모두 성공 | 2-1, 2-2 확인 뒤 2단계 다시 실행 |
| R7 | EC2-B가 아직 Target Group에 등록되지 않음 | 전환을 멈추고 현재 CloudFront origin과 등록 경위를 확인한 뒤 복구 절차를 정합니다 |

게이트 통과 뒤에도 4단계가 끝날 때까지 backend 배포 금지를 유지합니다. 게이트는 조회할 때의 배포 상태를 확인합니다.

## 4. Target Group 등록(`season_capacity = on` apply)

- `envs/prod/season.auto.tfvars`의 `season_capacity`를 `on`으로 바꾸는 PR을 머지한 뒤 관리자가 `compute` → `database` → `obs` 순서로 apply합니다
- apply 전에 아래 두 가지를 확인합니다
  - 같은 이름의 콘솔 경보: 결과가 `[]`이면 없는 것입니다. 남아 있으면 obs apply가 덮어쓰므로 설정을 기록하고 진행 여부를 정합니다
  - RDS에 대기 중인 변경: 조회된 DB마다 `{}`여야 합니다(DB가 1대면 결과는 `[{}]`). 하나라도 다르면 apply하지 않습니다. 대기 중인 변경은 plan에 나오지 않지만 database apply 때 함께 적용되어 DB가 재시작될 수 있습니다. 시즌 전환이 아닌 database apply 전에도 확인합니다

```bash
aws cloudwatch describe-alarms --query 'MetricAlarms[].AlarmName' \
  --alarm-names boaz-prod-alb-healthy-hosts-low boaz-prod-alb-5xx-count boaz-prod-ec2-b-agent-data-missing
aws rds describe-db-instances --query 'DBInstances[].PendingModifiedValues' --output json
```

- 확인이 끝나면 아래 명령을 한 번에 실행합니다. 앞 그룹이 실패하거나 취소되면 다음 그룹은 실행되지 않습니다. 이때는 원인을 해결하고 멈춘 그룹부터 다시 실행하며, 세 그룹이 모두 끝나기 전에는 5단계로 넘어가지 않습니다

```bash
ALLOW_FROZEN_GROUP=1 scripts/apply-group.sh compute &&
  ALLOW_FROZEN_GROUP=1 scripts/apply-group.sh database &&
  scripts/apply-group.sh obs
```

- 승인 후 apply workflow를 켠 뒤에도 이 단계는 위 명령으로 관리자가 로컬에서 apply합니다. workflow의 apply 역할에는 ALB·listener 생성 권한이 없고, `database`와 `obs`는 workflow 대상이 아닙니다(`docs/wbs/11-sta.md` STA-11)
- compute plan에서 예상하는 변경: ALB, listener, EC2-B 등록 생성. EC2-B 전원과 `app` 태그는 1단계에서 이미 맞춰져 변경이 없습니다
- database plan에서 예상하는 변경: Multi-AZ 켜기. `apply_immediately`라 유지보수 창을 기다리지 않고 apply 즉시 바뀝니다
- `compute`를 `obs`보다 먼저 apply하는 이유: `obs`가 새 ALB의 정보를 받아 시즌 경보 3개(6-2)와 대시보드 ALB 구역을 만듭니다. `obs`를 먼저 실행하면 plan에 ALB 생성이 섞여 `apply-group.sh`가 멈춥니다
- 시즌을 끌 때(`season_capacity = off`)도 `compute`, `database`, `obs` 순서입니다. `obs` apply 전까지는 지표가 끊겨 시즌 경보가 울릴 수 있으며 예상된 경보로 봅니다. 시즌 종료는 7절을 따릅니다
- EC2-B 전원이나 태그 변경이 plan에 나오면 1단계가 빠진 것입니다. apply하지 않고 1단계부터 확인합니다

## 5. origin 교체 전 대상 상태 확인(CMP-02-03)

`api_origin = alb` apply는 4단계와 따로 합니다. 전환 전에 예상한 EC2-A·B가 모두 `EC2_A_PORT`에 등록돼 있고 두 대 모두 `healthy`인지 확인합니다. 15초 간격으로 최대 15분 동안 확인합니다(SEA-02-02)

```bash
python3 scripts/check_ec2b_redeploy.py --wait-target-health
```

RDS Multi-AZ와 시즌 경보도 확인합니다. 4단계의 database나 obs apply가 빠져도 대상 상태는 `healthy`로 나오기 때문입니다

```bash
aws rds describe-db-instances --query 'DBInstances[].[DBInstanceStatus,MultiAZ,PendingModifiedValues]'
aws cloudwatch describe-alarms --query 'MetricAlarms[].AlarmName' \
  --alarm-names boaz-prod-alb-healthy-hosts-low boaz-prod-alb-5xx-count boaz-prod-ec2-b-agent-data-missing
```

- 기대 값: RDS는 `available`, `true`, `{}`이고 경보는 3개 이름이 모두 나옵니다. 하나라도 다르면 origin 교체를 중단하고 4단계를 다시 확인합니다
- 대상 상태 확인이 통과(exit 0)하고 RDS·경보도 기대 값과 같은 경우에만 `api_origin`을 `alb`로 바꾸는 별도 PR을 머지하고 관리자가 cdn을 apply합니다

```bash
ALLOW_FROZEN_GROUP=1 scripts/apply-group.sh cdn
```

- 승인 후 apply workflow를 켠 뒤에는 위 명령 대신 workflow에서 `cdn` 그룹을 `allow_frozen_group`을 켜고 수동으로 실행합니다(`operations.md` 2절). 동결 기간이면 `freeze_approval`도 넣습니다

- 대상이나 포트가 다르거나 한 대라도 `healthy`가 아니면 시간 초과 시 exit 1을 반환합니다. 조회 실패는 exit 2를 반환합니다. 두 경우 모두 origin 교체를 중단합니다

## 6. 전환 중·시즌 중 경보 확인(2026-12 시즌부터)

6-1의 두 경보(`boaz-prod-api-health-check-failed`, `boaz-prod-cloudfront-api-502-504-count`)는 OBS apply(PR #119)가 끝난 경우에만 해당합니다. 2026-11-26 밤 apply를 하지 못하면 두 경보는 시즌 뒤로 미루고(`docs/wbs/20-obs.md` 적용 시점) 6-1은 건너뜁니다

### 6-1. 원본 전환 중 경보

- 재배포와 원본 교체(season-up), 원복(season-down) 중에는 두 경보가 울릴 수 있습니다. 예상된 경보로 봅니다
- 전환 확인이 끝난 시점부터 복구 알림을 아래 시간만큼 기다립니다

| 경보 | 복구 조건 | 기다리는 시간 |
| --- | --- | --- |
| 헬스체크 | 1분 점검이 한 번 성공 | 약 2분 |
| 502·504 | 1분 단위 5개 구간 모두 0.5건 미만 | 마지막 502·504 뒤 약 6분 |

- 기다린 뒤에도 경보 상태면 장애로 보고 아래를 확인합니다
  1. `/actuator/health`를 직접 호출해 200과 `UP`이 오는지 확인함: `curl -s https://api.bigdataboaz.com/actuator/health`
  2. `aws elbv2 describe-target-health --target-group-arn "$TARGET_GROUP_ARN"`로 두 대가 `healthy`인지 확인합니다(값은 SSM `/boaz/infra/TARGET_GROUP_ARN`)
  3. 원복 여부는 decisions.md "2026-12 season-up 시점·담당"을 따릅니다. 2026-11-27은 인프라 작업 담당, 2026-11-28은 PO가 정했습니다

### 6-2. 서버 한 대 이탈

- ALB 뒤 서버 한 대가 빠지면 남은 한 대가 응답하므로 헬스체크는 성공하고 502도 나지 않을 수 있습니다. `season-up.sh`는 전환 때만 두 대가 healthy가 될 때까지 기다립니다
- 2026-11-27 season-up 직후 경보를 만들었으므로(19:53 KST) 하루 2번 수동 확인은 하지 않습니다. 재시도 등으로 경보가 없는 동안에만 하루 2번(오전·저녁) `describe-target-health`로 두 대가 `healthy`인지 확인합니다
- 운영 대시보드 `boaz-prod-ops`(2026-12-05 생성)의 "6. ALB" 구역과 경보 상태 위젯의 시즌 경보는 `season_capacity` 값을 따라 Terraform이 넣고 뺍니다(#174, `modules/obs/dashboard.tf`). season-up·season-down 때 대시보드를 손으로 고치지 않습니다. 시즌 전환 PR이 `season_capacity`를 바꾸면 다음 obs apply에서 대시보드가 맞춰집니다
  - 예외: #174 최초 import 전 마지막 season-down(2026-12-20)은 이전 절차대로 콘솔에서 "6. ALB" 구역 위젯 3개와 경보 상태 위젯의 시즌 경보 2개를 한 번 지웁니다. 지우지 않으면 import 전 운영 대시보드가 시즌 모양으로 남아 아래 apply 전 plan에 대시보드 변경이 나옵니다. 콘솔이 지운 자리로 아래 위젯을 당길 수 있으므로, 지운 직후 plan(`season_capacity` `off`)에서 대시보드가 변경 없이 import로 나오는지 확인하고, 위치 차이가 나오면 콘솔에서 위젯 위치를 템플릿 값으로 맞춥니다
  - #174 최초 apply 직전에 `aws cloudwatch get-dashboard`로 운영 정의를 한 번 받아 노션 #174 티켓에 첨부합니다(계정 ID가 들어 있어 저장소에는 두지 않습니다). 대시보드가 잘못 바뀌면 이 정의로 `put-dashboard`해 되돌립니다. 지표 필터·경보는 import만 하므로 되돌릴 때는 `terraform state rm`으로 state에서만 뺍니다
- #174 obs apply는 2026-12-28 이후에 합니다(decisions.md "Phase 2 2차 동결 후 착수 시점": 2026-12-28 전에는 #174 obs도 import·apply하지 않습니다). `season.auto.tfvars`가 `off`인 채로 시즌 중에 apply하면 시즌 구역이 지워지므로 apply하지 않습니다. #174 import는 동결 해제 뒤 첫 apply에 함께 나가므로, apply 전 plan 대조·멈출 조건·apply 뒤 수신 시험은 `operations.md` 8절을 따릅니다(#174 import는 그 표에 import로 들어갑니다).
- #174 import 뒤에는 대시보드·경보(시즌 구역 밖 위젯과 경보 임계값·설명 포함)를 콘솔에서 고치지 않습니다. 콘솔에서 고치면 다음 obs apply가 `modules/obs` 템플릿 값으로 되돌리므로 템플릿을 고치는 PR로 바꿉니다(#232 경보 3차 조정도 같습니다). 장애 대응으로 콘솔에서 먼저 고쳤다면 같은 내용을 PR로 옮기기 전에는 obs apply를 하지 않습니다
- 시즌 경보 3개는 Terraform이 만들고 지웁니다(SEA-02, `modules/obs/season_alarms.tf`). 서버 한 대가 비정상이거나 대상 그룹에서 빠지면 정상 서버 수 경보가 울립니다
  - `boaz-prod-alb-healthy-hosts-low`: 정상 서버 2대 미만 3분 연속
  - `boaz-prod-alb-5xx-count`: ALB가 직접 만든 5xx가 5분에 1건 이상
  - `boaz-prod-ec2-b-agent-data-missing`: 예비 서버 B의 메모리 지표가 10분 이상 없음
- **백업 스크립트(`scripts/season/`)로 전환했을 때만** 아래 내용대로 경보를 수동으로 만들고 지웁니다. 이때는 ALB가 Terraform 상태 밖에 있어 Terraform이 경보를 만들 수 없습니다. 원복 뒤 다시 season-up 하면 새 ALB 기준으로 다시 만듭니다. `boaz-prod-alb-5xx-count`는 백업 경로에서 만들지 않습니다

| 항목 | 값 |
| --- | --- |
| 이름 | `boaz-prod-alb-healthy-hosts-low` |
| 지표 | `AWS/ApplicationELB` `HealthyHostCount` |
| 차원 | `TargetGroup`(대상 그룹 ARN의 `targetgroup/...` 부분), `LoadBalancer`(ALB ARN의 `app/...` 부분) |
| 조건 | 1분 최솟값 < 2가 3번 연속 |
| 데이터 없음 | 실패로 봅니다(breaching). 만들기 전에 콘솔 지표에서 1분마다 값이 있는지 확인하고, 비는 구간이 있으면 "누락(missing)"으로 둡니다 |
| 알림 | 서울 `boaz-alerts`. 복구 알림도 같은 주제 |
| 설명 첫 줄 | `확인 필요 · 로드밸런서 정상 서버 수 부족 (영향 확인 필요, 심각도 중간)`. Discord 알림 제목과 요약이 이 줄에서 나옵니다. 형식은 `modules/obs`의 Terraform 관리 경보와 같고, 둘째 줄부터 "먼저 볼 것"을 적습니다 |

- 만든 날 decisions.md에 기록합니다("시즌 중 콘솔 변경 범위": 대상, 값, 날짜, 이유)
- season-down 때 ALB를 지우기 전에 이 경보를 지웁니다. 남겨 두면 데이터 없음으로 계속 울립니다. 지운 뒤 season-down이 실패하거나 취소되어 ALB가 계속 운영되면 위 표의 조건으로 바로 다시 만듭니다.
- EC2-B 에이전트 데이터 누락 경보 `boaz-prod-ec2-b-agent-data-missing`도 시즌 전용입니다(2026-12-05 생성)
  - 조건: `BOAZ/Backend` `mem_used_percent`(EC2-B) 5분 샘플 수 < 1이 2번 연속이면 울립니다(데이터 없음은 실패로 봄)
  - 만들 때: season-up 때 없으면 같은 조건으로 만듭니다
  - 지울 때: season-down 때 EC2-B를 멈추기 전에 ALB 경보와 함께 지웁니다. 남겨 두면 데이터 없음으로 계속 울립니다
  - 다시 만들 때: 지운 뒤 중지가 실패하거나 season-down을 취소·되돌려 EC2-B가 계속 운영되면 같은 조건으로 바로 다시 만듭니다
  - 설명 첫 줄: `참고 · 예비 서버 B 지표 수집이 끊김 (영향 확인 필요, 심각도 낮음)`
  - 설정과 기록: `docs/records/decisions.md` "앱 5xx·에이전트 데이터 누락 경보(시즌 중 콘솔)"
- 설명은 `modules/obs/season_alarms.tf`의 `alarm_description`을 그대로 옮겨 적습니다

### 6-3. 경보가 울렸을 때 먼저 볼 곳

| 경보 | 먼저 볼 곳 |
| --- | --- |
| 앱 로그 전달 중단 `boaz-prod-app-log-missing` | API 헬스체크 경보가 함께 울렸으면 그 경보를 먼저 처리합니다. 아니면 에이전트 데이터 누락 경보, 서버의 `/var/log/boaz/application.log` 갱신, `amazon-cloudwatch-agent` 로그 순으로 확인합니다 |
| 앱 5xx `boaz-prod-api-5xx-count` | 대시보드 `boaz-prod-ops` "4. 앱" 구역의 "5xx·예외 경로" 표에서 경로와 건수를 봅니다. 경로가 비어 있으면 컨트롤러 전에 끝난 요청(보안 필터 단계 오류)입니다. 원문은 로그 그룹 `/boaz/api/application`에서 `status`가 500 이상이거나 `failed`가 true인 줄의 `requestId`로 찾습니다 |
| 에이전트 데이터 누락 `boaz-prod-ec2-a-agent-data-missing`, `boaz-prod-ec2-b-agent-data-missing` | 대시보드 "5. EC2" 구역에서 메모리·디스크 선만 끊겼는지, CPU(에이전트와 상관없는 AWS 기본 지표)와 상태 검사도 끊겼는지 봅니다. 메모리만 끊겼으면 에이전트 문제이므로 SSM으로 `amazon-cloudwatch-agent` 상태를 확인합니다. 모두 끊겼거나 상태 검사가 실패하면 서버 자체 문제로 봅니다. ALB가 있으면 6-2를 따르고 ALB가 없는 평시의 EC2-A는 아래 "평시 EC2-A 확인과 복구"를 따릅니다 |
| 상태 검사 `EC2-A-StatusCheckFailed` | ALB가 있으면 6-2를 따르고 ALB가 없는 평시에는 아래 "평시 EC2-A 확인과 복구"를 따릅니다 |

#### 평시 EC2-A 확인과 복구

ALB가 없고 EC2-A 1대로 서비스하는 평시에 씁니다. EC2-A가 멈추면 api 전체가 중단됩니다. 복구 순서, 승인, 재판단 시점은 engineering-playbook `process/incident.md`의 "평시 복구 순서"를 따릅니다

먼저 로컬 셸에서 API 헬스 체크와 EC2 상태 검사를 확인합니다. 출력의 자원 ID는 공개 이슈에 붙이지 않습니다

```bash
curl -i https://api.bigdataboaz.com/actuator/health

export AWS_PROFILE='<관리자 프로필>' AWS_REGION=ap-northeast-2
EC2_A_ID=$(aws ec2 describe-instances \
  --filters "Name=tag:Name,Values=boaz-api-prod-A" "Name=instance-state-name,Values=pending,running,stopping,stopped" \
  --query 'Reservations[].Instances[].InstanceId' --output text)

# 순서대로 인스턴스 상태, 시스템 검사, 인스턴스 검사, EBS 검사
aws ec2 describe-instance-status --instance-ids "$EC2_A_ID" --include-all-instances \
  --query 'InstanceStatuses[0].[InstanceState.Name,SystemStatus.Status,InstanceStatus.Status,AttachedEbsStatus.Status]' \
  --output text
```

- 헬스 체크 정상 기준은 응답 코드 200과 본문의 `"status":"UP"`입니다. 경보는 `boaz-prod-api-health-check-failed`입니다
- 상태 검사 정상 기준은 `running`과 `ok` 3개입니다
- 상태 검사는 정상인데 헬스 체크가 실패하면 playbook의 순서(직전 배포 되돌리기, 앱 재시작, 서버 재시작)를 따릅니다. `aws ssm start-session --target "$EC2_A_ID"`로 접속해 `systemctl is-active boaz.service`와 `curl -s localhost:8080/actuator/health`를 확인할 수 있습니다

#### 평시 상태 검사 실패 복구

상태 검사 실패는 playbook의 "서버 재시작" 적용 조건입니다. 대응 담당이 판단하고 시작 전에 PM에게 알립니다. 실패한 검사에 따라 방법이 다릅니다

| 실패한 검사 | 뜻 | 복구 |
| --- | --- | --- |
| 시스템(`SystemStatus`) | EC2-A가 올라간 AWS 장비나 네트워크의 문제. 인스턴스 검사도 함께 실패할 수 있습니다 | AWS 자동 복구나 조치를 기다리거나 중지 후 시작합니다. 재부팅은 같은 장비에 남으므로 쓰지 않습니다 |
| 인스턴스(`InstanceStatus`)만 | 운영체제, 네트워크 설정, 메모리 고갈, 파일 시스템 등 서버 안의 문제 | 재부팅합니다. 계속 실패하면 시스템 로그를 확인하고 중지 후 시작합니다 |
| EBS(`AttachedEbsStatus`) | 볼륨이 입출력을 처리하지 못함 | AWS 조치를 기다리거나 중지 후 시작합니다 |

재부팅:

```bash
aws ec2 reboot-instances --instance-ids "$EC2_A_ID"
```

시스템 로그(개인정보나 내부 값이 있을 수 있어 공개 이슈에 붙이지 않습니다):

```bash
aws ec2 get-console-output --instance-id "$EC2_A_ID" --latest --output text
```

중지 후 시작:

```bash
aws ec2 stop-instances --instance-ids "$EC2_A_ID" > /dev/null &&
  aws ec2 wait instance-stopped --instance-ids "$EC2_A_ID" &&
  aws ec2 start-instances --instance-ids "$EC2_A_ID" > /dev/null &&
  aws ec2 wait instance-running --instance-ids "$EC2_A_ID"
```

- 처음 확인할 때 이미 `stopped`면 누가 왜 중지했는지 확인한 뒤 `start-instances`부터 실행합니다
- `wait instance-stopped`는 약 10분 뒤 실패로 끝나고 시작 명령은 실행되지 않습니다. 그대로 두면 서버가 꺼진 채로 남으므로 인스턴스 상태를 다시 확인합니다
  - `stopped`면 `start-instances`부터 이어서 실행합니다
  - 계속 `stopping`이면 `stop-instances --force`를 쓸지 인프라 담당이 판단합니다. 강제 중지는 파일 시스템을 손상시킬 수 있습니다
- 중지 후 시작하면 보통 다른 AWS 장비에서 켜집니다. 메모리 내용은 사라지고 EBS 루트 볼륨은 남습니다
- EC2-A의 고정 IP(Elastic IP, `modules/compute/eip.tf`)는 중지 후 시작해도 연결이 유지돼 CloudFront api 원본 주소가 바뀌지 않습니다
- `boaz.service`는 부팅 때 자동으로 시작합니다(decisions.md "EC2-B 기동·재배포 연동")
- 실행한 뒤 위의 상태 검사와 헬스 체크를 다시 확인합니다. playbook의 재판단 시점은 기동 뒤 10분입니다

교체(EC2-B 투입):

- 재부팅이나 중지 후 시작으로 복구되지 않으면 [operations.md](operations.md) 9절 "평시 예비 서버(EC2-B) 투입"의 투입 조건을 확인합니다. 투입 전에 PM에게 알립니다
- 9절은 검증 전 초안이므로 인프라 담당과 PM이 함께 판단합니다
- EC2-A를 새 인스턴스로 바꾸는 절차는 이 런북에 없습니다

AWS 문서: [상태 검사 종류](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/monitoring-system-instance-status-check.html), [재부팅](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-instance-reboot.html), [중지 후 시작](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/Stop_Start.html), [자동 복구](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-instance-recover.html)

## 7. 시즌 종료(SEA-03)

Terraform으로 켠 시즌을 끄는 절차입니다. 두 값을 한 PR에서 함께 바꾸지 않습니다. 원본을 되돌리기 전에 ALB를 지우면 502 오류가 납니다. 0절의 backend 배포 금지는 6단계 확인이 끝날 때까지 유지합니다

1. `api_origin`만 `ec2`로 바꾸는 PR을 머지하고 `cdn`을 apply합니다(로컬과 workflow 구분은 5절). `season_capacity`를 바꾸는 PR은 이 apply 뒤에 머지합니다
2. 아래 명령을 실행합니다. 원본 확인이 exit 0이고 헬스 체크가 `200`일 때만 다음 단계로 갑니다. 마지막 `sleep`은 남은 연결이 끝나도록 1분 기다립니다

```bash
python3 scripts/check_season_off_gate.py &&
  curl -fsS -o /dev/null -w '%{http_code}\n' https://api.bigdataboaz.com/actuator/health &&
  sleep 60
```

3. `season_capacity = "off"` PR을 머지합니다. 그달 예산을 유지하는 `budget_season`은 `season.auto.tfvars` 주석을 따릅니다
4. RDS에 대기 중인 변경이 없는지 4절의 `PendingModifiedValues` 명령으로 확인합니다. DB마다 `{}`가 아니면 apply하지 않습니다
5. 아래 명령을 한 번에 실행합니다. `obs`는 `compute`와 `database`의 값을 참조하므로 마지막입니다. 앞 그룹이 실패하거나 취소되면 다음 그룹은 실행되지 않습니다. 이때는 원인을 해결하고 멈춘 그룹부터 다시 실행합니다

```bash
ALLOW_FROZEN_GROUP=1 scripts/apply-group.sh compute <이슈 번호> &&
  ALLOW_FROZEN_GROUP=1 scripts/apply-group.sh database <이슈 번호> &&
  scripts/apply-group.sh obs <이슈 번호>
```

6. 아래를 모두 확인합니다
   - RDS가 `available`, Multi-AZ `false`, 대기 중인 변경 `{}`(5절의 RDS 명령)
   - 시즌 경보 3개가 없음(4절의 `describe-alarms` 명령 결과 `[]`)
   - EC2-B가 `stopped`: `aws ec2 describe-instances --instance-ids "$EC2_B_ID" --query 'Reservations[].Instances[].State.Name'`
   - 2단계의 헬스 체크 명령 결과 `200`

| 그룹 | plan에서 예상하는 변경 |
| --- | --- |
| `compute` | ALB, listener, EC2-B 등록 삭제. EC2-B `app` 태그 제거와 중지 |
| `database` | Multi-AZ 해제 |
| `obs` | 시즌 경보 3개 삭제. 대시보드 ALB 구역 제거 |

- 표에 없는 속성 변경이 plan에 나오면 `yes`를 입력하지 않고 원인을 확인합니다. 안전 게이트(G4)는 위 표의 삭제만 허용합니다
- `compute`, `database`, `obs`는 관리자가 로컬에서 `apply-group.sh`로만 apply합니다. 승인 후 apply workflow와 직접 `terraform apply`는 CloudFront 확인을 거치지 않으므로 쓰지 않습니다
- `compute` apply는 ALB를 지우는 plan이면 `yes` 입력 뒤 apply 직전에 원본 확인을 다시 실행하고, 통과하지 못하면 멈춥니다
- EC2-B는 등록 삭제, `app` 태그 제거, 중지 순서로 처리됩니다
- `compute` apply 뒤 `obs` apply 전까지는 지표가 끊겨 시즌 경보가 울릴 수 있습니다. 예상된 경보로 보고 `obs`까지 이어서 apply합니다

### 7-1. 멈춤과 되돌리기

- 5단계의 `compute` apply를 시작하기 전: `api_origin = "alb"` PR을 머지하고 `cdn`을 apply해 되돌립니다(5절 확인 뒤). `season_capacity = "off"` PR을 이미 머지했으면 `on`으로 되돌리는 PR을 먼저 머지합니다. `off`에서는 `alb`를 쓸 수 없습니다
- `compute` apply가 중간에 실패하면 원인을 해결하고 다시 실행합니다
- `compute` apply를 시작한 뒤 시즌을 유지하기로 하면 `season_capacity = "on"`만 apply하지 않습니다. listener나 EC2-B 등록이 이미 지워졌을 수 있으므로 EC2-B 기동·재배포·게이트를 포함한 0~5절의 시작 절차를 처음부터 합니다
