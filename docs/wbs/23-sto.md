# STO 스토리지 명세서

기준일 2026-09-26 · → 전체 일정은 `docs/wbs/00-wbs.md` 참조

## 명세서 목적

- 배포 번들·프론트엔드·지원서·아카이빙 S3 버킷을 코드로 관리합니다.
- 버전 관리·암호화·퍼블릭 차단·수명 주기·버킷 정책을 각각 별도 리소스로 둡니다.
- 관리하지 않을 버킷은 사유와 함께 제외 목록에 적습니다.

**범위:** 서비스 중인 S3 버킷과 보호 설정
**범위 밖:** state 버킷(→ STA 명세서), 설정 변경(퍼블릭 차단 적용 등은 별도 승인 후 별도 PR)

---

## STO-01 storage 그룹 import

**목적:** storage 모듈을 작성하고 서비스 버킷을 import해 plan "No changes"를 확인합니다.

| 규모 | 선행 | 차단 결정 | Phase | tasks.md | GitHub 이슈 |
| --- | --- | --- | --- | --- | --- |
| 한 주 | STA-07 | 관리 대상 버킷·레코드 | Phase 2 1차 | 4.4, 6.3 | 없음 |

> 공통 절차 적용 → 공통 절차(`docs/guides/import-procedure.md`) 참조
> 수정 파일: `modules/storage/`, `envs/prod/storage.tf`, `envs/prod/imports_storage.tf`
> 그룹 값 키·테스트: 코드에 못 적는 값은 `docs/guides/import-procedure.md` 1-1-1절의 키 규칙·키 표를 따릅니다. 새 키와 import 블록을 쓰는 PR에서 `envs/prod/tests/season.tftest.hcl`의 자기 그룹 가짜 값과 import 대상 `override_resource`를 같은 PR에서 추가합니다(1-2절).

| 기능 ID | 기능 | 완료 확인 방법 |
| --- | --- | --- |
| STO-01-01 | 버전 관리·암호화·퍼블릭 차단·수명 주기·정책을 `aws_s3_bucket`과 분리된 별도 리소스로 정의합니다. 실제로 설정이 있는 것만 씁니다. 없는 설정을 쓰면 plan에 create가 생깁니다 | 코드에 인라인 인자 없음, plan "No changes" |
| STO-01-02 | 지원서 버킷의 30일 만료 수명 주기를 코드에 그대로 반영 | plan에 수명 주기 삭제 없음 |
| STO-01-03 | 아카이빙 버킷의 공개 읽기 정책은 의도 확인 후 그대로 반영, 변경은 별도 PR | decisions.md에 유지 결정 기록, plan에 정책 변경 없음 |
| STO-01-04 | 프론트엔드 버킷 퍼블릭 차단 적용은 이번 PR에서 하지 않고 별도 승인 대상으로 분리 | decisions.md에 "승인 대기" 기록, plan에 해당 변경 없음 |
| STO-01-05 | 프론트엔드 버킷 2개(www·admin)의 정책에 들어가는 CloudFront 배포 ARN은 cdn 그룹 output을 쓰지 않고 data source(`aws_cloudfront_distribution`)로 조회합니다. cdn 그룹이 storage output을 참조하므로 반대 방향 참조는 순환 참조가 됩니다. 이 data source는 배포 ID로만 조회됩니다. 배포 ID는 코드에 적지 않고 SSM 그룹 값(`local.group_vars.storage.<키>`, import-procedure.md 1-1절)으로 받습니다 | 코드에 cdn 모듈 output 참조 없음, plan에 정책 변경 없음 |
| STO-01-06 | WAF 로그 버킷 `aws-waf-logs-boaz-prod-api`(서울)를 새로 만듭니다(2026-11-25 추가, 이슈 #120). api 웹 ACL(us-east-1)의 로그를 받습니다. 이름은 WAF 규칙상 `aws-waf-logs-`로 시작합니다. 퍼블릭 차단, SSE-S3, 객체 소유권 버킷 소유자 강제, 90일 뒤 삭제, 로그 전달 서비스(`delivery.logs.amazonaws.com`)만 이 계정 로그를 쓰도록 버킷 정책을 둡니다. 관리 대상 버킷 5개와 따로 정의합니다(`modules/storage/waf_logs.tf`). 웹 ACL 로깅 설정(`Authorization`·`Cookie` 헤더와 쿼리 문자열 가리기, 모든 요청 기록)은 웹 ACL이 Terraform 밖이라 콘솔로 하고 decisions.md에 기록합니다(`docs/wbs/20-obs.md` "WAF 로그 설정") | apply 뒤 다시 plan "No changes". 로깅은 정액 요금제 플랜 제한으로 켜지 않고 버킷만 유지합니다(decisions.md "api WAF 로그 S3 전송 보류", 2026-11-26). 로깅을 켜게 되면 버킷에 로그가 쌓이고(경로 `WAFLogs/us-east-1/`), 로그 한 건에서 두 헤더와 쿼리 문자열이 `REDACTED`로 남는지 확인합니다 |
| STO-01-07 | 출결 증빙 버킷 `boaz-prod-attendance`(서울)를 새로 만듭니다(2026-12-30 추가, 이슈 #348·#350). 퍼블릭 차단, SSE-S3, 객체 소유권 버킷 소유자 강제, HTTPS가 아닌 요청 거부 정책을 둡니다. 관리 대상 버킷 5개와 따로 정의합니다(`modules/storage/attendance.tf`). 버전 관리와 수명 주기는 보관 기간을 정할 때 함께 정합니다(decisions.md "출결 증빙 보관 기간") | plan에 storage 생성 5건만 있고 변경·삭제 0건, apply 뒤 "No changes" |

## STO-02 관리 대상 외 버킷 확정

**목적:** 레거시·용도 불명 버킷을 관리 대상과 제외로 나누고 사유를 남깁니다.

| 규모 | 선행 | 차단 결정 | Phase | tasks.md | GitHub 이슈 |
| --- | --- | --- | --- | --- | --- |
| 하루이틀 | STO-01 | 관리 대상 버킷·레코드 | Phase 2 1차 | 신규 | 없음 |

| 기능 ID | 기능 | 완료 확인 방법 |
| --- | --- | --- |
| STO-02-01 | 레거시 웹사이트 버킷, dev 웹사이트 버킷, 구 홈페이지 버킷, 설문 버킷 등을 관리·제외로 분류 | decisions.md에 버킷별 분류·사유 존재 |
| STO-02-02 | 서비스하지 않는 dev 프론트 버킷 정책이 이미 삭제된 CloudFront 배포를 참조하는 문제의 처리 방침 기록 | decisions.md에 처리 방침 존재 |

---

## 확인 필요 사항

- 관리 대상 5개: 운영 프론트·관리자 프론트·지원서·배포 번들·아카이빙 버킷만 현행 그대로 import합니다. 레거시·dev·구 홈페이지·설문 버킷은 관리 제외입니다(삭제하지는 않습니다). 공개 읽기 정책·30일 수명 주기는 현행 유지로 반영합니다. 프론트 버킷 퍼블릭 차단은 이번 import에서 적용하지 않습니다. 모두 2026-10-02에 확정했습니다(decisions.md).
- 레거시·설문 버킷의 소유자·사용 여부, 아카이빙 버킷 버전 관리 적용은 설정 변경이라 import 범위 밖입니다. 삭제·정리·설정 변경은 운영진 확인 후 별도 PR로 합니다.
