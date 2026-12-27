# 아카이브 이미지 공개 읽기 제거 순서 (#242)

`boaz-archiving` 버킷의 공개 읽기를 CloudFront 경유로 바꾸고, 계정 수준 S3 퍼블릭 액세스 차단(이하 PAB)을 켜기까지의 1회성 절차 기록
순서가 바뀌면 홈페이지 아카이브 이미지가 바로 깨지므로 단계마다 시작 조건을 확인한 뒤 진행함

- 상위 이슈: #242. 이 문서는 #281
- 공개 저장소 규칙: 계정 ID는 `<계정ID>`로 적음. 실제 값은 `inventory.md` 1절 참조

## 1. 적용 전 기준선 (2026-12-25 읽기 조회)

- 계정 수준 PAB: 미설정
- 버킷 12개 중 정책으로 공개된 버킷은 `boaz-archiving` 하나
- `boaz-prod-frontend`: 버킷 PAB는 꺼져 있으나 정책이 OAC 전용이라 비공개
- `boaz-archiving`, `boaz-prod-frontend`: BucketOwnerEnforced(ACL 비활성)
- 나머지 버킷: 버킷 PAB 4개 모두 true
- 이 기준선과 달라지면 6단계 시작 조건 재조회에서 원인을 확인한 뒤 진행함

## 2. 버킷 구분

| 버킷 | 용도 | 이번 작업 |
|---|---|---|
| `boaz-archiving` | 홈페이지 아카이브 공개 이미지. `Principal:*` `s3:GetObject` 정책(`Statement1`)으로 공개 | 대상 |
| `boaz-archive-<계정ID>` | 2023 사이트 빌드 tar.gz 보관(Deep Archive). `bootstrap/` 관리, PAB 전체 true | 무관 |

- 이름이 비슷하므로 명령·PR에서 버킷 이름을 끝까지 적음

## 3. 적용 순서

| 단계 | 작업 | 담당 이슈 | 시작 조건 | 확인 방법 |
|---|---|---|---|---|
| 1 | 정적 파일 전용 CloudFront 배포(`static.bigdataboaz.com`, OAC) 생성 | #245 | cdn 동결 종료, cdn import(#60·#61·#62) apply 완료와 "No changes" 확인. 그 뒤에 #245 PR을 머지함(비고 1) | apply 종료 코드 0, 배포 상태 Deployed |
| 1-1 | 새 배포 ID를 storage 그룹 값(SSM 파라미터)에 아카이브 전용 키로 추가 | #246 | 1단계 완료 | `terraform -chdir=envs/prod plan -target=module.storage`가 "No changes"(기존 코드가 새 키를 쓰지 않으므로 바뀌는 것이 없어야 함) |
| 2 | `boaz-archiving` 정책에 CloudFront 읽기 추가(공개 읽기는 그대로 둠) | #246 | 1-1단계 완료(그 전에는 #246 PR을 머지하지 않음) | 정책 JSON에 `Statement1`(공개)이 그대로 남고 CloudFront 문이 추가됨. plan은 정책 update 1건, 교체·삭제 0 |
| 3 | 새 주소로 샘플 이미지 조회 | (확인만) | 2단계 apply 완료 | 새 주소 샘플 여러 건이 HTTP 200 |
| 4 | 백엔드가 새 주소를 쓰도록 배포 | backend#308 | 3단계 확인 | 응답의 이미지 주소가 새 주소로 나옴 |
| 5 | DB에 저장된 옛 S3 주소 수정 | backend#308 | 4단계 완료, 4절 조건 충족 | 4절 전후 건수 대조 |
| 6 | `boaz-archiving` 공개 읽기 제거와 버킷 PAB 켜기 | #283 | 5절 조건 충족, 운영진 승인 | 아래 비고 3 |
| 7 | 계정 수준 PAB 4개 켜기(`bootstrap/`) | #282 | 6단계 완료 | 로컬 bootstrap plan 생성 1·변경 0, apply 뒤 `inventory.md` 1절 갱신 |

비고

1. #245는 cdn import와 묶지 않고, import apply가 "No changes"로 끝난 뒤 따로 apply함
   - 묶으면 import 완료 기준 "import 11건, update 2건, 생성 0건"을 쓸 수 없게 됨
   - 묶으면 실패 원인을 구분하기 어려움
   - `apply-group.sh`가 `module.cdn` 전체를 적용하므로 #245 PR도 import apply 뒤에 머지함
   - cdn은 동결 그룹이라 `ALLOW_FROZEN_GROUP=1`로 실행하고, 동결 종료와 OPS-02 전체 plan 확인(`decisions.md`) 뒤에만 착수함
2. storage는 순환 참조 때문에 cdn output을 참조할 수 없어 새 배포 ID를 그룹 값으로 받음
   - `frontend_distribution_ids`에 넣지 않고 아카이브 전용 키를 따로 둠(예: `archive_distribution_id`, 이름은 #246에서 확정)
   - 기존 키에 더하면 validation이 www·admin만 허용해, 파라미터와 코드 중 한쪽만 바뀐 동안 plan이 실패함. 전용 키는 코드보다 파라미터를 먼저 갱신해도 됨
   - 파라미터는 관리자가 갱신함(`import-procedure.md` 1-1절)
   - #246 PR에서 `modules/storage/variables.tf`의 `group_vars` 타입에 키 추가, `policies.tf`의 archiving 정책에 CloudFront 문 추가, `import-procedure.md` 1-1절 그룹별 키 표와 `envs/prod/tests/season.tftest.hcl`의 storage 가짜 값에 키 추가
3. 6단계 확인
   - apply 전 plan에서 `Principal:*` 문이 사라지고 CloudFront 문만 남는지 확인함
   - plan은 정책·버킷 PAB update만이고 교체·삭제 0
   - apply 뒤 새 주소 200, 옛 S3 주소 403
   - 한 번의 apply에서 버킷 PAB와 정책 교체가 충돌해 실패하면 정책 먼저, PAB 다음으로 2회 나눔
4. 6단계 코드(`Statement1` 제거와 storage `block_public_access = true`)는 storage가 동결 대상이 아니라 머지하면 바로 apply 대상이 됨. 시작 조건을 충족하기 전에는 PR을 올리지 않음
5. 7단계 PR은 Draft로 두었다가 6단계 완료 뒤 Ready로 바꿈
## 4. 5단계 DB 주소 수정 조건 (backend#308에서 지킴)

backend#308에서 먼저 정할 것: 응답 시점 변환과 DB 수정 중 하나만 택함 [확인 필요: backend#308 결정]
응답 시점 변환만 택하면 이 절의 DB 조건은 해당하지 않으나, 변환 코드가 배포되어 있어야 6단계로 갈 수 있음

DB를 수정한다면 아래를 모두 충족한 뒤 실행함

- 수동 RDS 스냅샷을 만들고 사용 가능 상태를 확인함
- 수정 대상 행의 id와 원본 URL을 파일로 내보내 보관함
- 수정 전후로 옛 주소를 포함한 행의 건수를 센 뒤 대조함(수정 뒤 옛 주소 건수 0, 새 주소 건수는 대상 건수와 같음)
- 되돌리는 SQL(새 주소를 옛 주소로 되돌림)을 미리 작성하고, 내보낸 원본 URL로 검증함
- 운영진 승인을 받음

## 5. 6단계 시작 조건

아래를 모두 충족해야 6단계 PR을 올림

- 1~5단계 완료, 새 주소 샘플 200 확인
- 외부에 남은 옛 S3 주소(Notion, Discord, 검색엔진 결과 등)는 6단계 뒤 열리지 않게 됨. 이 끊김을 감수할지 운영진이 확인함
- 버킷 상태를 다시 조회해 1절 기준선과 비교함. 읽기 전용 명령만 사용함

```bash
# 버킷 이름 목록
aws s3api list-buckets --query 'Buckets[].Name' --output text

# 버킷마다 반복
aws s3api get-public-access-block --bucket <버킷>
aws s3api get-bucket-policy-status --bucket <버킷>
aws s3api get-bucket-website --bucket <버킷>
aws s3api get-bucket-acl --bucket <버킷>

# 계정 단위
aws s3control list-access-points --account-id <계정ID>
aws s3control get-public-access-block --account-id <계정ID>
```

- 정책 공개 버킷이 `boaz-archiving` 하나뿐이고, 다른 버킷은 정적 웹사이트·공개 ACL·액세스 포인트가 없어야 함
- 7단계 직전에 같은 조회를 한 번 더 하고, 정책 공개 버킷이 0이어야 함
- `NoSuchPublicAccessBlockConfiguration`, `NoSuchBucketPolicy`, `NoSuchWebsiteConfiguration` 오류는 설정이 없다는 뜻이며, 1절 기준선과 같으면 정상

## 6. 되돌리기

실행 순서와 횟수

1. `bootstrap/` apply 1회: 계정 PAB 4개 값을 false로 바꿈(update). `prevent_destroy`는 update를 막지 않음. 자원 삭제로 되돌리려면 `lifecycle` 블록을 먼저 지워야 함
2. `envs/prod` apply 1회: 버킷 PAB 해제
3. `envs/prod` apply 1회: 공개 읽기 정책 복원
4. DB 주소 되돌림(4절의 되돌리는 SQL)

나누는 이유
- `block_public_policy`가 켜져 있는 동안은 공개 정책을 넣을 수 없음
- 버킷 PAB(`modules/storage/main.tf`)와 정책(`modules/storage/policies.tf`) 사이에 `depends_on`이 없어 같은 apply 안에서 순서가 보장되지 않음
- `depends_on`을 거는 대안도 있으나, 되돌리기 중 코드 변경을 줄이려고 나눔

되돌리기를 시작하기 전에 이미지가 깨진 원인이 PAB인지, 새 주소 쪽인지 먼저 구분함
