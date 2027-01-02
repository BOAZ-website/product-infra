# dev 서버 가이드

기준일 2027-01-02, 작성: 인프라 담당, 관련 이슈: #379(서버 생성), #380(주소 연결과 443 공개)

FE와 BE가 함께 쓰는 dev 서버(Lightsail 1대)를 `envs/dev`로 만들고 바꾸는 절차입니다.

## 이 문서의 범위

- 서버, 고정 IP, 방화벽, 초기 설정 스크립트를 다룹니다. 앱과 DB 실행은 BOAZ-website/backend#391을 따릅니다.
- plan과 apply는 관리자가 로컬에서 실행합니다. CI 역할과 읽기 전용 팀원은 dev state를 읽을 수 없습니다.
- PR의 CI는 `envs/prod`만 plan합니다. `envs/dev`는 `validate`, 테스트, TFLint만 검사하므로 plan 결과를 관리자가 직접 확인합니다.
- 가짜 데이터만 씁니다. 운영 DB, 버킷, 파라미터, 비밀값은 연결하지 않습니다.

## 1. 준비

저장소 루트에서 실행합니다. AWS 로그인은 [import-procedure.md 0-1절](import-procedure.md#0-1-aws-계정과-자격-증명)을 따릅니다.

```bash
export AWS_PROFILE=boaz
cp envs/dev/backend.hcl.example envs/dev/backend.hcl
cp envs/dev/terraform.tfvars.example envs/dev/terraform.tfvars
# 두 파일의 값을 채운 뒤 실행
terraform -chdir=envs/dev init -input=false -lockfile=readonly -backend-config=backend.hcl
```

- state 버킷 이름과 계정 ID는 `docs/records/inventory.md`에 있습니다.
- `https_allowed_cidrs`에는 443 접속을 허용할 IP를 적습니다. IP 1개는 끝에 `/32`를 붙입니다.
- 두 파일은 커밋되지 않습니다. 팀원 IP는 PR, 이슈, 문서 어디에도 적지 않습니다.

## 2. plan과 apply 순서

| 순서 | 할 일 | 통과 기준 |
| --- | --- | --- |
| 1 | PR 브랜치에서 아래 plan 명령을 실행 | 첫 생성이면 create 4건만 있음(서버, 고정 IP, 고정 IP 연결, 방화벽) |
| 2 | 요약의 개수와 자원 주소만 PR에 기록 | IP, 계정 ID, plan 원문이 없음 |
| 3 | PR을 머지하고 최신 `main`에서 plan 명령을 다시 실행 | 1번과 결과가 같음 |
| 4 | 저장한 plan을 적용 | 오류 없이 끝남 |
| 5 | 3절의 첫 apply 뒤 확인을 진행 | 모든 항목 통과 |

plan 명령입니다. 저장한 plan과 JSON에는 IP가 들어 있으므로 공유하지 않습니다.

```bash
terraform -chdir=envs/dev plan -input=false -lock-timeout=5m -out=plan.bin
terraform -chdir=envs/dev show -json plan.bin > /tmp/dev-plan.json
python3 scripts/plan_summary.py summary /tmp/dev-plan.json
python3 scripts/plan_gate.py /tmp/dev-plan.json
```

적용 명령입니다. 적용하거나 중단한 뒤에는 두 파일을 지웁니다.

```bash
terraform -chdir=envs/dev apply plan.bin
rm -f envs/dev/plan.bin /tmp/dev-plan.json
```

- 예상하지 못한 변경이나 삭제가 있으면 적용하지 않습니다.
- 첫 apply에서 서버가 생긴 뒤 방화벽이 적용되기 전까지는 Lightsail 기본 규칙(22와 80 전체 공개)이 쓰입니다. apply가 중간에 실패하면 바로 원인을 확인하고 plan부터 다시 실행합니다.

## 3. 첫 apply 뒤 확인

관리자 컴퓨터에서 plan을 한 번 더 실행합니다. `No changes`가 나와야 합니다.

```bash
terraform -chdir=envs/dev plan -input=false -lock-timeout=5m
```

Lightsail 콘솔의 방화벽에서 아래를 확인합니다.

- 80은 전체, 443은 `https_allowed_cidrs`에 적은 IP만 허용합니다.
- 22는 브라우저 SSH만 허용하고 다른 IP가 없습니다.
- 다른 포트와 IPv6 규칙이 없습니다.

브라우저 SSH로 접속해 초기 설정을 확인합니다.

```bash
cloud-init status --wait --long
swapon --show
docker compose version
sudo docker info --format '{{.LoggingDriver}}'
cat /etc/docker/daemon.json
apt-config dump | grep 'APT::Periodic'
```

| 확인 항목 | 통과 기준 |
| --- | --- |
| `cloud-init` | `status: done`, `errors: []` |
| 스왑 | `/swapfile`, 2G |
| Docker Compose | 버전이 나옴 |
| 컨테이너 로그 | `json-file`, `max-size` 10m, `max-file` 3 |
| 자동 보안 업데이트 | `Update-Package-Lists`와 `Unattended-Upgrade`가 `"1"` |

`status: error`이면 아래 로그에서 마지막으로 실행한 명령을 찾습니다. 스크립트는 실패한 명령에서 멈추며 정상으로 끝나면 `dev server setup finished`를 남깁니다.

```bash
sudo tail -n 50 /var/log/cloud-init-output.log
```

## 4. 바꿀 때 주의할 점

### 443 허용 범위를 바꿀 때

Lightsail 방화벽 규칙은 제자리에서 수정되지 않습니다. 허용 범위를 바꾸면 plan에 방화벽 교체 1건(삭제 1, 추가 1)이 나오고 적용하는 동안 80, 443, 22 접속이 잠시 끊깁니다. 2027-01-09에 443을 전체 공개로 바꿀 때도 같습니다.

- QA나 시연 중에는 바꾸지 않고 쓰는 사람에게 시각을 미리 알립니다.
- plan에 `aws_lightsail_instance_public_ports.dev` 교체만 있는지 확인합니다. 서버 교체가 함께 나오면 적용하지 않습니다.
- `plan_gate.py`는 이 교체를 `G4`로 차단합니다. [확인 필요: 이 1건을 예외로 승인할 사람]

### 초기 설정 스크립트를 고칠 때

`envs/dev/user_data.sh`는 서버를 처음 만들 때 한 번만 실행됩니다. 파일을 고쳐도 기존 서버에는 반영되지 않고 plan에도 변경이 나오지 않습니다. 기존 서버에는 브라우저 SSH로 접속해 같은 내용을 직접 적용합니다.

### 서버가 교체되는 변경

서버 크기(`bundle_id`), OS(`blueprint_id`), 이름, 가용 영역을 바꾸면 서버가 교체되어 DB와 서버에 만든 설정이 사라집니다. 고정 IP는 유지되고 새 서버에 다시 연결됩니다. 바꾸기 전에 다시 설정할 항목을 확인합니다.

## 5. 커널 업데이트와 재부팅

보안 업데이트는 매일 자동으로 설치되지만 서버는 스스로 재부팅하지 않습니다. 커널 업데이트는 직접 재부팅해야 적용됩니다.

1. 재부팅이 필요한지 확인합니다. 파일이 없다는 메시지가 나오면 필요하지 않습니다.

   ```bash
   cat /var/run/reboot-required
   ```

2. 패키지 설치가 진행 중인지 확인합니다. 둘 다 `inactive`여야 합니다.

   ```bash
   systemctl is-active apt-daily.service apt-daily-upgrade.service
   ```

3. 쓰는 사람에게 알리고 재부팅합니다.

   ```bash
   sudo systemctl reboot
   ```

4. 다시 접속해 스왑과 컨테이너를 확인합니다.

   ```bash
   swapon --show
   sudo docker ps
   ```
