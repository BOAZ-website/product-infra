# 그룹 import 공통 절차

기준일 2026-10-03

## 이 문서의 목적

- 운영 AWS 자원을 Terraform state로 가져오는(import) 그룹 작업의 공통 절차를 정합니다
- 대상 독자: Phase 2 그룹 담당 팀원(Terraform 처음 쓰는 팀원 포함), PR 리뷰어, apply를 실행하는 관리자
- 적용 티켓: OBS-01(신규 생성), NET-01, IAM-02, IAM-03, STO-01, CMP-01, CMP-02, RDB-01, CDN-01·CDN-02·CDN-03, DEP-01·DEP-02
- 각 명세서(`docs/wbs/2x-*.md`)에는 그 그룹에만 해당하는 항목만 있습니다. 이 문서의 절차는 모든 그룹이 따릅니다
- 예외는 네 가지뿐입니다: obs는 기존 자원 import 없이 새로 만들고 CDN-02와 RDB-01은 import와 함께 정해진 update가 나오며 CDN-03은 import된 자원의 설정을 바꿉니다(3절 완료 기준 참조)
- GitHub 이슈 본문의 체크리스트는 완료 조건입니다. 구현 순서는 3절, 코드 모양은 1-0-2절 예시가 기준입니다

용어

| 용어 | 뜻 |
| --- | --- |
| 그룹 | Terraform 코드 단위 9개(obs·network·iam·params·storage·compute·database·cdn·deploy). 1절 표 |
| 파트 | 팀원 배정 단위 8개(OBS·NET·IAM·STO·CMP·RDB·CDN·DEP). IAM 파트가 iam·params 두 그룹을 맡습니다 |
| 관리자 | AWS Admin 그룹 운영진. apply·그룹 값 갱신·잠금 강제 해제를 수행합니다 |
| 읽기 전용 팀원 | AWS `terraform-readonly` 그룹. 재조사·plan까지 가능합니다 |
| 안전 게이트 | `scripts/plan_gate.py`. plan JSON을 검사해 G1~G5 위반이면 실패합니다(2절) |
| 그룹 값 | 코드에 적을 수 없는 자원 ID·CIDR. SSM 파라미터 `/boaz/terraform/group-vars`에 둡니다(1-1절 3번) |
| plan | 적용 전에 Terraform이 바꿀 내용을 미리 보여 주는 명령. 자원을 바꾸지 않습니다 |
| apply | plan 내용을 실제 AWS에 반영하는 명령. 관리자만 실행합니다 |
| state | Terraform이 관리하는 자원 목록 파일. S3 state 버킷에 있습니다 |
| import 블록 | 이미 있는 AWS 자원을 state에 연결하는 선언. `envs/prod/imports_<그룹>.tf`에 둡니다 |
| 모듈 | 그룹 하나의 자원 정의 묶음. `modules/<그룹>/` |
| `prevent_destroy` | 삭제를 막는 설정. 보호 자원에 붙입니다 |

## 절차 요약

```text
착수 선언 → 재조사 → 코드 작성 → plan 맞추기 → PR·리뷰 → 머지·apply → 최종 확인 → 기록
(3절 1)     (2)       (3·4)       (5)          (6)        (7)          (8)        (9)
```

| 단계 | 누가 | 무엇을 | 결과물 |
| --- | --- | --- | --- |
| 착수 선언 | 그룹 담당 | `import-log.md` 상태 `작업 중`(import-log.md만 고치는 PR), 브랜치 생성 | import-log 행 |
| 재조사 | 그룹 담당 | 그 그룹 자원만 AWS CLI 읽기 명령으로 다시 조사(부록 A-4), 새 그룹 값 키 요청 | `inventory.md` 갱신 |
| 코드 작성·plan | 그룹 담당 | 모듈·import 블록 작성, 로컬 plan에서 차이 0건 | 그룹 파일 |
| PR·리뷰 | 그룹 담당·리뷰어 | PR CI plan 코멘트 확인, 5절 체크리스트 확인, 리뷰어에게 리뷰 요청 | 승인 1명, `Apply Ready` 통과(`main` 룰셋이 강제합니다. `operations.md` 1절) |
| 머지·apply | 관리자 | `apply 중` 기록 → 머지 → `main`에서 `scripts/apply-group.sh` 실행(plan → 로컬 게이트 → apply → No changes 확인 → 이슈 코멘트) | state 등록 |
| 최종 확인·기록 | 관리자·그룹 담당 | `main`에서 plan "No changes", import-log `완료`(import-log.md만 고치는 PR) | import-log 행 |

- 착수 조건: 재조사·모듈 초안·로컬 plan은 Phase 2 1차 시작 때 8개 파트 모두 시작합니다(`docs/wbs/01-schedule.md`)
- 머지·apply 조건: STA-07 안전 게이트가 PR CI에서 동작해야 합니다. PR에 "Terraform Plan (envs/prod)" 코멘트와 게이트 결과가 붙으면 동작 중입니다
- 머지·apply 순서는 2절을 따릅니다

## 처음이라면: 빠른 시작

선행: 관리자가 IAM 사용자를 만든 상태. 역할·질문 대상·리뷰어·마감은 GitHub Milestone 설명 참조. 처음 하루에 아래를 끝냅니다. 질문은 해당 티켓의 GitHub 이슈 코멘트에 남깁니다

- [ ] 도구 설치·버전 확인(0-3절)
- [ ] IAM 사용자 첫 로그인과 비밀번호 변경, MFA 등록, `aws login`으로 `boaz` 프로필 등록(0-1절)
- [ ] `git clone` 후 `git config core.hooksPath .githooks` 실행(0-3절)
- [ ] `backend.hcl`·`terraform.tfvars` 준비, `init`·`plan` 성공(0-2절)
- [ ] 1절(파일 규칙), 1-0-2절(코드 예시), 1-1절(자원 ID를 코드 밖으로 빼는 규칙), 3절(작업 순서), 4절(멈춰야 하는 경우) 읽기
- [ ] 자기 그룹 명세서(`docs/wbs/2x-*.md`)와 GitHub 이슈 확인. 노션 티켓과 GitHub 이슈는 1:1이며 커밋에 쓰는 번호는 GitHub 이슈 번호입니다
- [ ] 이슈 본문 체크리스트는 완료 조건이고 구현 순서는 3절 9단계임을 확인. 7단계 apply는 관리자가 수행하므로 이슈 코멘트로 요청합니다

---

## 0. 로컬 준비

그룹 작업을 시작하기 전 한 번만 합니다. 이 절에서 만드는 파일(`backend.hcl`, `terraform.tfvars`, `~/.aws/credentials`)은 커밋하지 않습니다

### 0-1. AWS 계정과 자격 증명

- 팀원은 관리자가 만든 IAM 사용자로 접근합니다. 콘솔 초기 비밀번호는 비공개 채널로 1회 받고 첫 로그인 때 바로 바꿉니다
- 권한(decisions.md "팀원 권한 범위", "apply 실행 주체")

| 구분 | 할 수 있음 | 할 수 없음 |
| --- | --- | --- |
| 관리자(Admin 그룹) | 재조사, plan, apply(한 번에 한 그룹), 그룹 값 갱신, 잠금 강제 해제, state 복구 | 없음(시크릿 조회는 규칙으로 하지 않습니다) |
| 읽기 전용(`terraform-readonly` 그룹) | 모든 조회, state 읽기, state 잠금 파일 쓰기, plan | 자원 생성·변경, apply, 그룹 값 갱신, 시크릿·S3 객체 내용 조회 |

- MFA 등록(필수, decisions.md "사람 계정 MFA 등록 필수"): MFA 없이 로그인하면 MFA 등록·비밀번호 변경 말고 모두 거부됩니다
  1. 콘솔에 비밀번호로 로그인 → 오른쪽 위 계정 메뉴 → 보안 자격 증명 → MFA 디바이스 할당. 인증 앱(가상 MFA)은 장치 이름을 본인 IAM 사용자 이름으로 시작해야 합니다(예: `<본인 사용자 이름>-phone`). 다르면 생성이 거부됩니다
  2. 등록 뒤 로그아웃하고 MFA로 다시 로그인해야 다른 작업이 됩니다(MFA 없이 시작한 세션은 등록 뒤에도 계속 거부됩니다)
- CLI 자격 증명: `aws login`(브라우저 로그인 임시 세션)을 씁니다. 관리자·읽기 전용 모두 같습니다. AWS CLI 2.32 이상, Terraform 1.15.0 이상이 필요합니다(S3 backend가 `aws login` 자격 증명을 읽는 버전)
  1. `aws login --profile boaz` 실행 → 브라우저에서 MFA로 콘솔 로그인. 리전 `ap-northeast-2`
  2. `aws --profile boaz sts get-caller-identity`로 동작 확인
- 장기 액세스 키는 만들지 않습니다. MFA 정보가 없어 모든 요청이 거부됩니다
- 프로필 이름은 모든 문서·명령에서 `boaz`로 통일합니다
- Terraform은 환경 변수 `AWS_PROFILE=boaz`로만 프로필을 지정합니다. `providers.tf`에 `profile`을 넣지 않습니다(공통 파일이고, PR CI의 OIDC 자격 증명과 충돌합니다)
- 시크릿은 조회하지 않습니다. 읽기 전용 그룹·CI 역할은 `kms:Decrypt`, `secretsmanager:GetSecretValue`, SecureString 복호화, S3 객체 내용(state 제외)이 거부됩니다. 관리자 권한은 막혀 있지 않으므로 관리자도 규칙으로 조회하지 않습니다. import 재조사에는 `describe-*` 등 설정 조회만 필요합니다

### 0-2. 작업 파일 준비

| 순서 | 할 일 | 완료 확인 방법 |
| --- | --- | --- |
| 1 | `envs/prod/backend.hcl.example`을 `backend.hcl`로, `terraform.tfvars.example`을 `terraform.tfvars`로 복사. `docs/records/inventory.md`의 state 버킷 이름·계정 ID로 채웁니다. `terraform.tfvars`에는 계정 ID(`expected_account_id`)만 들어갑니다. 그룹 값은 넣지 않습니다 | 두 파일 존재, `git status`에 나타나지 않습니다 |
| 2 | `aws --profile boaz sts get-caller-identity`의 Account가 inventory.md 계정 ID와 같은지 확인 | Account 일치 |
| 3 | `export AWS_PROFILE=boaz` 후 `terraform -chdir=envs/prod init -input=false -lockfile=readonly -backend-config=backend.hcl` | `Successfully configured the backend "s3"!` |
| 4 | `terraform -chdir=envs/prod plan -input=false -lock-timeout=5m` | 오류 없이 plan 완료 |

- 계정 가드: provider와 backend 모두 `allowed_account_ids`가 있어 다른 계정 자격 증명이면 init·plan이 실패합니다
- `-lockfile=readonly`: 로컬 init이 `.terraform.lock.hcl`을 바꾸지 않게 합니다(CI와 같습니다). 잠금 파일 변경이 필요하면 STA 담당에게 요청합니다
- workspace는 쓰지 않습니다(`terraform workspace new` 금지). 쓰면 state가 `env:/` 경로로 갈라집니다
- plan·apply에는 항상 `-input=false`를 붙입니다. 변수가 빠지면 입력을 기다리지 않고 바로 실패합니다
- state 잠금을 끄는 옵션(`-lock=false`)은 쓰지 않습니다. 대신 `-lock-timeout=5m`(다른 사람이 state를 잠그고 있으면 최대 5분 기다립니다)을 붙입니다(2절)

### 0-3. 도구 준비

| 도구 | 버전 | 근거 |
| --- | --- | --- |
| Terraform | `1.15.8`(최소 1.15.0, `aws login` 자격 증명으로 S3 backend 사용) | `.github/workflows/ci.yml` `TF_VERSION` |
| AWS provider | 6.x(`aws login`은 6.23.0 이상, 잠금 6.66.0) | `envs/prod/versions.tf` |
| AWS CLI | v2 | `aws login`을 쓰므로 2.32 이상 |
| tflint | `v0.64.0`(최소 0.64.0) | ci.yml, `.tflint.hcl` |
| Python | 3.12 | ci.yml Python Tests |
| Node.js | 24 | `tests/static/test_www_spa_rewrite.py`가 CloudFront Function 코드를 `node`로 실행합니다. CI는 러너에 설치된 Node를 씁니다 |

- 클론 후 1회: `git config core.hooksPath .githooks`
  - `pre-commit`: 민감 정보 검사(`scripts/check-sensitive.sh`)
  - `commit-msg`: 커밋 메시지 형식 `type: 설명 (#이슈번호)` 검사. 허용 type은 소문자 `feat fix docs style refactor test chore ci build perf revert`. 끝의 `(#숫자)`가 없으면 거부됩니다. 예: `feat: network 모듈 VPC 추가 (#48)`
  - `--no-verify`는 쓰지 않습니다. 민감 정보 검사도 함께 건너뛰게 됩니다
- Python 테스트용 가상 환경은 저장소 밖에 만듭니다(`.venv/`는 `.gitignore`에 없습니다). 명령은 부록 A-3
- 커밋 전 로컬 검사 명령은 부록 A-3

## 1. 파일 규칙

그룹마다 자기 파일만 수정합니다. 다른 그룹 파일을 고쳐야 하면 그 그룹 담당에게 요청합니다

| 그룹 | 파트·명세서 | 모듈 폴더 | envs/prod 파일 | import 블록 파일 |
| --- | --- | --- | --- | --- |
| obs | OBS | `modules/obs/` | `envs/prod/obs.tf` | 없음(신규 생성) |
| network | NET | `modules/network/` | `envs/prod/network.tf` | `envs/prod/imports_network.tf` |
| iam | IAM | `modules/iam/` | `envs/prod/iam.tf` | `envs/prod/imports_iam.tf` |
| params | IAM | `modules/params/` | `envs/prod/params.tf` | `envs/prod/imports_params.tf` |
| storage | STO | `modules/storage/` | `envs/prod/storage.tf` | `envs/prod/imports_storage.tf` |
| compute | CMP | `modules/compute/` | `envs/prod/compute.tf` | `envs/prod/imports_compute.tf` |
| database | RDB | `modules/database/` | `envs/prod/database.tf` | `envs/prod/imports_database.tf` |
| cdn | CDN | `modules/cdn/` | `envs/prod/cdn.tf` | `envs/prod/imports_cdn.tf` |
| deploy | DEP | `modules/deploy/` | `envs/prod/deploy.tf` | `envs/prod/imports_deploy.tf` |

- 그룹 코드 PR에 함께 넣을 수 있는 문서: `docs/records/inventory.md`의 자기 그룹 부분(3절 2단계)
- `docs/records/import-log.md`는 코드 PR에 넣지 않고 별도 PR로 올립니다(3절 1·9단계). 여러 그룹이 같은 표를 고쳐 충돌이 나기 때문입니다
- 공통 파일(STA 담당만 수정): `envs/prod/versions.tf`, `providers.tf`, `backend.tf`, `variables.tf`, `locals.tf`, `season.auto.tfvars`, `.terraform.lock.hcl`, `tests/`. 단 `tests/season.tftest.hcl`의 그룹 값·`override_resource` 구역은 그룹 담당이 자기 그룹 부분만 같은 PR에서 수정합니다(1-2절)
- import 블록 파일은 `envs/prod/` 바로 아래 평면 파일입니다. Terraform은 root 디렉터리 바로 아래 `.tf`만 읽으므로 하위 폴더에 두면 무시됩니다
- 시즌에 따라 상태가 달라지는 자원(compute·database·cdn)은 `var.season_capacity`·`var.api_origin`을 직접 쓰지 않고 `local.season`을 모듈 입력으로 받습니다. 시즌 값은 `season.auto.tfvars`가 자동으로 넘깁니다
- 그룹 사이 값 전달은 상대 그룹 모듈의 output을 참조합니다(예시 D). 필요한 output이 없으면 그 그룹 담당에게 추가를 요청합니다
- 두 그룹이 서로의 output을 참조하면 순환 참조가 됩니다. 한쪽은 data source로 조회합니다(예: storage 버킷 정책의 CloudFront 배포 ARN, `23-sto.md` STO-01-05)
- import가 끝나 state에 등록되면 import 블록을 지워도 됩니다. plan "No changes" 확인 뒤 별도 커밋으로 지웁니다

### 1-0. `envs/prod/`와 `modules/`의 차이

| 구분 | `envs/prod/` (root) | `modules/<그룹>/` (모듈) |
| --- | --- | --- |
| 역할 | 운영 환경 실행 진입점. `plan`·`apply`를 여기서 실행합니다 | 자원 정의 묶음. 단독 실행 불가. root가 호출해야 동작합니다 |
| 들어가는 것 | backend·provider·계정 가드, `local.season`, `local.group_vars`, `module "<그룹>"` 호출, import 블록 | `resource`·`data` 블록, `variables.tf`, `outputs.tf`, `versions.tf` |
| state | state 하나(`envs/prod/terraform.tfstate`)에 모든 그룹 자원이 기록됩니다 | state 없음. 자원 주소가 `module.<그룹>.<자원>`으로 root state에 들어갑니다 |
| 값의 출처 | 환경마다 다른 값(자원 ID, CIDR, 시즌 상태)을 정해 모듈에 넘깁니다 | 값을 정하지 않고 입력으로 받습니다 |
| 수정 담당 | 공통 파일은 STA 담당, `<그룹>.tf`·`imports_<그룹>.tf`는 그룹 담당 | 그룹 담당 |

- 같은 모듈을 다른 환경에서 다른 입력으로 쓰기 위한 구조입니다. dev 서버(`envs/dev/`)는 운영과 구성이 달라 이 모듈을 호출하지 않고 자원을 직접 정의합니다([dev-server.md](dev-server.md))
- 그룹 파일(`envs/prod/<그룹>.tf`)에는 `module "<그룹>"` 호출과 그룹 전용 variable·locals만 둡니다
- 모듈 입력으로 넘기는 값: 그룹 값, 시즌 값, 다른 그룹 output
- import 블록은 root에만 둘 수 있습니다. 모듈 안 자원은 `to = module.<그룹>.<자원>`으로 가리킵니다
- 각 모듈 폴더에는 빈 기본 파일(`versions.tf`, `main.tf`, `variables.tf`, `outputs.tf`, 파일 맨 위 주석만 있습니다)이 있습니다. `envs/prod/<그룹>.tf`의 `module` 호출은 그룹 담당이 첫 작업 때 추가합니다
- us-east-1 provider: cdn·obs 모듈의 `versions.tf`에 `configuration_aliases = [aws.us_east_1]`가 선언되어 있습니다. 두 그룹의 `module` 호출에는 `providers = { aws = aws, aws.us_east_1 = aws.us_east_1 }`를 넘깁니다(예시 C). 별칭 provider 자체는 `providers.tf`에 있습니다

팀원이 손대는 파일(network 그룹 예)

```text
product-infra/
├── modules/network/
│   ├── versions.tf, variables.tf, outputs.tf       그룹 담당 (output 이름 변경은 사용 그룹과 합의)
│   └── main.tf, vpc.tf, security_groups.tf …       그룹 담당
├── envs/prod/
│   ├── network.tf                그룹 담당 (module "network" 호출)
│   ├── imports_network.tf        그룹 담당 (import 블록)
│   ├── versions.tf, providers.tf, backend.tf, variables.tf, locals.tf,
│   │   season.auto.tfvars, .terraform.lock.hcl, tests/   STA 담당 (tests/season.tftest.hcl의 자기 그룹 구역은 그룹 담당)
│   ├── backend.hcl, terraform.tfvars                      커밋 금지 (gitignore)
│   └── generated.tf, plan.bin                             커밋 금지 (작업 중 임시 파일)
└── /tmp/plan.json                저장소 밖. 값이 평문이라 확인 뒤 삭제
```

### 1-0-1. 모듈 작성 규칙

- 파일 구성: `versions.tf`(provider 요구 사항. 버전 범위는 `envs/prod/versions.tf`와 같게), `variables.tf`, `outputs.tf`, 자원 파일(`main.tf` 또는 역할별 파일, 예: `vpc.tf`, `security_groups.tf`)
- 이름: 그룹에 하나뿐인 자원은 `main`, 여러 개면 역할 키(`ec2_a`, `ec2_b`, `www`, `admin` 등). 이름·`for_each` 키에 ID·IP를 쓰지 않습니다(자원 주소가 PR CI 코멘트에 공개됩니다)
- 모듈 안에 환경 이름·자원 ID·IP·계정 ID·도메인·인스턴스 타입을 고정값이나 default로 넣지 않습니다. 값은 root에서 넘깁니다
- variable·output: 모두 `type`과 `description`을 적습니다(tflint 검사). 쓰지 않는 variable은 선언하지 않습니다
- 입력 이름: 시즌은 `season`(compute·database·cdn), 그룹 값은 `group_vars`(자기 그룹 부분만), 다른 그룹 값은 상대 모듈 output
- output 이름: 각 이슈 "착수 전 확인 사항"의 제안을 따릅니다. 바꿀 때는 사용하는 그룹 담당과 합의합니다
- 태그: 지금은 넣지 않습니다. `default_tags`는 STA-09 뒤 태그 전용 PR로 적용합니다(기준은 2-1절, 시점은 decisions.md "default_tags 적용 시점")
- 보호: 명세서가 정한 보호 대상 자원에 `prevent_destroy`를 둡니다. `prevent_destroy`는 변수로 바꿀 수 없습니다. `envs/dev/`는 이 모듈을 쓰지 않아 영향을 받지 않습니다
- 새 provider(예: obs의 `archive`): 실제로 쓰는 PR에서 모듈 `versions.tf`에 추가합니다. root 잠금 파일 갱신은 STA 담당에게 요청합니다

### 1-0-2. 코드 예시

network·database·cdn 그룹 기준 예시입니다. 예시 번호(N·D·C)는 부록 A·B와 무관합니다. `example-…`, `10.0.…` 값은 형식만 맞춘 예시 값입니다. 실제 값은 inventory.md 기준으로 맞춥니다. 예시 코드는 `fmt`·`validate`·mock provider `terraform test`를 통과합니다

**예시 N. envs/prod와 모듈 연결(network)**

N-1. 그룹 값 파라미터 모양. `<…>`는 실제 값 자리이며 저장소에 적지 않습니다

```json
{
  "network": {
    "vpc_id": "<VPC ID>",
    "private_subnet_ids": { "a": "<서브넷 ID>", "c": "<서브넷 ID>" },
    "security_group_ids": { "ssh": "<보안 그룹 ID>", "rds": "<보안 그룹 ID>" },
    "ssh_rule_ids": { "ops_1": "<규칙 ID>", "ops_2": "<규칙 ID>" },
    "ssh_allowed_cidrs": { "ops_1": "<CIDR>", "ops_2": "<CIDR>" }
  },
  "database": { "<키>": "<값>" }
}
```

- 키는 역할 키(`a`, `c`, `ssh`, `rds`, `ops_1`)로 쓰고 모듈의 `for_each` 키로도 씁니다
- `ssh_rule_ids`와 `ssh_allowed_cidrs`는 같은 키를 가집니다(규칙 1개 = CIDR 1개)

N-2. `modules/network/variables.tf`

```hcl
# 모듈이 쓰는 키만 타입에 적음. 나머지 키(import id 등)는 변환 때 버려짐
variable "group_vars" {
  description = "network 그룹 값(local.group_vars.network)"
  type = object({
    ssh_allowed_cidrs = map(string) # 역할 키(ops_1, ops_2) → CIDR
  })
}

# 사설 대역 CIDR은 공개 가능한 값이라 root에서 직접 넘김
variable "vpc_cidr" {
  description = "VPC CIDR"
  type        = string
}

variable "private_subnets" {
  description = "프라이빗 서브넷. 역할 키(a, c) → CIDR·가용 영역"
  type = map(object({
    cidr_block        = string
    availability_zone = string
  }))
}
```

N-3. `modules/network/vpc.tf`

```hcl
resource "aws_vpc" "main" {
  cidr_block = var.vpc_cidr

  lifecycle {
    prevent_destroy = true
  }
}

# vpc_id는 ID를 적지 않고 같은 모듈 자원 참조로 연결함
resource "aws_subnet" "private" {
  for_each = var.private_subnets

  vpc_id            = aws_vpc.main.id
  cidr_block        = each.value.cidr_block
  availability_zone = each.value.availability_zone
}
```

N-4. `modules/network/security_groups.tf`

```hcl
locals {
  # 예시 값. 실제 이름·설명과 같게 적음(다르면 교체됨)
  security_groups = {
    ssh = { name = "example-ssh", description = "example ssh" }
    rds = { name = "example-rds", description = "example rds" }
  }
}

# 인라인 ingress·egress 블록은 쓰지 않음. 규칙은 규칙별 리소스로 둠
resource "aws_security_group" "main" {
  for_each    = local.security_groups
  name        = each.value.name
  description = each.value.description
  vpc_id      = aws_vpc.main.id
}

# CIDR 1개당 규칙 1개. for_each 키는 역할 키이며 IP를 키로 쓰지 않음
resource "aws_vpc_security_group_ingress_rule" "ssh" {
  for_each          = var.group_vars.ssh_allowed_cidrs
  security_group_id = aws_security_group.main["ssh"].id
  cidr_ipv4         = each.value
  ip_protocol       = "tcp"
  from_port         = 22
  to_port           = 22
}
```

- 자원 주소는 `module.network.aws_vpc_security_group_ingress_rule.ssh["ops_1"]` 형태로 PR CI 코멘트에 공개됩니다. CIDR 값은 그룹 값에서 오므로 코드에 남지 않습니다

N-5. `modules/network/outputs.tf`

```hcl
output "vpc_id" {
  description = "VPC ID"
  value       = aws_vpc.main.id
}

output "public_subnet_ids" {
  description = "퍼블릭 서브넷 ID. 가용 영역 키(a, c) → ID"
  value       = { for k, s in aws_subnet.public : k => s.id }
}

output "private_subnet_ids" {
  description = "프라이빗 서브넷 ID. 가용 영역 키(a, c) → ID"
  value       = { for k, s in aws_subnet.private : k => s.id }
}

output "security_group_ids" {
  description = "보안 그룹 ID. 역할 키(ssh, rds 등) → ID"
  value       = { for k, sg in aws_security_group.main : k => sg.id }
}
```

N-6. `envs/prod/network.tf`

```hcl
module "network" {
  source = "../../modules/network"

  group_vars = local.group_vars.network

  vpc_cidr = "10.0.0.0/16" # 예시 값. 실제 CIDR과 같게
  private_subnets = {
    a = { cidr_block = "10.0.1.0/24", availability_zone = "ap-northeast-2a" }
    c = { cidr_block = "10.0.2.0/24", availability_zone = "ap-northeast-2c" }
  }
}
```

N-7. `envs/prod/imports_network.tf`

```hcl
import {
  to = module.network.aws_vpc.main
  id = local.group_vars.network.vpc_id
}

# 여러 개인 자원은 for_each로 씀. 키는 모듈의 for_each 키와 같아야 함
import {
  for_each = local.group_vars.network.private_subnet_ids
  to       = module.network.aws_subnet.private[each.key]
  id       = each.value
}

import {
  for_each = local.group_vars.network.security_group_ids
  to       = module.network.aws_security_group.main[each.key]
  id       = each.value
}

# 규칙 import id는 규칙 ID(sgr-...)
import {
  for_each = local.group_vars.network.ssh_rule_ids
  to       = module.network.aws_vpc_security_group_ingress_rule.ssh[each.key]
  id       = each.value
}
```

**예시 D. 그룹 사이 값 전달(network → database)**

```hcl
# envs/prod/database.tf
module "database" {
  source = "../../modules/database"

  season = local.season

  # network output 참조. ID를 코드나 그룹 값에 다시 적지 않음
  subnet_ids        = module.network.private_subnet_ids
  security_group_id = module.network.security_group_ids["rds"]
}
```

```hcl
# modules/database/variables.tf
variable "season" {
  description = "시즌 상태(local.season)"
  type = object({
    rds_multi_az = bool
  })
}

variable "subnet_ids" {
  description = "DB 서브넷 그룹에 넣을 서브넷 ID. 가용 영역 키 → ID(module.network.private_subnet_ids)"
  type        = map(string)
}

variable "security_group_id" {
  description = "RDS 보안 그룹 ID(module.network.security_group_ids[\"rds\"])"
  type        = string
}
```

```hcl
# modules/database/main.tf
resource "aws_db_subnet_group" "main" {
  name       = "example-db-subnet-group" # 예시 값
  subnet_ids = values(var.subnet_ids) # map → list. values()는 키 순으로 정렬되어 결과가 일정함
}

# 나머지 속성(엔진·스토리지·백업 창 등)은 생략. 실제 값과 같게 적음
resource "aws_db_instance" "main" {
  identifier     = "example-db"   # 예시 값
  instance_class = "db.t4g.micro" # 예시 값

  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [var.security_group_id]
  multi_az               = var.season.rds_multi_az

  lifecycle {
    prevent_destroy = true
    ignore_changes  = [password]
  }
}
```

- 모듈 변수 타입에 `rds_multi_az`만 적으면 `local.season`의 나머지 속성은 변환 때 버려집니다
- RDS 보안 그룹은 network가 import·관리하고 database는 output만 참조합니다. 같은 자원을 두 주소가 관리하지 않습니다
- 참조 방향은 network → database 한쪽만입니다
- output 이름·타입은 1-1-2절 표를 따릅니다. 여러 개 값은 map으로 받고 list가 필요한 자원 속성에서만 `values()`로 바꿉니다

**예시 C. cdn·obs의 us-east-1 provider 전달**

```hcl
# modules/cdn/versions.tf (obs도 같음)
terraform {
  required_version = ">= 1.11.0, < 2.0.0"

  required_providers {
    aws = {
      source                = "hashicorp/aws"
      version               = ">= 6.0.0, < 7.0.0"
      configuration_aliases = [aws.us_east_1]
    }
  }
}
```

```hcl
# modules/cdn/main.tf: CloudFront viewer 인증서는 us-east-1에만 있음
data "aws_acm_certificate" "www" {
  provider = aws.us_east_1

  domain   = var.domain_name
  statuses = ["ISSUED"]
}
```

```hcl
# envs/prod/cdn.tf
module "cdn" {
  source = "../../modules/cdn"

  # 왼쪽: 모듈 안 이름, 오른쪽: providers.tf의 provider
  providers = {
    aws           = aws
    aws.us_east_1 = aws.us_east_1
  }

  domain_name = "www.example.com" # 예시 값
}
```

- `provider =`를 적지 않은 자원(CloudFront 배포·Route53)은 기본 provider(ap-northeast-2)를 씁니다

### 1-1. 자원 ID·IP를 코드 밖으로 빼는 규칙

공개 저장소이므로 자원 ID(VPC·서브넷·보안 그룹·인스턴스·CloudFront 배포·Route53 영역·AMI 등), 계정 ID가 들어간 ARN, 개인 IP는 `.tf` 파일에 적지 않습니다. `-generate-config-out`(기존 자원에서 코드 초안을 만드는 옵션) 초안에는 이 값이 그대로 들어가므로 아래 순서로 바꾼 뒤 옮깁니다

1. **다른 자원 참조**: 같은 state의 자원 속성을 참조합니다. 예: 서브넷의 `vpc_id`는 `aws_vpc.main.id`(예시 N-3), 다른 그룹 자원은 그 그룹 모듈의 output(예시 D)
2. **data source 조회**: 참조할 자원이 없으면 이름·태그 기준 data source로 조회합니다. 예: 버킷 정책의 CloudFront 배포 ARN(`23-sto.md` STO-01-05), AMI는 `data "aws_ami"` 이름 필터, ACM 인증서(예시 C)
3. **그룹 값**: 위 두 가지로 없앨 수 없는 값(import 블록의 `id`, SSH 허용 CIDR 등)은 SSM String 파라미터 `/boaz/terraform/group-vars`(JSON 객체 하나)에 `<그룹>.<키>` 형태로 둡니다. 코드는 `local.group_vars.<그룹>.<키>`로 참조합니다(예시 N-1, N-7)
   - 로컬 plan과 PR CI 모두 같은 파라미터를 읽습니다. 그룹 값을 위한 별도 파일·GitHub secret은 없습니다(CI의 secret 3개는 backend·계정 ID용)
   - 읽기 전용 권한(`ssm:GetParameter`)으로 읽힙니다. String 유형이라 KMS 복호화가 필요 없습니다
   - 실제 값은 `docs/records/inventory.md` 또는 아래 읽기 명령으로 확인합니다. 값을 저장소·PR·공개 채널에 적지 않습니다
     ```bash
     aws --profile boaz ssm get-parameter --name /boaz/terraform/group-vars --query Parameter.Value --output text
     ```
     - 출력에 전 그룹의 자원 ID와 SSH 허용 CIDR이 들어 있습니다. 터미널에서만 확인하고 파일 저장(`>`, `tee`)·화면 캡처·이슈·PR·채팅 붙여넣기를 하지 않습니다
     - `--with-decryption`을 붙이지 않습니다. String 유형이라 필요 없고 시크릿 조회 금지 규칙과도 맞습니다
   - 새 키 추가 절차(이 문서에서 이 절만 기준입니다)
     1. 그룹 담당: 3절 2단계(재조사) 직후, 필요한 새 키 이름(`<그룹>.<키>`)과 inventory.md의 참조 위치(머지 전이면 브랜치 경로)를 이슈 코멘트에 적어 관리자에게 갱신을 요청합니다. 값은 코멘트에 적지 않습니다. 관리자는 값을 AWS에서 직접 조회해 확인합니다
     2. 관리자: 현재 값을 읽어 키를 추가한 JSON 파일을 저장소 밖에 만들고 `aws ssm put-parameter --name /boaz/terraform/group-vars --type String --overwrite --value file://<파일>`로 덮어씁니다. 작업 후 JSON 파일을 지웁니다
     3. 갱신은 그 키를 쓰는 첫 plan(3절 3단계) 전에 합니다. 갱신 전에는 plan이 키 누락("Unsupported attribute")으로 실패합니다. 코드가 아직 쓰지 않는 키는 plan에 영향이 없으므로 먼저 넣어 둬도 됩니다
   - 이전 값은 파라미터 이력(`aws ssm get-parameter-history`)으로 되돌립니다(관리자만)
   - Standard 등급이라 값 전체가 4KB를 넘을 수 없습니다. 넘을 것 같으면 STA 담당과 파라미터 분리를 정합니다
   - 파라미터 값은 plan 출력에 그대로 나타날 수 있습니다(sensitive 표시 없음). plan 원문을 공개 채널에 붙이지 않습니다

- `check-sensitive.sh`가 잡는 것은 계정 ID·IP·키 형태뿐입니다. 자원 ID 대부분은 걸리지 않으므로 PR 리뷰에서 직접 확인합니다(5절)

### 1-1-1. 그룹 값 키 이름 규칙과 키 표

**이름 규칙**

| 항목 | 규칙 |
| --- | --- |
| 표기 | 키는 snake_case, 그룹 키는 소문자 그룹명(`network`, `cdn` 등) |
| 단일 값 | `<대상>_id`, `<대상>_arn`. 예: `vpc_id`, `kms_key_arn` |
| 여러 개 | 항상 맵(`map(string)`)이며 이름은 복수형에 종류 접미사. 예: `private_subnet_ids`, `web_acl_arns`, `ssh_allowed_cidrs`. 목록은 순서가 바뀌면 `for_each` 자원 주소가 바뀌므로 쓰지 않습니다 |
| 맵의 키 | 역할 이름(`a`, `c`, `ssh`, `ops_1`, `www`, `admin`). ID·IP를 키로 쓰지 않습니다(1-0-1절) |
| 같은 자원군 | 키 집합이 같아야 합니다. 예: `ssh_rule_ids`와 `ssh_allowed_cidrs`. 모듈 `for_each` 키, import 맵 키와도 같습니다 |
| 설정 값 | import `id`가 아닌 값(CIDR, 이메일 등)은 용도 이름으로 씁니다. 시크릿은 넣지 않습니다 |
| 다른 그룹 값 | 모듈 output 참조가 우선입니다(예시 D). 순환 참조라 data source로 조회하는 경우에만 읽는 쪽 그룹이 자기 키로 둡니다. 다른 그룹의 키를 참조하지 않습니다 |
| 이름 기반 import | 자원 이름이 import `id`이고 이름이 공개돼도 되면 그룹 값 키를 만들지 않고 코드에 적습니다 |

**그룹별 키 표(초안)**. 그룹 담당이 재조사해 키가 달라지면 이 표를 같은 PR에서 고칩니다. 타입은 모듈 `variable "group_vars"` 선언과 같아야 합니다

| 그룹 | 키 | 타입 | 용도 |
| --- | --- | --- | --- |
| network | `vpc_id` | string | VPC import. main 라우트 테이블(`aws_default_route_table`)도 이 값으로 import |
| network | `internet_gateway_id` | string | 인터넷 게이트웨이 import |
| network | `default_network_acl_id` | string | 기본 Network ACL(`aws_default_network_acl`) import |
| network | `public_subnet_ids`, `private_subnet_ids` | map(string), 키 `a`·`c` | 서브넷 import |
| network | `route_table_ids` | map(string), 키 `public`·`private` | 라우트 테이블 import. main은 `aws_default_route_table`이라 키가 없습니다 |
| network | `security_group_ids` | map(string), 키 `alb`·`alb_to_ec2`·`cf_to_ec2`·`rds`·`ec2_to_rds`·`ssh` | 보안 그룹 import |
| network | `ingress_rule_ids` | map(string), 키 `alb`·`alb_to_ec2`·`cf_to_ec2`·`rds` | SSH 외 인바운드 규칙 import(보안 그룹마다 1개) |
| network | `egress_rule_ids` | map(string), 키 `alb`·`alb_to_ec2`·`cf_to_ec2`·`rds`·`ec2_to_rds`·`ssh` | 아웃바운드 규칙 import(보안 그룹마다 1개) |
| network | `ssh_rule_ids`, `ssh_allowed_cidrs` | map(string), 키 `ops_1` | SSH 인바운드 규칙 import·허용 CIDR. 허용 IP 1개 = 키 1개(2026-10-26 재조사 기준 1개). 키를 추가·삭제할 때는 두 맵과 `envs/prod/network.tf`의 `ssh_rule_descriptions`(규칙 설명)를 함께 고칩니다. 설명에 키가 없으면 plan이 사전 검사(precondition) 오류로 멈춥니다 |
| iam | `distribution_ids` | map(string), 키 `www`·`dev`·`admin` | 프론트 배포 정책의 CloudFront 무효화 대상 ARN 조립. `dev`는 이미 삭제된 배포이며 현행 정책 그대로 import합니다. 롤·정책·인라인 정책·인스턴스 프로파일은 이름 기반 import, ARN의 계정 ID는 `var.expected_account_id`로 조립합니다 |
| params | 없음 | - | 파라미터 이름이 import `id` |
| storage | `frontend_distribution_ids` | map(string), 키 `www`·`admin` | 버킷 정책용 CloudFront 배포 조회(STO-01-05) |
| storage | `archive_distribution_id` | string | 아카이브 버킷 정책용 이미지 CloudFront 배포 조회(#246) |
| compute | `instance_ids` | map(string), 키 `ec2_a`·`ec2_b` | 인스턴스 import |
| compute | `eip_allocation_id`, `eip_association_id` | string | EIP import |
| compute | `target_group_arn` | string | 대상 그룹 import |
| database | 없음 | - | 이름 기반 import. 암호화 키는 `data "aws_kms_alias"`(`alias/aws/rds`)로 조회 |
| cdn | `distribution_ids` | map(string), 키 `api`·`www`·`admin` | 배포 import |
| cdn | `oac_ids` | map(string), 키 `www`·`admin` | OAC import |
| cdn | `web_acl_arns` | map(string), 키 `api`·`www`·`admin` | 연결된 웹 ACL 지정 |
| deploy | 없음 | - | 이름 기반 import |
| obs | `alert_emails` | map(string), 키 `ops_1`·`ops_2` | 경보 수신 이메일(웹훅 URL은 시크릿이라 키가 없습니다). 기존 서울 구독 2개와 같은 주소 |
| obs | `alert_subscription_ids` | map(string), 키는 `alert_emails`와 같습니다 | 기존 서울 이메일 구독 import(구독 ARN 끝의 ID 부분) |
| obs | `distribution_ids` | map(string), 키 `api`·`www` | `api`: CloudFront 5xx 경보 대상 배포(OBS-01-04). `www`: 홈페이지 4xx 비율 경보 대상(#162, #192). cdn 그룹 import 뒤 output 참조로 바꾸면 삭제 |

- data source(`aws_route53_zone`, `aws_acm_certificate` 등)로 조회할 수 있는 값은 키를 만들지 않습니다(1-1절 2번)
- 키 이름 변경·삭제는 그 키를 쓰는 코드가 없을 때만 하고, 파라미터 갱신은 관리자가 합니다
- 그룹 값 키와 모듈 output은 이름이 같아도 별개입니다. 그룹 값은 import용 입력(자원 ID), output은 모듈이 내보내는 결과(1-1-2절). 예: `private_subnet_ids`는 양쪽에 있습니다

### 1-1-2. 그룹 간 output 계약

다른 그룹이 쓰는 값은 모듈 output으로 내보내고(예시 D), 소비 그룹은 `module.<그룹>.<output>`으로 참조합니다. 이름·타입은 아래 표가 기준입니다. 기준일 2026-10-06, `docs/records/inventory.md`(Phase 0 조사)와 대조했습니다. 재조사(3절 2단계)에서 달라지면 소비 그룹과 합의해 이 표를 같은 PR에서 고칩니다

규칙

- 여러 개 값은 `map(string)`으로 내보냅니다. 키는 가용 영역(`a`·`c`), 보안 그룹 역할, 버킷 역할(`www`·`admin`) 같은 이름입니다. list는 쓰지 않습니다. list가 필요한 자원 속성(DB 서브넷 그룹 등)은 소비 모듈 안에서 `values()`로 바꿉니다
- 소비 그룹이 없는 output은 만들지 않습니다. 필요해지면 그때 소비 그룹이 요청합니다
- 공인 IP·EC2 퍼블릭 DNS가 값에 들어가는 output은 `sensitive = true`를 붙입니다. PR CI plan 코멘트가 공개되기 때문입니다
- output 이름을 바꾸면 소비 그룹 코드도 같은 PR에서 고치거나, 소비 그룹 PR보다 먼저 머지합니다
- 선행 그룹 output이 아직 없을 때: 후행 그룹은 모듈 변수를 default 없이 선언하고(1-0-1절), 선행 그룹 브랜치를 자기 브랜치에 합쳐 로컬 plan을 맞춥니다. `envs/prod/<그룹>.tf`의 모듈 호출은 선행 PR이 머지된 뒤 올립니다

| 출처 | output | 타입 | 소비 그룹·용도 |
| --- | --- | --- | --- |
| network | `vpc_id` | string | compute(ALB), database |
| network | `public_subnet_ids` | map(string), 키 `a`·`c` | compute(EC2 서브넷 CMP-01, ALB 서브넷 CMP-02) |
| network | `private_subnet_ids` | map(string), 키 `a`·`c` | database(DB 서브넷 그룹) |
| network | `security_group_ids` | map(string), 키 `alb`·`alb_to_ec2`·`cf_to_ec2`·`rds`·`ec2_to_rds`·`ssh` | database(`rds`), compute(EC2·ALB용 키) |
| iam | `ec2_instance_profile_name` | string | compute(EC2) |
| iam | `codedeploy_service_role_arn` | string | deploy |
| storage | `bucket_regional_domain_names` | map(string), 키 `www`·`admin`·`archiving` | cdn(S3 origin) |
| storage | `bundle_bucket_name` | string | deploy(배포 번들 output 전달, STA-10 계약 검사용). CodeDeploy 리소스는 참조하지 않으며 STO-01 머지 뒤 별도 PR에서 연결 |
| compute | `ec2_a_id`, `ec2_b_id` | string | obs(상태 검사 경보) |
| compute | `ec2_names` | map(string), 키 `ec2_a`·`ec2_b`(Name 태그 값) | obs(경보 대상 조회) |
| compute | `ec2_a_public_dns` | string, `sensitive = true` | cdn(api origin, CDN-02) |
| compute | `alb_dns_name` | string, 시즌 off면 null | cdn(api origin, 시즌 on) |
| compute | `alb_arn_suffix`, `target_group_arn_suffix` | string, `alb_arn_suffix`는 시즌 off면 null | obs(시즌 경보·대시보드) |
| compute | `target_group_arn` | string | params(`TARGET_GROUP_ARN`) |
| database | `db_instance_identifier` | string | obs(RDS 경보), params(`RDS_IDENTIFIER`) |
| cdn | `api_distribution_id` | string | params(`CLOUDFRONT_DIST_ID`) |
| deploy | `application_name`, `deployment_group_name` | string | backend workflow 배포 계약 검사(STA-10) |
| params, obs | 없음(obs의 테스트용 output 2개 제외) | - | - |

- compute 인스턴스(EC2-A·B)가 쓰는 서브넷: EC2-A는 public subnet 2a, EC2-B는 public subnet 2c에 있습니다(2026-10-26 NET-01 재조사, `docs/records/inventory.md` 2절). compute는 `public_subnet_ids`를 사용합니다
- Target Group ARN은 소비 그룹이 없어 output을 만들지 않습니다(그룹 값 `compute.target_group_arn`은 import용으로 별개)
- storage ↔ cdn은 순환이므로 storage 쪽이 data source로 CloudFront를 조회합니다(1-1절 2번, `23-sto.md` STO-01-05). cdn → storage output 참조는 그대로 둡니다

### 1-2. 그룹 값을 plan 때 읽어 오는 원리

1-1절 3번의 그룹 값은 data source로 읽습니다. data source는 state에 저장되지 않고 plan마다 AWS에서 새로 조회됩니다. 관리자가 파라미터를 고치면 다음 plan부터 로컬·PR CI 모두에 반영됩니다

```hcl
# envs/prod/locals.tf (요약)
data "aws_ssm_parameter" "group_vars" {
  name = "/boaz/terraform/group-vars"
}

locals {
  group_vars = jsondecode(data.aws_ssm_parameter.group_vars.insecure_value)
}
```

| 순서 | `terraform plan` 실행 때 일어나는 일 |
| --- | --- |
| 1 | `envs/prod/`의 모든 `.tf`를 읽습니다(`locals.tf`의 data 블록 포함) |
| 2 | AWS provider가 자격 증명을 정합니다. 로컬은 `AWS_PROFILE=boaz`, PR CI는 OIDC로 받은 plan 역할 |
| 3 | provider가 `ssm:GetParameter`로 파라미터 값을 가져옵니다 |
| 4 | JSON 문자열을 `jsondecode`로 객체로 바꿔 `local.group_vars`에 둡니다 |
| 5 | 그룹 코드의 `local.group_vars.<그룹>.<키>` 자리에 실제 값이 들어갑니다 |
| 6 | 값이 채워진 설정을 state·실제 AWS와 비교해 plan 결과를 출력합니다 |

- `insecure_value`를 쓰는 이유: `value`는 sensitive로 표시되어 import `id`·`cidr_blocks`까지 sensitive가 전파됩니다. 이 파라미터는 시크릿이 아닌 String 유형입니다. SecureString이면 `insecure_value`가 비어 `locals.tf`의 검사(postcondition)가 "String 유형이어야 함" 오류로 plan을 중단합니다
- 테스트(`envs/prod/tests/season.tftest.hcl`)는 AWS에 요청하지 않는 mock provider로 실행되며 이 data source 값을 가짜 JSON 객체로 지정합니다
- **그룹 담당이 할 일**: 그룹 값 키를 처음 쓰는 PR에서 `envs/prod/tests/season.tftest.hcl`의 자기 그룹 부분을 같은 PR에서 수정합니다
  1. `override_data`의 `jsonencode({ ... })` 안에 자기 그룹 키와 가짜 값을 추가합니다. 타입(맵·문자열)은 1-1-1절 표와 같게 하고, 값은 실제 ID 형식을 흉내 내지 않고 `fake-`로 시작하게 씁니다
  2. import 블록이 있으면 import 대상 자원마다 `override_resource`를 추가합니다. `target`은 `module.<그룹>.<자원 주소>`입니다. `for_each` 자원은 자원 한 개당 한 블록이면 됩니다. 주소를 잘못 적으면 경고만 나고 통과하므로 자원 주소를 정확히 적습니다
  3. 로컬에서 `terraform -chdir=envs/prod init -backend=false -lockfile=readonly` 뒤 `terraform -chdir=envs/prod test`로 통과를 확인합니다(부록 A-3)
  - 원인: 테스트는 AWS에 요청하지 않는 mock provider를 쓰고 그룹 값도 가짜 값으로 지정합니다. 그룹 코드가 가짜 값에 없는 키를 참조하면 "Unsupported attribute"로, mock provider에서 import 블록을 평가하면 import 불가 오류로 실패합니다
  - `season.tftest.hcl`의 시즌 `run` 블록과 다른 그룹 구역은 수정하지 않습니다. 그 외 테스트가 실패하면 STA 담당에게 요청합니다

## 2. apply 순서 규칙

import는 한 번에 한 그룹만 apply하며 관리자만 수행합니다. PR을 머지하기 전에 `APPLY_AUTO_START`가 꺼져 있는지 확인합니다. 켜져 있으면 머지할 때 apply workflow가 시작되어 아래 순서와 겹칩니다(decisions.md "apply 실행 주체", "Phase 2 게이트 범위")

- `import-log.md`의 그룹 상태는 `대기` → `작업 중` → `apply 중` → `완료` 네 단계입니다
  - `작업 중`: 재조사·코드 작성·plan 맞추기·PR 리뷰. 여러 그룹이 동시에 있어도 됩니다
  - `apply 중`: 관리자가 머지·apply를 실행하는 동안. 동시에 `apply 중`인 그룹은 최대 1개
- apply는 `apply 중`으로 먼저 적은 그룹부터 합니다
- 머지·apply 순서(관리자)
  1. `import-log.md`에 `apply 중` 기록
  2. PR 머지
  3. `main` 최신 커밋에서 `plan -out=plan.bin`
  4. 그 plan 파일로 로컬 게이트 실행(부록 A-1). 통과한 경우만 진행
  5. 같은 plan 파일로 apply
  6. 같은 커밋에서 다시 plan해 "No changes" 확인
  7. apply 결과 요약을 그룹 이슈와 apply한 PR에 코멘트로 남깁니다
  8. 이어서 apply할 그룹이 없으면 state를 맞추고 `LAST_APPLIED_SHA`를 갱신합니다(`docs/guides/operations.md` 4절 "state 맞추기", "기준 커밋 갱신")
  - 3~7단계는 반드시 `scripts/apply-group.sh <그룹> <이슈 번호>`로 실행합니다(부록 A-1). `terraform apply`를 직접 실행하지 않습니다(8단계의 `-refresh-only` 적용은 예외). 직접 실행하면 로컬 게이트·다른 그룹 자원 검사·No changes 확인·이슈 기록을 건너뛸 수 있기 때문입니다
- 머지 뒤 `main`에서 apply하는 이유: 브랜치에서 apply하고 나중에 머지하면, 그 사이 다른 그룹의 plan에 이 그룹 자원이 코드에 없어 삭제로 나옵니다
- 로컬 게이트가 필수인 이유: PR CI의 게이트는 관리자가 실제로 apply하는 plan 파일을 검사하지 않습니다
- 안전 게이트(`scripts/plan_gate.py`)가 차단하는 것

| 규칙 | 차단 대상 |
| --- | --- |
| G1 | 보호 자원(RDS·EC2·EIP와 연결·CloudFront·Route53 레코드·영역·S3 버킷) 삭제·교체 |
| G2 | 시크릿 노출(RDS 비밀번호 변경, 시크릿을 state에 저장하는 설정, sensitive output) |
| G3 | `0.0.0.0/0`·`::/0`에서 80·443 외 포트를 여는 inbound 규칙 추가·변경 |
| G4 | Phase 2 동안 보호 자원 밖을 포함한 모든 자원의 삭제·교체 |
| G5 | 원본 주소가 미확정인 CloudFront 배포 생성·변경(ALB 생성과 api 원본 전환을 한 plan에 넣은 경우 등) |

- 게이트는 신규 생성(create)·설정 변경(update)·import·`removed` 블록(forget)은 통과시킵니다. "그 그룹의 import와 승인된 변경만 있는지"는 사람이 plan 요약을 보고 확인합니다. 다른 그룹 자원의 변경이 하나라도 보이면 멈추고 `main` 최신 상태부터 다시 확인합니다
- apply 대기가 겹치면 2026-12-07 시즌 동결 전 마감이 걸린 두 순서를 먼저 apply합니다(decisions.md): ① STO-01 → CDN-02 1단계 → CDN-03(관리자 페이지 오픈), ② IAM-02 → CMP-01 → CMP-02(시즌 전환). 2026-12-23부터 CDN-02는 단계를 나누지 않고 CMP-02 apply 뒤에 한 번에 apply합니다(decisions.md "CDN-02 진행 단위"). 나머지(OBS·NET·IAM-03·RDB·DEP 등)는 그 사이에 apply합니다
- `apply 중`인 동안 다른 PR은 머지하지 않습니다
- apply가 일부 자원만 반영하고 실패하면 원인을 고친 뒤 같은 스크립트를 다시 실행합니다. 이미 반영된 자원은 plan에서 빠져 건수가 줄어드므로, 건수 대신 남은 항목이 모두 처음 승인된 import·변경에 들어 있고 새로 생긴 생성·교체·삭제가 없는지 확인합니다. 실패 시각과 남은 건수를 `import-log.md`에 적고 3절 8단계 "No changes."로 마무리합니다
- `Apply Ready` 통과는 `main` 룰셋이 강제합니다(`operations.md` 1절). `apply 중` 동안 머지 금지는 GitHub가 강제하지 않으며 사람이 지키는 규칙입니다
- 기다리는 사람은 plan만 실행하며 코드를 맞춥니다. plan도 state 잠금을 잡으므로 `-lock-timeout=5m`을 붙입니다. `-lock=false`는 쓰지 않습니다
- 잠금이 오래 풀리지 않으면 잠금을 잡은 사람에게 먼저 확인합니다. 강제 해제·state 복구의 운영 기준은 `operations.md`(5·6절)이며, 아래는 import 작업 중 요약입니다
  1. 오류 메시지의 Lock ID·Who·Created 확인
  2. 잠금을 잡은 사람에게 연락해 terraform 프로세스 종료 확인
  3. `import-log.md`에 해제 사유·Lock ID·시각 기록
  4. `terraform -chdir=envs/prod force-unlock <Lock ID>`
  5. 바로 `terraform -chdir=envs/prod plan -input=false`로 state 확인. plan에 이상이 있으면 state를 되돌리지 않고 `operations.md` 6절(state 복구) 절차를 따릅니다

### 2-1. 최종 일치 확인과 `default_tags` 적용(STA-09)

최종 일치 확인은 모든 그룹이 `완료`가 된 뒤 `envs/prod` 전체 plan으로 합니다. 통과하면 Phase 2 import를 마친 것으로 봅니다.

- 부록 A-1처럼 저장소 밖에 만든 plan JSON으로 `python3 scripts/check_import_convergence.py <plan.json> --require-all-groups --post-apply`를 실행합니다
- 생성·수정·삭제·교체나 apply하지 않은 import가 하나라도 있거나, 9개 그룹 중 빠진 그룹이 있으면 실패합니다. 오류가 났거나 `-target`으로 일부만 만든 plan도 실패합니다
- 통과는 Terraform이 관리하는 자원에 변경이 없다는 뜻입니다. 콘솔에서 추가한 보안 그룹 규칙·IAM 정책 연결, WAF 규칙, `ignore_changes` 속성, `bootstrap`은 이 확인에 들어가지 않습니다
- PR CI plan에는 obs Lambda 2개의 `environment` 변경이 항상 나오므로, 판정은 관리자의 로컬 plan으로 합니다
- plan에 `-refresh=false`를 쓰지 않습니다. 실제 자원을 조회하지 않아도 검사를 통과하고, plan JSON으로는 이 옵션을 썼는지 구분할 수 없습니다

`default_tags`는 최종 일치 확인을 통과한 뒤 태그 전용 PR로 적용합니다.

- PR 범위: `envs/prod/providers.tf`의 두 provider에 `Project=boaz`, `Environment=prod`, `ManagedBy=terraform`, `Repository=BOAZ-website/product-infra`만 추가합니다. 다른 변경은 섞지 않습니다
- 허용하는 plan: 모든 변경이 `update`이고, 바뀌는 속성이 `tags`·`tags_all`뿐입니다(블록 안의 `tags_all` 포함)
- 멈추는 경우: 생성·삭제·교체나 다른 속성 변경이 나온 경우, 기존 태그의 값이 바뀌거나 빠지는 경우. 특히 `app=boaz-api`는 CodeDeploy 배포 대상을 정하는 태그이므로 그대로여야 합니다
- 값 확인: apply 전에 관리자의 로컬 `terraform plan` 본문에서 바뀌는 태그 값을 확인합니다. `plan_gate.py`는 `app` 태그가 빠지는 `update`도 통과시킵니다. 요약에는 속성 이름만 나와, 볼륨 크기 변경과 볼륨 태그 추가가 똑같이 `root_block_device`로 보입니다. `scripts/apply-group.sh`도 plan 본문을 보여 주지 않습니다
- 판정 기준: CI plan에는 Lambda `environment` 차이가 항상 나오므로, 태그만 바뀌는지도 로컬 plan으로 판정합니다
- apply: `scripts/apply-group.sh`로 그룹을 하나씩 진행합니다. 모두 끝나면 최종 일치 확인을 다시 실행합니다
- 순서: network → iam → storage → database → compute → deploy → cdn → obs → params. 뒤 그룹이 앞 그룹의 output을 참조하므로, 순서가 바뀌면 앞 그룹의 변경이 plan에 섞여 스크립트가 멈춥니다. 다른 그룹의 변경이 보이면 그 그룹부터 적용합니다
- 태그를 붙일 수 없는 자원은 종류와 사유를 `docs/records/import-log.md`에 적습니다

안전 게이트 G4는 최종 일치 확인 뒤에도 그대로 둡니다. 태그 적용은 수정만 하므로 예외가 필요하지 않습니다. 시즌 ALB 삭제 예외는 SEA-03, 그 밖의 예외와 해제는 STA-11에서 정합니다(decisions.md "Phase 2 게이트 범위").

## 3. 작업 순서

| 단계 | 할 일 | 완료 확인 방법 |
| --- | --- | --- |
| 1. 착수 선언 | `import-log.md`에 상태 `작업 중`, 담당 역할, 시작 시각을 적어 import-log.md만 고치는 PR로 올립니다. 브랜치 `feat/import-<그룹>`을 `main`에서 만듭니다 | import-log.md 해당 행 갱신 |
| 2. 직전 재조사 | 그 그룹 자원만 AWS CLI 읽기 명령으로 다시 조사해(부록 A-4) `inventory.md` 갱신. 시크릿 값은 조회하지 않습니다. 새 그룹 값 키가 필요하면 이 단계 끝에 1-1절 3번 절차로 요청하고, 관리자가 파라미터를 갱신하기 전에는 3단계로 넘어가지 않습니다 | inventory 갱신 시각이 착수 이후 |
| 3. 코드 작성 | `-generate-config-out`으로 초안을 만들고(부록 A-2), 1-1절 규칙대로 ID·ARN·IP를 바꿔 `modules/<그룹>/`로 옮깁니다. import 블록의 `to`를 `module.<그룹>.<자원>`으로 바꿉니다. `generated.tf`는 삭제. obs는 import 없이 명세대로 새 자원을 작성합니다 | `validate` 통과, `.tf`에 자원 ID·IP 없음 |
| 4. 보호 설정 | 보호 대상 자원에 `prevent_destroy` 추가. 재생성을 일으키는 속성은 실제 값과 똑같이 맞춥니다 | 코드에 `prevent_destroy` 존재 |
| 5. plan 맞추기 | `git merge origin/main`으로 최신 `main`을 반영한 뒤 로컬 plan(부록 A-1). 차이가 0이 될 때까지 코드 수정. 삭제·교체가 나오면 즉시 멈춥니다(4절) | import만 있고 변경·교체·삭제 0건(예외는 아래) |
| 6. PR | base `main`, 제목 `[Feat] network 그룹 import` 형식, PR 템플릿 작성. plan 결과는 PR CI 요약 코멘트로 대체하고 plan 원문은 붙이지 않습니다. 요청한 그룹 값 키가 모두 갱신됐는지 확인하고 PR 본문에 키 이름만 적습니다. 리뷰어 1명 이상에게 리뷰를 요청합니다 | 승인 1명, `Apply Ready` 통과 |
| 7. 머지·apply | 이슈 코멘트로 관리자에게 apply 요청. 관리자가 2절 순서로 머지 뒤 `scripts/apply-group.sh`로 apply | 로컬 게이트 통과, apply 결과가 5단계 기준과 같습니다 |
| 8. 최종 확인 | `main` 같은 커밋에서 다시 plan | 출력에 "No changes." |
| 9. 기록 | `import-log.md`에 대상 자원, plan 결과 문구, 남은 차이, 관리 제외 항목과 사유 기록. 상태 `완료`(import-log.md만 고치는 PR) | import-log.md 해당 행 갱신 |

- 완료 기준 예외(5·7단계)
  - obs(OBS-01): 기존 자원 import가 없습니다. plan에 신규 생성(create)만 있고 변경·교체·삭제 0건
  - CDN-02: import 11건과 변경(update) 2건만 있고 생성·교체·삭제 0건. 변경은 www 함수(#191 로그에서 가용성 점검 요청 제외, 주석·설명 문구 변경. apply하면 운영에 게시됩니다)와 api 배포(설정값은 같고 sensitive 표시만 추가). plan 요약에서 api 배포 옆에 속성 이름이 나오면 실제 값이 바뀌거나 미정인 것이므로 멈춥니다. 요약은 www 함수의 바뀐 내용을 보여 주지 않으므로, apply 직전에 `aws cloudfront get-function --name <함수 이름> --stage LIVE <저장소 밖 파일 경로>`로 받은 운영 코드를 `modules/cdn/functions/www-spa-rewrite.js`와 `diff`해 차이가 가용성 점검 요청 제외 조건과 주석뿐인지 확인합니다. 받은 파일은 되돌리기용으로 보관합니다
  - RDB-01: import 3건과 인스턴스 변경(update) 1건만 있고 생성·교체·삭제 0건. update는 AWS에 저장되지 않는 Terraform 전용 속성 3개(`skip_final_snapshot`, `final_snapshot_identifier`, `apply_immediately`)만 허용합니다. plan 요약에서 인스턴스 옆에 다른 속성 이름이 나오면 실제 DB 설정이 바뀌는 것이므로 멈춥니다
  - CDN-03: import된 CloudFront의 설정 변경. plan에 명세서가 정한 설정 변경(update)과 승인된 관리자 SPA 함수 생성(create) 1건(#160)만 있고 교체·삭제 0건. PR 본문에 변경 항목을 적고 리뷰를 받은 뒤 머지합니다
  - CDN-03-01(WAF 규칙)은 추가하지 않기로 결정했습니다(decisions.md "관리자 로그인 API용 WAF 규칙(CDN-03-01)"). WebACL은 참조만 하므로 plan에 나오지 않습니다
  - 모든 경우에 apply 뒤 8단계 "No changes."는 같게 적용합니다
- 로컬 plan과 PR CI plan의 차이
  - PR CI는 PR 브랜치를 그 시점 `main`에 합친 결과(`refs/pull/<번호>/merge`)로 plan합니다. 코멘트의 "커밋 xxx"는 브랜치 최신 커밋이지만 plan 대상은 합친 결과입니다
  - 로컬 plan은 현재 브랜치 그대로 plan합니다. 브랜치가 오래되면 그 사이 apply된 다른 그룹 자원이 삭제로 나옵니다. 5단계에서 `main`을 먼저 합쳐 이를 막습니다
  - `main`이 바뀐 뒤 CI plan을 다시 보려면 Actions에서 workflow를 다시 실행합니다
- PR CI 작업과 실패 시 할 일

| 작업 | 실패 시 할 일 |
| --- | --- |
| Sensitive Info Check, Gitleaks | 값을 지우고 커밋을 다시 만듭니다. 우회하지 않습니다 |
| Terraform Format | `terraform fmt -recursive` 후 커밋 |
| Terraform Validate | 로컬 validate·test 재현(부록 A-3). 테스트 mock 문제면 자기 그룹의 가짜 값·`override_resource`를 추가합니다(1-2절) |
| TFLint | 부록 A-3 명령으로 재현해 수정 |
| Python Tests | 부록 A-3 명령으로 재현 |
| Terraform Plan (envs/prod) | PR 코멘트의 사유 확인. 게이트 차단이면 4절 |
| Apply Ready | 위 작업이 모두 성공해야 통과합니다 |

## 4. 멈춰야 하는 경우

아래 중 하나라도 해당하면 작업·머지·apply를 멈춥니다

- plan에 어떤 자원이든 삭제(delete)·교체(replace)가 나온 경우. 보호 자원이 아니어도 Phase 2 동안은 G4로 차단됩니다
- 안전 게이트가 PR CI나 로컬에서 실패한 경우
- 로컬 plan에 다른 그룹 자원의 변경이 나온 경우(`main`을 합친 뒤에도 남을 때)
- plan 출력에 비밀번호·시크릿 값이 보이는 경우. 출력을 어디에도 붙이지 않습니다
- 시크릿을 조회해야만 진행되는 경우
- 조사로 확정되지 않은 식별자를 써야 하는 경우(추정값 사용 금지)
- 12월 시즌 동결 기간(2026-12-07부터 운영진의 서류 평가가 끝날 때까지. 기준은 engineering-playbook `products/infra.md` "동결")이거나 2027-01 출결 기능 배포 주인 경우(OPS-03-04)

멈추면 PR(PR이 없으면 티켓 이슈)에 상황을 적고 STA 담당·관리자·해당 그룹 담당이 함께 확인합니다. plan 원문 대신 PR CI 요약 코멘트의 자원 주소와 사유만 적습니다

## 5. 그룹 PR 리뷰 체크리스트

리뷰어는 아래 항목을 모두 확인한 뒤 승인합니다

- [ ] 수정 파일이 자기 그룹 파일(1절 표)과 `inventory.md`의 자기 그룹 부분뿐
- [ ] 착수 기록(`import-log.md` `작업 중`)이 `main`에 있습니다. `완료` 기록은 apply 뒤 작은 PR로 올립니다
- [ ] PR CI plan 요약에 변경·교체·삭제가 0건(obs는 create만, CDN-02는 3절 예외의 update 2건만, RDB-01은 3절 예외의 인스턴스 update 1건만, CDN-03은 명세의 update와 관리자 SPA 함수 create 1건만). 다른 그룹 자원이 나오지 않습니다(나오면 `main` 변경 뒤 workflow 재실행 요청)
- [ ] 보호 대상 자원에 `prevent_destroy`가 있습니다
- [ ] 코드에 시크릿 값, 계정 ID, 개인 IP, 자원 ID(`vpc-`·`subnet-`·`sg-`·`sgr-`·`i-`·`ami-`·CloudFront 배포 ID·Route53 영역 ID 등)가 없습니다. 자원 이름·`for_each` 키에도 없습니다
- [ ] PR 본문에 plan 원문이 붙어 있지 않습니다
- [ ] 새 그룹 값 키가 있으면 본문에 키 이름이 있고 파라미터가 갱신됐습니다(1-1절 3번). 키 이름이 규칙(1-1-1절)을 따르고 키 표·`season.tftest.hcl`(가짜 값·`override_resource`)이 같은 PR에서 갱신됐습니다
- [ ] 명세서의 그룹 고유 기능이 모두 반영됐습니다

---

## 부록 A. 명령 모음

모든 명령은 저장소 루트에서 실행합니다. 모듈 폴더에서는 init·plan을 실행하지 않습니다. `-chdir`를 쓰면 `-out=plan.bin`·`-backend-config=backend.hcl`은 `envs/prod/` 기준 경로입니다

### A-1. plan과 로컬 게이트

```bash
export AWS_PROFILE=boaz
git fetch origin +refs/heads/main:refs/remotes/origin/main && git merge --ff origin/main   # 로컬 plan 전 최신 main 반영(3절 5단계)

# 최초 1회, module 블록을 추가·변경한 뒤에도 다시 실행
terraform -chdir=envs/prod init -input=false -lockfile=readonly -backend-config=backend.hcl

terraform -chdir=envs/prod validate
terraform -chdir=envs/prod plan -input=false -lock-timeout=5m -out=plan.bin

# 로컬 게이트. plan JSON에는 값이 평문으로 들어가므로 저장소 밖에 두고 확인 뒤 지움
terraform -chdir=envs/prod show -json plan.bin > /tmp/plan.json
python3 scripts/plan_gate.py /tmp/plan.json   # 위반 있으면 exit 1
rm -f /tmp/plan.json envs/prod/plan.bin
```

- 관리자는 apply 직전에 apply할 plan 파일로 이 게이트를 반드시 실행합니다(2절)

**관리자 apply(2절 3~7단계)**

apply는 이 스크립트로만 실행합니다. `terraform apply`를 직접 실행하지 않습니다(2절 8단계의 `-refresh-only` 적용은 예외)

```bash
git fetch origin +refs/heads/main:refs/remotes/origin/main && git switch main && git merge --ff-only origin/main
AWS_PROFILE=boaz scripts/apply-group.sh iam 51   # <그룹> <이슈 번호>
```

- `compute`·`database`·`cdn`은 스크립트의 동결 그룹이라 `ALLOW_FROZEN_GROUP=1`을 붙여야 실행됩니다. 동결 기간(동결 시작일부터 종료일까지)에는 붙이지 않습니다. 예외는 `docs/guides/operations.md` 3절을 따릅니다. 시즌 전환 스크립트가 바꾼 자원을 apply가 되돌립니다

```bash
ALLOW_FROZEN_GROUP=1 AWS_PROFILE=boaz scripts/apply-group.sh cdn 62   # 동결 그룹, 동결 기간 사용 금지
```

- 순서: `main` 최신 커밋 확인 → `-target=module.<그룹>` plan 파일 생성 → 로컬 게이트 → 요약 출력 → `yes` 입력 → 같은 plan 파일로 apply → 다시 plan해 "No changes" 확인 → 요약을 그룹 이슈와 apply한 PR(`main` 최신 커밋을 머지한 PR, 직접 push면 건너뜁니다)에 코멘트
- 멈추는 경우: `main`이 아니거나 `origin/main`과 다름, 작업 트리에 변경 있음, 게이트 위반, plan에 다른 그룹 자원 있음, `yes` 외 입력, apply 뒤 plan에 변경 남음
- `-target`을 쓰는 이유: `main`에 apply 전 그룹이 둘 이상 머지된 경우에도 한 번에 한 그룹만 apply하기 위함입니다
- plan 파일·JSON은 임시 폴더에 두고 끝나면 지웁니다. 이슈 코멘트는 PR CI 코멘트와 같은 요약(주소·개수만, 값 없음)

### A-2. 코드 초안 생성(`-generate-config-out`)

초안 생성에는 두 가지 제한이 있습니다

- root 주소만 됩니다. 모듈 주소(`module.network.…`)는 "Only resources within the root module are eligible for config generation" 오류
- `for_each` import는 안 됩니다. "The target resource does not use for_each" 오류. 여러 개인 자원도 import 블록을 하나씩 먼저 씁니다

1) `imports_network.tf`에 root 주소로 임시 작성

```hcl
import {
  to = aws_vpc.main
  id = local.group_vars.network.vpc_id
}

import {
  to = aws_subnet.private_a
  id = local.group_vars.network.private_subnet_ids.a
}
```

2) 초안 생성

```bash
terraform -chdir=envs/prod plan -input=false -generate-config-out=generated.tf
```

3) `envs/prod/generated.tf`의 자원을 `modules/network/`로 옮깁니다
   - ID·ARN·IP를 참조·data source·그룹 값으로 바꿉니다(1-1절)
   - 보안 그룹의 인라인 `ingress`·`egress`는 지우고 규칙별 리소스로 옮깁니다
   - 하나씩 생성한 자원(`private_a`, `private_c`)은 `for_each` 자원 하나(`aws_subnet.private`)로 합칩니다
4) 임시 import 블록을 예시 N-7 형태(`to = module.network.…`, 필요하면 `for_each`)로 바꿉니다
5) `generated.tf` 삭제 후 다시 확인

```bash
rm envs/prod/generated.tf
terraform -chdir=envs/prod init -input=false -lockfile=readonly -backend-config=backend.hcl
terraform -chdir=envs/prod validate
terraform -chdir=envs/prod plan -input=false -lock-timeout=5m
```

### A-3. 커밋 전 로컬 검사(자격 증명 불필요)

```bash
terraform fmt -recursive
bash scripts/check-sensitive.sh   # Windows Git Bash에서는 몇 분 걸릴 수 있음

# CI와 같은 validate·test. 이미 S3 backend로 init한 .terraform/과 섞이지 않게 데이터 디렉터리를 따로 씀
export TF_DATA_DIR=/tmp/tf-validate
terraform -chdir=envs/prod init -backend=false -input=false -lockfile=readonly
terraform -chdir=envs/prod validate
terraform -chdir=envs/prod test
unset TF_DATA_DIR

tflint --init --config "$PWD/.tflint.hcl" && tflint --recursive --config "$PWD/.tflint.hcl"

# Python 테스트. 가상 환경은 저장소 밖에 둠(.venv/는 gitignore 대상이 아님)
# CloudFront Function 시험이 node를 실행함. 없으면 https://nodejs.org 에서 24 버전을 먼저 설치함
node --version
python3.12 -m venv ~/.venvs/boaz-infra
~/.venvs/boaz-infra/bin/pip install --require-hashes --no-deps -r tests/requirements.txt
HYPOTHESIS_PROFILE=ci ~/.venvs/boaz-infra/bin/python -m pytest
```

### A-4. 그룹별 재조사 읽기 명령(3절 2단계)

모두 `--profile boaz`를 붙여 실행합니다. 조회 결과의 자원 ID·IP는 `inventory.md`(`docs/records/`)에만 적고 다른 문서·이슈·PR에는 옮기지 않습니다. `<…>`는 이름·ARN 자리이며 자원 ID는 명령에 직접 쓰지 않고 이름·태그 필터로 찾습니다

| 그룹 | 명령 |
| --- | --- |
| network | `ec2 describe-vpcs`, `ec2 describe-subnets`, `ec2 describe-route-tables`, `ec2 describe-internet-gateways`, `ec2 describe-security-groups`, `ec2 describe-security-group-rules`, `ec2 describe-network-acls` |
| iam | `iam list-roles`, `iam get-role --role-name <롤 이름>`, `iam list-attached-role-policies --role-name <롤 이름>`, `iam list-instance-profiles` |
| params | `ssm describe-parameters`(이름·type만, 값은 조회하지 않습니다), `ssm get-parameter --name /boaz/terraform/group-vars`(1-1절 3번) |
| storage | `s3api list-buckets`, `s3api get-bucket-policy --bucket <버킷명>`, `s3api get-bucket-versioning --bucket <버킷명>`, `s3api get-public-access-block --bucket <버킷명>`, `s3api get-bucket-encryption --bucket <버킷명>`. 객체 내용은 조회하지 않습니다 |
| compute | `ec2 describe-instances --filters Name=tag:app,Values=boaz-api`, `ec2 describe-addresses`, `elbv2 describe-load-balancers`, `elbv2 describe-target-groups`, `elbv2 describe-listeners --load-balancer-arn <ALB ARN>` |
| database | `rds describe-db-instances`, `rds describe-db-subnet-groups`, `rds describe-db-parameter-groups`. 비밀번호는 조회하지 않습니다 |
| cdn | `cloudfront list-distributions`, `cloudfront get-distribution-config --id <배포 ID>`, `route53 list-hosted-zones`, `route53 list-resource-record-sets --hosted-zone-id <영역 ID>`, `acm list-certificates --region us-east-1` |
| deploy | `deploy list-applications`, `deploy get-application --application-name <앱 이름>`, `deploy list-deployment-groups --application-name <앱 이름>`, `deploy get-deployment-group --application-name <앱 이름> --deployment-group-name <그룹 이름>` |
| obs | `cloudwatch describe-alarms`, `logs describe-log-groups`, `sns list-topics`(신규 생성 전 기존 자원 확인용) |

## 부록 B. 자주 묻는 질문

| 질문 | 답 |
| --- | --- |
| apply·그룹 값 갱신·잠금 해제는 어디에 요청하나 | 해당 티켓의 GitHub 이슈 코멘트로 관리자(Admin 그룹 운영진)에게 요청합니다 |
| 로컬 plan에는 다른 그룹 삭제가 나오는데 CI plan은 깨끗합니다 | 브랜치가 오래된 것입니다. `git merge origin/main` 후 다시 plan합니다(3절) |
| CI plan에만 다른 그룹 자원이 나옵니다 | `main`에 다른 그룹 머지가 들어온 뒤 apply 전일 수 있습니다. 관리자에게 확인하고 workflow를 다시 실행합니다 |
| CI plan에만 obs Lambda 2개(`discord_notify`·`health_check`)가 `update (environment)`로 나옵니다 | 권한 때문에 생기는 거짓 차이입니다. CI plan 역할은 `kms:Decrypt`가 거부돼(`bootstrap/ci_plan_role.tf`) KMS로 암호화된 Lambda 환경 변수를 읽지 못하고 빈 값으로 봅니다. 관리자 로컬 plan에서는 변경이 없으므로 apply 대상이 아닙니다. 다른 속성이 함께 나오면 실제 변경이므로 확인합니다(2026-12-07, #181) |
| plan이 "Unsupported attribute"로 멈춥니다 | 키 이름 오타를 먼저 확인합니다. 오타가 없으면 그룹 값 파라미터에 키가 없는 것이므로 1-1절 3번 절차로 요청합니다(요청 시점은 3절 2단계 직후) |
| init이 잠금 파일 때문에 실패합니다 | 새 provider가 필요한 경우입니다. STA 담당에게 잠금 파일 갱신을 요청합니다(1-0-1절) |
| Terraform Validate의 `terraform test`만 실패합니다 | 그룹 값 mock 문제일 수 있습니다. 자기 그룹의 가짜 값·`override_resource`를 `season.tftest.hcl`에 추가합니다(1-2절) |
| plan이 잠금을 못 얻습니다 | `-lock-timeout=5m`으로 다시 실행합니다. 계속되면 2절 순서로 관리자에게 요청합니다 |
| `aws login`·CLI 호출이 거부됩니다 | MFA를 등록했는지, MFA로 콘솔에 로그인한 세션에서 `aws login`을 했는지 확인합니다(0-1절). AWS CLI 2.32 이상인지 확인합니다 |
