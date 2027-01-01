# 운영 절차

기준일 2026-12-07, 결정: PM(2026-11-29), 7절은 인프라 담당(2026-12-02, #167, 2026-12-07 #179 개정), 3절 대상의 모집 기간 성능 저하는 PM(2026-12-07, #179), 관련 티켓: STA-11-03, STA-12

## 이 문서의 범위

- `envs/prod` 운영 중 룰셋·머지 게이트, hotfix, 동결 기간 hotfix, 동결 해제 뒤 첫 apply, drift 점검, state 잠금 고착 해제, state 복구, RDS 여유 메모리 경보 대응의 기준 절차를 정합니다
- 이 문서가 운영 기준입니다. 아래 문서와 내용이 다르면 이 문서를 따릅니다
  - `import-procedure.md` "2. apply 순서 규칙": import 그룹 작업 중 머지·apply 순서와 잠금 요약. 잠금 해제·state 복구는 이 문서 5·6절이 기준입니다
  - `season-runbook.md`: 시즌 전환(season-up/down) 실행 단계. 동결의 정의와 기간은 engineering-playbook `products/infra.md` "동결", 동결 중 예외 처리는 이 문서 3절이 기준입니다
- 9절은 평시(시즌 밖)에 EC2-A를 쓸 수 없을 때 예비 서버(EC2-B)를 투입하는 절차입니다(검증 전 초안)
- 10절은 서버 보안 업데이트를 앱과 커널에 반영하는 절차입니다(검증 전 초안)
- 11절은 서버, 공인 IP, CloudFront 배포를 없앨 때 DNS 레코드를 먼저 지우는 절차입니다
- 실행 주체: apply 권한자(Admin 그룹 운영진 중 apply를 맡은 사람). apply 권한자는 2명이며 실행과 확인은 서로 다른 사람이 맡습니다
- 계정 ID·자원 ID·ARN·IP는 `docs/records/` 밖에 적지 않습니다

## 1. 룰셋과 머지 게이트

| 룰셋 | 대상 | 내용 | 우회 |
| --- | --- | --- | --- |
| main 리뷰 | main | PR 필수, 승인 1명, 새 커밋 시 승인 무효화, code owner 리뷰, 대화 해결, merge commit만, 필수 검사 `repo-rule-keeper`, 강제 push·삭제 금지 | 없음 |
| main plan 게이트 | main | 필수 검사 `Apply Ready`(출처 GitHub Actions), strict(최신 브랜치 요구) 켬, code owner 리뷰 필수(승인 수 0, code owner만), 강제 push·삭제 금지 | 없음(`master`·조직 Owner 포함) |

- 동작: `master`를 포함한 모든 팀원은 승인 1명 + `Apply Ready` 통과가 필요합니다. CI 장애로 `Apply Ready`가 돌지 못하면 누구도 머지할 수 없습니다

- `Apply Ready`는 `ci.yml`의 `apply-ready` 잡. `pull_request`(base `main`)에서만 실행되고, sensitive·gitleaks·fmt·validate·tflint·python-tests·plan이 모두 성공해야 통과합니다. plan 잡의 안전 게이트가 보호 자원(RDS, S3, CloudFront) 삭제·교체를 막습니다. `terraform apply`는 실행하지 않으며 apply는 머지 뒤 승인 후 apply workflow나 관리자가 실행합니다(2절)
- `ci.yml`에서 `Apply Ready`를 조건부로 건너뛰게 바꾸지 않습니다(건너뛴 필수 검사는 통과로 처리됩니다)
- 승인 수는 0명에서 1명으로 늘었습니다
- 룰셋을 켜고 클래식 보호를 지우기 전 확인할 3가지
  1. plan 게이트 룰셋 우회 주체 없음
  2. `Apply Ready` 미통과 PR은 `master`도 머지 불가
  3. strict는 `main`에 걸려 있습니다
- 게이트 변경 운영 규칙(2026-11-29 범위 확대): `pull_request` 검사는 PR의 `ci.yml`·scripts로 실행되어 게이트를 약하게 고친 PR이 스스로 통과할 수 있습니다
  - 무력화할 수 있는 변경: Terraform 코드(`data "external"`은 plan 때 임의 프로그램을 실행할 수 있고 같은 잡에서 게이트 스크립트를 덮어쓸 수 있습니다), `scripts/` 새 파일(모듈 이름 가로채기), `tests/`·`pyproject.toml`·`pytest.ini`·`.gitleaks.toml`·`.tflint.hcl`·lock 파일
  - code owner 범위: 문서와 Terraform 코드(`*.tf`)를 뺀 모든 파일입니다. `/bootstrap/`과 `versions.tf`는 포함합니다
  - Terraform 코드를 뺀 이유: 봇이 승인한 장애 hotfix를 머지할 수 있게 하기 위해서입니다(#388). 일반 PR은 승인 1명이 그대로 필요합니다
  - 리뷰어 확인: 리뷰어는 `data "external"`처럼 plan 때 프로그램을 실행하는 코드가 있는지 확인합니다
  - CODEOWNERS 설정: `*`가 현 기수 엔지니어 팀(26&27기 `2nd-infra`, 27&28기 `3rd-engineer`, 28&29기 `4th-engineer`), `*.tf`·`/docs/`·`*.md`는 code owner 없음, `/bootstrap/`·`versions.tf`·`/.github/`(md 포함)는 다시 보호합니다
  - 하네스 파일 예외: `/.githooks/commit-msg`와 `/.github/PULL_REQUEST_TEMPLATE.md`는 게이트와 관계없는 하네스 파일이라 code owner가 없습니다(engineering-playbook 결정 0048)
  - 강제 방법: `main` 룰셋의 code owner 리뷰 필수로 GitHub가 강제하므로 code owner가 있는 파일을 고치는 PR은 `master`도 엔지니어 팀 다른 구성원의 승인이 필요합니다. 작성자 본인 승인은 인정되지 않습니다. 머지 뒤 감사 로그를 확인해도 됩니다
- 기수 이관 필수 절차: CODEOWNERS의 엔지니어 팀 이름 전체를 새 기수 엔지니어 팀으로 바꿉니다(26&27기 `2nd-infra` → 27&28기 `3rd-engineer` → 28&29기 `4th-engineer` → 이후 번호 1씩 증가). `.github/CODEOWNERS`를 고치는 PR로 하며, 새 팀에 이 저장소 쓰기 권한을 먼저 줍니다(engineering-playbook `org/handover.md` "부여와 회수 절차" 5-1)
- 비상 절차: 서비스운영팀장 부재 시 다른 Owner는 리뷰 룰셋만 잠시 고칠 수 있고 plan 게이트 룰셋은 고치지 않습니다
- 후속 과제(시즌 뒤)
  - `plan_gate.py`가 잡지 못하는 in-place 위험(IAM 권한 확대, 보안 그룹 개방 등)의 보안 스캔·규칙 추가
  - 게이트 검사를 기준 브랜치 코드로 실행하는 신뢰된 실행 경로로 옮겨 게이트 변경 PR이 스스로 통과하지 못하게 기술적으로 강제. 완료돼도 code owner 범위는 더 좁히지 않습니다. Terraform 코드는 plan과 apply 때 직접 실행되므로 code owner가 아니어도 리뷰가 계속 필요합니다
  - plan 잡에서 `python3 -I` 사용 검토

## 2. hotfix 경로

| 상황 | 처리 |
| --- | --- |
| hotfix(`hotfix/*` → `main` `[Hotfix]` PR) | 일반 PR과 같은 경로입니다. `Apply Ready` 통과 뒤 머지 → `main`에서 apply(apply 직전 재plan·`plan_gate.py`, 저장 plan 적용). 승인 조건은 표 아래를 따릅니다 |
| `Apply Ready`가 코드 문제로 실패 | 코드를 고칩니다 |
| CI가 돌 수 없는 장애 | 우회하지 않습니다. CI를 고치거나 재실행합니다. 재실행은 PR의 실패한 실행을 Actions 화면에서 전체 다시 실행(Re-run all jobs)하거나 PR 이벤트를 다시 일으킵니다(빈 커밋 push 또는 PR 닫았다 다시 열기). `workflow_dispatch`는 `pull_request` 조건이 아니라 PR의 `Apply Ready`를 다시 만들지 못하며, 실패한 잡만 재실행하는 방식은 쓰지 않습니다. 복구 완료 기준은 대상 PR의 필수 검사 통과입니다. 급한 복구는 콘솔·런북으로 먼저 합니다. 이 경우 동결 기간에도 사후 PR 기한은 CI 복구 뒤 24시간입니다. 장애 이슈에 콘솔 변경 목록(자원, 변경 내용, 담당, 시각)을 바로 기록하고, 사후 PR이 머지되기 전에는 이슈를 닫지 않습니다. 이 예외는 이 행에만 정의하고 다른 문서는 여기를 참조합니다 |

- 콘솔·런북으로 먼저 바꿀 때(동결 여부와 관계없음)
  - 바꾸기 전에 저장소 변수 `APPLY_AUTO_START`를 `false`로 바꾸고, 승인을 기다리는 apply 실행은 거절합니다
  - 이미 승인된 apply 실행은 변수를 꺼도 계속되며 콘솔에서 바꾼 내용을 되돌릴 수 있습니다. Actions에서 확인하고, 진행 중이면 취소하지 않고 끝날 때까지 기다립니다
  - 바꾼 내용을 코드에 반영하고 `-target` 없는 전체 plan에 변경이 없으면 `APPLY_AUTO_START`를 원래 값으로 되돌립니다. 끈 동안 머지한 변경은 다시 켜도 자동으로 시작되지 않으므로 수동 실행이나 `scripts/apply-group.sh`로 적용합니다
- hotfix 승인
  - 봇 승인: 열린 `[Hotfix]` 이슈 1개를 연결하고 `.tf`·`.md`만 고쳤으면 봇 승인만으로 머지할 수 있습니다(engineering-playbook 결정 0036)
  - 엔지니어 팀 승인: `scripts/`·`tests/`·`.github/`·검사 설정과 `bootstrap/`·`versions.tf`·`.tfvars`를 고친 경우입니다
  - 사후 리뷰는 복구 뒤 24시간 안에 합니다
- apply 기준 브랜치는 `main`(`scripts/apply-group.sh`). 머지 뒤 `main`에서 승인 후 apply workflow나 관리자가 apply합니다
- `main`에 머지하면 바로 apply합니다. apply하지 못하면 되돌리는 PR을 올립니다. 동결 기간에는 3절에 적은 것만 머지합니다
- 승인 후 apply workflow를 켠 뒤에는 `iam`·`obs`·`database`를 뺀 그룹을 workflow로 apply합니다. 실행 방법과 관리자가 직접 apply하는 예외는 `docs/wbs/11-sta.md` STA-11을 따릅니다. 자동 시작을 켠 뒤에는 `main` 머지로 workflow가 시작됩니다
- apply 직전 재plan과 `plan_gate.py`가 필수이며 저장한 plan만 적용합니다
- 보호 자원 delete·replace가 plan에 나오면 승인 없이 apply하지 않습니다

## 3. 동결 기간 인프라 hotfix (A)

- 동결 기간: 정의와 기간은 engineering-playbook `products/infra.md` "동결"을 따릅니다. 동결은 운영진의 서류 평가가 끝날 때까지 이어지고, 실제 착수일은 `docs/records/decisions.md`에 적습니다(28기는 2026-12-28부터). 시작일은 시즌 이슈를 따릅니다(이번 시즌은 `envs/prod` apply 금지가 2026-11-30부터이고 시즌 동결이 2026-12-07부터이므로 가장 이른 2026-11-30을 시작일로 봅니다. 근거: `docs/records/decisions.md` "2026-12 시즌 apply 금지 유예", `docs/wbs/01-schedule.md` 12월 시즌 일정. 시즌 동결 2026-12-07은 같은 문서와 `docs/records/2026-12-season-readiness.md`). `envs/prod` 일반 apply·import·설정 변경 금지
- 동결 중 허용: 장애 복구, season-up/down 런북, 코드·PR 준비. 머지는 아래 승인을 받은 긴급 수정, 계획된 season-down, 운영에 영향이 없는 문서만 합니다(engineering-playbook `products/infra.md` "동결")
- 대상: 심각도 높음, 지원·접수 기능 중단, 또는 모집 기간에 지원서 제출·임시저장을 눈에 띄게 느리게 만드는 성능 저하(제출이 완료되더라도 포함합니다. 해당 여부는 PM이 판단하고, 응답 시간 수치 기준은 응답 시간 경보(#131)를 만든 뒤 시즌 뒤에 정합니다). 불명확하면 한 단계 높게 봅니다
- 승인: PM 1명 + apply 권한자 1명(실행자와 다른 사람). 콘솔 선조치는 PM에게 알린 뒤 진행하고 승인은 사후 기록합니다. 미충족이면 동결 해제 뒤로 미루고 PR만 준비합니다
- 경로 선택: 복구가 분 단위로 급하고 되돌릴 수 있으면 콘솔·런북 선조치, 아니면 코드 경로. 콘솔·런북으로 먼저 바꿀 때는 2절의 자동 시작 끄기를 먼저 합니다
- 코드 경로: `hotfix/*` → main `[Hotfix]` PR → `Apply Ready` 통과 후 머지 → `main`에서 apply(재plan·게이트 → 저장 plan 적용). apply 방법은 2절과 같습니다
  - `iam`·`obs`·`database`를 뺀 그룹은 workflow를 `freeze_approval`(승인 기록 이슈·PR 번호)과 함께 수동으로 실행합니다. 머지로 시작된 자동 실행은 동결 기간 확인에서 실패하므로 쓰지 않습니다
  - 나머지 그룹, STA-11에 적힌 관리자 apply 예외 변경(인스턴스 타입, 보안 그룹 연결 등), workflow를 켜기 전에는 main·origin/main 일치 상태에서 `apply-group.sh`를 씁니다
  - `compute`, `cdn`, `database`는 동결 그룹이라 위 승인을 받은 hotfix에 한해 `allow_frozen_group`(로컬은 `ALLOW_FROZEN_GROUP=1`)도 켭니다
- workflow의 `freeze_approval`은 숫자인지만 자동으로 검사합니다. environment 승인자는 승인하기 전에 그 이슈·PR을 열어 PM 1명과 실행자가 아닌 apply 권한자 1명의 승인이 있는지 확인하고 없으면 거부합니다
- main에 대기 중인 다른 변경: 재plan에서 hotfix 외 diff가 0인지 확인합니다. 0이 아니면 대기 변경을 main에서 분리해 되돌립니다(PM 상의)
- `-target`: 자원 하나만 고르는 `-target`은 원칙 금지입니다. workflow와 `apply-group.sh`가 항상 쓰는 그룹 단위 `-target=module.<그룹>`은 허용하는 예외입니다
  - 어느 경우든 대상·사유·승인자를 기록합니다
  - 사후 plan은 그 그룹만 보므로 직후 관리자가 `-target` 없는 전체 plan이 "No changes"인지 확인합니다
- 보호 자원 delete·replace가 보이면 승인 없이 apply하지 않습니다
- 사후
  - 콘솔 선조치는 24시간 안 사후 PR로 drift를 해소합니다(기존 문서의 "동결 종료 후 3일"을 24시간으로 맞춥니다). CI 장애로 `Apply Ready`가 돌 수 없으면 기한과 기록은 2절 CI 장애 행을 따릅니다
  - 사후 PR 뒤와 동결 종료 때 plan "No changes" 확인
  - `decisions.md`·`import-log.md`에 시각·근거·승인자·명령·plan 해시 기록
  - 사후 분석 수행

## 4. drift 점검 (B)

- 주기: 주 1회(월요일) + 시즌 시작 전·종료 후 각 1회. STA-12의 "24시간마다"를 4인 팀 규모로 완화했습니다(`docs/wbs/11-sta.md` 반영)
- 기준 고정: 마지막으로 운영에 apply한 커밋(apply 기록의 SHA)과 운영 변수·백엔드로 실행합니다. 작업 트리의 미배포 코드나 main 대기 변경으로 실행하지 않습니다
- drift 판정: `terraform plan -refresh-only -detailed-exitcode`로 원격 자원과 state의 차이만 봅니다(종료 코드 2 = 차이 있음). 종료 코드 2여도 `resource_drift`가 비어 있고, output이 그대로이거나 새로 추가되기만 했고, 검증 조건 실패가 없으면 drift로 세지 않습니다(data source가 있으면 변화가 없어도 종료 코드 2가 나옵니다). obs Lambda 2개(`discord_notify`·`health_check`)의 `environment`만 빈 값으로 나온 차이도 세지 않습니다. 점검 역할이 이 값을 읽지 못하므로 환경 변수 변경은 이 점검으로 알 수 없고, 관리자 로컬 plan으로 확인합니다. 운영 RDS(`module.database.aws_db_instance.main`)의 update에서 `latest_restorable_time`만 바뀌고 바뀐 값이 비어 있지 않은 차이도 세지 않습니다(RDS가 계속 올리는 값입니다). 값이 사라지거나 다른 속성·다른 RDS가 바뀌면 drift로 봅니다. output 값이 바뀌거나 삭제되면 drift로 봅니다(관리 밖 파라미터 추가처럼 data source로만 드러나는 변화가 있습니다). 미배포 구성 변경은 별도 기준으로 비교합니다: `origin/main` 최신 커밋의 일반 plan을 따로 실행해 마지막 apply 커밋 이후 머지된 변경을 확인하고 drift로 세지 않습니다. 고정 커밋의 일반 plan으로 미배포 변경을 판단하지 않습니다(drift 되돌림이 섞일 수 있습니다)
- 방식: 별도 워크플로(schedule + workflow_dispatch). plan 잡과 같은 OIDC 읽기 전용 역할·백엔드·`-lock-timeout=5m`을 씁니다. concurrency 그룹은 `terraform-drift-envs-prod`로 따로 둡니다(같은 그룹이면 PR push가 대기 중인 정기 점검을 취소합니다. state 동시 접근은 state 잠금이 막습니다). 결과는 `plan_summary.py` 마스킹 요약만 이슈로 올립니다(라벨로 중복 방지). 2026-12-29부터 `.github/workflows/drift.yml`로 점검합니다
- plan 실패 처리(종료 코드 1): 인증·잠금·provider 오류 등으로 plan이 실패하면 drift 여부를 판정할 수 없으므로 그 주 점검은 미완료로 봅니다. 수동 점검에서도 당번이 당일 인프라 담당에게 알리고, 점검 이슈에 실행 시각·고정 커밋 SHA·마스킹한 오류 요약(`plan_summary.py`의 `redact()`를 거친 오류 첫 줄)을 증적으로 남깁니다. 원인을 고친 뒤 같은 기준으로 다시 실행하고, 결과(drift 없음 또는 drift)를 같은 이슈에 이어 적습니다
- state 맞추기: `envs/prod` apply 직후에는 AWS가 채운 값(배포 상태, 빈 값 표기, 따로 붙인 버킷·SNS 정책)이 state에 없어 drift로 나옵니다. 마지막 그룹의 apply 뒤 한 번 맞춥니다
  - 목록 만들기: `terraform -chdir=envs/prod plan -refresh-only -out=<파일>`. plan 파일과 JSON에는 민감한 값이 들어갈 수 있으므로 저장소 밖의 절대 경로에 만들고, 적용하거나 중단한 뒤 지웁니다
  - 기록: 적용하기 전에 `terraform -chdir=envs/prod show -json <파일> > <JSON 파일>`과 `python3 scripts/plan_summary.py drift <JSON 파일>`로 만든 요약과 차이별 원인을 그룹 이슈에 남깁니다. 값은 적지 않습니다
  - 조건: 요약에 나온 차이를 모두 설명할 수 있을 때만 적용합니다. 이번 apply와 관계없거나 원인을 모르는 차이가 있으면 적용하지 않고 "drift 처리"를 따릅니다(적용하면 그 차이가 점검에 다시 나오지 않습니다). 위 "drift 판정"에서 세지 않는 알려진 차이는 요약에 나오지 않으며 이 조건에서 제외합니다
  - 적용: `terraform -chdir=envs/prod apply <파일>`. 자원은 바꾸지 않고 state만 갱신합니다
- 기준 커밋 갱신: `envs/prod` apply를 마치면 apply를 실행한 사람(승인 후 apply workflow는 승인한 사람)이 저장소 변수 `LAST_APPLIED_SHA`를 그 apply 커밋으로 바꿉니다
  - 시점: apply 뒤 "No changes"를 확인한 직후. 여러 그룹을 이어서 apply하면 마지막 그룹까지 마친 뒤 한 번 바꿉니다
  - 조건: `-target` 없는 전체 plan에 아직 apply하지 않은 import·주소 이동(`moved`)이 없어야 합니다. 남아 있으면 자원이 같아도 drift로 나옵니다
  - 명령: `gh variable set LAST_APPLIED_SHA --body <apply 커밋 SHA>`. `scripts/apply-group.sh`가 끝에 SHA를 채워 출력합니다. 그 밖의 경로로 apply했으면 apply한 커밋의 SHA로 직접 실행합니다
  - 되돌림 방지: 바꾸기 전에 현재 값을 보고, 다른 사람이 더 나중 커밋으로 이미 바꿨으면 그대로 둡니다
  - 확인: apply를 확인하는 사람이 `gh variable get LAST_APPLIED_SHA` 결과가 마지막 apply 커밋과 같은지 봅니다
  - apply가 중간에 실패했거나 "No changes"가 아니면 바꾸지 않습니다. 원인을 고쳐 다시 apply할 때까지 그 사이의 점검 결과는 쓰지 않습니다
  - `bootstrap` apply는 점검 대상이 아니므로 바꾸지 않습니다
- apply와 겹친 점검: 점검이 대기하는 동안 다른 apply가 state를 갱신하면, 점검은 시작 때의 기준 커밋으로 새 state를 읽게 되어 결과를 믿을 수 없습니다. 점검 실행 시간대에 apply가 끝났으면 그 점검 결과는 쓰지 않고, `LAST_APPLIED_SHA`를 새 apply 커밋으로 갱신한 뒤 다시 실행합니다. 수동 실행(`workflow_dispatch`)으로 다시 돌릴 때는 입력 `apply_ref`를 비우거나 새 apply 커밋 SHA로 지정합니다(`apply_ref`가 변수보다 우선하므로 이전 값을 그대로 두면 이전 기준으로 다시 점검합니다)
- drift 처리: 당번 엔지니어가 영업일 2일 안에 판정하고 5일 안에 종결합니다. 콘솔 선조치 건은 사후 PR로 코드에 반영합니다. 원인 불명이면 CloudTrail 확인 후 코드 수용 또는 콘솔 되돌림(일반 PR → `Apply Ready` → 재plan·게이트 → apply). 보호 자원 delete·replace는 PM + apply 권한자 2인 승인 전 apply 금지

## 5. state 잠금 고착 해제 (C)

- 잠금 방식: S3 native lockfile(`use_lockfile = true`), DynamoDB 없음
- 고착 판단(모두 만족)
  - Actions에 진행·대기 중인 plan·apply 없음
  - 팀 메신저로 로컬 실행 없음 확인
  - 잠금 정보(Lock ID·Who·Created)가 위 확인 결과와 맞습니다
  - `-lock-timeout=5m` 대기 후에도 안 풀림
  - 승인 대기 중인 apply 없음
- 권한: apply 권한자 2명 중 1명이 실행, 다른 1명이 독립 확인, PM 사전 통보
- 절차: Lock ID·Who·Created 확인 → 보유자에게 종료 확인 → 기록 → `terraform -chdir=envs/prod force-unlock <Lock ID>` → 즉시 plan으로 결과 확인
- plan에 이상이 있으면 state를 되돌리지 않고 6절(state 복구)로 넘깁니다. 잠금 해제 절차 안에서 state를 복구하지 않습니다
- 기록: 이슈 또는 `import-log.md`에 사유·Lock ID·시각·실행자·확인자·plan 요약(계정·자원 ID 제외)
- 금지
  - 진행·승인 대기 apply가 있을 때 해제
  - 보유자 확인 없는 해제
  - Lock ID 추측
  - 해제 뒤 plan 없이 apply
  - 한 사람이 확인과 실행 겸임
  - 잠금 오류 원문 공개
  - state·`.tflock` 직접 수정·삭제

## 6. state 복구 (D, 잠금 해제와 별도)

- 시작 조건: 중단된 apply 등으로 state와 실제 인프라가 어긋났다고 판단될 때. 심각도 높음으로 장애 절차를 따릅니다
- 순서
  1. 쓰기 중지: 팀 메신저에 공지하고 apply·import·로컬 쓰기를 멈춥니다. CI plan은 읽기만 하므로 계속 돌아도 되나 apply 경로는 막습니다
  2. 현재 state 버전 보존: S3 버전 목록에서 현재 버전을 기록하고 `terraform state pull`로 현재본을 파일로 보존했는지 확인합니다(복구 후 되돌릴 기준)
  3. 복구 후보 검증: 후보 버전과 현재 버전의 lineage·serial·자원 목록을 비교하고, 중단된 apply가 실제로 만든 자원이 있는지 콘솔·CLI(읽기)로 대조합니다. 현재 state에만 있는 자원이 실제로 존재하면 복구 대신 `import`·`state rm` 같은 개별 정정을 검토합니다
  4. 독립 승인: apply 권한자 2명 중 실행자가 아닌 1명과 PM이 승인합니다
  5. 복구 실행: 승인된 후보 버전의 state 파일을 S3 버전에서 내려받아 `terraform state push`로 반영합니다. 후보와 현재본의 lineage가 같아야 합니다. serial이 낮으면 push가 거부되며 `-force`는 독립 승인자가 동석할 때만 씁니다. S3 객체를 콘솔에서 직접 덮어쓰지 않습니다
  6. 복구 후 전체 plan 검토: 교체·삭제가 0건이고 실제 인프라와 맞는지 확인합니다. 교체·삭제가 0건이 아니거나 실제 인프라와 맞지 않으면 실패로 봅니다
  7. 실패 시: 쓰기 중지를 유지하고, 보존한 현재 버전을 같은 방법(`state pull` 보존본 또는 S3 버전을 `state push`)으로 되돌립니다. 승인자는 실행자가 아닌 apply 권한자 1명과 PM입니다. 기록 항목은 시각, 근거, 승인자와 이전·복구·되돌린 버전 ID이며 버전 ID는 `docs/records/`에만 적습니다. 되돌린 뒤 전체 plan을 다시 확인하고 장애 회고로 넘깁니다
  8. 성공 시: 쓰기 재개를 공지하고 사후 분석과 기록(이전·이후 버전, 근거, 승인자)을 남깁니다
- 금지
  - 복구 전 검증 없이 plan 결과만 보고 이전 버전으로 되돌리지 않습니다
  - 현재 버전을 보존하지 않고 복구
  - 쓰기를 멈추지 않고 복구

## 7. RDS 여유 메모리 경보 대응

- 경보: `boaz-prod-db-Low-FreeableMemory`, FreeableMemory 평균 60MiB 미만 300초 3회 연속, 지표 누락도 위반으로 봅니다(`treat_missing_data = "breaching"`, `envs/prod/obs.tf`). 임계값과 DB 용량 결정은 `docs/records/decisions.md` "2026-12 RDS 여유 메모리 재발 대응" 행
- 적용 여부: 위 설정은 2026-12-28 obs apply(#322)로 운영에 반영했습니다. 반영 여부가 불확실하면 콘솔(읽기 전용)에서 경보의 임계값과 누락 처리를 먼저 확인합니다. 아직 이전 설정(80MiB, 누락은 위반으로 보지 않는 설정)이면 아래 표의 60MiB를 80MiB로 읽고, 경보가 누락을 잡지 못하므로 누락 행은 데이터 포인트를 직접 조회해 적용합니다
- 경보가 울리면 engineering-playbook `process/incident.md`를 따릅니다. 경보만 울리고 서비스 영향이 없어도 심각도 낮음이며 주관 이슈를 만듭니다
- 확인 지표(CloudWatch 읽기 전용, 5분 주기): FreeableMemory Average(경보 판정 기준)·Minimum, SwapUsage Maximum, DatabaseConnections Maximum, CPUCreditBalance Minimum, CPUUtilization Maximum. 앱 서버 대수(시즌에는 2대)와 ALB 5xx·응답 시간도 함께 봅니다
- 판단과 조치

| 상황 | 조치 |
| --- | --- |
| 1시간 안에 OK로 돌아오고 서비스 영향 없음 | 먼저 OK 전환 시각 앞뒤 FreeableMemory 데이터 포인트가 실제로 수집됐는지 확인합니다(평가 구간에 실제 표본이 충분하면 CloudWatch는 누락 처리 설정을 쓰지 않으므로, OK만으로 수집이 이어졌다고 볼 수 없습니다). 수집됐고 경보 판정에 쓰는 5분 Average가 60MiB 이상으로 회복했으면 관찰하고 주관 이슈에 시각과 같은 구간의 Minimum(최저값)을 기록합니다 |
| 경보 상태와 관계없이 평가 구간에 FreeableMemory 데이터 포인트가 빠져 있음 | 수집된 표본 중 60MiB 미만 값이 있으면 메모리 부족 가능성을 유지하고 아래 행(지속·재발·서비스 영향)도 함께 적용합니다. 60MiB 미만 값이 없더라도(정상 표본과 누락이 섞여 있어도) 누락 구간의 메모리 상태는 알 수 없는 것으로 보고(메모리 부족이 아니라고 단정하지 않습니다) RDS 인스턴스 상태와 다른 RDS 지표(DatabaseConnections 등)의 수집 여부를 확인하고, 주관 이슈에 누락 구간을 적고 PM에 알립니다 |
| OK로 바뀐 뒤 5분 Average가 다시 60MiB 미만으로 내려감(3회 연속 평가 중 한 지점만 60MiB 이상이어도 OK가 될 수 있습니다) | 회복으로 보지 않습니다. 첫 ALARM 시각부터 이어진 것으로 보고 아래 "ALARM이 1시간 넘게 이어지거나 첫 ALARM 뒤 24시간 안에 다시 울림" 행을 따릅니다. 주관 이슈에 OK 전환·재하락 시각을 기록합니다 |
| ALARM이 1시간 넘게 이어지거나 첫 ALARM 뒤 24시간 안에 다시 울림(자정을 넘겨도 같은 기준) | 연결 수·스왑 추이를 확인하고 PM에 알립니다. 클래스 변경을 검토합니다. 동결 기간이면 3절 대상(심각도 높음, 지원·접수 기능 중단, 모집 기간에 지원서 제출·임시저장을 느리게 만드는 성능 저하. 불명확하면 한 단계 높게 판정)일 때만 3절 예외 승인을 따르고, 대상이 아니면(서비스 영향 없는 경보는 심각도 낮음) 동결 해제 뒤로 미루고 PR만 준비합니다 |
| DB 연결 실패, 응답 오류·지연, DB 재시작 등 서비스 영향 | 심각도를 다시 판정합니다. 3절 대상(심각도 높음, 지원·접수 기능 중단, 모집 기간에 지원서 제출·임시저장을 느리게 만드는 성능 저하. 불명확하면 한 단계 높게 판정)이면 3절 대상으로 처리하고, 그 밖이면 위 행처럼 동결 해제 뒤로 미루고 PR만 준비합니다 |

- 하지 않는 일: 경보 임계값을 콘솔에서 바꾸지 않습니다(`obs.tf` 수정 PR). 시즌 중 연결 풀 설정 변경은 backend `main` 배포가 필요하므로 "시즌 중 backend `main` 머지 제한" 결정을 따릅니다
- 조사 기록: 읽기 전용 조사는 주관 이슈 댓글에 조회 범위·통계·단위와 "변경 없음"을 적습니다(engineering-playbook `process/dev-cycle.md`)

## 8. 동결 해제 뒤 첫 apply (매 시즌)

동결 기간에 준비한 PR은 머지하지 않고 두었다가(3절) 동결이 풀리면 하나씩 머지하고 apply합니다. 동결 전에 머지했지만 apply하지 못한 변경이 남아 있으면 첫 apply에 함께 나오므로, 새 PR을 머지하기 전에 아래 절차로 먼저 적용합니다. 남은 변경이 없으면 이 절차를 건너뜁니다

| 순서 | 할 일 | 통과 기준 |
|---|---|---|
| 1 | 목록 만들기: 마지막 운영 apply 커밋(apply 기록의 SHA) 뒤에 `main`으로 머지된 PR을 모읍니다(`git log --first-parent <마지막 apply 커밋>..origin/main -- envs/prod modules`). PR마다 본문의 "영향 리소스"와 plan 결과에서 자원과 변경 종류(import·생성·수정)를 옮깁니다 | 이번 시즌 준비 기록(`docs/records/<연-월>-season-readiness.md`) "동결 해제 뒤 첫 apply" 표에 PR별 자원·변경 종류가 있습니다 |
| 2 | 로컬 plan을 표와 한 줄씩 대조합니다. import 그룹 항목은 OPS-02 기준("apply 전인 그룹의 승인된 항목만 있음")과 `import-procedure.md`를 따릅니다 | 교체·삭제 0. 표에 없는 생성·수정 0. 있으면 멈추고 원인을 확인합니다. 표에 더하려면 그 변경을 낸 PR 번호와 함께 기록을 먼저 고칩니다 |
| 3 | apply 전 알림: 새 경보가 있으면 지표가 쌓이기 전에 한 번 울렸다 복구될 수 있음을 팀에 알립니다 | 팀 메신저에 알림이 나갑니다 |
| 4 | apply(저장 plan 적용, 1·2절 규칙 그대로). `apply-group.sh`가 새로 만든 저장 plan의 요약을 표와 다시 대조한 뒤에 `yes`를 입력합니다(2번 plan 뒤 AWS 상태가 바뀌었을 수 있습니다). 요약은 주소 50개를 넘으면 나머지를 생략하므로, 생략 표시가 있으면 저장 plan 전체(`terraform show`)를 대조합니다. apply 뒤 재plan | `yes` 전 대조에서 표 밖 변경 0. 재plan "No changes" |
| 5 | 수신 시험: 새로 만들거나 바꾼 경보가 Discord로 들어오고 복구 표시가 나오는지 확인합니다. 서울 경보와 us-east-1 경보(CloudFront·WAF)를 각각 1개 이상 확인합니다. 점검 Lambda가 있으면 점검 대상마다 정상 결과 로그를 따로 확인합니다(예: 홈페이지 점검은 `target: "www"`인 로그의 `healthy: true`. 해당 로그가 없으면 실패로 봅니다) | 결과가 준비 기록 표와 관련 이슈에 있습니다 |

- 1번 표는 시즌마다 새로 만들고, 그 시즌 기록에만 둡니다. 이 절에는 PR 번호를 적지 않습니다
- 동결 중 콘솔로 선조치한 변경(3절)은 사후 PR로 이미 코드에 들어왔어야 합니다. 표를 만들 때 사후 PR이 빠진 콘솔 변경이 있는지 함께 확인합니다

## 9. 평시 예비 서버(EC2-B) 투입

> 검증 전 초안입니다. 리허설(#278) 전에는 실제 장애에서 이 절차를 단독 근거로 쓰지 않고 인프라 담당과 PM이 함께 판단합니다

평시에는 EC2-B가 중지 상태이고 CloudFront api 원본은 EC2-A(포트 8080)입니다. EC2-A가 복구되지 않을 때 EC2-B를 켜고 EC2-A의 고정 IP(Elastic IP)를 EC2-B로 옮기는 절차입니다. api 원본이 ALB인 시즌 구성에서는 쓰지 않습니다

- api 원본 주소는 고정 IP에서 나온 퍼블릭 DNS라, 고정 IP를 옮기면 CloudFront 설정을 바꾸지 않아도 요청이 EC2-B로 갑니다
- 고정 IP 이동은 Terraform이 아니라 CLI로 합니다. 옮길 때마다 연결 ID가 바뀌므로 9-6의 5번 정리가 필요합니다
- 어느 단계든 통과하지 못하면 다음 단계로 가지 않고 9-7을 따릅니다
- 코드 블록은 하나씩 실행하고 결과를 확인한 뒤 다음으로 갑니다

리허설에만 적용하는 조건

- 시험 등급은 PM이 #278에서 확정합니다. playbook `process/incident.md`가 금지(C)하는 보호 리소스(RDS, S3, CloudFront)에 고정 IP는 없어 B로 볼 수 있으나, 이 저장소는 고정 IP와 연결을 보호 자원으로 다룹니다(`scripts/plan_gate.py` G1)
- `compute`·`cdn` import가 끝나고 plan이 "No changes"인 상태에서 시작합니다

### 9-0. 투입 판단

- 투입 조건: 원인이 EC2-A 서버에 있다고 판단했고, 직전 배포 되돌리기, 앱 재시작, 서버 재시작으로 복구되지 않거나 EC2-A 복구가 불가능한 경우. 투입 전에 PM에게 알립니다
- 투입하지 않는 경우: DB 장애나 배포 번들 자체의 문제. EC2-B도 같은 DB와 마지막 성공 번들을 쓰므로 같은 이유로 실패합니다
- 9-6을 마칠 때까지 backend `main` 머지와 수동 배포 금지(`cd.yml`이 `main` CI 완료 시 자동 배포합니다)
- 9-6을 마칠 때까지 `envs/prod` apply 금지(EC2-B가 중지되거나 고정 IP가 EC2-A로 돌아갈 수 있습니다)
- 9-6을 마칠 때까지 `main`에 인프라 코드를 머지하지 않습니다. 투입 전에 2절 "콘솔·런북으로 먼저 바꿀 때"에 따라 자동 시작을 끄고 진행 중인 apply가 없는지 확인합니다. 자동 시작은 전체 plan을 쓰므로 다른 PR을 머지해도 EC2-B를 중지하는 변경이 승인 요청에 들어갑니다. 9-6을 마치고 plan에 변경이 없으면 원래 값으로 되돌립니다
- 보안 그룹을 임시로 열지 않습니다
- 투입 시각·근거·승인자·실행한 명령을 장애 이슈와 `docs/records/decisions.md`에 남기고, playbook `process/incident.md`의 운영 변경 기록 규칙을 따릅니다. 동결 기간이면 3절 승인(PM 1명 + apply 권한자 1명)도 따릅니다
- 명령은 저장소 루트에서 실행합니다. 9-3에는 로컬 `session-manager-plugin`과 MFA 세션 자격 증명이 필요합니다
- 아래 블록으로 값을 불러옵니다. `<관리자 프로필>`만 직접 바꿉니다. 새 터미널을 열면 이 블록부터 다시 실행합니다(고정 IP를 옮긴 뒤에도 동작합니다)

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
EC2_A_ID=$(aws ec2 describe-instances \
  --filters "Name=tag:Name,Values=boaz-api-prod-A" "Name=instance-state-name,Values=pending,running,stopping,stopped" \
  --query 'Reservations[].Instances[].InstanceId' --output text)
# 고정 IP는 EC2-A와 EC2-B 중 어느 쪽에 붙어 있어도 찾음
EIP_ALLOC_ID=$(aws ec2 describe-addresses --filters "Name=instance-id,Values=$EC2_A_ID,$EC2_B_ID" \
  --query 'Addresses[].AllocationId' --output text)
echo "A=[$EC2_A_ID] B=[$EC2_B_ID] 고정 IP=[$EIP_ALLOC_ID]"
```

- 대괄호 안의 값이 각각 1개여야 합니다. 비었거나 2개 이상이면 9-1로 가지 않습니다. 출력은 공개 이슈에 붙이지 않습니다
- EC2-A가 삭제된(terminated) 경우는 이 절의 범위 밖입니다. 고정 IP 할당 ID는 `docs/records/inventory.md`에서 확인하고, 진행 방법은 인프라 담당과 PM이 정합니다

### 9-1. 기동

`season-runbook.md` 1단계와 같습니다

```bash
aws ec2 create-tags --resources "$EC2_B_ID" --tags "Key=app,Value=boaz-api"
aws ec2 start-instances --instance-ids "$EC2_B_ID" > /dev/null
aws ec2 wait instance-running --instance-ids "$EC2_B_ID"
```

- EC2-B 서브넷은 공인 IP 자동 부여가 켜져 있어(`modules/network/vpc.tf`) 기동하면 공인 IP가 붙습니다. NAT가 없어 공인 IP가 없으면 외부 통신이 안 되고 9-2와 9-3을 할 수 없습니다. 시즌에 EC2-B 배포가 성공한 기록이 있어 외부 통신은 확인됐습니다
- EC2-A는 가용 영역 2a, EC2-B는 2c에 있습니다(`docs/records/inventory.md`)

### 9-2. 마지막 성공 번들 재배포

배포 대상은 `app=boaz-api` 태그가 붙은 서버 전체입니다(`modules/deploy/main.tf`). EC2-A에 태그가 남아 있으면 EC2-A 배포가 먼저 실패해 EC2-B까지 배포되지 않거나, 살아 있는 EC2-A의 앱이 중지될 수 있습니다. 그래서 EC2-A의 태그를 먼저 뗍니다(9-6에서 다시 붙입니다)

```bash
aws ec2 delete-tags --resources "$EC2_A_ID" --tags "Key=app,Value=boaz-api"

# 배포 대상 확인: 출력이 EC2_B_ID 하나와 같아야 함(중지된 서버도 대상이 되므로 함께 조회함)
aws ec2 describe-instances \
  --filters "Name=tag:app,Values=boaz-api" "Name=instance-state-name,Values=pending,running,stopping,stopped" \
  --query 'Reservations[].Instances[].InstanceId' --output text
```

1. 출력이 EC2-B 하나인지 확인합니다. 아니면 재배포하지 않습니다
2. `season-runbook.md` 2단계 코드 블록을 실행합니다. 블록의 마지막 줄이 재배포를 바로 시작하므로 1번을 확인하기 전에 붙여 넣지 않습니다
3. `echo "[$DEPLOYMENT_ID]"`로 이번 배포 ID를 확인합니다. 비어 있으면 배포가 만들어지지 않은 것이므로 9-3으로 가지 않고 9-7을 따릅니다
4. 배포 ID가 있으면 명령이 실패로 끝났더라도 `season-runbook.md` 2-1의 명령으로 결과를 확인합니다. 대상이 EC2-B 하나이고 `Succeeded`여야 9-3으로 갑니다

- 미검증(리허설에서 확인): EC2-A의 태그를 뗀 상태에서 EC2-B만 배포되는지
- 미검증(리허설에서 확인): 재배포 시간 상한. 정하기 전에는 인프라 담당과 PM이 중단 시점을 판단합니다

### 9-3. EC2-B 직접 확인

8080 포트는 CloudFront·ALB에서만 열려 있어 외부에서 부를 수 없습니다. SSM 세션으로 EC2-B 안에서 확인합니다

```bash
# PingStatus가 Online이어야 세션을 열 수 있음
aws ssm describe-instance-information \
  --filters "Key=InstanceIds,Values=$EC2_B_ID" \
  --query 'InstanceInformationList[0].PingStatus' --output text
```

```bash
aws ssm start-session --target "$EC2_B_ID"
```

세션이 열린 뒤 그 안에서 실행합니다

```bash
hostname
curl -s localhost:8080/actuator/health
```

- 통과 기준: 응답에 `"status":"UP"`이 있습니다
- 확인 뒤 `exit`로 세션을 끝내고 로컬 셸로 돌아옵니다
- 통과한 뒤 EC2-B를 재기동했다면 다시 확인합니다
- 미검증(리허설에서 확인): EC2-B에서 세션이 열리는지. 시즌에 EC2-B가 SSM에 상태를 보고한 기록은 있으나 세션을 연 기록은 EC2-A에만 있습니다
- `scripts/check_ec2b_redeploy.py`는 쓰지 않습니다. R6(가장 최근 배포에서 EC2-A·B 모두 성공)이 이 절차와 맞지 않습니다

### 9-4. 고정 IP 이동

두 서버의 보안 그룹과 포트(8080)가 같아 다른 설정은 바꾸지 않습니다

```bash
aws ec2 associate-address --allocation-id "$EIP_ALLOC_ID" --instance-id "$EC2_B_ID" \
  --allow-reassociation > /dev/null

# 출력이 EC2_B_ID와 같아야 함
aws ec2 describe-addresses --allocation-ids "$EIP_ALLOC_ID" \
  --query 'Addresses[0].InstanceId' --output text
```

- 옮기는 순간 EC2-A에서 처리 중이던 요청은 실패할 수 있습니다
- EC2-B의 임시 공인 IP는 반납됩니다
- 미검증(리허설에서 확인): 옮긴 뒤 api가 EC2-B로 응답하기까지 걸리는 시간, 켜져 있는 EC2-A에 새 공인 IP가 자동으로 붙는지

### 9-5. 사용자 확인

로컬 셸에서 실행합니다. 응답 코드가 200이고 본문에 `"status":"UP"`이 있어야 합니다

```bash
curl -i https://api.bigdataboaz.com/actuator/health
```

고정 IP가 붙은 서버(투입 뒤에는 EC2-B, 되돌린 뒤에는 EC2-A)에 9-3처럼 SSM 세션을 열고, 그 안에서 실행합니다. 끝내려면 `Ctrl+C`를 누릅니다

```bash
sudo tail -n 50 -f /var/log/boaz/application.log
```

- 로그를 띄워 둔 채 홈페이지에서 로그인과 조회를 해 봅니다. 둘 다 정상이고 그 요청이 로그에 남아야 합니다
- 로그는 개인정보가 있을 수 있어 공개 이슈에 붙이지 않습니다
- 헬스체크 경보(`boaz-prod-api-health-check-failed`)가 있으면 해소되는지 확인합니다. obs apply 전이라 경보가 없으면 위 확인만으로 판단합니다
- 결과와 시각을 장애 이슈에 남깁니다

### 9-6. 되돌리기

1. EC2-A를 복구하고 9-3과 같은 방법(`--target "$EC2_A_ID"`)으로 `UP`인지 확인합니다. 확인하기 전에는 2번을 하지 않습니다
   - EC2-A의 `PingStatus`가 `Online`이 아니면 공인 IP가 없어 SSM에 연결하지 못하는 것일 수 있습니다. EC2-A를 중지했다가 다시 시작해 새 공인 IP를 받은 뒤 확인합니다(미검증, 리허설에서 확인)
2. 고정 IP를 EC2-A로 되돌립니다. 출력이 `EC2_A_ID`와 같아야 합니다

```bash
aws ec2 associate-address --allocation-id "$EIP_ALLOC_ID" --instance-id "$EC2_A_ID" \
  --allow-reassociation > /dev/null
aws ec2 describe-addresses --allocation-ids "$EIP_ALLOC_ID" \
  --query 'Addresses[0].InstanceId' --output text
```

3. 9-5를 다시 합니다. 정상이 아니면 4번을 하지 않고 9-7의 "되돌린 뒤 사용자 확인 실패"를 따릅니다
4. EC2-A에 `app` 태그를 다시 붙이고, EC2-B의 태그를 떼고 중지합니다. 고정 IP가 EC2-A에 없으면 아무것도 하지 않습니다
   - 먼저 남은 배포가 없는지 확인합니다. 배포 그룹에 자동 롤백이 켜져 있어 9-2가 실패하면 롤백 배포가 새로 생길 수 있습니다

```bash
# 출력이 비어 있어야 함
aws deploy list-deployments \
  --application-name "$CODEDEPLOY_APP" --deployment-group-name "$CODEDEPLOY_GROUP" \
  --include-only-statuses Created Queued InProgress \
  --query 'deployments' --output text
```

   - 배포 ID가 나오면 끝날 때까지 기다렸다가 다시 확인합니다. 끝나지 않으면 아래 블록을 실행하지 않고 인프라 담당과 PM이 정합니다
   - 출력이 비어 있으면 아래 블록을 실행합니다

```bash
OWNER=$(aws ec2 describe-addresses --allocation-ids "$EIP_ALLOC_ID" \
  --query 'Addresses[0].InstanceId' --output text)
if [ -n "$EC2_A_ID" ] && [ "$OWNER" = "$EC2_A_ID" ]; then
  aws ec2 create-tags --resources "$EC2_A_ID" --tags "Key=app,Value=boaz-api" &&
    aws ec2 delete-tags --resources "$EC2_B_ID" --tags "Key=app,Value=boaz-api" &&
    aws ec2 stop-instances --instance-ids "$EC2_B_ID" > /dev/null &&
    aws ec2 wait instance-stopped --instance-ids "$EC2_B_ID" && echo "정리 완료"
else
  echo "고정 IP가 EC2-A에 없음. 태그와 전원을 바꾸지 않음" >&2
fi
```

5. 고정 IP 연결 ID를 새 값으로 맞춥니다. 맞추기 전에는 `envs/prod` plan이 실패하거나 연결 추가가 나와 인프라 PR 머지가 막힐 수 있습니다(예상, 리허설에서 확인)

```bash
aws ec2 describe-addresses --allocation-ids "$EIP_ALLOC_ID" \
  --query 'Addresses[0].AssociationId' --output text
```

   - 공통: 그룹 값 `compute.eip_association_id`(`import-procedure.md`)와 `docs/records/inventory.md`를 새 값으로 고칩니다
   - `compute` import 뒤: 새 연결 ID로 state에 다시 import합니다
6. `envs/prod` plan을 확인합니다. import 전이면 승인된 import 항목만, import 뒤면 "No changes"여야 합니다. 아니면 원인을 확인하기 전에 apply하지 않습니다

### 9-7. 중단할 때

| 상황 | 조치 |
| --- | --- |
| 고정 IP를 옮기기 전(9-1~9-3 실패, 9-4 출력이 EC2-B가 아님). 아래 대안을 쓰는 경우는 제외 | 9-6의 4번을 실행해 태그와 EC2-B 전원을 되돌립니다. EC2-A 복구를 계속합니다 |
| 고정 IP를 옮긴 뒤 EC2-B가 비정상이고 EC2-A는 `UP` | 9-6을 1번부터 따릅니다 |
| 고정 IP를 옮긴 뒤 두 서버가 모두 비정상 | 고정 IP와 EC2-B를 그대로 둡니다. EC2-B를 중지하지 않고 다음 행동을 인프라 담당과 PM이 정합니다 |
| 되돌린 뒤 사용자 확인 실패(고정 IP는 EC2-A) | EC2-B를 중지하지 않고 9-3으로 상태를 다시 확인합니다. EC2-B가 `UP`이고 투입 중 9-5를 통과했으면 9-4로 고정 IP를 EC2-B에 다시 옮기고 9-5를 확인합니다. 그 밖의 경우(EC2-B 상태를 확인할 수 없는 경우 포함)는 고정 IP를 EC2-A에 두고 다음 행동을 인프라 담당과 PM이 정합니다 |

- 모든 경우에 PM에게 알리고 장애 이슈에 시각과 상태를 남깁니다
- 고정 IP를 EC2-B에 다시 옮긴 뒤에는 EC2-A의 원인을 찾기 전에 되돌리기를 다시 하지 않습니다
- 미검증(리허설에서 확인): 고정 IP를 뗀 EC2-B에 새 공인 IP가 붙어 SSM 세션이 다시 열리는지
- 정리가 끝날 때까지 9-0의 배포·apply 금지를 유지합니다
- 대안(미검증): 9-3은 통과했지만 고정 IP 이동이 실패하면 CloudFront api 원본을 EC2-B의 퍼블릭 DNS(포트 8080)로 바꿀 수 있습니다(`scripts/season/cf_set_origin.py`). 보호 자원 변경이라 PM 승인을 먼저 받습니다. 고정 IP 이동보다 전파에 시간이 더 걸리지만 EC2-A의 공인 IP는 유지됩니다
  - 원본이 EC2-B인 동안에는 고정 IP가 EC2-A에 있어도 9-6의 4번을 실행하지 않습니다. 실행하면 사용 중인 EC2-B가 중지됩니다. 원본을 EC2-A로 되돌리고 9-5를 통과한 뒤 실행합니다

## 10. 서버 보안 업데이트 반영

보안 업데이트는 매일 자동 설치되지만 앱은 자동 재시작되지 않습니다(`docs/records/decisions.md` "앱 서버 needrestart 앱 자동 재시작 예외"). 정기 재부팅 자동화는 아직 없어 아래 절차를 손으로 합니다. 결정은 `docs/records/decisions.md`의 #189 행을 따릅니다

로컬 셸에서 9절의 값 불러오기 블록을 실행한 뒤 `aws ssm start-session --target "$EC2_A_ID"`로 접속합니다(서버 B는 `$EC2_B_ID`)

### 10-1. 재시작 필요 여부 확인(읽기 전용)

```bash
cat /var/run/reboot-required
sudo needrestart -r l
sudo zgrep -hE '^(Start-Date|Upgrade):' /var/log/apt/history.log*
systemctl show boaz.service -p ActiveEnterTimestamp
```

- `reboot-required` 파일이 있으면 재부팅이 필요합니다
- APT 기록은 매달 새 파일로 바뀌므로 지난 파일(`history.log.*.gz`)까지 함께 봅니다
- 앱이 쓰는 라이브러리(OpenJDK, glibc 등)가 `boaz.service` 기동 뒤에 업데이트됐으면 앱 재시작이 필요합니다. `needrestart` 출력에 앱 서비스가 없다는 것만으로 반영됐다고 판단하지 않습니다

### 10-2. 지켜보는 수동 재부팅(평시)

시작 전에 engineering-playbook `process/incident.md` "계획된 운영 시험"의 등급·승인·공지를 정합니다. 장애 복구를 위한 재시작은 같은 문서 "평시 복구 순서"를 따릅니다

1. 진행 중인 배포가 없는지 로컬 셸에서 확인합니다. 9-6의 4번 `list-deployments` 명령의 출력이 비어 있어야 합니다
2. 서버 B가 중지 상태인지 확인합니다(시즌에는 10-4를 따릅니다)
3. 서버 A에서 패키지 설치가 없는지 확인합니다. `systemctl is-active apt-daily.service apt-daily-upgrade.service`가 둘 다 `inactive`여야 합니다
4. `systemctl is-enabled boaz.service`가 `enabled`인지 확인합니다
5. 알림 채널에 재부팅 시각을 미리 알립니다. 경보는 끄지 않습니다
6. 서버 A에서 `sudo systemctl reboot`를 실행합니다
7. 9-5의 방법으로 헬스체크 `UP`과 로그를 확인합니다. 앱이 안 뜨면 10-3을 따릅니다
8. 재부팅 시각, 복구까지 걸린 시간, 울린 경보를 #189에 남깁니다

### 10-3. 앱이 안 뜰 때

서버에 접속되면 아래를 실행합니다

```bash
sudo systemctl reset-failed boaz.service
sudo systemctl restart boaz.service
curl -s localhost:8080/actuator/health
journalctl -u boaz.service -n 50
```

접속되지 않거나 `UP`이 오지 않으면 PM에게 알린 뒤 로컬 셸에서 인스턴스를 중지하고 시작합니다. 명령과 중지가 끝나지 않을 때의 조치는 [season-runbook.md](season-runbook.md#평시-상태-검사-실패-복구) "중지 후 시작"을 따릅니다. 그래도 복구되지 않으면 9절을 확인합니다

### 10-4. 긴급 보안 업데이트

기준, 기한, 담당은 `docs/records/decisions.md` "긴급 보안 업데이트 기준·담당" 행을 따릅니다. 시즌 배포 금지와 부딪칠 때의 우선순위는 미정이므로 PM과 인프라 담당이 정합니다

1. 10-1의 APT 기록으로 해당 업데이트가 설치됐는지 확인합니다. 설치 전이면 반영된 것으로 보지 않고 인프라 담당에게 알립니다
2. 평시(1대): 앱 라이브러리는 `sudo systemctl restart boaz.service`, 커널은 10-2로 반영합니다
3. 시즌(2대): 두 대가 `healthy`인지 확인하고 한 대를 대상 그룹에서 뺀 뒤 재시작(커널은 재부팅)합니다. 다시 등록해 `healthy`를 확인한 뒤 다음 서버로 넘어갑니다. 아래는 로컬 셸에서 실행하며 `ID`에 대상 서버를 넣습니다

```bash
TARGET_GROUP_ARN=$(ssm_get "TARGET_GROUP_ARN"); EC2_A_PORT=$(ssm_get "EC2_A_PORT"); ID="$EC2_A_ID"
aws elbv2 describe-target-health --target-group-arn "$TARGET_GROUP_ARN" --query 'TargetHealthDescriptions[].TargetHealth.State'
aws elbv2 deregister-targets --target-group-arn "$TARGET_GROUP_ARN" --targets "Id=$ID,Port=$EC2_A_PORT"
aws elbv2 wait target-deregistered --target-group-arn "$TARGET_GROUP_ARN" --targets "Id=$ID,Port=$EC2_A_PORT"
# 여기서 서버를 재시작하고 localhost 헬스체크 UP을 확인한 뒤 다시 등록
aws elbv2 register-targets --target-group-arn "$TARGET_GROUP_ARN" --targets "Id=$ID,Port=$EC2_A_PORT"
aws elbv2 wait target-in-service --target-group-arn "$TARGET_GROUP_ARN" --targets "Id=$ID,Port=$EC2_A_PORT"
```

### 10-5. 서버를 교체할 때

`user_data`에는 needrestart 예외가 없습니다. 새 서버는 대상 그룹에 넣거나 고정 IP를 옮기기 전에 확인합니다

```bash
cat /etc/needrestart/conf.d/50-boaz.conf
sudo needrestart -r l -v 2>&1 | grep 50-boaz
```

- 첫 명령은 `$nrconf{override_rc}{qr(^boaz\.service$)} = 0;` 한 줄, 둘째 명령은 `eval /etc/needrestart/conf.d/50-boaz.conf`가 나와야 합니다
- 파일이 없으면 위 한 줄로 만든 뒤 다시 확인합니다

## 11. 서버·IP·배포를 없앨 때 DNS 정리

반납한 공인 IP는 다른 AWS 고객에게 다시 배정될 수 있습니다. 그 IP를 가리키는 레코드가 남아 있으면 서비스 도메인이 외부 서버로 연결되므로 레코드를 먼저 지우고 자원을 없앱니다.

- 대상: EC2 종료, 공인 IP 반납, ALB 삭제, CloudFront 배포 삭제
- 서버를 중지하면 자동 할당된 공인 IP도 반납됩니다. 고정 IP(EIP)가 없는 서버는 중지할 때도 이 절차를 따릅니다
- 나중에 다시 쓸 주소여도 레코드를 남겨 두지 않습니다. 자원을 새로 만들 때 레코드도 새로 만듭니다

| 순서 | 작업 |
| --- | --- |
| 1 | 아래 명령으로 레코드를 저장하고, 없앨 자원의 IP나 DNS 이름을 가리키는 레코드를 모두 찾습니다. CloudFront 원본도 조회해 없앨 자원을 원본으로 쓰는 배포를 찾습니다. CloudFront 원본으로만 쓰여 지울 레코드가 없으면 2~4번을 건너뛰고 5번으로 갑니다 |
| 2 | 1번에서 저장한 `dns-before.json`을 백업으로 두고 PM에게 레코드 삭제를 승인받습니다. 이 파일은 저장소에 커밋하지 않습니다 |
| 3 | 레코드를 지웁니다. Terraform이 관리하는 레코드는 아래 기준을 따르고, 그 밖의 레코드는 콘솔에서 지웁니다 |
| 4 | 삭제한 레코드의 TTL이 지난 뒤 레코드 유형별로 `dig <주소> <유형> @dns.google +noall +comments +answer`를 실행합니다. 상태가 NOERROR 또는 NXDOMAIN이고 그 유형의 응답이 없으면 통과입니다. SERVFAIL이나 시간 초과는 통과가 아니므로 다시 확인합니다 |
| 5 | 없앨 자원을 원본으로 쓰는 배포가 있으면 원본을 교체하거나 배포를 비활성화하고, 배포 상태가 Deployed인지 확인합니다. 그 뒤 자원을 없앱니다 |
| 6 | 백엔드의 CORS와 로그인 이동 허용 목록에 그 주소가 남아 있으면 제거 PR을 올립니다 |

```bash
AWS_PROFILE=boaz aws route53 list-hosted-zones --query 'HostedZones[].[Id,Name]' --output text
AWS_PROFILE=boaz aws route53 list-resource-record-sets --hosted-zone-id <호스팅 영역 ID> \
  --output json > <저장소 밖 로컬 경로>/dns-before.json
AWS_PROFILE=boaz aws cloudfront list-distributions \
  --query 'DistributionList.Items[].[Aliases.Items[0],Status,Origins.Items[].DomainName]' --output json
```

- Windows에는 `dig`가 기본으로 없으므로 4번에서 PowerShell의 `Resolve-DnsName <주소> -Type <유형> -Server dns.google -DnsOnly`를 씁니다. 이름이 없다는 오류(DNS name does not exist)가 나오거나 그 유형의 레코드 없이 SOA만 나오면 통과입니다. 시간 초과 같은 다른 오류는 통과가 아닙니다
- 시즌 종료 때 지우는 ALB는 `season-runbook.md`의 시즌 종료 절차를 따릅니다
- api 배포는 평시에 EC2-A 고정 IP의 퍼블릭 DNS를, 시즌에는 ALB DNS 이름을 원본으로 씁니다. 이 참조는 Route53 조회에 나오지 않습니다
- Terraform이 관리하는 레코드(api·www·admin·static)는 `prevent_destroy`와 안전 게이트 G1이 삭제를 막으므로 코드 PR과 apply만으로 지울 수 없습니다. 지울 일이 생기면 PM 승인을 받아 보호 해제와 게이트 예외 절차를 `docs/records/decisions.md`에 먼저 정합니다. 정하기 전에는 레코드와 자원을 모두 그대로 둡니다. 콘솔로 우회해서 지우지 않습니다
- 조회 결과에는 IP와 자원 정보가 있으므로 공개 이슈나 PR에 붙이지 않습니다
- 프로젝트 자원이 아닌 곳을 가리키는 레코드를 발견하면 PM에게 바로 알리고, 승인받아 레코드를 지운 뒤 engineering-playbook `process/incident.md`에 따라 보안 문제로 기록합니다
