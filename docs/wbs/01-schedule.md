# Phase 일정

| 기준일 | 근거 | 성격 |
| --- | --- | --- |
| 2026-09-26 | `docs/wbs/00-wbs.md`(WBS), `docs/records/decisions.md`(결정·확인 필요 레지스터) | Phase별 일정과 티켓 순서. 날짜는 팀 확인 전까지 기준선, 담당자는 노션에서 배정 |

> 팀원에게 일을 나눌 때 보는 페이지. 티켓 상세는 각 명세서(`docs/wbs/1x~5x-*.md`), 티켓 전체 목록은 WBS에 있습니다.

---

## Phase별 일정

> 팀원에게는 Phase 단위로 일을 나눕니다. Phase 번호는 이전 계획서(Phase 0~5)를 따르되 3·4 순서만 바꿨습니다.
> 이전 계획서와 달라진 점: ① PR 검사·안전 게이트는 팀원 PR을 받기 전에 필요해 Phase 2 준비로 앞당겼습니다 ② Phase 3·4 순서를 바꿨습니다. 시즌 전환을 운영 환경에 apply하려면 승인 후 apply가 먼저 있어야 하므로 Phase 3 = 인프라 CI/CD, Phase 4 = 시즌 전환 코드화 ③ 시즌 변수 최소 구현(SEA-01)은 Phase 2 준비로(2026-09-27 변경, 이전 Phase 2 2차), 구 스크립트 정리(OPS-08)는 Phase 5로 옮겼습니다 ④ Phase 2 1차 시작 시 8개 파트를 동시에 배정·착수하고, 1차·2차는 머지·apply 순서 묶음으로 씁니다(2026-09-27).

| Phase | 기간 | 담당 | 목표 | 티켓 | 완료 기준 |
| --- | --- | --- | --- | --- | --- |
| Phase 0 사전 조사 | 완료(2026-09-26) | 인프라 리드 | 운영 자원 조사, 결정 항목 정리 | 없음(PR #10) | 조사 기록 3종 머지 |
| Phase 1 저장소·state 기반 | 완료(2026-09-27) | 인프라 리드 | 문서 정리, 저장소 구조, state 저장소 | DOC-01~07, STA-01~04 | PR #9·#10·#12 머지, CI Terraform 1.11 이상, bootstrap apply 성공, envs/prod 초기화와 잠금 확인 |
| Phase 2 준비 | ~2026-10-25 [추정] | 인프라 리드 | 팀원 PR을 받기 전 PR 검사·안전 게이트 구축, 시즌 변수 최소 구현 | STA-05, STA-06, STA-07, SEA-01 | 샘플 PR에 plan 코멘트 자동 게시, 교체·삭제 plan 차단 확인, 잘못된 시즌 변수 조합에서 plan 오류 |
| Phase 2 1차 (위험 낮은 그룹) | ~2026-11-08 [추정] | 팀원(파트별, 8개 파트 동시 배정) | 1차 시작 시 8개 파트 전부 착수. 경보 신규 생성, 네트워크·IAM·SSM·스토리지 import 머지 | OBS-01, NET-01, IAM-01~04, STO-01~02 | 그룹별 plan "No changes", 삭제·교체 0건, import 기록 갱신, RDS 메모리 경보 수신 |
| Phase 2 2차 (보호 자원 그룹) | apply 완료(2026-12-28). 남은 일: CMP-03은 CMP-03-02 EC2-B 사전 점검(#278), CDN-03은 원본 보안 보완(#316). CMP-01~03, RDB-01, CDN-01~03의 import·apply: 동결 종료(운영진의 서류 평가 종료) 뒤 OPS-02 확인을 거쳐 착수. 2027-01 출결 기능 배포 주에는 멈춥니다. DEP-01·02는 완료. 동결 전에는 재조사·코드·PR까지만 진행할 수 있습니다. 관리자 페이지 경로(CDN-01, CDN-02 1단계, CDN-03)도 2026-11-24 PO 결정으로 시즌 뒤로 옮겼습니다. CDN-03-02·03은 2026-11-29까지 콘솔로 먼저 적용(decisions.md "RDB·CDN import 시즌 뒤 연기") | 팀원(파트별, 1차 시작 시 착수) | 서버·DB·CDN·배포 import 머지, 관리자 CloudFront 설정 | CMP-01~03, RDB-01, CDN-01~03, DEP-01~02 | 그룹별 plan "No changes", EC2-B 재배포 순서 확인, RDS 사전 스냅샷, 관리자 페이지 접속 확인 |
| Phase 2 마무리 | 완료(2026-12-28) | 노션에서 배정 | 그룹 간 연결 점검, 전체 일치 확인 | STA-08, STA-09 | 전체 plan "No changes" |
| 운영 구간 | 12월 시즌 ~ 2027-01 | 인프라 리드 | 12월 동결, 시즌 직후 검증, 2027-01 앱 릴리스 월 | OPS-01, OPS-02, OPS-03 | 동결 기간 apply 0건, 시즌 후 전체 plan 재확인(OPS-02-01 기준), 2027-01 출결 기능 배포 주 import·설정 변경 0건 |
| Phase 3 인프라 CI/CD | ~2027-02 중순 [추정] | 노션에서 배정 | 배포 계약 검사, 승인 후 apply, drift 감지 | STA-10~12, OBS-02 | 승인 없이 apply 불가, 주 1회 drift 감지 동작, 배포 계약 불일치 0건 |
| Phase 4 시즌 전환 코드화 | ~2027-03 말 [추정] | 노션에서 배정 | 시즌 on/off를 Terraform으로 전환(승인 후 apply 사용), 정적·통합 검증 구성 | SEA-02~04, STA-13 | 테스트 통과, 비시즌 새벽 on→off 리허설 성공 |
| Phase 5 리허설·이관 완료 | 차기 시즌 4주 전 [추정, 예: 2027-04-30] | 노션에서 배정 | 리허설 증적, 문서 완비, 구 스크립트 deprecated | DOC-08~12, OPS-04~10 | 완료 기준 8항목(→ `docs/overview/migration-plan.md` 8절) 증적, 리허설 2회 성공 |

- 12월 전 목표는 Phase 2 1차까지로 합니다. 이전 목표는 Phase 2 전체였고, 2026-11-18에 Phase 2 1차와 관리자 페이지 경로(CDN-01, CDN-02 1단계, CDN-03)까지로 줄였습니다(decisions.md "Phase 2 2차 apply 마감"). 2026-11-24 PO 결정으로 관리자 페이지 경로도 시즌 뒤로 옮기고, 시즌 전에 필요한 CDN 변경은 콘솔로 먼저 적용했습니다(decisions.md "RDB·CDN import 시즌 뒤 연기", `docs/wbs/26-cdn.md` "시즌 전 콘솔 변경").
- 2026-12 시즌의 `envs/prod` apply 금지는 2026-11-30부터 시작했습니다. OPS-01-01 기준(season-up 시작 7일 전)으로는 2026-11-24부터였으나, 2026-11-24 PO 결정으로 `envs/prod` 전체 그룹에 대해 유예했습니다. season-up을 2026-11-27에 해서 실제 apply 마감은 2026-11-26 밤이었고, 예외로 2026-11-27 12:00까지 정해진 obs 항목만 apply할 수 있게 했습니다(decisions.md "2026-12 시즌 apply 금지 유예").
- CMP·RDB를 동결 전에 import하지 않는 이유: `envs/prod`는 모든 그룹이 state 하나를 같이 씁니다. compute를 import한 뒤 `season-up.sh`로 시즌을 켜면, 시즌 중 어느 그룹의 apply든 `season.auto.tfvars`(off) 기준으로 EC2-B를 중지하고 `app` 태그를 지웁니다. 동결 전에는 비시즌 상태에서 재조사·코드·PR까지만 진행하고 apply하지 않습니다.
- 2027-01 출결 기능 배포 주에는 CodeDeploy·IAM apply와 모든 그룹의 import·설정 변경을 금지합니다(OPS-03-04). 배포 주 밖에서는 Phase 2 2차 import를 진행합니다.

---

## Phase별 티켓 순서

### Phase 1 저장소·state 기반 (인프라 리드)

1. DOC-05 PR #9·#10 리뷰·머지 (선행 없음)
2. DOC-01 새 WBS PR #12 머지 (DOC-05 이후)
3. DOC-02 결정 레지스터 통합
4. DOC-03 이슈 #13 범위 경계 정리 (DOC-02 이후)
5. DOC-04 스펙 결함 일괄 정정 (DOC-02 이후)
6. DOC-06 GitHub Milestone·이슈 생성 규칙 (DOC-05 이후). 이후 각 Phase 시작 시 사용자 승인을 받아 그 Phase의 Milestone·이슈만 생성
7. DOC-07 tasks.md에 기준 문서 안내 추가 (선행 없음)
8. STA-01 저장소 디렉터리 구조 (PR #9 머지 후 그룹별 파일만 추가)
9. STA-02 버전·provider 규칙 (STA-01 이후)
10. STA-03 state 버킷 구현 (STA-02 이후, 결정 "state 버킷·키" 필요)
11. STA-04 envs/prod backend 초기화 (STA-03 이후)

### Phase 2 준비 (팀원 PR을 받기 전)

1. STA-05 PR CI (STA-02 이후, Phase 1과 동시 진행 가능)
2. STA-06 property 테스트 실행 환경 (STA-01 이후)
3. STA-07 안전 게이트 + P1·P6 (STA-04·STA-06 이후) — Phase 2 1차 모든 그룹의 시작 조건
4. SEA-01 시즌 변수 모델 최소 구현 (STA-04 이후, STA-05~07과 동시 진행 가능) — CMP-01·RDB-01의 선행

### Phase 2 1차 (위험 낮은 그룹, 팀원)

1차 시작 시 8개 파트(OBS·NET·IAM·STO·CMP·RDB·CDN·DEP)를 동시에 배정합니다. 2차 파트는 이 기간에 재조사·모듈 초안·output 요청을 진행합니다.

0. OBS-01 경보 자원 신규 생성 (STA-01 이후, 다른 그룹과 무관)
1. NET-01 network 그룹 (STA-07 이후)
2. IAM-01 관리자 콘솔 배포 Role 신설 + 재조사 (NET-01과 동시 진행 가능)
3. IAM-02 IAM 롤·정책 그룹 (IAM-01 이후)
4. IAM-03 SSM 파라미터 그룹 (IAM-01 이후, IAM-02와 동시 진행 가능)
5. IAM-04 앱 시크릿 잔여 항목 결정·적용 (IAM-03 이후)
6. STO-01 storage 그룹 (STA-07 이후, NET·IAM과 동시 진행 가능)
7. STO-02 관리 대상 외 버킷 확정 (STO-01 이후)

### Phase 2 2차 (보호 자원 그룹, 팀원)

착수는 1차 시작 시입니다. 아래는 선행 그룹 머지 후의 plan 맞추기·PR·apply 순서입니다. 2026-11-18부터 동결 전 묶음과 동결 후 묶음으로 나눕니다(decisions.md "Phase 2 2차 apply 마감"). 2026-11-24부터 동결 전 묶음의 CDN 항목(2~4번)도 동결 후로 옮겼습니다(decisions.md "RDB·CDN import 시즌 뒤 연기").

**동결 전 묶음 (원래 apply ~2026-11-23, 2026-11-24에 CDN 항목은 동결 후로 옮김)**

- 12월 관리자 페이지 오픈에 필요한 CDN-03-02·03은 2026-11-27에 콘솔로 먼저 적용했고, 동결 종료 후 코드에 반영합니다(decisions.md "CDN-03 지연 시 대응").

1. (SEA-01은 Phase 2 준비에서 완료)
2. CDN-01 cdn 모듈 작성 (STO-01 이후). 동결 후로 옮겼습니다.
3. CDN-02 1단계 admin·www·Route53·ACM import (CDN-01 이후). 동결 후로 옮겼습니다.
4. CDN-03 관리자 CloudFront 보안·SPA 설정 (CDN-02 1단계 직후). 동결 후로 옮겼습니다. 보안 헤더 정책·SPA 오류 응답은 2026-11-27에 콘솔로 먼저 적용했고, 동결 종료 후 코드에 반영합니다(decisions.md "CDN-03 지연 시 대응").
5. DEP-01 deploy 모듈 작성, DEP-02 CodeDeploy import (완료)

**동결 후 묶음 (동결 종료 뒤 착수, 2026-12-29부터)**

- 착수 조건은 OPS-02 전체 plan 확인. `dev`에 머지됐고 아직 apply하지 않은 그룹(compute·cdn 등)의 import와 그 PR에서 승인된 추가·변경만 있고, 그 밖의 추가·변경과 모든 삭제·교체가 0건이면 통과로 봅니다(2026-12-23 변경, #61). `-target`은 쓰지 않습니다(`docs/guides/operations.md` 3절 원칙 금지). compute apply 직후 전체 plan을 다시 확인해 compute 항목이 없고 apply 전인 다른 그룹의 승인된 항목만 남았는지 봅니다. 모든 그룹을 apply한 뒤에는 "No changes"여야 합니다. 2027-01에도 진행하되 출결 기능 배포 주에는 import·설정 변경을 하지 않습니다(OPS-03-04, 2026-12-09 변경). 동결 전에는 비시즌 상태에서 재조사·코드·PR까지만 진행하고 apply하지 않습니다.
- 착수 전에 재조사를 다시 합니다. 시즌 전환으로 바뀐 값이 없는지 확인한 뒤 plan을 맞춥니다.
- 동결 전 묶음에서 옮긴 CDN-01, CDN-02 1단계, CDN-03도 이 묶음에서 합니다. import 때 시즌 전 콘솔 변경 값(`docs/wbs/26-cdn.md` "시즌 전 콘솔 변경")으로 코드를 맞춥니다.

6. CMP-01 EC2·EIP 그룹 (SEA-01·IAM-02·NET-01 이후)
7. RDB-01 RDS 그룹 (SEA-01·NET-01 이후, CMP-01과 동시 진행 가능). apply는 season-down(2026-12-20 서류 모집 마감(23:59) 직후(12-21 00:00 이후)) 뒤
8. CMP-02 Target Group·ALB 그룹 (CMP-01 이후)
9. CDN-02 2단계 api import (CMP-02 이후)
10. CMP-03 EC2-B 재배포 순서 게이트 (CMP-02·DEP-02 이후)

### Phase 2 마무리

1. STA-08 그룹 간 연결 점검 (Phase 2 2차 완료 후)
2. STA-09 최종 일치 확인 + P2 (STA-08 이후) — Phase 2 완료 조건

### 운영 구간 (2026-12 시즌 ~ 2027-01)

> 시즌 전환은 공통 지침(`docs/records/decisions.md` "모집 시즌 전환 공통 지침")을 따릅니다. 2026-12 리크루팅 적용 날짜:
> - `envs/prod` apply 금지: 2026-11-30(월)부터 시작했습니다. 실제 apply 마감은 2026-11-26 밤이었습니다(예외: 2026-11-27 12:00까지 정해진 obs 항목만). OPS-01-01 기준일 2026-11-24를 PO 결정으로 유예했습니다(decisions.md "2026-12 시즌 apply 금지 유예").
> - season-up 실행: 2026-11-27(금) 낮(28기 서류 접수 시작 2026-11-30 00:00 전, decisions.md "2026-12 season-up 시점·담당"). season-up 뒤에는 `envs/prod` apply를 하지 않습니다.
> - season-up 버퍼(기존 계획): 2026-12-01(화)~12-05(토). 둘째 주 2026-12-07(월)부터 동결합니다(변동 금지).
> - season-down: 서류 모집 마감 직후 전환합니다(2026-11-25 변경). 2026-12-20 서류 모집 마감(23:59) 직후(12-21 00:00 이후)로 확정했습니다(마감일은 decisions.md "28기 서류 모집 마감일과 배포 금지 기간", 마감 시각은 공고 등록 마감 시각(2026-12-20 23:59:59)). 동결은 운영진의 서류 평가가 끝난 뒤 풉니다(engineering-playbook `products/infra.md` "동결"). 이번 시즌 apply·import(#174 obs 포함)는 최종 발표 다음 날인 2026-12-29부터 합니다(decisions.md "Phase 2 2차 동결 후 착수 시점").

1. OPS-01 2026-12 시즌 동결 시행(2026-12-07부터)
2. OPS-02 시즌 종료 후 plan 재확인
3. OPS-03 2027-01 앱 릴리스 월 동결 절차

### Phase 3 인프라 CI/CD

1. STA-10 배포 workflow 계약 검사 + P8
2. STA-11 승인 후 apply (STA-10 이후, 결정 "apply 승인자" 필요)
3. STA-12 drift 감지 CI + P9 (STA-11 이후)
4. OBS-02 접근 로그·대시보드 (권장, 동시 진행 가능)

### Phase 4 시즌 전환 코드화 (Phase 3 이후)

1. SEA-02 시즌 시작(on) 순서 제어 + P4 (STA-11 이후)
2. SEA-03 시즌 종료(off) 2단계 apply + P5 (SEA-02 이후)
3. SEA-04 시즌 상태 매핑 테스트 P3
4. STA-13 정적·통합 검증 구성 (SEA-02·SEA-03·STA-12 완료 후)

### Phase 5 리허설·이관 완료

1. DOC-08 README
2. DOC-09 시즌 전환 런북 (DOC-08과 동시 진행 가능)
3. OPS-04 on 리허설 증적 (STA-13 이후)
4. OPS-05 off 리허설 증적 (OPS-04 이후)
5. OPS-06 backend·frontend 배포 계약 검증
6. OPS-09 런북 인수 테스트 P10 (OPS-04·05 이후)
7. DOC-10 최종 Import_Log
8. DOC-11 workflow·CI 계약 문서
9. DOC-12 결정 결과 문서
10. OPS-10 운영 런북 보강 (권장)
11. OPS-08 구 스크립트 deprecated 안내 (DOC-09 이후)
12. OPS-07 최종 인수 판정 (1~11 완료 후, 마지막 관문)
