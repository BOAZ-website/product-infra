# 시즌 전환 런북

기준일 2026-11-19, 작성: 컴퓨팅 담당, 관련 티켓: CMP-03-01, CMP-02-03, SEA-02-04, DOC-09

## 이 문서의 범위

- 시즌 시작 중 "EC2-B 기동 → 최신 번들 재배포 성공 → Target Group 등록" 순서와, origin 교체 전 대상 상태 확인(CMP-02-03)을 다룸
- 시즌 종료 절차, 배포 그룹 기본값과 실제 배포 방식 차이 등 나머지 내용은 DOC-09(Phase 5)에서 이 파일에 보탬
- 실행 주체: 관리자. 1, 2, 4단계는 AWS 쓰기 권한이 필요함. 3단계 게이트와 5단계 확인은 읽기 전용 조회만 함
- 시즌 전체의 단계·확인 항목(공고 준비부터 회고·개인정보 파기까지)과 배포 금지 기간은 engineering-playbook `process/recruiting-season.md`(모집 시즌 체크리스트)와 `process/release.md`가 기준. 이 문서는 그중 인프라 항목(INF, TF)의 실행 절차를 다룸. 시즌별 증빙은 `docs/records/YYYY-MM-season-readiness.md`

## 적용 시점

| 시즌 | 전환 방법 | 이 런북과의 관계 |
| --- | --- | --- |
| 2026-12 | `scripts/season/season-up.sh`(OPS-01-02. 2026-12 backend 저장소에서 이관, #266) | 스크립트가 1, 2단계(태그 부착, 기동, 재배포 성공 대기)를 끝낸 뒤에만 등록함(`set -eo pipefail`, `aws deploy wait deployment-successful`). 이 런북의 3·5단계 게이트는 Terraform 전환 이후에 사용함. 이번 시즌의 인스턴스별 배포 결과 확인은 이슈 #58의 운영 체크리스트를 따름 |
| Terraform 전환 이후(SEA-02, Phase 4) | 1, 2단계는 CLI, 4단계는 `season_capacity = on` apply | 1~5단계를 이 순서로 실행함. 사람이 2단계와 4단계 사이에 apply를 하므로 3단계 게이트로 순서를 확인함 |

Terraform 전환 이후에는 이 런북이 기본 절차임. `scripts/season/`의 스크립트는 백업용으로 남겨 두며, Terraform으로 전환할 수 없을 때만 씀. 스크립트로 전환하면 ALB 등이 Terraform 상태 밖에 생기므로, 다음 `envs/prod` apply 전에 plan을 확인함(`scripts/season/README.md` 첫머리)

## 0. 사전 조건

- 전환 중 backend `main` 머지와 수동 배포 금지. `cd.yml`이 `main` CI 완료 시 자동 배포하므로, 전환 중 새 배포가 끼면 3단계 게이트가 실패함. 금지 방법은 백엔드 리드와 확정해야 함. [결정 기록](../records/decisions.md)의 「EC2-B 기동·재배포 연동」 참조
- 전환 전 이 런북과 `docs/guides/operations.md`가 현재 코드·설정과 맞는지 확인함. 어긋나면 전환 전에 문서만 담은 PR로 고침(README "문서 반영 시점")
- **전환 중 `envs/prod` apply 금지**(SEA-02-04). 1~3단계 동안 Terraform 목표값은 `season_capacity = off`임. compute 그룹 import 뒤에 이 사이 apply를 하면 EC2-B `app` 태그가 지워지고 EC2-B가 다시 중지됨
- 설정 값 불러오기. `/boaz/infra/*`는 String 파라미터라 복호화하지 않음(`season-up.sh` 0단계와 같음)

```bash
export AWS_PROFILE='<관리자 프로필>' AWS_REGION=ap-northeast-2

ssm_get() {
  aws ssm get-parameter --name "/boaz/infra/$1" --query "Parameter.Value" --output text
}
EC2_B_ID=$(ssm_get "EC2_B_ID")
CODEDEPLOY_APP=$(ssm_get "CODEDEPLOY_APP")
CODEDEPLOY_GROUP=$(ssm_get "CODEDEPLOY_GROUP")
```

## 1. EC2-B 태그 부착과 기동

`season-up.sh` 1단계와 같음. 기동 전에 CodeDeploy 대상 태그(`app=boaz-api`)를 먼저 붙여야 2단계 재배포 대상에 EC2-B가 들어감. 태그는 중지 상태 인스턴스에도 붙일 수 있음

```bash
aws ec2 create-tags --resources "$EC2_B_ID" --tags "Key=app,Value=boaz-api"
aws ec2 start-instances --instance-ids "$EC2_B_ID" > /dev/null
aws ec2 wait instance-running --instance-ids "$EC2_B_ID"
```

## 2. 최신 번들 재배포

배포 그룹의 마지막 성공 배포 번들을 다시 배포해 EC2-A와 EC2-B에 같은 번들을 반영함. 배포 방식은 항상 `OneAtATime`(decisions.md "CodeDeploy 배포 방식")

```bash
redeploy_last_success() {
  local last_deploy_id bundle_bucket bundle_key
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

- 재배포 성공 판정은 CodeDeploy ValidateService 훅(`/actuator/health` 200 확인)을 그대로 씀(decisions.md "EC2-B 기동·재배포 연동")
- 재배포 명령이나 성공 대기가 실패하면 등록 단계로 이동하지 않음

### 2-1. 인스턴스별 배포 결과 확인

인스턴스가 두 대이면 마지막 인스턴스 배포가 실패해도 전체 배포가 성공으로 끝날 수 있음(decisions.md "CodeDeploy 배포 방식"). EC2-A·B가 모두 대상에 포함되고 두 대 모두 `Succeeded`인지 확인함. 한 대라도 빠졌거나 실패하면 등록 단계로 이동하지 않음

```bash
aws deploy batch-get-deployment-targets --deployment-id "$DEPLOYMENT_ID" \
  --target-ids $(aws deploy list-deployment-targets --deployment-id "$DEPLOYMENT_ID" --query 'targetIds' --output text) \
  --query 'deploymentTargets[].instanceTarget.[targetId,status]' --output text
```

### 2-2. CodeDeploy 에이전트 상태 확인

EC2-B에서 `systemctl is-active codedeploy-agent` 결과가 `active`인지 한 번 확인함(decisions.md "EC2-B 기동·재배포 연동")

## 3. 재배포 순서 게이트

Target Group 등록 전에 실행함. 통과(exit 0)한 경우에만 4단계로 감. `/boaz/infra/*`와 Terraform 그룹 값에서 예상 대상과 Target Group을 읽고, 출력에는 자원 ID를 쓰지 않음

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
| R7 | EC2-B가 아직 Target Group에 등록되지 않음 | 전환을 멈추고 현재 CloudFront origin과 등록 경위를 확인한 뒤 복구 절차를 정함 |

게이트 통과 뒤에도 4단계가 끝날 때까지 backend 배포 금지를 유지함. 게이트는 조회할 때의 배포 상태를 확인함.

## 4. Target Group 등록(`season_capacity = on` apply)

- `envs/prod/season.auto.tfvars`의 `season_capacity`를 `on`으로 바꾸는 PR을 머지한 뒤 관리자가 apply함
- plan에서 예상하는 변경: ALB, listener, EC2-B 등록 생성. EC2-B 전원과 `app` 태그는 1단계에서 이미 맞춰져 변경 없음
- EC2-B 전원이나 태그 변경이 plan에 나오면 1단계가 빠진 것임. apply하지 않고 1단계부터 확인함

## 5. origin 교체 전 대상 상태 확인(CMP-02-03)

`api_origin = alb` apply는 4단계와 따로 함. 전환 전에 예상한 EC2-A·B가 모두 `EC2_A_PORT`에 등록돼 있고 두 대 모두 `healthy`인지 확인함. 15초 간격으로 최대 15분 동안 확인함(SEA-02-02)

```bash
python3 scripts/check_ec2b_redeploy.py --wait-target-health
```

- 통과(exit 0)한 경우에만 `api_origin`을 `alb`로 바꾸는 PR을 머지하고 관리자가 apply함
- 대상이나 포트가 다르거나 한 대라도 `healthy`가 아니면 시간 초과 시 exit 1을 반환함. 조회 실패는 exit 2를 반환함. 두 경우 모두 origin 교체를 중단함

## 6. 전환 중·시즌 중 경보 확인(2026-12 시즌부터)

6-1의 두 경보(`boaz-prod-api-health-check-failed`, `boaz-prod-cloudfront-api-502-504-count`)는 OBS apply(PR #119)가 끝난 경우에만 해당함. 2026-11-26 밤 apply를 하지 못하면 두 경보는 시즌 뒤로 미루고(`docs/wbs/20-obs.md` 적용 시점) 6-1은 건너뜀

### 6-1. 원본 전환 중 경보

- 재배포와 원본 교체(season-up), 원복(season-down) 중에는 두 경보가 울릴 수 있음. 예상된 경보로 봄
- 전환 확인이 끝난 시점부터 복구 알림을 아래 시간만큼 기다림

| 경보 | 복구 조건 | 기다리는 시간 |
| --- | --- | --- |
| 헬스체크 | 1분 점검이 한 번 성공 | 약 2분 |
| 502·504 | 1분 단위 5개 구간 모두 0.5건 미만 | 마지막 502·504 뒤 약 6분 |

- 기다린 뒤에도 경보 상태면 장애로 보고 아래를 확인함
  1. `/actuator/health`를 직접 호출해 200과 `UP`이 오는지 확인함: `curl -s https://api.bigdataboaz.com/actuator/health`
  2. `aws elbv2 describe-target-health --target-group-arn "$TARGET_GROUP_ARN"`로 두 대가 `healthy`인지 확인함(값은 SSM `/boaz/infra/TARGET_GROUP_ARN`)
  3. 원복 여부는 decisions.md "2026-12 season-up 시점·담당"을 따름. 2026-11-27은 인프라 작업 담당, 2026-11-28은 PO가 정함

### 6-2. 서버 한 대 이탈

- ALB 뒤 서버 한 대가 빠지면 남은 한 대가 응답하므로 헬스체크는 성공하고 502도 나지 않을 수 있음. `season-up.sh`는 전환 때만 두 대가 healthy가 될 때까지 기다림
- 2026-11-27 season-up 직후 경보를 만들었으므로(19:53 KST) 하루 2번 수동 확인은 하지 않음. 재시도 등으로 경보가 없는 동안에만 하루 2번(오전·저녁) `describe-target-health`로 두 대가 `healthy`인지 확인함
- 운영 대시보드 `boaz-prod-ops`(2026-12-05 생성)의 "6. ALB" 구역과 경보 상태 위젯의 시즌 경보 2개(ALB 정상 서버 수, EC2-B 에이전트 데이터 누락)는 `season_capacity` 값을 따라 Terraform이 넣고 뺌(#174, `modules/obs/dashboard.tf`). season-up·season-down 때 대시보드를 손으로 고치지 않음. 시즌 전환 PR이 `season_capacity`를 바꾸면 다음 obs apply에서 대시보드가 맞춰짐
  - 예외: #174 최초 import 전 마지막 season-down(2026-12-20)은 이전 절차대로 콘솔에서 "6. ALB" 구역 위젯 3개와 경보 상태 위젯의 시즌 경보 2개를 한 번 지움. 지우지 않으면 import 전 운영 대시보드가 시즌 모양으로 남아 아래 apply 전 plan에 대시보드 변경이 나옴. 콘솔이 지운 자리로 아래 위젯을 당길 수 있으므로, 지운 직후 plan(`season_capacity` `off`)에서 대시보드가 변경 없이 import로 나오는지 확인하고, 위치 차이가 나오면 콘솔에서 위젯 위치를 템플릿 값으로 맞춤
  - #174 최초 apply 직전에 `aws cloudwatch get-dashboard`로 운영 정의를 한 번 받아 노션 #174 티켓에 첨부함(계정 ID가 들어 있어 저장소에는 두지 않음). 대시보드가 잘못 바뀌면 이 정의로 `put-dashboard`해 되돌림. 지표 필터·경보는 import만 하므로 되돌릴 때는 `terraform state rm`으로 state에서만 뺌
- #174 obs apply는 2026-12-29 이후에 함(decisions.md "Phase 2 2차 동결 후 착수 시점": 2026-12-29 전에는 #174 obs도 import·apply하지 않음). 시즌 중에는 apply하지 않음(`season.auto.tfvars`가 `off`인 채로 apply하면 시즌 구역이 지워짐). apply 전 plan의 obs 항목은 대시보드를 포함한 #174 import와 아래 "2026-12-29 obs apply 허용 변경"의 생성·수정만 있어야 함. 교체·삭제가 있거나 표에 없는 생성·수정이 있으면 멈추고 원인을 확인함(표에 더하려면 그 변경을 낸 PR 번호와 함께 이 표를 고치는 PR을 먼저 머지함). obs 밖 그룹의 항목은 OPS-02 기준("apply 전인 그룹의 승인된 항목만 있음", decisions.md "Phase 2 2차 동결 후 착수 시점")을 따름. 시즌 중 상태로 미리 확인할 때는 ALB가 남아 있는 시즌 중에만 `-var season_capacity=on`으로 plan을 실행하며(season-down 뒤에는 ALB 이름 조회가 실패함), 이때 대시보드는 변경 없이 import로 나와야 함
  - 2026-12-29 obs apply 허용 변경(#174 import 밖. 머지됐지만 apply하지 않은 obs PR)

    | PR | 자원 | 변경 |
    | --- | --- | --- |
    | #235 | `aws_cloudwatch_metric_alarm.existing["rds_freeable_memory"]` | 수정(설명, 임계값, 누락 데이터 처리) |
    | #237 | `aws_cloudwatch_metric_alarm.waf_api_rate_limit` | 수정(설명) |
    | #244 | 비용 알림 SNS 주제·정책·구독, `aws_budgets_budget.monthly`, 비용 이상 탐지 모니터·구독, `aws_lambda_permission.discord_notify["cost"]` | 생성 7 |
    | #207 | `aws_cloudwatch_metric_alarm.www_4xx`(us-east-1) | 수정(설명, 수식) |
    | #272 | `aws_cloudwatch_metric_alarm.www_health` | 생성 1 |
    | #272 | Lambda `health_check`·`discord_notify`, 운영 대시보드 | 수정 |

    - Lambda 2개의 `environment` 차이는 CI plan에만 나오고 로컬 plan에는 없을 수 있음(#207 본문). 로컬 plan에 나오면 위 #272 수정에 포함해 봄
    - apply 전에 로컬 plan의 obs 항목을 이 표와 한 줄씩 대조하고, 대조 결과를 apply 주관 이슈에 남김
    - apply 직후 홈페이지 가용성 경보가 지표가 쌓이기 전에 한 번 울렸다 복구될 수 있으므로 apply 전에 팀에 알림(#272)
    - apply 뒤 확인: 헬스체크 Lambda 로그에 홈페이지 점검 정상 결과가 있음. 서울(api·RDS 경보)과 us-east-1(CloudFront·WAF 경보) 경보가 각각 Discord로 들어오고 복구 표시가 나오는지 시험함. 결과는 #271과 apply 주관 이슈에 남김
- #174 import 뒤에는 대시보드·경보(시즌 구역 밖 위젯과 경보 임계값·설명 포함)를 콘솔에서 고치지 않음. 콘솔에서 고치면 다음 obs apply가 `modules/obs` 템플릿 값으로 되돌리므로 템플릿을 고치는 PR로 바꿈(#232 경보 3차 조정도 같음). 장애 대응으로 콘솔에서 먼저 고쳤다면 같은 내용을 PR로 옮기기 전에는 obs apply를 하지 않음
- season-up 직후 아래 시즌 ALB 경보를 수동으로 만듦(서울, 2026-11-27 생성). 원복 뒤 다시 season-up 하면 새 ALB 기준으로 다시 만듦. ALB는 `season-up.sh`가 만들어 OBS Terraform에서 경보를 둘 수 없음

| 항목 | 값 |
| --- | --- |
| 이름 | `boaz-prod-alb-healthy-hosts-low` |
| 지표 | `AWS/ApplicationELB` `HealthyHostCount` |
| 차원 | `TargetGroup`(대상 그룹 ARN의 `targetgroup/...` 부분), `LoadBalancer`(ALB ARN의 `app/...` 부분) |
| 조건 | 1분 최솟값 < 2가 3번 연속 |
| 데이터 없음 | 실패로 봄(breaching). 만들기 전에 콘솔 지표에서 1분마다 값이 있는지 확인하고, 비는 구간이 있으면 "누락(missing)"으로 둠 |
| 알림 | 서울 `boaz-alerts`. 복구 알림도 같은 주제 |

- 만든 날 decisions.md에 기록함("시즌 중 콘솔 변경 범위": 대상, 값, 날짜, 이유)
- season-down 때 ALB를 지우기 전에 이 경보를 지움. 남겨 두면 데이터 없음으로 계속 울림. 지운 뒤 season-down이 실패하거나 취소되어 ALB가 계속 운영되면 위 표의 조건으로 바로 다시 만듦. Terraform 반영은 시즌 ALB를 Terraform으로 옮길 때(SEA-02) 정함
- EC2-B 에이전트 데이터 누락 경보 `boaz-prod-ec2-b-agent-data-missing`도 시즌 전용임(2026-12-05 생성). `BOAZ/Backend` `mem_used_percent`(EC2-B) 5분 샘플 수 < 1이 2번 연속이면 울림(데이터 없음은 실패로 봄). season-up 때 없으면 같은 조건으로 만들고, season-down 때 EC2-B를 멈추기 전에 ALB 경보와 함께 지움. 지운 뒤 중지가 실패하거나 season-down을 취소·되돌려 EC2-B가 계속 운영되면 같은 조건으로 바로 다시 만듦. 남겨 두면 데이터 없음으로 계속 울림. 설정과 기록은 `docs/records/decisions.md` "앱 5xx·에이전트 데이터 누락 경보(시즌 중 콘솔)"

### 6-3. 경보가 울렸을 때 먼저 볼 곳

| 경보 | 먼저 볼 곳 |
| --- | --- |
| 앱 5xx `boaz-prod-api-5xx-count` | 대시보드 `boaz-prod-ops` "4. 앱" 구역의 "5xx·예외 경로" 표에서 경로와 건수를 봄. 경로가 비어 있으면 컨트롤러 전에 끝난 요청(보안 필터 단계 오류)임. 원문은 로그 그룹 `/boaz/api/application`에서 `status`가 500 이상이거나 `failed`가 true인 줄의 `requestId`로 찾음 |
| 에이전트 데이터 누락 `boaz-prod-ec2-a-agent-data-missing`, `boaz-prod-ec2-b-agent-data-missing` | 대시보드 "5. EC2" 구역에서 메모리·디스크 선만 끊겼는지, CPU(에이전트와 상관없는 AWS 기본 지표)와 상태 검사도 끊겼는지 봄. 메모리만 끊겼으면 에이전트 문제이므로 SSM으로 `amazon-cloudwatch-agent` 상태를 확인함. 모두 끊겼거나 상태 검사가 실패하면 서버 자체 문제로 보고 6-2를 따름 |
