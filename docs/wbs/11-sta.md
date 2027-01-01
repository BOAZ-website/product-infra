# STA state·CI 기반 명세서

기준일 2026-09-26 · → 전체 일정은 `docs/wbs/00-wbs.md` 참조

## 명세서 목적

- Terraform state를 안전하게 저장할 곳을 만듭니다.
- 운영 apply 전에 반드시 통과해야 하는 검사(삭제·교체 차단, 시크릿 비노출, 배포 계약 일치)를 자동화합니다.
- PR 검사, 승인 후 apply, drift 감지 CI 3종을 만듭니다.

**범위:** 저장소 구조, bootstrap, envs/prod backend, 안전 게이트, 모듈 연결, CI workflow, property 테스트 실행 환경
**범위 밖:** 각 자원 그룹 코드(→ NET·IAM·STO·CMP·RDB·CDN·DEP 명세서)

---

## STA-01 저장소 디렉터리 구조

**목적:** 설계 문서에 정한 폴더 구조를 만듭니다.

> 진행: 완료. STA-01-01은 #7(PR #9), STA-01-02는 #16(PR #17)의 민감 정보 검사로 충족했고, STA-01-03은 #23에서 완료했습니다.

| 규모 | 선행 | 차단 결정 | Phase | tasks.md | GitHub 이슈 |
| --- | --- | --- | --- | --- | --- |
| 하루이틀 | 없음 | 없음 | Phase 1 | 2.1 | #7, #23 |

| 기능 ID | 기능 | 완료 확인 방법 |
| --- | --- | --- |
| STA-01-01 | `bootstrap/`, `envs/prod/`, `modules/` 하위 8개, `docs/`, `.github/workflows/`, `scripts/`, `tests/` 생성 | `find` 결과에 폴더 모두 존재 |
| STA-01-02 | 계정 ID·리전·자원 ID를 코드에 직접 쓰지 않았는지 검사 | 저장소 전체 검색 결과에 계정 ID 패턴 없음 |
| STA-01-03 | `envs/prod`를 그룹별 파일(`network.tf`, `iam.tf` … `deploy.tf`)과 그룹별 import 파일(`imports_network.tf` … `imports_deploy.tf`)로 나누고 빈 파일을 미리 만들어 둡니다. import 블록은 root 모듈 바로 아래 파일에만 둘 수 있어 하위 폴더를 쓰지 않습니다. 공통 파일(`versions.tf`, `providers.tf`, `backend.tf`)은 STA 담당만 수정 | `envs/prod`에 그룹 파일 8개와 `imports_<그룹>.tf` 8개 존재 |

## STA-02 버전·provider 규칙

**목적:** Terraform·AWS provider 버전과 리전 설정, tflint 규칙을 고정합니다.

| 규모 | 선행 | 차단 결정 | Phase | tasks.md | GitHub 이슈 |
| --- | --- | --- | --- | --- | --- |
| 하루이틀 | STA-01 | 없음(DOC-04에서 버전 정정) | Phase 1 | 2.2 | #24 |

| 기능 ID | 기능 | 완료 확인 방법 |
| --- | --- | --- |
| STA-02-01 | Terraform `>= 1.11.0, < 2.0.0`, AWS provider 버전 범위 지정 | `versions.tf`에 값 존재, `terraform version` 결과가 범위 안 |
| STA-02-02 | 기본 서울 리전 provider와 CloudFront 인증서 조회용 us-east-1 provider 구성. envs/prod는 `default_tags` 없이 둡니다(적용은 STA-09 뒤 태그 전용 PR), bootstrap은 처음부터 적용 | `providers.tf`에 두 provider 블록 존재 |
| STA-02-03 | `.terraform.lock.hcl` 생성·커밋 | `terraform providers lock` 실행 후 파일이 git에 추가됩니다 |
| STA-02-04 | `.tflint.hcl` 작성: AWS 규칙 묶음 사용, `terraform_documented_variables`·`terraform_documented_outputs` 켜기(모든 variable·output에 `description` 필수). CI의 `tflint_version: latest`를 고정 버전으로 교체 | `description` 없는 variable을 넣으면 tflint 실패, `ci.yml`에 `latest` 없음 |

> 진행: 완료(#24). Terraform `>= 1.11.0`, AWS provider 6.x(잠금 6.66.0), 잠금 파일은 root마다(envs/prod, bootstrap) linux_amd64·darwin_arm64·darwin_amd64 체크섬을 포함합니다. tflint 0.64.0·aws 규칙 0.49.0, CI에서 플러그인 설치 실패를 무시하지 않도록 수정했습니다.

## STA-03 state 버킷 구현

**목적:** state를 저장할 전용 S3 버킷을 보호 설정과 함께 만듭니다.

| 규모 | 선행 | 차단 결정 | Phase | tasks.md | GitHub 이슈 |
| --- | --- | --- | --- | --- | --- |
| 한 주 | STA-02 | state 버킷·키 | Phase 1 | 3.1 | 없음 |

| 기능 ID | 기능 | 완료 확인 방법 |
| --- | --- | --- |
| STA-03-01 | 버전 관리·암호화·퍼블릭 액세스 차단 적용 | `aws s3api get-bucket-versioning`·`get-bucket-encryption`·`get-public-access-block` 결과 모두 활성 |
| STA-03-02 | 버킷과 보호 설정 전부에 `prevent_destroy` 적용 | 삭제하는 plan을 만들면 오류로 차단됩니다 |
| STA-03-03 | DynamoDB 잠금 테이블을 만들지 않습니다(S3 자체 잠금 사용) | 코드 검색에서 `dynamodb_table` 없음 |

> 진행: 완료(#25). 2026-09-27 bootstrap apply(추가 7, 변경·삭제 0). SSE-S3(AES256), `BucketOwnerEnforced`, TLS 강제 정책, lifecycle 3개를 추가했습니다. provider에 `allowed_account_ids` 계정 가드를 뒀습니다. bootstrap state는 같은 버킷 `bootstrap/terraform.tfstate`로 이전했습니다. 버킷 이름은 `docs/records/inventory.md`에 있습니다.

## STA-04 envs/prod backend 초기화

**목적:** 운영 환경 코드가 STA-03 버킷에 state를 저장하도록 연결합니다.

| 규모 | 선행 | 차단 결정 | Phase | tasks.md | GitHub 이슈 |
| --- | --- | --- | --- | --- | --- |
| 하루이틀 | STA-03 | state 버킷·키 | Phase 1 | 3.2 | 없음 |

| 기능 ID | 기능 | 완료 확인 방법 |
| --- | --- | --- |
| STA-04-01 | backend 설정에 `use_lockfile = true`만 사용 | `backend.tf`에 해당 값 존재, `dynamodb_table` 없음 |
| STA-04-02 | bootstrap 완료 전에는 envs/prod 초기화가 실패하도록 합니다 | bootstrap 전 `terraform init` 실행 시 명확한 오류 |

> 진행: 완료(#26). 2026-09-27 init 성공·plan "No changes". backend 설정 없이 init, 버킷 없이 init 모두 오류로 실패하는 것을 확인했습니다. 승인 대기 중인 apply가 잠금을 잡은 상태에서 동시 plan이 차단되는 것을 확인했습니다. provider 두 개와 backend에 `allowed_account_ids` 계정 가드를 뒀고, 다른 계정 자격 증명은 plan 단계에서 실패합니다. 팀원용 로컬 준비·force-unlock 절차는 `docs/guides/import-procedure.md` 0절·2절

## STA-05 PR CI(fmt·validate·plan)

**목적:** PR마다 형식·문법 검사와 plan을 자동 실행하고 결과를 PR에 남깁니다.

> 진행: 완료(#31). 2026-10-02 bootstrap apply·secret 3개 등록, 샘플 PR #45에서 plan 코멘트·`Apply Ready`를 확인했습니다.
> - `ci.yml`에 plan 작업(`Terraform Plan (envs/prod)`)과 집계 작업(`Apply Ready`)을 추가했습니다. Apply Ready는 민감 정보·gitleaks·fmt·validate·tflint·plan이 모두 성공해야 초록입니다(STA-05-02).
> - plan 역할: `bootstrap/ci_plan_role.tf`. 기존 GitHub OIDC provider를 참조하고(IAM 그룹에서 import 완료), 이 저장소 `pull_request` 토큰만 허용합니다. ReadOnlyAccess + state 조회·`.tflock` 쓰기를 주고, S3 객체(state 제외)·복호화·시크릿·로그 읽기를 명시적으로 거부합니다.
> - 공개 저장소라 plan 원문·plan JSON은 출력·업로드하지 않습니다. `scripts/plan_summary.py`가 개수와 자원 주소만 요약하고 오류 로그는 식별자를 가립니다(검사: `tests/static/test_plan_summary.py`).
> - 모든 workflow의 `uses:`를 커밋 SHA로 고정했습니다. `pull_request_target`은 PR 코드를 받거나 실행하는 workflow(plan 포함)에서 쓰지 않습니다. 기존 제목·base 검사·자동 라벨 workflow는 코드를 checkout하지 않는 github-script만 실행해 유지합니다.
> - 운영 반영 완료(2026-10-02): bootstrap apply(plan 역할·정책 생성 3건, 기존 자원 변경 0), 저장소 secret 3개(`AWS_PLAN_ROLE_ARN`, `TF_STATE_BUCKET`, `AWS_ACCOUNT_ID`) 등록, 샘플 PR #45에서 OIDC plan·"No changes" 코멘트·안전 게이트 통과·`Apply Ready` 성공을 확인했습니다.
> - `Apply Ready`는 모든 PR에서 실행하고 skip하지 않습니다. job이 `if:`로 skip되면 GitHub가 필수 검사를 Success로 처리하기 때문입니다. plan이 돌지 않은 PR(포크 PR, secret 미구성)은 실패로 판정합니다.
> - `dev` 브랜치 보호 적용 완료: PR 필수, 승인 1명, 필수 검사 `Apply Ready`. 2026-11-29에 룰셋으로 옮겼습니다(decisions.md "룰셋 분리(리뷰·plan 게이트)". CodeRabbit은 리뷰 한도 때문에 필수로 걸지 않습니다).
> - plan 역할은 `kms:Decrypt`를 거부합니다. 설계상 앱 시크릿(SecureString)은 값 관리 대상이 아니고(requirements.md Secret_Parameter, design.md "값 소유 resource로 만들지 않는다"), IAM-03이 import하는 `/boaz/infra/*` 12개는 String이라 복호화가 필요 없습니다. 앱 시크릿을 `aws_ssm_parameter`로 import하면 plan이 권한 오류로 실패하고 안전 게이트(G2)도 막습니다. 존재·타입 확인 방법은 `docs/wbs/22-iam.md` IAM-03을 참고합니다.

| 규모 | 선행 | 차단 결정 | Phase | tasks.md | GitHub 이슈 |
| --- | --- | --- | --- | --- | --- |
| 한 주 | STA-02 | 없음(브랜치 전략 해소: dev → main) | Phase 2 준비 | 7.4 | #31 |

| 기능 ID | 기능 | 완료 확인 방법 |
| --- | --- | --- |
| STA-05-01 | `terraform fmt -check`, `validate`, plan 실행 후 결과를 PR 코멘트로 게시 | 샘플 PR에 자동 코멘트 확인 |
| STA-05-02 | 세 검사가 모두 성공해야 apply 대상으로 표시 | 검사 하나를 일부러 실패시키면 표시되지 않습니다 |
| STA-05-03 | GitHub OIDC 인증 사용, 장기 액세스 키는 사용하지 않습니다 | workflow에 `id-token: write` 존재, 저장소 시크릿에 액세스 키 없음 |
| STA-05-04 | PR 코드를 받거나 실행하는 workflow에서 `pull_request_target` 트리거를 쓰지 않습니다(2026-12-25 PM 결정으로 범위 한정, engineering-playbook 결정 기록 0035). checkout은 `persist-credentials: false`. 외부 액션은 커밋 SHA로, 설치 도구는 버전으로 고정(`latest` 금지) | PR 코드를 받거나 실행하는 workflow에 `pull_request_target` 없음, `latest` 없음, `uses:`가 SHA로 고정 |

## STA-06 property 테스트 실행 환경

**목적:** 설계 문서의 검증 속성(P1~P10) 테스트를 돌릴 Python 환경을 만듭니다.

| 규모 | 선행 | 차단 결정 | Phase | tasks.md | GitHub 이슈 |
| --- | --- | --- | --- | --- | --- |
| 한 주 | STA-01 | 없음 | Phase 2 준비 | 신규 | #32 |

| 기능 ID | 기능 | 완료 확인 방법 |
| --- | --- | --- |
| STA-06-01 | hypothesis 라이브러리 설치, 테스트당 100회 이상 실행 설정 | `pytest tests/property/` 실행 성공 |

> 진행: 완료(#32). `tests/requirements.in`(pytest·hypothesis 고정) → 해시 잠금 `tests/requirements.txt`, pytest 설정 `pyproject.toml`(testpaths `tests/static`·`tests/property`), hypothesis 프로필 `tests/property/conftest.py`(기본 `ci` 100회·derandomize, `thorough` 1000회). 환경 자체 검사 `tests/property/test_harness.py`. CI `Python Tests` 작업이 실행하고 `Apply Ready` 조건에 포함. 결정 "property 테스트 범위"는 대기 상태라 권장안(판정 로직은 고정 입력 테스트, hypothesis는 P1·P6)으로 선행 구현했습니다.

## STA-07 안전 게이트 + P1·P6

**목적:** import를 시작하기 전에 삭제·교체·시크릿 노출을 막는 검사를 만듭니다. Phase 2 1차 모든 그룹의 시작 조건입니다.

| 규모 | 선행 | 차단 결정 | Phase | tasks.md | GitHub 이슈 |
| --- | --- | --- | --- | --- | --- |
| 2~3주 | STA-04, STA-06 | 없음 | Phase 2 준비 | 5.3, 8.1, 8.3 | #33 |

| 기능 ID | 기능 | 완료 확인 방법 |
| --- | --- | --- |
| STA-07-01 | plan 결과(JSON)에서 보호 자원(RDS·EC2·EIP와 연결·CloudFront·Route53 레코드·S3)의 삭제·교체가 나오면 차단 | 보호 자원마다(EIP 포함) 일부러 교체·삭제를 일으키는 변경에서 검사 실패 |
| STA-07-02 | RDS 비밀번호 변경이나 시크릿 실제 값이 plan에 나오면 차단 | 시크릿 테스트 값으로 실행 시 원문이 출력에 없음 |
| STA-07-03 | 보안 그룹 규칙의 과도한 변경만 골라서 차단(다른 자원 변경은 통과) | 보안 그룹 규칙만 바꾼 plan은 차단, 그 외는 통과 |
| STA-07-04 | P1 테스트: 보호 자원은 교체되지 않습니다 | `pytest -k P1` 통과 |
| STA-07-05 | P6 테스트: 시크릿 값이 출력되지 않습니다 | `pytest -k P6` 통과 |

> 진행: 완료(#33). 샘플 PR #45의 실제 CI plan에서 게이트가 돌아 통과("No changes")하는 것을 확인했습니다. 차단 경로: G3·G4는 2026-12-13 실제 CI plan에서 차단, `Apply Ready` 실패, PR 코멘트의 차단 사유 표시를 확인했습니다(이슈 #195, 확인용 draft PR #196은 머지 없이 닫았습니다). 이때 찾은 CI 셸 종료 코드 처리 문제는 PR #198에서 고쳤습니다. G1·G2는 고정 입력·property 테스트와 로컬 `terraform show -json` 결과로만 확인했습니다. G1은 `prevent_destroy`가 있는 자원이면 plan 단계에서 먼저 오류가 나 게이트까지 오지 않습니다(`prevent_destroy`를 함께 지우는 경로는 실제 plan으로 확인하지 않았습니다).
> - `scripts/plan_gate.py`: plan JSON을 검사합니다. G1 보호 자원(`aws_db_instance`·`aws_instance`·`aws_eip`·`aws_eip_association`·`aws_cloudfront_distribution`·`aws_route53_record`·`aws_route53_zone`·`aws_s3_bucket`) 삭제·교체, G2 RDS 비밀번호 설정·변경·SecureString/Secrets Manager 값을 state에 저장하는 설정·sensitive output, G3 `0.0.0.0/0`·`::/0`에 80·443 외 포트를 여는 inbound 규칙 추가·변경. import-only(no-op)와 그 외 변경은 통과합니다. 출력에는 규칙·주소(마스킹)·사유만 남깁니다.
> - CI plan 작업에서 요약 뒤에 실행하고, 차단이면 plan 작업 실패 → `Apply Ready` 실패. PR 코멘트 제목이 "안전 게이트 차단"으로 바뀝니다.
> - 테스트: 고정 입력 `tests/static/test_plan_gate.py`(보호 자원 8종 × 삭제·교체 2순서, 통과 사례 포함), property `tests/property/test_design_invariants.py`의 P1·P6(각 100회). 규칙을 일부러 빼거나 약하게 바꾸면 테스트가 실패하는 것을 확인했습니다.
> - 2026-10-03 G4 추가: Phase 2 동안 보호 자원 밖 자원의 삭제·교체도 차단합니다(removed 블록의 forget은 통과). 관리자 로컬 apply 직전에도 같은 게이트 실행을 필수로 합니다(decisions.md "Phase 2 게이트 범위", import-procedure.md 2절). 테스트: 고정 입력 G4 사례, P1을 "게이트 통과 = 어떤 자원에도 delete 없음"으로 확장했습니다.
> - 승인된 예외(예: 보안 그룹 규칙 변경 승인)로 게이트를 넘기는 방법은 없습니다. 필요하면 STA-11(승인 후 apply)에서 GitHub Environment 승인과 함께 설계합니다.

## STA-08 그룹 간 연결 점검

**목적:** 그룹별 파일로 나눠 작성된 모듈이 서로 output으로 올바르게 연결됐는지 점검합니다. 각 그룹이 자기 파일에서 연결하므로 이 티켓은 점검과 누락 보완만 합니다.

| 규모 | 선행 | 차단 결정 | Phase | tasks.md | GitHub 이슈 |
| --- | --- | --- | --- | --- | --- |
| 하루이틀 | CMP-03, RDB-01, CDN-03, DEP-02 | 없음 | Phase 2 마무리 | 5.2 | 없음 |

| 기능 ID | 기능 | 완료 확인 방법 |
| --- | --- | --- |
| STA-08-01 | 그룹 간 참조가 network → iam·params·storage·compute·database → cdn·deploy 방향으로만 이어지고 순환이 없는지 확인 | `terraform graph`에 순환 없음, `terraform validate` 통과 |
| STA-08-02 | ALB 주소·EC2-A origin·서브넷 ID 등을 손으로 입력하지 않고 다른 그룹 output에서 받아 씁니다 | 코드에 직접 적은 DNS·ID 문자열 없음 |

## STA-09 최종 일치 확인 + P2

**목적:** 모든 그룹의 plan이 "No changes"인지 확인하는 절차를 만듭니다. Phase 2 완료 조건입니다.

| 규모 | 선행 | 차단 결정 | Phase | tasks.md | GitHub 이슈 |
| --- | --- | --- | --- | --- | --- |
| 한 주 | STA-08 | 없음 | Phase 2 마무리 | 6.9, 8.6 | 없음 |

| 기능 ID | 기능 | 완료 확인 방법 |
| --- | --- | --- |
| STA-09-01 | 그룹별 plan이 "No changes"이거나 승인된 신규 자원만 있을 때만 통과 | `terraform show -json`의 `resource_changes`가 비었거나 승인 목록과 일치 |
| STA-09-02 | P2 검사: import 결과가 조사 내용과 일치 | `pytest tests/integration/test_import_convergence.py` 통과 |

## STA-10 배포 workflow 계약 검사 + P8

**목적:** 기존 backend·frontend 배포 workflow가 쓰는 이름·ARN이 Terraform output과 같은지 검사합니다.

| 규모 | 선행 | 차단 결정 | Phase | tasks.md | GitHub 이슈 |
| --- | --- | --- | --- | --- | --- |
| 하루이틀 | STA-08, DEP-02 | 없음 | Phase 3 | 7.3, 8.5 | #211 |

| 기능 ID | 기능 | 완료 확인 방법 |
| --- | --- | --- |
| STA-10-01 | backend `cd.yml`, frontend 배포 workflow의 참조 값과 output 비교. 비교 대상은 이름·ARN만(#13 R3 배포 방식 변경과 충돌 방지) | 검사 스크립트 결과 불일치 0건 |
| STA-10-02 | P8 테스트: 값 하나라도 다르면 실패 | 값을 일부러 바꾸면 테스트 실패 |

## STA-11 승인 후 apply

**목적:** `main` 머지 뒤 승인자가 승인해야 apply가 실행되도록 합니다.

| 규모 | 선행 | 차단 결정 | Phase | tasks.md | GitHub 이슈 |
| --- | --- | --- | --- | --- | --- |
| 한 주 | STA-10 | 없음(2026-12-29 확정) | Phase 3 | 7.5 | #213 |

| 기능 ID | 기능 | 완료 확인 방법 |
| --- | --- | --- |
| STA-11-01 | GitHub Environment 승인 전에는 apply를 실행하지 않습니다 | 승인 없이 workflow를 실행하면 apply 작업이 대기 상태로 멈춥니다 |
| STA-11-02 | plan용 읽기 롤과 apply용 쓰기 롤 분리 | 두 workflow가 서로 다른 롤을 사용(실제 ARN은 비공개 변수) |
| STA-11-03 | 롤 신뢰 조건(OIDC `sub`)을 이 저장소의 `production` environment 하나로 정확히 고정(와일드카드 금지, decisions.md "배포 롤 신뢰 조건 공통 규칙"). apply 기준 브랜치는 `main`(`scripts/apply-group.sh`) | 다른 브랜치·PR에서 apply 롤을 요청하면 거부됩니다 |

- 자동 시작(#387): `main`에 인프라 코드(`envs/prod`, `modules`, `scripts`, `apply.yml`) 변경이 머지되면 workflow가 시작됩니다. 머지가 운영 변경의 시작입니다.
  - 저장소 변수 `APPLY_AUTO_START`가 `true`일 때만 동작합니다. 첫 수동 apply가 성공한 뒤(#373) 저장소 관리자가 `gh variable set APPLY_AUTO_START --body true`로 켭니다. 끌 때는 `false`로 바꿉니다.
  - 전체 plan에서 바뀌는 그룹을 모두 찾아 한 plan으로 만들고 승인을 기다립니다. 그룹 사이의 순서는 Terraform이 정합니다.
  - 바뀌는 것이 없으면 승인 요청 없이 끝납니다.
  - 관리자가 직접 적용하는 그룹의 변경, ALB·listener 변경, 새 버킷·CloudFront 자원 생성, 인스턴스 타입·보안 그룹 연결 변경이 하나라도 있으면 승인 전에 실패하고 실행 요약에 "관리자 적용 필요"와 자원 주소를 표시합니다. 관리자가 최신 `main`에서 `scripts/apply-group.sh <그룹>`으로 그 변경을 적용한 뒤(`compute`·`database`·`cdn`은 `ALLOW_FROZEN_GROUP=1`을 붙이고, 동결 기간이면 `operations.md` 3절 승인이 필요합니다) 실행을 전체 다시 실행(Re-run all jobs)합니다. 그사이 인프라 PR이 더 머지됐으면 이전 실행은 승인해도 실패하므로 최신 `main`의 실행을 다시 실행합니다.
  - 동결 기간에는 자동 실행이 실패합니다. `compute`와 `cdn`도 자동 실행에서는 `APPLY_FREEZE_PERIOD`로만 막습니다. 승인받은 긴급 수정은 `freeze_approval`을 넣어 수동으로 실행합니다.
  - obs Lambda 2개의 환경 변수는 plan 역할이 읽지 못해 항상 차이로 나오므로 자동 실행이 제외하고 실행 요약에 주소를 표시합니다. 이 환경 변수를 바꾼 PR은 관리자가 로컬에서 적용합니다.
- 수동 실행: Actions의 `CD - Terraform Apply (Approved)`를 `main`에서 실행하고 그룹과 사유(PR 번호 포함)를 넣습니다. `compute`와 `cdn`은 평시에도 `allow_frozen_group`을 켜고, 동결 기간에는 `freeze_approval`도 넣습니다. 자동 시작을 켜기 전, 거절·실패 뒤 재시도, 동결 중 긴급 수정에 씁니다.
- 승인: `2nd-PMO` 팀원이 실행 요약의 plan을 보고 승인합니다. 실행을 시작한 사람(자동 실행은 머지한 사람)은 승인할 수 없습니다.
  - 실행 요약에는 `LAST_APPLIED_SHA` 뒤에 머지된 인프라 PR 링크가 나옵니다. 모르는 PR이나 변경이 있으면 거절합니다.
  - 승인을 기다리는 동안 인프라 코드가 더 머지되면 새 실행이 따로 시작됩니다. 이전 실행은 거절하고 새 실행을 승인합니다. 이전 실행을 승인해도 적용 전에 실패합니다. 문서만 머지된 경우에는 그대로 승인할 수 있습니다.
  - 승인자는 요약에 나온 PR의 코드 변경과 실행 요약의 자원·속성을 대조하고 PR에 없는 변경이 있으면 거부합니다. 요약에는 속성 이름만 나오고 값은 나오지 않기 때문입니다. 예를 들어 CloudFront 원본 주소가 바뀌어도 `origin`으로만 표시되며 `plan_gate.py`도 이를 막지 못합니다.
  - 지원서 버킷 설정, WAF 로그 버킷의 공개 차단, #351의 출결 버킷 설정 변경은 workflow가 걸러내지 못합니다. plan에 있으면 거절하고 관리자가 적용합니다. 승인하면 권한이 부족해 중간에 실패합니다.
- 대상 그룹: `network`, `params`, `storage`, `compute`, `cdn`, `deploy`입니다. `iam`, `obs`, `database` 그룹과 일부 변경(인스턴스 타입, 보안 그룹 연결, 지원서 버킷 설정, WAF 로그 버킷의 공개 차단, #351의 출결 버킷 설정 변경, 새 버킷 생성, #352의 이미지 배포 같은 새 CloudFront 배포 생성 등)은 관리자가 `scripts/apply-group.sh`로 apply합니다(이유: decisions.md "Terraform 실행 세션의 SSM 복호화 거부"). state 맞추기(`plan -refresh-only` 결과 apply)도 관리자가 로컬에서 합니다(`operations.md` 4절).
- 쓰기 권한: `bootstrap/ci_apply_write.tf`에 적은 자원의 수정만 허용하고 삭제는 허용하지 않습니다. 새 자원을 추가하는 PR은 이 파일도 함께 고칩니다.
- 처음 켤 때(관리자): `bootstrap` apply → environment secret `AWS_APPLY_ROLE_ARN` 등록 → 저장소 변수 `APPLY_FREEZE_PERIOD` 설정(동결 기간이 없으면 `none`) → `production` environment 배포 브랜치를 `main`으로 변경 순서로 진행합니다.
- 동결 변수: `APPLY_FREEZE_PERIOD`는 평시에 `none`입니다. 동결 시작 전에 `YYYY-MM-DD..YYYY-MM-DD`(KST, 양 끝 포함)로 바꾸고 기간이 바뀌거나 동결이 끝나면 다시 갱신합니다. 갱신하지 않으면 검사가 그대로 통과합니다.
  - 바꾸는 사람은 저장소 관리자이고 명령은 `gh variable set APPLY_FREEZE_PERIOD --body <값>`입니다.
  - 값을 바꾸면 승인 대기 중인 실행은 거부하고 새로 실행합니다. 이미 시작한 실행에는 바뀐 값이 반영되지 않을 수 있습니다.
- 실패 처리: apply 실행 중에는 workflow를 취소하지 않습니다. 새로 머지해도 적용 중인 실행은 취소되지 않습니다.
  - 적용 중에 시작된 다른 실행은 state 잠금을 5분까지 기다리다 실패할 수 있습니다. 적용이 끝난 뒤 다시 실행합니다.
  - 실행 결과에 "적용하는 동안 main에 인프라 변경이 머지됐거나 확인하지 못함" 경고가 나오면(실패한 실행 포함) 최신 `main`의 실행을 다시 실행해 남은 변경을 확인합니다.
  - 적용하지 않기로 한 변경은 `main`에서 되돌리는 PR을 올립니다. 새 실행이나 관리자 apply로 적용할 변경은 되돌리지 않습니다. 되돌리지도 적용하지도 않으면 다음 실행의 plan에 함께 나옵니다.
  - 실패하면 새로 실행하기 전에 state 잠금과 실제 자원 상태를 확인하고 `operations.md` 5절(잠금 해제)·6절(state 복구)을 따릅니다.
  - state 저장에 실패하면 Terraform이 만드는 `errored.tfstate`는 러너와 함께 사라지므로 state와 실제 자원이 다를 수 있습니다.
- 거부 확인: 설정을 마친 뒤 `main`이 아닌 브랜치에서 workflow를 실행해 `precheck`가 실패하는지 봅니다. 롤의 `sub`는 정적 테스트(`tests/static/test_apply_workflow.py`)가 검사합니다.
  - `precheck` 실패만으로는 environment 제한이 확인되지 않습니다. 아래 두 가지를 추가로 확인합니다.
    1. `gh api repos/BOAZ-website/product-infra/environments/production/deployment-branch-policies` 결과에 `main`만 있는지 봅니다.
    2. 시험용 브랜치와 PR에서 `environment: production`만 지정하고 AWS를 호출하지 않는 시험용 job을 실행해 승인 대기로 가지 않고 배포가 거부되는지 봅니다. 확인 뒤 시험용 PR을 닫고 브랜치를 지웁니다.

## STA-12 drift 감지 CI + P9

**목적:** 주 1회와 시즌 전후에 고정 커밋 기준 refresh-only plan을 읽기 전용으로 돌려 실제 자원과 state가 달라졌는지 알립니다.

> 진행: 완료했습니다(#215, PR #221). `drift.yml`이 주 1회(월요일 09:00 KST)와 수동 실행으로 refresh-only plan을 돌립니다.

| 규모 | 선행 | 차단 결정 | Phase | tasks.md | GitHub 이슈 |
| --- | --- | --- | --- | --- | --- |
| 하루이틀 | STA-11 | 없음 | Phase 3 | 7.6, 8.9 | #215 |

| 기능 ID | 기능 | 완료 확인 방법 |
| --- | --- | --- |
| STA-12-01 | 주 1회와 시즌 시작 전·종료 후 각 1회, 마지막 apply 커밋 기준 읽기 전용 refresh-only plan 실행(`-detailed-exitcode`, 2 = 차이 있음. 근거: PM 결정 2026-11-29, `docs/guides/operations.md` 4절) | workflow 예약 설정과 실행 이력 확인. 마지막 apply 커밋으로 실행, `plan -refresh-only -detailed-exitcode` 사용, 종료 코드 2를 drift로 판정해 이슈 생성함을 확인(자원 변화가 없거나 알려진 차이만 있는 경우는 제외, `docs/guides/operations.md` 4절) |
| STA-12-02 | P9 검사: 장기 액세스 키 0건, OIDC 권한 설정 | `pytest tests/static/test_ci_security.py` 통과 |

## STA-13 정적·통합 검증 구성

**목적:** 형식·문법·잠금 파일·직접 입력된 ID 검사를 CI 한 곳에 모읍니다.

> 진행: 완료했습니다(#218). fmt·validate·tflint, 잠금 파일 체크섬, 직접 입력 ID 검사가 모두 `ci.yml`에서 실행됩니다.

| 규모 | 선행 | 차단 결정 | Phase | tasks.md | GitHub 이슈 |
| --- | --- | --- | --- | --- | --- |
| 한 주 | SEA-02, SEA-03, STA-12 | 없음 | Phase 4 | 8.11 | 없음 |

| 기능 ID | 기능 | 완료 확인 방법 |
| --- | --- | --- |
| STA-13-01 | `terraform fmt -check -recursive`, `init -backend=false`, `validate`, 잠금 파일 체크섬, 직접 입력 ID 검사 구성 | CI 로그에 전체 명령 결과 존재 |

---

## 확인 필요 사항

- property 테스트 범위: 판정 로직은 고정 입력 테스트로 하고 hypothesis는 P1·P6만 적용하기로 확정했습니다(결정 레지스터 "property 테스트 범위")
- AWS provider 6.x 사용 여부: 6.x로 확정(결정 레지스터 "AWS provider 버전", #24)
- 안전 게이트 G1·G2 차단 경로의 실제 plan 확인(STA-07): G3·G4는 실제 CI plan으로 확인했습니다(#195). G1(`prevent_destroy`를 함께 지우는 경로)·G2는 실제 plan으로 확인하지 않았습니다 [확인 필요]
