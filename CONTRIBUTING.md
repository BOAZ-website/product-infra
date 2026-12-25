# 기여 가이드

BOAZ 서비스의 AWS 인프라를 Terraform으로 관리하는 저장소입니다. 공개 저장소이므로 시크릿과 식별자를 올리지 않도록 특히 주의합니다.

## 규칙

브랜치, 커밋, 이슈, PR, 리뷰 규칙은 [engineering-playbook](https://github.com/BOAZ-website/engineering-playbook)을 따릅니다. 이 문서와 playbook이 다르면 playbook이 우선합니다.

- 이슈는 playbook의 `tools/new-issue.sh`로 만듭니다.
- 기능 PR은 `dev`로 올립니다. `main` 대상 PR은 릴리스(`dev` → `main`)와 `hotfix/*`만 허용합니다.
- 커밋 메시지는 `type: 설명 (#이슈번호)` 형식입니다(type 11종: feat fix docs style refactor test chore ci build perf revert).
- PR 제목은 `[Type] 내용`, 본문은 PR 템플릿을 쓰고 `Closes #번호` 1개로 이슈를 연결합니다.

## 라이선스

이 저장소에 올리는 기여물은 저장소의 라이선스([Apache-2.0](./LICENSE))로 제공됩니다. BOAZ 이름과 로고는 라이선스에 포함되지 않습니다.

## 개발 환경과 PR 전 확인

- Terraform(CI 기준 `1.15.8`, 최소 `1.15.0`)이 필요합니다. 준비 절차는 [README](README.md)의 "사전 준비"를 봅니다.
- 클론한 뒤 훅을 한 번 켭니다. 커밋 메시지 형식과 민감 정보(`scripts/check-sensitive.sh`)를 검사하며, `--no-verify`로 건너뛰지 않습니다.

  ```bash
  git config core.hooksPath .githooks
  ```

- PR 전에 포맷과 검증을 확인합니다.

  ```bash
  terraform fmt -recursive
  terraform -chdir=envs/prod init -input=false -backend-config=backend.hcl
  terraform -chdir=envs/prod validate
  terraform -chdir=envs/prod plan -input=false
  ```

- 문서만 바꾸는 PR도 이슈와 PR을 거칩니다.
- 공인 IP, 시크릿·키, 개인 계정명은 어디에도 적지 않습니다. 계정 ID와 자원 ID는 `docs/records/`에만 적고, 다른 곳에는 역할명을 씁니다.
- plan에 보호 리소스(RDS, S3, CloudFront)의 `delete`나 `replace`가 있으면 승인 없이 apply하지 않습니다. 운영 절차는 [docs/guides/operations.md](docs/guides/operations.md)를 봅니다.
