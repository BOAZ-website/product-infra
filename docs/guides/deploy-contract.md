# 배포 workflow 계약

backend·frontend 배포 workflow가 참조하는 값과 Terraform 자원의 대응 규칙입니다. 번들·프론트 버킷, CodeDeploy 앱·배포 그룹, 배포 역할, CloudFront 배포 ID를 바꾸기 전과 `Deploy Contract Check`(`.github/workflows/deploy-contract.yml`)가 실패했을 때 이 문서를 봅니다.

## 대응 표

backend 행은 backend `main`의 `.github/workflows/cd.yml`(job `deploy`)이 기준입니다. output은 모두 module output이라 `envs/prod`의 `terraform output`에는 나오지 않습니다. 자동 비교에 쓰는 이름은 `envs/prod`의 파일에서 읽습니다.

| 저장소·workflow | 값과 적힌 형태 | Terraform 자원 | output | 확인 방법 |
| --- | --- | --- | --- | --- |
| backend `cd.yml` | CodeDeploy 앱, 문자열 `boaz-backend` | `module.deploy.aws_codedeploy_app.this` | `module.deploy.application_name` | CI 자동 비교 |
| backend `cd.yml` | 배포 그룹, 문자열 `codedeploy-prod` | `module.deploy.aws_codedeploy_deployment_group.this` | `module.deploy.deployment_group_name` | CI 자동 비교 |
| backend `cd.yml` | 번들 버킷, 문자열 `boaz-codedeploy-bucket` | `module.storage.aws_s3_bucket.this["bundle"]` | `module.storage.bundle_bucket_name`, `module.deploy.bundle_bucket_name` | CI 자동 비교 |
| backend `cd.yml` | 배포 역할, ARN 문자열 안의 `role-prod-github-actions` | `module.iam.aws_iam_role.this["backend"]` | 없음 | 이름은 CI 자동 비교. 계정 ID는 secret `AWS_ACCOUNT_ID`가 있을 때만 비교 |
| frontend `deploy-www.yml`, `rollback-www.yml` | 배포 역할, secret `AWS_ROLE_ARN` | `module.iam.aws_iam_role.this["frontend"]` | 없음 | 자동 비교 불가 |
| frontend 위와 같음 | www 버킷, secret `S3_BUCKET_WWW` | `module.storage.aws_s3_bucket.this["www"]` | 없음 | 자동 비교 불가 |
| frontend 위와 같음 | www 배포 ID, secret `CF_DIST_ID_WWW` | `module.cdn.aws_cloudfront_distribution.www` | 없음 | 자동 비교 불가 |
| frontend_recruiting_admin `deploy.yml`, `restore.yml` | 배포 역할, secret `AWS_ROLE_ARN` | `module.iam.aws_iam_role.this["frontend_admin"]` | 없음 | 자동 비교 불가 |
| frontend_recruiting_admin 위와 같음 | admin 버킷, secret `S3_BUCKET_ADMIN` | `module.storage.aws_s3_bucket.this["admin"]` | 없음 | 자동 비교 불가 |
| frontend_recruiting_admin 위와 같음 | admin 배포 ID, secret `CF_DIST_ID_ADMIN` | `module.cdn.aws_cloudfront_distribution.admin` | 없음 | 자동 비교 불가 |

- secret 행의 자원 대응은 용도에 따른 것입니다. secret의 실제 값은 확인하지 않았습니다.
- `frontend_recruiting_admin`은 28기 서류 평가용 임시 앱입니다. `frontend_admin`에는 배포 workflow가 없고 frontend에는 dev 배포 workflow가 없습니다.

## 자동 검사

`scripts/check_deploy_contract.py`는 backend `main`의 `cd.yml`에 적힌 문자열을 `envs/prod/deploy.tf`, `storage.tf`, `iam.tf`의 문자열과 비교합니다.

- 비교하는 것: 앱, 배포 그룹, 번들 버킷(`s3://` 업로드와 `--s3-location` 모두), 배포 역할 이름, ARN의 계정 ID(secret이 있을 때)
- 비교하지 않는 것: frontend·frontend_recruiting_admin workflow, 배포 방식, AWS 실제 자원, Terraform state와 output
- `modules/` 안의 이름은 읽지 않습니다. `modules/iam/main.tf`와 `envs/prod/iam.tf`의 역할 이름이 서로 달라도 이 검사는 잡지 못합니다.
- 실행 시점: `dev`·`main` 대상 PR, 매주 월요일 10:00 KST, 수동 실행
- 필수 검사(`Apply Ready`)에 포함되지 않고 workflow에 실패 알림 단계도 없습니다. PR 검사 목록이나 Actions 화면에서 확인합니다.

`tests/static/test_deploy_contract.py`는 `envs/prod`의 이름 8개(admin 포함)가 테스트에 적은 기대값과 같은지 별도로 확인합니다.

## 검사가 실패했을 때

| 메시지 | 뜻 | 할 일 |
| --- | --- | --- |
| `값 불일치` | workflow와 `envs/prod`의 값이 다릅니다 | backend `main`과 이 저장소에서 어느 쪽이 바뀌었는지 확인하고 의도한 값으로 맞춥니다. 의도하지 않은 변경이면 바꾼 담당에게 알립니다. 계정 ID 항목이면 secret `AWS_ACCOUNT_ID`도 확인합니다 |
| `workflow 참조 값 누락` | `cd.yml`에서 값을 읽지 못했습니다 | 인자가 삭제됐거나 변수·secret으로 바뀌었는지 확인합니다. 표현 방식이 바뀐 것이면 검사 스크립트를 함께 고칩니다 |
| `Terraform 구성에서 ... 찾지 못함` | `envs/prod`에서 이름을 읽지 못했습니다 | `deploy.tf`, `storage.tf`, `iam.tf`의 선언 형태가 바뀌었는지 확인하고 검사 스크립트의 검사식을 맞춥니다 |
| 경고 `계정 ID 비교를 건너뜀` | 기대 계정 ID가 전달되지 않았습니다. 이 경고만으로는 실패하지 않습니다 | 저장소 secret `AWS_ACCOUNT_ID`가 설정돼 있는지 확인합니다 |

## 값을 바꿀 때

**CodeDeploy 이름과 배포 ID 변경은 plan 안전 게이트와 `prevent_destroy`에 걸리지 않습니다.** 둘 다 삭제·교체만 막는데 이 값들은 update로 바뀌기 때문입니다. apply하는 순간 운영에 반영되므로 아래 내용을 먼저 확인합니다.

| 바꾸는 값 | plan | 순서를 정하지 않고 apply하면 |
| --- | --- | --- |
| CodeDeploy 앱·배포 그룹 이름 | update(막히지 않음) | backend `cd.yml`에 옛 이름이 남아 다음 배포가 실패합니다 |
| 그룹 값의 www·admin 배포 ID | 버킷 정책 update(막히지 않음) | 버킷이 새 배포만 허용해 서비스 중인 배포가 파일을 읽지 못합니다. 이 값만 바꿔서는 배포가 교체되지도 않습니다 |
| S3 버킷 이름, 배포 역할 이름 | 교체(막힘) | 별도 이전 계획이 필요합니다 |

바꾸는 순서와 되돌리는 절차는 정해지지 않았습니다. 작업 전에 인프라 담당과 backend 또는 frontend 담당이 순서, 되돌리는 방법, 되돌릴 담당을 정합니다. 정할 때 다음을 고려합니다.

- 검사는 코드의 문자열만 비교합니다. 양쪽 PR을 머지해 검사가 통과해도 apply 전이면 AWS에는 옛 값이 남아 있습니다.
- backend 값은 어느 쪽을 먼저 머지해도 다른 쪽이 따라올 때까지 검사가 실패합니다. backend `main` 머지는 운영 배포입니다.
- CodeDeploy 이름과 번들 버킷은 SSM에도 값이 있습니다. 이 값은 `envs/prod/params.tf`가 관리하므로 해당 그룹과 `params` 그룹을 각각 apply합니다. 시즌 전환 스크립트 `season-up.sh`는 CodeDeploy 이름을 SSM에서 읽지만 번들 버킷은 SSM에서 읽지 않습니다.
- `season-up.sh`는 마지막으로 성공한 배포를 찾아 그 배포가 쓴 번들 버킷과 키로 다시 배포합니다. CodeDeploy 이름을 바꿨다면 새 이름으로 배포가 성공한 것을 확인한 뒤 실행합니다. 번들 버킷을 바꿨다면 그때까지 옛 버킷을 남겨 둡니다.
- 코드를 되돌려도 AWS와 SSM 값은 돌아오지 않습니다. 같은 그룹을 다시 apply해야 합니다.

### 함께 고칠 곳

| 값 | 이 저장소 | 앱 저장소 |
| --- | --- | --- |
| 번들 버킷 | `envs/prod/storage.tf`, `modules/iam/policies.tf`, `bootstrap/ci_apply_write.tf`, `scripts/season/register-ssm-params.sh`, 테스트 기대값 | backend `cd.yml` |
| www·admin 버킷 | `envs/prod/storage.tf`, `modules/iam/policies.tf`, `bootstrap/ci_apply_write.tf`, 테스트 기대값 | secret `S3_BUCKET_WWW`, `S3_BUCKET_ADMIN` |
| CodeDeploy 앱·배포 그룹 | `envs/prod/deploy.tf`, `bootstrap/ci_apply_write.tf`, `scripts/season/register-ssm-params.sh`, 테스트 기대값 | backend `cd.yml` |
| 배포 역할 이름 | `modules/iam/main.tf`, `envs/prod/iam.tf`, 테스트 기대값 | backend `cd.yml` 또는 secret `AWS_ROLE_ARN` |
| CloudFront 배포 ID | 그룹 값의 `distribution_ids`(cdn·iam·obs)와 `storage.frontend_distribution_ids` | secret `CF_DIST_ID_WWW`, `CF_DIST_ID_ADMIN` |

- 테스트 기대값은 `tests/static/test_deploy_contract.py`에 있습니다. CodeDeploy 이름과 번들 버킷은 `scripts/season/README.md`의 현재 값 표도 고칩니다.
- `bootstrap/ci_apply_write.tf`는 apply workflow의 쓰기 권한입니다. 관리자가 `bootstrap`에서 따로 apply하며, 빠뜨리면 workflow가 권한 부족으로 실패할 수 있습니다.
- 그룹 값은 SSM 파라미터에 있고 관리자만 갱신합니다. 구조는 [import-procedure.md](import-procedure.md)를 봅니다.
