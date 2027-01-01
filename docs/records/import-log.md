# Import 기록 (Import Log)

자원을 Terraform으로 편입(import)할 때 각 자원마다 아래 레코드를 남깁니다. 그룹 담당이 `docs/guides/import-procedure.md` 3절 1·9단계에서 채웁니다

secret 값·RDS password·복호화된 SSM 값은 어떤 필드에도 기록하지 않습니다

## 레코드 필드 정의

| 필드 | 설명 |
|---|---|
| group | network / iam / params / storage / compute / database / cdn / deploy (`docs/guides/import-procedure.md` 1절과 같음) |
| terraform_address | Terraform 리소스 주소 (예: `module.network.aws_vpc.main`) |
| aws_identifier | 실제 AWS 식별자 (import ID) |
| identifier_source | 확인에 사용한 AWS CLI 명령 + 출력 필드 |
| observed_at_utc | 조사 시점 (UTC) |
| current_configuration_summary | 현재 설정 요약 |
| ownership | managed / data_source / excluded / unconfirmed |
| import_block_commit | import 블록을 추가한 커밋 해시 |
| plan_exit_code_and_summary | `terraform plan` 종료 코드 + 요약 (No changes / create N / update N) |
| remaining_diff | 잔여 diff (없으면 none) |
| destroy_replace_check | pass / blocked (delete·replace 포함 시 blocked) |
| approval_or_recovery_action | 승인·복구 조치 |
| operator | 작업자 |

## 레코드 템플릿

```text
- group:
  terraform_address:
  aws_identifier:
  identifier_source:
  observed_at_utc:
  current_configuration_summary:
  ownership:
  import_block_commit:
  plan_exit_code_and_summary:
  remaining_diff:
  destroy_replace_check:
  approval_or_recovery_action:
  operator:
```

## 그룹별 진행 상태

상태는 `대기` → `작업 중` → `apply 중` → `완료`. 착수 시 `작업 중`으로 바꾸고 담당자·시작 시각을 적습니다(여러 그룹 동시 가능). PR 승인 뒤 apply 직전에 `apply 중`으로 바꾸며, `apply 중`인 그룹은 한 번에 1개만 둡니다(apply 순서 규칙, `docs/guides/import-procedure.md` 2절). 담당자는 역할·그룹명으로 적습니다. 실제 식별자는 `docs/records/inventory.md` 참조

| 순서 | group | 주요 대상 | 담당자 | 시작 시각(KST) | 상태 |
|---|---|---|---|---|---|
| 0 | obs | 콘솔로 만든 SNS 주제 `boaz-alerts`·구독·앱 로그 그룹·경보 12개 import, CloudFront api 5xx 경보와 us-east-1 SNS 주제·구독 신규 생성(#48, #95. 2026-11-15 apply: import 16건·생성 4건, 같은 날 수신자 1명 추가로 구독 2건 생성, 다시 plan No changes). 2026-11-15 RDS 여유 메모리 경보를 `set-alarm-state`로 ALARM 전환해 수신 확인(OBS-01-02, 약 40초 뒤 OK 복귀). 같은 날 CloudFront api 5xx 경보(us-east-1)도 같은 방식으로 ALARM·OK 메일 수신 확인(OBS-01-04). 2026-11-24 동결 시작 뒤 예외 apply(decisions.md "Phase 2 2차 apply 마감"): 팀 공용 그룹 주소 구독 2건 생성과 승인, 개인 주소 구독 6건 삭제(plan 게이트 G4의 이메일 구독 삭제 예외 적용). 삭제 apply 뒤 서울 구독 import 블록이 지운 키를 가리켜 다시 plan이 실패해, 그룹 값 `obs.alert_subscription_ids`를 빈 값으로 바꾼 뒤 다시 plan No changes 확인. 2026-11-25 로그 그룹 apply(#112, #114): RDS 오류 로그 그룹 import와 보관 기간 무기한 → 90일, 느린 쿼리 로그 그룹 생성(90일), 다시 plan No changes. 앱 로그 그룹은 같은 날 EC2-A CloudWatch Agent 설정의 보관 기간을 30일에서 90일로 바꿔 Agent가 먼저 90일로 맞춰 plan 변경이 없습니다(EC2-B Agent는 2026-11-27 season-up 직후 같은 변경). RDS 오류 로그 중 2026-08-27 이전 기록은 이 apply로 만료됐습니다(PO 승인). 2026-11-26 16:02 KST Discord 전달 Lambda·api 헬스체크·502·504·WAF 차단 경보 apply(#115, #118, `dev` af3face): import 0, create 23, update 10(기존 경보 10개 정상 복구 알림 켬), replace·delete·forget 0, 다시 plan No changes. 같은 날 시험: 헬스체크(서울)·WAF·502·504(us-east-1) 경보를 `set-alarm-state`로 울려 Discord와 그룹 메일 도착, 형식이 틀린 이벤트를 비동기 호출로 보내 이메일 전용 주제의 실패 메일 도착, 502·504 지표 수집 시작(16:05 KST), EventBridge 일정을 끈 시험에서 약 9분 뒤 헬스체크 경보(decisions.md "api 헬스체크 데이터 없음 판정 지연"). 2026-12-28 동결 해제 뒤 apply(#322, `dev` b2c94d1): import 18, create 8, update 23, replace·delete·forget 0, 다시 plan No changes. 서울·us-east-1 경보 수신과 복구 확인(2026-12-season-readiness.md "동결 해제 뒤 첫 apply") | 모니터링·경보 담당 | 2026-11-08 | 완료 |
| 1 | network | VPC, Subnet 4개, Route Table 3개(+association), IGW, 기본 Network ACL, SG 6개와 규칙, prefix list(data_source)(import 32건, #49, #88) | 네트워크 담당 | 2026-10-26 | 완료 |
| 2 | iam | OIDC provider, role 5개(IAM-01에서 신규 생성한 frontend_admin 배포 role 포함), 고객 관리형 정책 4개, role별 정책 연결 8개·인라인 정책 4개, EC2 instance profile(import 23건, #69) | IAM 담당 | 2026-10-13 | 완료 |
| 3 | params | `/boaz/infra/*` 12개, 앱 시크릿 존재·타입 확인(값 제외)(#52) | IAM 담당 | 2026-10-14 | 완료 |
| 4 | storage | S3 버킷(codedeploy·prod-frontend·frontend-admin·recruitment·archiving) + 버킷별 정책·퍼블릭 차단·암호화·lifecycle(import 19건, #54, #94. 2026-11-15 apply, 다시 plan No changes). 2026-11-26 WAF 로그 버킷 `aws-waf-logs-boaz-prod-api` 생성(#120, `dev` af3face): create 6, 다시 plan No changes. 웹 ACL 로깅은 켜지 않았습니다(decisions.md "api WAF 로그 S3 전송 보류") | 스토리지 담당 | 2026-11-07 | 완료 |
| 5 | compute | EC2-A, EC2-B, EIP와 연결, Target Group과 EC2-A 등록(ALB는 `season_capacity = on`일 때만)(#56, #57). 2026-12-28 apply(#322, `dev` b45704d): import 7, create·update·replace·delete·forget 0, 다시 plan No changes. 직후 EC2-B `stopped` 유지와 API 정상 응답 확인 | 컴퓨팅 담당 | 2026-11-17 | 완료 |
| 6 | database | RDS(암호화 키 포함), subnet group, parameter group. 2026-12-28 apply(#312, `dev` c7c58c6): import 3, update 1(인스턴스의 Terraform 전용 속성 `apply_immediately`·`final_snapshot_identifier`·`skip_final_snapshot`), create·replace·delete·forget 0, 다시 plan No changes. 직전 수동 스냅샷 생성 | DB 담당 | 2026-12-27 | 완료 |
| 7 | cdn | CloudFront api·www·admin(`web_acl_id`·OAC·오류 응답 포함), OAC 2개, www 함수, Route53 zone·record, ACM(us-east-1)(import 11건, #61. apply는 #62). 2026-12-28 apply(#62, `dev` f97aca7): import 11, update 2(www 함수 code·comment·publish, api 배포는 sensitive 표시만), create·replace·delete·forget 0, 전체 plan No changes. 직후 www 함수 LIVE 코드 일치, `www-postcheck.sh` 통과, 관리자 로그인 정상 | CDN 담당 | 2026-12-23 | 완료 |
| 8 | deploy | CodeDeploy app, deployment group(`ec2_tag_set` `app=boaz-api`, 자동 롤백)(import 2건, #63, #64, #81, #82. 2026-10-23 apply, 다시 plan No changes) | 인프라 담당 | 2026-10-20 | 완료 |

평시 모델 실측 검증 완료(OPS-02-02, 2026-12-28): 9개 그룹을 모두 apply한 뒤 `envs/prod` 전체 plan(`-target` 없음)이 No changes임을 확인했습니다. `scripts/check_import_convergence.py --require-all-groups --post-apply` 통과(#210)

bootstrap 계정 보안 자원(#241, #286): 콘솔 비밀번호 정책, EBS 기본 암호화, CloudTrail과 로그 버킷, 보관 버킷을 `bootstrap/` state로 import했습니다. 2026-12-29 apply(`dev` 2cfa66e): import 14, update 3(CloudTrail·로그 버킷·보관 버킷의 공통 태그 4개 추가), create·replace·delete·forget 0, 다시 plan No changes. 직후 CloudTrail 기록 상태가 정상임을 확인했습니다

## 관리 제외 / 미확정 (조사 기준)

| 대상 | 분류 | 사유 |
|---|---|---|
| default SG | excluded | VPC 기본 SG |
| NAT Gateway | data_source | 존재하지 않음 (private subnet 외부 경로 없음) |
| CloudFront 관리형 prefix list | data_source | AWS 관리형 |
| RDS option group `default:mysql-8-4` | data_source | AWS 기본 |
| Route53 NS/SOA/TXT/ACM 검증 CNAME | data_source | 도메인 검증·인증서 발급용 |
| S3 `boaz-website` | excluded | 관리 대상 5개에 들지 않는 레거시 웹사이트 버킷이라 관리 제외, 삭제 아님 (decisions "관리 제외 버킷별 사유" 참조) |
| S3 `boaz-website-dev` | excluded | 관리 대상 5개에 들지 않는 dev 웹사이트 버킷이라 관리 제외, 삭제 아님 (decisions "관리 제외 버킷별 사유" 참조) |
| S3 `boazweb` | excluded | 관리 대상 5개에 들지 않는 구 홈페이지 버킷이라 관리 제외, 공개 읽기 정책은 Terraform 밖에 현행 유지 (decisions "관리 제외 버킷별 사유" 참조) |
| S3 `survey-da.bigdataboaz.com` | excluded | 관리 대상 5개에 들지 않는 설문 버킷이라 관리 제외, 삭제 아님 (decisions "관리 제외 버킷별 사유" 참조) |
| S3 `survey-dv.bigdataboaz.com` | excluded | 관리 대상 5개에 들지 않는 설문 버킷이라 관리 제외, 삭제 아님 (decisions "관리 제외 버킷별 사유" 참조) |
| Route53 `dev`/`dev-back` A 레코드 | excluded | 서비스 버킷·레코드에 들지 않아 관리 제외 (decisions "관리 대상 버킷·레코드" 참조) |
| S3 `boaz-dev-frontend` | excluded | 서비스 중인 배포가 없는 dev 프론트 버킷이라 관리 제외, 삭제된 배포를 참조하는 정책은 현행 유지 (decisions "관리 제외 버킷별 사유"·"dev 프론트 버킷 정책 처리 방침" 참조) |
| WAF WebACL 3개 | data_source | CloudFront에서 연결만 참조하고 WebACL import는 보류 (decisions "WAF WebACL 관리 방식" 참조) |
| 레거시 OAI 4개, ACM 검증 CNAME `back`/`cdn`/`server` | excluded | 미사용·고아 추정이라 관리 제외, OAI 2개는 2026-12-22 삭제 (decisions "관리 대상 버킷·레코드" 참조) |
| 고객 관리형 정책 `boaz-ec2-s3-policy` | excluded | 어디에도 연결되지 않습니다(연결 수 0). iam 그룹 import 대상이 아닙니다 |
| `rds-monitoring-role` | excluded | RDS enhanced monitoring용. database 그룹에서 RDS가 참조만 하며 iam 그룹 import 대상이 아닙니다 |
| 서비스 연결 역할(`AWSServiceRoleFor*`) 12개 | excluded | AWS가 자동 생성·관리(SSM·RDS·ELB·SSO·Organizations 등). import·관리 대상이 아닙니다 |
| 사용자·그룹용 정책, bootstrap 관리 자원 | excluded | IAM 사용자/그룹 정책은 iam 그룹 범위 밖. CI plan 역할·공용 plan 정책·state 버킷 등은 bootstrap이 관리 |

## IAM-01 콘솔·CLI 변경 기록 (import 아님, 신규 생성)

- 2026-10-13 관리자(Admin 그룹)가 AWS CLI로 적용했습니다. frontend_admin(관리자 콘솔) 배포 전용 role과 정책을 신설했습니다
- 기존 frontend 배포 role은 변경하지 않았으므로 www 배포에 영향이 없습니다
- 신설한 role과 정책은 IAM-02에서 import 대상에 포함합니다

| 항목 | 내용 |
|---|---|
| role | `role-prod-github-actions-frontend-admin` (최대 세션 시간(max session) 3600초) |
| 신뢰 조건 | GitHub OIDC, `aud=sts.amazonaws.com`, `sub=repo:BOAZ-website@258640138/frontend_admin@1351152812:ref:refs/heads/main` (불변 형식(immutable) subject, 와일드카드 없음, main 브랜치만 허용) |
| 정책 | `boaz-prod-frontend-admin-deploy` (이 role에만 연결) |
| 허용 동작 | admin 버킷 `boaz-prod-frontend-admin`에 `s3:PutObject`·`DeleteObject`·`ListBucket`, admin CloudFront 배포 `E2GM63NBDWPND0`에 `cloudfront:CreateInvalidation` |
| 되돌리기 | `aws iam detach-role-policy`로 정책 연결을 먼저 분리한 뒤 role과 정책을 삭제해 복구합니다(연결이 남아 있으면 삭제 불가). 배포 워크플로(frontend_admin#28)가 아직 없어 삭제해도 기존 배포에 영향이 없습니다 |

> frontend 배포 role 신뢰 정책의 중복된 `sub` 조건 제거는 완료했습니다. 지금 코드에는 조건이 하나만 있습니다(`modules/iam/main.tf`)

> IAM-02 주의: 고객 관리형 정책 `boaz-ec2-s3-archiving-policy`는 import 당시 `role-prod-ec2`와 IAM 사용자 1명에게 함께 연결되어 있었습니다. 2026-12-22 사용자 정리(engineering-playbook#231) 때 사용자 쪽 연결을 떼어 지금은 `role-prod-ec2`에만 연결되어 있습니다. 독점 관리 방식(`aws_iam_policy_attachment`)은 코드에 없는 연결을 떼므로 계속 쓰지 않고 개별 `aws_iam_role_policy_attachment`만 씁니다.

## 참고

- 조사 근거: `docs/records/inventory.md` (조사 시점 2026-09-23, read-only)
- 결정 필요 항목: `docs/records/decisions.md`
- import 블록은 그룹별로 `envs/prod/imports_<group>.tf`에 추가(`docs/guides/import-procedure.md` 1절).
