# product-infra

BOAZ 프로덕트(frontend/backend)의 AWS 인프라를 **Terraform으로 관리**하는 저장소입니다. 리크루팅 시즌 트래픽 대응(EC2 증설 + ALB 구성 전환)을 포함합니다.

기존에 콘솔/스크립트로 운영되던 AWS 리소스를 Terraform으로 import 하여 코드로 관리하는 것이 목표이며, 애플리케이션 저장소(`backend`, `frontend`)와는 분리되어 인프라만 담당합니다.

## 대상 아키텍처 (요약)

```text
Route53 → CloudFront ┬─ (www / admin)  → S3
                     └─ (api)          → EC2-A  ──→ RDS   (평시)

Route53 → CloudFront ┬─ (www / admin)  → S3
                     └─ (api)          → ALB → EC2-A/EC2-B → RDS(Multi-AZ)  (리크루팅 시즌)
```

- 리전: `ap-northeast-2`
- backend: EC2 + CodeDeploy (systemd `boaz.service`)
- frontend/admin: S3 + CloudFront
- 시즌 전환: `season_capacity`(`off` / `on`: ALB·EC2-B·RDS Multi-AZ)와 `api_origin`(`ec2` / `alb`: api CloudFront origin) 두 변수로 관리합니다.

## 저장소 구조

```text
product-infra/
├── bootstrap/                # Terraform state 저장 기반 (S3 state bucket 등). 최초 1회.
├── envs/
│   └── prod/                 # 운영 환경 root. 공통 파일(versions·providers·backend) + 그룹별 파일(<그룹>.tf, imports_<그룹>.tf)
├── modules/                  # 재사용 모듈 (network, compute, database, storage, cdn, deploy, iam, params, obs)
├── docs/                     # import 근거, 시즌 전환 절차, 검증 증적
├── .github/                  # 워크플로우 및 협업 템플릿
└── .kiro/specs/              # 마이그레이션 스펙(requirements/design/tasks)
```

> 문서 지도와 역할별 읽기 순서는 `docs/README.md`를 참고하세요. 처음 참여하는 팀원은 `docs/guides/import-procedure.md`의 "처음이라면: 빠른 시작"부터 읽습니다. `.kiro/specs/`는 초기 설계 참고용입니다.

## 사전 준비

| 도구 | 버전 |
| --- | --- |
| Terraform | `1.15.8`(CI 기준). 허용 범위는 `>=1.15.0, <2.0.0` |
| AWS CLI | 2.32 이상(`aws login`) |
| TFLint | `0.64.0`(설정 `.tflint.hcl`) |
| Python, Node.js | 3.12, 24(pytest를 돌릴 때) |

- provider 버전은 `.terraform.lock.hcl`이 고정합니다
- provider를 바꾸면 잠금 파일을 여러 플랫폼용으로 다시 만듭니다: `terraform providers lock -platform=linux_amd64 -platform=darwin_arm64 -platform=darwin_amd64` (envs/prod, bootstrap 각각)
- AWS IAM 사용자는 관리자가 만들며 MFA 등록이 필수입니다. 절차는 [import-procedure.md 0-1절](docs/guides/import-procedure.md#0-1-aws-계정과-자격-증명)을 따릅니다. 프로필 이름은 `boaz`입니다

## 자주 쓰는 명령

처음 한 번 저장소를 받고 커밋 훅을 켭니다. 아래 명령은 모두 저장소 루트에서 실행합니다.

```bash
git clone https://github.com/BOAZ-website/product-infra.git
cd product-infra
git config core.hooksPath .githooks   # 커밋 훅, 클론 후 1회
```

### AWS 없이 하는 검사

실제 backend로 init한 `.terraform/`과 섞이지 않게 `TF_DATA_DIR`를 따로 씁니다. pytest·tflint 명령은 [import-procedure.md A-3](docs/guides/import-procedure.md#a-3-커밋-전-로컬-검사자격-증명-불필요)에 있습니다.

```bash
terraform fmt -recursive
bash scripts/check-sensitive.sh
export TF_DATA_DIR=/tmp/tf-validate
terraform -chdir=envs/prod init -backend=false -input=false -lockfile=readonly
terraform -chdir=envs/prod validate
terraform -chdir=envs/prod test
unset TF_DATA_DIR
```

### 첫 plan

```bash
aws login --profile boaz   # 리전을 물으면 ap-northeast-2
export AWS_PROFILE=boaz
aws --profile boaz sts get-caller-identity
cp envs/prod/backend.hcl.example envs/prod/backend.hcl
cp envs/prod/terraform.tfvars.example envs/prod/terraform.tfvars
# 두 파일의 값을 채운 뒤 실행
terraform -chdir=envs/prod init -input=false -lockfile=readonly -backend-config=backend.hcl
terraform -chdir=envs/prod plan -input=false -lock-timeout=5m
```

- 값(state 버킷 이름, 계정 ID)은 `docs/records/inventory.md`에 있습니다. `sts` 결과의 Account가 그 계정 ID와 같아야 합니다([0-2절](docs/guides/import-procedure.md#0-2-작업-파일-준비))
- `envs/prod` plan은 읽기 전용 팀원도 할 수 있습니다. `bootstrap` plan은 관리자가 하고, `apply`는 [operations.md](docs/guides/operations.md)의 절차를 따릅니다
- CI의 plan에는 obs Lambda 2개의 `environment` 차이가 나올 수 있습니다. 읽기 전용 팀원에게도 CI와 같은 권한 제한이 있어 같은 차이가 보일 수 있습니다. 다른 변경이 함께 나오면 멈추고 확인합니다([부록 B](docs/guides/import-procedure.md#부록-b-자주-묻는-질문))

### CI

CI는 자격증명 없이 민감 정보 검사(`check-sensitive.sh`·gitleaks) / `fmt -check` / `validate`(`-backend=false`)·`terraform test` / `tflint` / Python 테스트(`pytest`: `tests/static` 정적 테스트, `tests/property` property 테스트)를 수행하고, PR에서는 GitHub OIDC 읽기 전용 역할로 `envs/prod` plan을 실행해 요약(개수·자원 주소)을 PR 코멘트로 남깁니다. 모든 검사가 성공하면 `Apply Ready` 체크가 초록색이 됩니다. plan 원문은 공개 저장소 규칙에 따라 출력하지 않습니다. drift는 `.github/workflows/drift.yml`로 점검합니다. `apply` 절차는 [operations.md](docs/guides/operations.md)를 따릅니다.

## plan·apply가 실패했을 때

| 상황 | 멈추는 기준 | 다음 행동 | 상세 |
| --- | --- | --- | --- |
| init·로그인·권한 실패 | plan을 만들지 못하면 apply하지 않음 | 계정·프로필·`backend.hcl`을 확인하고 다시 실행. 권한 부족은 관리자에게 문의. 시크릿 조회로 우회하지 않음 | [import 0-1](docs/guides/import-procedure.md#0-1-aws-계정과-자격-증명) |
| state 잠금 | 5분을 기다려도 안 풀림 | 보유자 확인. 해제는 apply 권한자 2명이 확인하고 PM에게 미리 알린 뒤 진행. `-lock=false` 금지 | [operations 5](docs/guides/operations.md#5-state-잠금-고착-해제-c) |
| 안전 게이트 차단 | 삭제·교체, 시크릿 노출 등 | apply하지 않음. PR(없으면 이슈)에 자원 주소와 사유만 적고 담당에게 알림 | [import 4](docs/guides/import-procedure.md#4-멈춰야-하는-경우) |
| 예상 밖의 변경 | 내 작업 밖의 변경이나 다른 그룹 자원이 보임 | `yes`를 입력하지 않음. 최신 `main`을 반영해 다시 확인 | [import 2](docs/guides/import-procedure.md#2-apply-순서-규칙) |
| 동결 그룹 차단 | `compute`·`database`·`cdn` | 멈추고 관리자에게 알림. 동결 기간에는 임의로 `ALLOW_FROZEN_GROUP=1`을 붙이지 않음 | [operations 3](docs/guides/operations.md#3-동결-기간-인프라-hotfix-a) |
| apply가 일부만 성공 | 일부 자원만 반영되고 실패 | 관리자가 남은 변경이 승인 범위 안인지 확인하고 다시 실행. 실패 시각과 남은 건수를 `import-log.md`에 기록. state가 실제와 어긋나면 state 복구 | [import 2](docs/guides/import-procedure.md#2-apply-순서-규칙), [operations 6](docs/guides/operations.md#6-state-복구-d-잠금-해제와-별도) |
| apply 뒤에도 변경이 남음 | "No changes"가 아님 | 완료로 보지 않음. `import-log.md`에 기록하고 원인 확인 | [import A-1](docs/guides/import-procedure.md#a-1-plan과-로컬-게이트) |
| drift 감지 | 원인을 모름 | apply나 state 맞추기를 하지 않음 | [operations 4](docs/guides/operations.md#4-drift-점검-b) |

- 혼자 다시 해도 되는 것: 원인을 고친 뒤 init·plan, PR CI 재실행
- 혼자 하면 안 되는 것: apply, `force-unlock`, state 직접 수정, 게이트 우회, `-lock=false`

## 안전 원칙

- 보호 리소스(RDS, S3, CloudFront 등)는 `prevent_destroy`로 관리하며, plan에 `delete`/`replace`가 있으면 승인 없이 apply하지 않습니다.
- AWS 식별자·현재 설정이 확정되지 않은 상태에서 추정값으로 import/apply하지 않습니다.
- secret/password 값은 코드·tfvars·plan·로그에 두지 않습니다.
- 조사 실패·미확정·승인 대기 상태는 `docs/records/import-log.md`, `docs/records/decisions.md`에 기록합니다.

## 보안 정보 공개 금지

이 저장소는 **공개 저장소**입니다. 코드·문서·커밋 메시지·PR·이슈·코멘트 어디에도 아래 정보를 적지 않습니다.

| 구분 | 금지 대상 | 허용 위치 |
| --- | --- | --- |
| 절대 금지 | 공인 IP 주소(개인·사무실·서버 모두, EC2 퍼블릭 DNS 포함), SSH 허용 IP, 비밀번호·토큰·시크릿 값, AWS 액세스 키, 개인 키, 개인 계정명(IAM 사용자명 등) | 없음 |
| 제한 | AWS 계정 ID, 계정 ID가 들어간 ARN, 자원 ID(VPC·서브넷·보안 그룹·인스턴스·EIP·CloudFront 배포·Route53 영역 등), IAM 고유 ID, ELB·RDS·CloudFront 엔드포인트 주소, KMS 키 ID | `docs/records/`(조사·import 기록)에만 |
| 허용 | 자원 이름(버킷명·롤 이름·Target Group 이름 등), 사설 IP 대역(`10.0.0.0/16` 등), 리전 | 어디든 |

- 다른 문서에는 역할명으로 씁니다. 예: "EC2-A", "api CloudFront 배포", "운영진 개인 IP 2개"
- 이미지·PDF·압축·오피스 문서 같은 바이너리 파일은 내용을 자동 검사할 수 없으므로 이 저장소에 올리지 않습니다. 필요하면 노션에 첨부하되, 첨부 전에 이 규칙대로 민감 정보를 지우거나 가립니다(노션 첨부물도 공개 범위를 벗어날 수 있습니다).
- 조사할 때 알게 된 값도 위 규칙을 따릅니다. 필요하면 AWS에서 직접 조회합니다.
- 자동 검사는 세 겹입니다. 걸리면 값을 지우거나 역할명으로 바꿉니다. 훅을 건너뛰지 않습니다.
  - GitHub push protection: 알려진 키·토큰 형식이 든 커밋은 push 자체가 거부됩니다(저장소 설정). secret scanning도 켜져 있어 저장소 전체를 상시 검사합니다.
  - gitleaks(CI): git 이력 전체에서 비밀번호·토큰·키를 찾습니다.
  - `scripts/check-sensitive.sh`(CI·커밋 전 훅 `.githooks/pre-commit`): 기성 도구가 모르는 이 저장소 규칙(공인 IP, EC2 퍼블릭 DNS, 계정 ID, 자원 ID)과 키=값 형태 자격 증명을 검사합니다. 회귀 테스트는 `scripts/test-check-sensitive.sh`
- 실수로 올렸다면 즉시 인프라 리드에게 알립니다. 파일에서 지워도 git 이력에는 남으므로 이력 정리가 필요합니다.

## 협업 규약

BOAZ 공통 규약을 따릅니다.

### 브랜치

- `main` 하나만 씁니다. 작업 브랜치에서 `main`으로 PR을 올리고, 머지하면 바로 `main`에서 apply합니다. apply하지 못하면 되돌리는 PR을 올립니다. 동결 기간은 예외입니다([docs/guides/operations.md](docs/guides/operations.md) 8절).
- 긴급 수정(`hotfix/*`)도 같은 경로입니다([docs/guides/operations.md](docs/guides/operations.md) 2절).

### 머지·리뷰
- `main`은 브랜치 보호가 걸려 있습니다. 관리자를 포함해 모든 변경(문서 포함)은 직접 push가 아니라 **PR로만** 머지하고, 필수 검사 `Apply Ready`가 통과해야 머지됩니다. 강제 push·브랜치 삭제는 별도 설정으로 막혀 있습니다.
- 리뷰 룰셋과 plan 게이트 룰셋(`Apply Ready`) 모두 `master`·조직 Owner를 포함해 우회 주체가 없습니다. `scripts/`, 테스트·검사 설정, `bootstrap/`, `versions.tf`, `/.github/` 등 code owner가 있는 파일을 바꾸는 `main` 대상 PR은 code owner 리뷰 필수에 따라 현 기수 엔지니어 팀 구성원의 승인 없이는 `master`도 머지할 수 없습니다(작성자 본인 승인은 인정되지 않습니다). 급한 복구는 콘솔·런북으로 먼저 처리하고 사후 PR을 올립니다. 기한과 CI 장애 때의 예외는 [docs/guides/operations.md](docs/guides/operations.md) 2절을 따릅니다. 운영 절차(hotfix, 동결 기간, drift 점검, state 잠금·복구)는 [docs/guides/operations.md](docs/guides/operations.md)를 따릅니다.
- 룰셋이 승인 1명을 요구합니다. 조건을 갖춘 장애 hotfix는 봇 승인으로 대신합니다([docs/guides/operations.md](docs/guides/operations.md) 2절). import·보호 자원 변경 PR은 리뷰를 받은 뒤 머지합니다.
- `apply`는 관리자(Admin 그룹)가 실행합니다. 승인 후 apply workflow를 켠 뒤에는 일부 그룹을 workflow로 apply합니다([operations.md](docs/guides/operations.md)). 읽기 전용 팀원은 재조사·plan·PR까지 하고, 머지·apply는 관리자에게 요청합니다.

### 문서 반영 시점

| 문서 종류 | 반영 시점 |
|---|---|
| 작업에 딸린 문서(설계, 가이드, 코드가 바꾸는 절차·값 설명) | 그 작업의 마지막 PR에 함께 넣습니다 |
| 운영 문서(`docs/guides/season-runbook.md`, `docs/guides/operations.md`, 장애 회고) | 코드 머지 직후, 늦어도 시즌 전환 전. 급히 고쳐야 하면 문서만 담은 PR로 바로 올림 |
| apply 결과 기록(`docs/records/import-log.md`, `inventory.md`) | apply 뒤 후속 작은 PR(기존 방식) |
| 코드 없는 문서(조사·결정 기록, 오타) | 모아서 한 PR(스프린트마다 또는 주 1회) |

- 모든 문서 변경도 PR로만 머지합니다(직접 push 없음). 문서만 담은 PR도 `Apply Ready`(plan 포함)를 거칩니다.
- 문서만 바뀐 PR의 plan 면제는 보류합니다(2026-11-29 PM 결정). 판정이 틀리면 코드가 plan 없이 머지될 위험이 있어, 시즌 뒤 실제 불편이 확인되면 허용 목록(`*.md`, `docs/**`) 방식으로 다시 검토합니다.

### 이슈 / PR 제목

`[Type] 내용` 양식을 사용합니다. (예: `[Feat] network module 구현`)

- 허용 Type: `[Feat]` `[Fix]` `[Docs]` `[Style]` `[Refactor]` `[Test]` `[Chore]` `[Hotfix]` `[Release]`

### Milestone / 이슈 생성

작업 관리는 노션(에픽·엔지니어링 작업)이 기준이고, GitHub에는 진행하는 Phase의 것만 만듭니다.

- Milestone과 티켓 이슈를 미리 일괄 생성하지 않습니다. (전체 티켓 57개를 한꺼번에 이슈로 만들지 않습니다)
- 현재 Phase 또는 다음 Phase를 시작할 때 **사용자가 승인하면**, 그때 해당 Phase의 Milestone 1개와 그 Phase 티켓 이슈만 생성합니다.
- Milestone 이름은 `docs/wbs/01-schedule.md`의 Phase 이름을 씁니다. (예: `Phase 2 준비`)
- 이슈 본문에 티켓 키(예: `STA-05`)와 명세서 경로를 적고, 해당 Phase Milestone을 지정합니다.
- Phase 0·Phase 1은 규칙을 정한 뒤 Milestone을 소급 생성해 기존 이슈·PR을 연결했습니다(2026-09-27). GitHub 이슈와 노션 엔지니어링 작업 티켓은 1:1로 맞춥니다.

### 커밋 메시지

`type: 내용 (#이슈번호)` 양식을 강제합니다. (예: `feat: bootstrap state bucket 구성 (#3)`)

- 허용 type(소문자): `feat fix docs style refactor test chore ci build perf revert`
- 끝에 `(#이슈번호)`가 없으면 커밋이 거부됩니다.
- 훅은 건너뛰지 않습니다(`git commit --no-verify` 금지). 커밋 메시지 훅과 함께 민감 정보 검사 훅도 우회되기 때문입니다.

### 언어

- 커밋 메시지·주석·문서·PR 설명은 **한국어**
- 식별자·리소스 이름·타입은 **영어**

## 라이선스

Copyright 2026 BOAZ contributors

이 저장소의 코드는 [Apache-2.0](./LICENSE)으로 배포합니다. BOAZ 이름과 로고는 이 라이선스에 포함되지 않습니다.
