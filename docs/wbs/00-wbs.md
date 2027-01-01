# product-infra Terraform 이전 WBS

| 기준일 | 근거 | 성격 |
| --- | --- | --- |
| 2026-09-26 | `docs/overview/migration-plan.md`(배경·원칙), `.kiro/specs/product-infra-migration/`(초기 설계 참고) | 실행 계획. 날짜는 팀 확인 전까지 기준선, 담당자는 노션에서 배정 |

> 운영 중인 AWS 인프라(수동 구축 + 셸 스크립트)를 Terraform 코드로 옮기는 작업 전체를 명세서 12개, 티켓 57개로 나눈 문서입니다.
> 12월 모집 시즌 전 목표는 **Phase 2 완료: 평시(off) 상태의 모든 자원을 import하고 `terraform plan` 결과가 "No changes"인 상태**까지입니다. 시즌 전환 자동화와 리허설은 2027년으로 넘깁니다.

---

## 읽는 법

### 규모

학기 중 학생 운영진 기준입니다. 시험·프로젝트 마감이 끼는 것을 전제로 합니다.

| 규모 | 뜻 |
| --- | --- |
| 하루이틀 | 1~2일 안에 끝나는 작업 |
| 한 주 | 1주 정도 걸리는 작업 |
| 2~3주 | 2~3주 걸리는 작업 |
| 한 달 이상 | 한 달 넘게 걸리는 작업(현재 해당 티켓 없음) |

### 번호 규칙

| 구분 | 형식 | 명세서에서의 위치 | 예시 |
| --- | --- | --- | --- |
| 명세서 | 영문 대문자 3글자 접두사 | 문서 1개 | `NET` 네트워크 명세서 |
| 티켓 키 | `접두사-두 자리` | 명세서의 **화면** | `NET-01` |
| 기능 ID | `티켓 키-두 자리` | 명세서의 **기능** | `NET-01-01` |

- 티켓 1개 = GitHub 이슈 1개, PR 1개 정도로 닫을 수 있는 단위입니다.
- 기능 ID마다 "완료 확인 방법"이 있습니다. 실행 명령 결과나 산출물로 확인할 수 있어야 완료로 봅니다.
- `P1`~`P10`은 설계 문서(design.md)의 검증 속성 번호입니다. 별도 Phase로 두지 않고 해당 티켓의 기능으로 넣었습니다.

### 문서 역할과 우선순위

| 문서 | 역할 |
| --- | --- |
| `docs/wbs/` WBS·명세서(이 문서) | 기준 문서(정본). 티켓 단위 완료 조건과 GitHub 이슈 연결. 바꿀 때는 저장소를 먼저 PR로 고칩니다. 노션 WBS·명세서는 PM이 필요할 때 저장소 내용을 옮겨 갱신하는 사본이며, 내용이 다르면 저장소가 맞습니다 |
| `01-schedule.md` | Phase 일정. 팀원에게 Phase 단위로 일을 나눌 때 기준 |
| `tasks.md` | 구현 순서·의존성·요구사항 추적용 보조 문서. WBS와 다르면 WBS 기준으로 맞춥니다 |
| `import-log.md` | 그룹별 import 대상·plan 결과 기록 |
| `decisions.md` | 결정·확인 필요 레지스터(결정 대기, 팀 확인 사항) |

- PR은 GitHub 이슈(티켓 단위)와 연결합니다. 기능 ID는 명세서 안에서 완료 여부를 확인하는 단위로 씁니다.
- 12월 전에는 import 대상 명세서(NET·IAM·STO·CMP·RDB·CDN·DEP)와 `import-log.md`를 우선 정확하게 관리하고, 나머지 명세서는 해당 Phase에 가까워지면 보강합니다.
- 남는 시간은 시즌 전환·롤백·장애 대응 런북에 먼저 씁니다.

### 명세서 목록

파일 번호 앞자리 = 명세서의 주된 Phase: 0x 모두가 먼저 읽는 페이지 · 1x Phase 1(인프라 리드) · 2x Phase 2(준비 20, 1차 21~23, 2차 24~27) · 4x Phase 4 · 5x 운영 구간·Phase 5. Phase 3 티켓은 STA·OBS 명세서 안에 있습니다.

| 접두사 | 명세서 | 범위 | Phase | 페이지 |
| --- | --- | --- | --- | --- |
| (일정) | Phase 일정 | Phase별 기간·담당·목표·완료 기준, Phase별 티켓 순서 | 전체 | 01-schedule.md |
| (공통) | 그룹 import 공통 절차 | 파일 규칙, apply 순서, 작업 9단계, 멈춤 조건, PR 리뷰 체크리스트 | Phase 2 | guides/import-procedure.md |
| DOC | Migration Planning & 문서화 | 이전 계획·WBS·일정 수립, 문서 상태 오기 정정, 결정 레지스터 통합, 스펙 결함 정정, README·런북·계약 문서 | Phase 1, 5 | 10-doc.md |
| STA | state·CI 기반 | 저장소 구조, state 저장소, 안전 게이트, PR·apply·drift CI, 자동 검증 | Phase 1, 2, 3, 4 | 11-sta.md |
| OBS | 모니터링·경보 | CloudWatch Agent, SNS 경보, 접근 로그·대시보드 | Phase 2, 3 | 20-obs.md |
| NET | 네트워크 | VPC, 서브넷, 라우팅, 보안 그룹 | Phase 2 1차 | 21-net.md |
| IAM | 권한·파라미터 | IAM 롤·정책·OIDC, SSM 인프라 파라미터, 앱 시크릿 | Phase 2 1차 | 22-iam.md |
| STO | 스토리지 | S3 버킷 | Phase 2 1차 | 23-sto.md |
| CMP | 서버 | EC2-A/B, Elastic IP, Target Group, ALB | Phase 2 2차 | 24-cmp.md |
| RDB | 데이터베이스 | RDS 인스턴스, 서브넷 그룹, 파라미터 그룹 | Phase 2 2차 | 25-rdb.md |
| CDN | CloudFront·Route53·ACM·WAF | CloudFront 배포 3개(api·www·admin)와 static 배포(#245), DNS, 인증서, WAF 연결 | Phase 2 2차 | 26-cdn.md |
| DEP | CodeDeploy | 배포 앱·배포 그룹·서비스 롤, 기존 배포 설정 보존 | Phase 2 2차 | 27-dep.md |
| SEA | 시즌 전환 | 시즌 on/off 변수 모델, 시즌 시작·종료 순서 제어 | Phase 2 2차, 4 | 40-sea.md |
| OPS | 운영 절차 | 12월 동결, 시즌 직후 검증, 2027-01 동결, 리허설, 최종 인수, 구 스크립트 정리 | 운영, Phase 5 | 50-ops.md |

### 용어

| 용어 | 뜻 |
| --- | --- |
| import | 이미 AWS에 있는 자원을 Terraform state에 등록해 코드로 관리하기 시작하는 절차. 자원을 새로 만들거나 지우지 않습니다 |
| plan | 코드와 실제 자원을 비교해 무엇이 바뀔지 미리 보여 주는 명령. "No changes"는 코드와 실제가 완전히 같다는 뜻 |
| apply | plan에 나온 변경을 실제 AWS 자원에 반영하는 명령 |
| state | Terraform이 관리 중인 자원의 현재 구성을 기록한 파일. 손상·유출 시 사고가 가장 큰 지점 |
| prevent_destroy | 자원을 지우거나 새로 만들어 바꾸는(교체) 계획이 나오면 apply 자체를 막는 설정 |
| drift | 콘솔 수동 변경 등으로 실제 자원이 코드와 달라진 상태 |
| season_capacity | 시즌 용량 변수(`off`/`on`). ALB·listener, EC2-B 기동과 기능 태그, Target Group 등록 대상, RDS Multi-AZ를 제어 |
| api_origin | api CloudFront origin 변수(`ec2`/`alb`). `alb`는 `season_capacity = on`일 때만 허용 |
| 그룹 | import를 함께 진행하는 자원 묶음. network, iam, params, storage, compute, database, cdn, deploy 8개 |

---

## 초기 작업 기록 (2026-09-27 기준)

Terraform 이전을 시작하기 전에 끝낸 작업입니다. 2026-12-28에 9개 그룹의 import와 apply를 모두 마쳤습니다. 현재 상태는 아래 티켓 표의 "상태" 칸에서 확인합니다.

| 구분 | 내용 | 근거 | 상태 |
| --- | --- | --- | --- |
| 저장소 자동화 | 이슈·PR 템플릿, 커밋 훅, PR 제목·base 검사, 자동 라벨·배정, CI(fmt·validate·tflint) | #1, PR #3 | 완료(머지) |
| 초기 설계 문서 | `.kiro` 스펙(requirements·design·tasks), 이전 계획서, 현행 인프라 스펙 | #2, PR #4 | 완료(머지) |
| 자동 코드 리뷰 | CodeRabbit 설정 | #5, PR #6 | 완료(머지) |
| 저장소 폴더 구조 | `bootstrap/`, `envs/prod/`, `modules/*`, `tests/*`, `.gitignore` | #7, PR #9 | 완료(머지) |
| AWS 운영 자원 조사 | inventory·decisions·import-log 문서 3종(tasks.md 1.1~1.3) | #8, PR #10 | 완료(머지). `docs/records/`로 이동(#14) |
| WBS·문서 개편 | 구 `docs/wbs.md`를 `docs/wbs/`로 대체, 문서 구조 개편 | #11, PR #12 | 완료(머지) |
| 조사 기록 이동·현행 인프라 문서 정리 | `docs/records/` 이동, `docs/overview/current-infra.md` 정리(개인 IP 삭제, EIP·WAF 반영) | #14, PR #15 | 완료(머지) |
| 공개 저장소 보안 정보 공개 방지 | 보안 정보 공개 금지 규칙(README·CLAUDE.md), 검사 스크립트·회귀 테스트, 커밋 전 훅, CI(민감 정보 검사·gitleaks), GitHub secret scanning·push protection | #16, PR #17 | 완료(머지). push protection·secret scanning은 2026-09-26 적용 |
| 관리자 콘솔 인프라 요구사항 | 요구사항 정리(R1~R18) | #13 | 완료. 인프라 항목은 이 WBS에 반영, 다른 저장소 후속 이슈 생성(backend#214·#215, frontend_admin#28) |
| 결정 레지스터 통합(DOC-02) | 레지스터 통합, 결론 난 결정 상태 갱신 | #18, PR #19·#20 | 완료(머지) |
| 스펙 원본 결함 정정(DOC-04) | `.kiro` 스펙을 Terraform 1.11 이상·시즌 2변수 모델·admin 표기로 정정, CI 버전 상향, 보안 그룹 표기 통일 | #2, PR #21 | 완료(머지) |

- 이 표의 "완료" 항목은 티켓으로 만들지 않았습니다. 여러 번에 나눠 끝낸 티켓(STA-01, STA-05, STA-13)은 각 명세서에 진행 내용을 적었습니다.

## 담당 구분

| 구간 | 계획서 단계 | 담당 | 티켓 |
| --- | --- | --- | --- |
| 사전 준비 | Phase 0~1 (조사, 저장소 구조, state 저장소) | 인프라 리드 1명 | DOC-01~07, STA-01~04 |
| 기반 작업 | Phase 2 준비 | 인프라 리드 | STA-05, STA-06, STA-07, SEA-01 |
| 파트별 구축 | Phase 2 1차·2차 (1차 시작 시 8개 파트 동시 배정) | 팀원이 노션 명세서(파트) 단위로 1명씩 분담 | 아래 배정표 |
| 마무리 | Phase 2 마무리 | 노션에서 배정 | STA-08, STA-09 |

- STA-05(PR CI)·STA-06·STA-07(안전 게이트)은 Phase 2 첫 PR 전에 끝나 있어야 합니다. 없으면 팀원 PR에서 plan 결과 자동 확인과 교체·삭제 차단이 동작하지 않습니다.
- SEA-01(시즌 변수 최소 구현)은 컴퓨팅·DB 그룹이 쓰므로 Phase 2 준비에서 인프라 리드가 끝냅니다. STA-08·09는 모든 그룹 완료 후에 필요합니다.
- 배정 단위는 노션 명세서(파트) 1개 = 팀원 1명, 작업 단위는 티켓 1개 = GitHub 이슈 1개(= 노션 엔지니어링 작업 1개)
- 예외: CDN은 규모(4~5주)가 커서 정·부 2명이 나눕니다. 이슈 담당자는 정, 부는 맡은 티켓 담당·PR 리뷰어입니다. 나누는 방식은 `26-cdn.md` CDN-02 참조

## import 그룹 배정표

> 이전 계획서의 Phase 2 그룹 8개와 명세서·티켓 대응. 담당자는 노션에서 배정합니다.
> 모든 그룹은 공통 절차(`docs/guides/import-procedure.md`)를 따릅니다. 파일은 그룹마다 따로 있으므로 서로 다른 그룹은 동시에 작업해도 코드 충돌이 없습니다. apply는 한 번에 한 그룹만 합니다.

| 순서 | 계획서 그룹 | 명세서 | 티켓 | 수정 파일(`envs/prod/`) | 선행 |
| --- | --- | --- | --- | --- | --- |
| 1 | 모니터링·경보 | OBS | OBS-01 | `obs.tf`(신규 자원, import 블록 없음) | STA-01 |
| 1 | 네트워크 | NET | NET-01 | `network.tf` | STA-07 |
| 2 | IAM | IAM | IAM-01, IAM-02 | `iam.tf` | STA-07 |
| 2 | SSM 파라미터 | IAM | IAM-03, IAM-04 | `params.tf` | IAM-01 |
| 3 | 스토리지 | STO | STO-01, STO-02 | `storage.tf` | STA-07 |
| 4 | 컴퓨팅(EC2·EIP) | CMP | CMP-01 | `compute.tf` | SEA-01, IAM-02, NET-01 |
| 5 | DB | RDB | RDB-01 | `database.tf` | SEA-01, NET-01 |
| 6 | 로드밸런싱(Target Group·ALB) | CMP | CMP-02, CMP-03 | `compute.tf`(CMP-01 담당이 이어서) | CMP-01 |
| 7 | CDN·DNS·인증서 | CDN | CDN-01, CDN-02, CDN-03 | `cdn.tf` | STO-01(api 배포는 CMP-02) |
| 8 | 배포(CodeDeploy) | DEP | DEP-01, DEP-02 | `deploy.tf` | IAM-02(번들 버킷 output만 STO-01) |

- **8개 파트(OBS·NET·IAM·STO·CMP·RDB·CDN·DEP)는 Phase 2 1차 시작 시 동시에 배정·착수합니다.** 순서 열은 착수 순서가 아니라 머지·apply 순서입니다.
- 1~3(Phase 2 1차)은 서로 선행 관계가 없어 바로 import까지 진행합니다. IAM만 IAM-01(전용 Role 신설 후 재조사)을 먼저 끝냅니다.
- 4~8(Phase 2 2차) 파트는 착수 직후 재조사·명세서 확인·모듈 초안(로컬 `generate-config-out`)·앞 그룹에 필요한 output 요청까지 진행하고, 선행 그룹이 `dev`에 머지되면 plan 맞추기와 PR을 진행합니다. 그룹 간 값은 output으로만 받으므로 선행 그룹 머지 전에는 plan "No changes"를 맞출 수 없습니다.
- 인원이 8명보다 적으면 선행 관계로 이어진 파트를 한 사람에게 묶습니다(예: CMP+DEP, NET+RDB).
- 2026-10-02 확정. 참여 인원 5명, 묶음 OBS+STO, NET+CDN(정), RDB+CDN(부), IAM+DEP, CMP 단독. 담당자 이름은 노션 배정 문서에 둡니다.
- EC2 인스턴스 프로파일은 IAM 그룹이 관리하고 컴퓨팅 그룹은 참조만 합니다.

---

## Phase 일정

Phase별 일정(기간·담당·목표·완료 기준)과 Phase별 티켓 순서는 `docs/wbs/01-schedule.md`(Phase 일정)에서 관리합니다. 전체 티켓 목록의 "Phase" 칸은 이 일정과 같습니다.

---

## 전체 티켓 목록

> 노션 데이터베이스로 가져올 때 이 표를 그대로 사용합니다. "12월 전"은 12월 시즌 전 목표 범위 포함 여부입니다.

| 티켓 키 | 티켓 이름 | 명세서 | 규모 | 선행 | 차단 결정 | Phase | 12월 전 | 상태 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DOC-01 | 새 WBS PR #12 머지 | DOC | 하루이틀 | DOC-05 | 없음 | Phase 1 | 예 | 완료(머지) |
| DOC-02 | 결정 레지스터 통합 | DOC | 하루이틀 | 없음 | 없음 | Phase 1 | 예 | 완료(#18) |
| DOC-03 | 이슈 #13 범위 경계 정리 | DOC | 하루이틀 | DOC-02 | 없음 | Phase 1 | 예 | 완료(코멘트 등록, 계획서 문구 반영) |
| DOC-04 | 스펙 결함 일괄 정정 | DOC | 한 주 | DOC-02 | 없음 | Phase 1 | 예 | 완료(#2) |
| DOC-05 | PR #9·#10 리뷰·머지 | DOC | 하루이틀 | 없음 | 없음 | Phase 1 | 예 | 완료(머지) |
| DOC-06 | GitHub Milestone·이슈 생성 규칙 | DOC | 하루이틀 | DOC-05 | 없음 | Phase 1 | 예 | 완료(#11) |
| DOC-07 | tasks.md 기준 문서 안내 | DOC | 하루이틀 | 없음 | 없음 | Phase 1 | 예 | 완료(#2) |
| DOC-08 | README 작성 | DOC | 한 주 | STA-04, STA-09, STA-12 | 없음 | Phase 5 | 아니오 | 대기 |
| DOC-09 | 시즌 전환 런북 작성 | DOC | 한 주 | SEA-02, SEA-03 | 없음 | Phase 5 | 아니오 | 대기 |
| DOC-10 | 최종 Import_Log 갱신 | DOC | 하루이틀 | STA-09, 모든 import 그룹 | 없음 | Phase 5 | 아니오 | 대기 |
| DOC-11 | workflow·CI 계약 문서 | DOC | 하루이틀 | STA-10 | 없음 | Phase 5 | 아니오 | 대기 |
| DOC-12 | 결정 결과 문서화 | DOC | 하루이틀 | 관련 결정 전부 | 없음 | Phase 5 | 아니오 | 대기 |
| STA-01 | 저장소 디렉터리 구조 | STA | 하루이틀 | 없음 | 없음 | Phase 1 | 예 | 완료(#23) |
| STA-02 | 버전·provider 규칙 | STA | 하루이틀 | STA-01 | 없음 | Phase 1 | 예 | 완료(#24) |
| STA-03 | state 버킷 구현 | STA | 한 주 | STA-02 | state 버킷·키 | Phase 1 | 예 | 완료(#25) |
| STA-04 | envs/prod backend 초기화 | STA | 하루이틀 | STA-03 | state 버킷·키 | Phase 1 | 예 | 완료(#26) |
| STA-05 | PR CI(fmt·validate·plan) | STA | 한 주 | STA-02 | 없음 | Phase 2 준비 | 예 | 완료(#31, 2026-10-02 bootstrap apply·secret 등록, 샘플 PR #45 확인) |
| STA-06 | property 테스트 실행 환경 | STA | 한 주 | STA-01 | 없음 | Phase 2 준비 | 예 | 완료(#32) |
| STA-07 | 안전 게이트 + P1·P6 | STA | 2~3주 | STA-04, STA-06 | 없음 | Phase 2 준비 | 예 | 완료(#33, 2026-10-03 G4 추가, 2026-12-13 실제 CI plan에서 G3·G4 차단 확인 #195, G1·G2는 테스트로 확인) |
| STA-08 | 그룹 간 연결 점검 | STA | 하루이틀 | CMP-03, RDB-01, CDN-03, DEP-02 | 없음 | Phase 2 마무리 | 예 | 완료(#209, SSM 값·RDS 식별자 연결은 #312) |
| STA-09 | 최종 일치 확인 + P2 | STA | 한 주 | STA-08 | 없음 | Phase 2 마무리 | 예 | 완료(#210, 2026-12-28 전체 plan으로 9개 그룹 No changes 확인) |
| STA-10 | 배포 workflow 계약 검사 + P8 | STA | 하루이틀 | STA-08, DEP-02 | 없음 | Phase 3 | 아니오 | 완료(#211) |
| STA-11 | 승인 후 apply | STA | 한 주 | STA-10 | 없음 | Phase 3 | 아니오 | 진행 중(#213 코드 머지. 남은 일: workflow 켜기 #373) |
| STA-12 | drift 감지 CI + P9 | STA | 하루이틀 | STA-11 | 없음 | Phase 3 | 아니오 | 완료(#215) |
| STA-13 | 정적·통합 검증 구성 | STA | 한 주 | SEA-02, SEA-03, STA-12 | 없음 | Phase 4 | 아니오 | 완료(#218) |
| OBS-01 | 경보 자원 신규 생성 | OBS | 한 주 | STA-01 | 없음 | Phase 2 1차 | 예 | 완료(#48·#95·#112·#115·#118, 2026-12-28 apply까지 마침. 후속 조정은 #232·#233) |
| OBS-02 | 접근 로그·대시보드 | OBS | 하루이틀 | OBS-01, CDN-02 | 없음 | Phase 3 | 아니오 | 종료(#217, 배포 3개가 Free 플랜이라 접근 로그 대상 없음. 대시보드는 obs 그룹에 반영) |
| NET-01 | network 그룹 import | NET | 2~3주 | STA-07 | Network ACL 관리 방식 | Phase 2 1차 | 예 | 완료(#49·#88, 2026-10-27 apply. import 32건, 다시 plan No changes) |
| IAM-01 | 관리자 콘솔 배포 Role 신설 + 재조사 | IAM | 한 주 | STA-07 | 없음 | Phase 2 1차 | 예 | 완료(#50, 2026-10-13 관리자 콘솔 배포 롤·정책 신설, IAM 재조사 반영) |
| IAM-02 | IAM 롤·정책 그룹 import | IAM | 한 주 | IAM-01 | 없음 | Phase 2 1차 | 예 | 완료(#51·#69, 2026-10-19 apply. import 23건, 다시 plan No changes) |
| IAM-03 | SSM 파라미터 그룹 import + P7 | IAM | 한 주 | IAM-01 | 앱 시크릿 SecureString 범위 | Phase 2 1차 | 예 | 완료(#52·#72, 2026-10-19 apply. import 12건, 다시 plan No changes. P7 테스트는 STA-08) |
| IAM-04 | 앱 시크릿 잔여 항목 결정·적용 | IAM | 하루이틀 | IAM-03 | 앱 시크릿 SecureString 범위 | Phase 2 1차 | 예 | 완료(#53, 2026-10-14 잔여 2개 현행 유지 확정, 후속 backend#219) |
| STO-01 | storage 그룹 import | STO | 한 주 | STA-07 | 관리 대상 버킷·레코드 | Phase 2 1차 | 예 | 완료(#94, 2026-11-15 apply. import 19건, 다시 plan No changes) |
| STO-02 | 관리 대상 외 버킷 확정 | STO | 하루이틀 | STO-01 | 관리 대상 버킷·레코드 | Phase 2 1차 | 예 | 완료(#55·#85, 2026-10-23 확정. 관리 제외 6개, decisions.md "관리 제외 버킷별 사유") |
| CMP-01 | EC2·EIP 그룹 import | CMP | 2~3주 | SEA-01, IAM-02, NET-01 | EC2-A EIP 처리, EC2-B 제어 방식 | Phase 2 2차 | 예 | 완료(#56, 2026-12-28 apply) |
| CMP-02 | Target Group·ALB 그룹 import | CMP | 한 주 | CMP-01 | 없음 | Phase 2 2차 | 예 | 완료(#57, 2026-12-28 apply. ALB는 시즌에만 생성) |
| CMP-03 | EC2-B 재배포 순서 게이트 | CMP | 하루이틀 | CMP-02, DEP-02 | 없음 | Phase 2 2차 | 예 | 완료(#58). 후속: EC2-B 사전 점검 CMP-03-02(#278) |
| RDB-01 | RDS 그룹 import | RDB | 2~3주 | SEA-01, NET-01 | 없음 | Phase 2 2차 | 예 | 완료(#59·#312, 2026-12-28 apply) |
| CDN-01 | cdn 모듈 작성 | CDN | 한 주 | STO-01 | 없음(admin 포함 여부 해소) | Phase 2 2차 | 예 | 완료(#60) |
| CDN-02 | CloudFront·Route53·ACM import | CDN | 2~3주 | CDN-01, STO-01(1단계), CMP-02(2단계) | WAF WebACL 관리 방식 | Phase 2 2차 | 예 | 완료(#61, 2026-12-28 apply) |
| CDN-03 | 관리자 CloudFront 보안·SPA 설정 | CDN | 한 주 | CDN-02 1단계 | WAF WebACL 관리 방식 | Phase 2 2차 | 예 | 완료(#62, 2026-12-28 apply. 관리자 SPA 함수 전환은 2026-12-29 apply, #160). 후속: 원본 보안 보완(#316) |
| DEP-01 | deploy 모듈 작성 | DEP | 하루이틀 | IAM-02(번들 버킷 output만 STO-01) | CodeDeploy 태그 방식(거의 해소) | Phase 2 2차 | 예 | 완료(#63·#81, 모듈 작성) |
| DEP-02 | CodeDeploy import | DEP | 한 주 | DEP-01 | CodeDeploy 태그 방식(거의 해소) | Phase 2 2차 | 예 | 완료(#64·#82, 2026-10-23 apply. import 2건, 다시 plan No changes) |
| SEA-01 | 시즌 변수 모델 최소 구현 | SEA | 한 주 | STA-04 | 없음 | Phase 2 준비 | 예 | 완료(#34) |
| SEA-02 | 시즌 시작(on) 순서 제어 + P4 | SEA | 한 주 | CMP-02, CDN-02, STA-09, STA-11 | 없음 | Phase 4 | 아니오 | 완료(#212). 실제 전환 확인은 리허설(#130)에서 함 |
| SEA-03 | 시즌 종료(off) 2단계 apply + P5 | SEA | 한 주 | SEA-02 | 없음 | Phase 4 | 아니오 | 진행 중(#214, PR #225) |
| SEA-04 | 시즌 상태 매핑 테스트 P3 | SEA | 하루이틀 | SEA-01 | 없음 | Phase 4 | 아니오 | 완료(#216) |
| OPS-01 | 12월 시즌 동결 시행 | OPS | 하루이틀 | STA-09 | 없음 | 운영(12월 동결) | 아니오 | 완료(2026-12-28 동결 종료) |
| OPS-02 | 시즌 종료 후 plan 재확인 | OPS | 하루이틀 | OPS-01 | 없음 | 운영(시즌 직후 검증) | 아니오 | 완료(2026-12-28 전체 plan No changes, `docs/records/import-log.md`에 기록) |
| OPS-03 | 2027-01 앱 릴리스 월 동결 절차 | OPS | 한 주 | OPS-02 | 없음 | 운영(2027-01) | 아니오 | 대기 |
| OPS-04 | on 리허설 증적 | OPS | 한 주 | STA-13, SEA-02 | 없음 | Phase 5 | 아니오 | 대기 |
| OPS-05 | off 2단계 리허설 증적 | OPS | 한 주 | OPS-04, SEA-03 | 없음 | Phase 5 | 아니오 | 대기 |
| OPS-06 | backend·frontend 배포 계약 검증 | OPS | 하루이틀 | STA-10 | 없음 | Phase 5 | 아니오 | 대기 |
| OPS-07 | 최종 인수 판정 | OPS | 한 주 | OPS-04~06, OPS-08, OPS-09, DOC-08~12 | 없음 | Phase 5 | 아니오 | 대기 |
| OPS-08 | 구 스크립트 deprecated 안내 | OPS | 하루이틀 | DOC-09 | 없음 | Phase 5 | 아니오 | 대기 |
| OPS-09 | 런북 인수 테스트 P10 | OPS | 한 주 | OPS-04, OPS-05 | 없음 | Phase 5 | 아니오 | 대기 |
| OPS-10 | 운영 런북 보강 | OPS | 한 주 | DOC-09 | 없음 | Phase 5 | 아니오 | 대기 |


---

## 결정·확인 필요 사항

결정 대기 항목과 팀 확인이 필요한 사항은 `docs/records/decisions.md`(결정·확인 필요 레지스터)에서 관리합니다. 티켓 목록의 "차단 결정" 칸은 레지스터 항목 이름과 같습니다.