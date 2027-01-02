# product-infra 문서 안내

운영 AWS 인프라를 Terraform으로 옮기는 작업의 문서 모음입니다. 이 저장소가 정본이고, 노션 WBS·명세서는 PM이 필요할 때 옮겨 갱신하는 사본입니다.

## 역할별 읽기 순서

**Phase 2부터 그룹을 맡은 팀원**

1. `wbs/00-wbs.md` — 읽는 법, 담당 구분, **import 그룹 배정표**(내 그룹·티켓·수정 파일 확인)
   - `wbs/01-schedule.md` — Phase 일정(내 Phase의 기간·완료 기준·티켓 순서)
2. `guides/import-procedure.md` — 모든 그룹이 따르는 공통 절차(파일 규칙, apply 순서, 작업 9단계, PR 체크리스트)
3. 내 그룹 명세서(`wbs/21-*.md` ~ `wbs/27-*.md`) — 그룹 고유 기능과 완료 확인 방법
4. 필요할 때: `overview/migration-plan.md`(배경·원칙), `records/inventory.md`(조사 기록)

**인프라 리드(Phase 0~1)**

1. `overview/migration-plan.md` → `wbs/00-wbs.md` → `wbs/01-schedule.md` → `wbs/1x-*.md`(Phase 1 명세서)

## 디렉터리

| 경로 | 내용 | 원본 |
| --- | --- | --- |
| `overview/` | 배경·목표·원칙·시즌 전환 모델(`migration-plan.md`), 현행 인프라(`current-infra.md`) | 저장소 |
| `wbs/` | WBS, Phase 일정, 명세서 12개. 티켓 키 `NET-01`, 기능 ID `NET-01-01` | 저장소(정본). 노션 WBS·명세서는 사본 |
| `guides/` | 팀원 공통 작업 절차(`import-procedure.md`), 시즌 전환 런북(`season-runbook.md`), 운영 절차(`operations.md`), dev 서버 가이드(`dev-server.md`), 배포 workflow 계약(`deploy-contract.md`) | 저장소 |
| `records/` | 조사 기록(inventory), 결정·확인 필요 레지스터(decisions), import 기록(import-log), 2026-12 시즌 기술 점검표(2026-12-season-readiness) | 저장소 |

`wbs/` 파일 번호 앞자리 = 명세서의 주된 Phase: 0x 모두가 먼저 읽는 페이지 · 1x Phase 1(인프라 리드) · 2x Phase 2(준비 20, 1차 21~23, 2차 24~27) · 4x Phase 4 · 5x 운영 구간·Phase 5. Phase 3 티켓은 STA·OBS 명세서 안에 있습니다.

## 문서 규칙

- 작업 순서·티켓·완료 조건의 기준은 `docs/wbs/`(정본). 바꿀 때는 저장소를 먼저 PR로 고칩니다. 노션 WBS·명세서는 PM이 필요할 때 저장소 내용을 옮겨 갱신하는 사본이며, 내용이 다르면 저장소가 맞습니다(engineering-playbook `products/infra.md`).
- `guides/`·`records/`는 저장소가 원본입니다. 노션에는 링크로 둡니다.
- `.kiro/specs/product-infra-migration/`(requirements·design·tasks)은 초기 설계 참고용입니다. 명세서의 P1~P10 검증 속성 정의가 `design.md`에 있습니다. 내용이 WBS와 다르면 WBS를 따릅니다.
- 공인 IP·시크릿·키는 어떤 문서에도 적지 않습니다. 계정 ID·자원 ID는 `records/`에만 적고, 다른 문서에는 역할명으로 씁니다. 전체 규칙은 저장소 README의 "보안 정보 공개 금지"와 `AGENTS.md`에 있습니다. `scripts/check-sensitive.sh`가 CI·커밋 전 훅에서 자동 검사합니다.
- 문체는 engineering-playbook `conventions/doc-style.md`를 따릅니다. `overview/`·`wbs/`·`guides/`와 `records/`의 조사·작업 기록은 `~합니다`, `records/decisions.md`의 새 기록은 `~한다`로 씁니다. 인칭 표현(우리 등)은 쓰지 않습니다.
- 추정값은 `[추정]`, 확인되지 않은 사실은 `[확인 필요]`로 표기합니다. 일정이 정해지지 않은 기한은 티켓·Phase 기준(예: "STO-01 전", "Phase 2 2차 중")으로 적고, 일정 확정 후 날짜로 바꿉니다.

