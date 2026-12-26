# AGENTS.md

AI 도구(Claude Code, Codex, Kiro 등)가 이 저장소에서 작업할 때 따르는 규칙. 사람에게도 같은 규칙이 적용된다. `CLAUDE.md`는 이 파일을 불러온다.

<!-- playbook-block:start 2026-11-29f -->
## 필수: engineering-playbook 먼저 받기

- 이 저장소에서 작업하기 전에 이 저장소 폴더에서 아래 명령을 그대로 실행한다. engineering-playbook 공식 저장소의 `main`을 같은 상위 폴더(`../engineering-playbook`)에 받고 확인한다. 처음이면 클론하고, 이미 있으면 최신으로 맞춘다.
  ```bash
  (
    set -e
    P=../engineering-playbook
    fail() { echo "중단: $1" >&2; exit 1; }
    [ -d "$P" ] || git clone -q https://github.com/BOAZ-website/engineering-playbook.git "$P" || fail "클론 실패"
    cdup=$(git -C "$P" rev-parse --show-cdup) || fail "저장소를 읽지 못함"
    [ -z "$cdup" ] || fail "${P}가 저장소 최상위 폴더가 아님"
    url=$(git -C "$P" remote get-url origin) || fail "origin을 읽지 못함"
    u=${url%/}; u=${u%.git}
    case "$u" in
      https://github.com/BOAZ-website/engineering-playbook|git@github.com:BOAZ-website/engineering-playbook|ssh://git@github.com/BOAZ-website/engineering-playbook) ;;
      *) fail "origin이 공식 저장소가 아님(허용: https://github.com/BOAZ-website/engineering-playbook, git@github.com:BOAZ-website/engineering-playbook, ssh://git@github.com/BOAZ-website/engineering-playbook)" ;;
    esac
    hidden() {
      lf=$(git -C "$P" ls-files -v) || fail "파일 목록을 읽지 못함"
      rc=0; printf '%s\n' "$lf" | LC_ALL=C grep -q '^[a-zS] ' || rc=$?
      [ "$rc" -ne 0 ] || fail "변경을 숨기는 표시(assume-unchanged·skip-worktree)가 있음"
      [ "$rc" -eq 1 ] || fail "검사 실패(grep 종료 코드 $rc)"
    }
    st=$(git -C "$P" status --porcelain -uno) || fail "상태를 읽지 못함"
    [ -z "$st" ] || fail "수정한 파일이 있음"
    hidden
    git -C "$P" fetch -q origin +refs/heads/main:refs/remotes/origin/main || fail "받기 실패"
    want=$(git -C "$P" rev-parse --verify refs/remotes/origin/main) || fail "origin/main을 읽지 못함"
    git -C "$P" switch -q main || fail "main으로 바꾸지 못함"
    git -C "$P" merge -q --ff-only "$want" || fail "main을 공식 main으로 맞추지 못함"
    head=$(git -C "$P" rev-parse --verify HEAD) || fail "HEAD를 읽지 못함"
    [ "$head" = "$want" ] || fail "HEAD가 공식 main과 다름"
    st=$(git -C "$P" status --porcelain -uno) || fail "상태를 읽지 못함"
    [ -z "$st" ] || fail "수정한 파일이 있음"
    hidden
    echo "확인 완료: $want"
  )
  ```
- 확인 기준: 명령이 `확인 완료`를 출력하고 종료 코드 0으로 끝났을 때만 그 내용을 따른다. 어느 단계든 실패하면 그 자리에서 멈추고 0이 아닌 종료 코드를 낸다. `../engineering-playbook`이 저장소 최상위 폴더가 아니거나 origin이 공식 저장소가 아니거나 수정한 파일·변경을 숨기는 표시가 있으면 받기 전에 멈춰 기존 `main`을 바꾸지 않는다.
- 공식 저장소 주소로 인정하는 것은 `https://github.com/BOAZ-website/engineering-playbook`, `git@github.com:BOAZ-website/engineering-playbook`, `ssh://git@github.com/BOAZ-website/engineering-playbook` 세 가지(끝의 `.git`, `/`는 있어도 됨)뿐이다. 포크나 다른 주소로 받은 폴더는 기준으로 쓰지 않는다.
- 브랜치·커밋·이슈·PR·리뷰·권한·문서 작성을 포함한 모든 개발 규칙은 engineering-playbook의 지침을 따른다. 이 파일과 playbook 내용이 다르면 playbook이 우선한다.
- AI 도구는 위 확인 기준을 만족하지 못하면 개발 작업(코드 수정, 커밋, 이슈·PR 생성)을 시작하지 않고 사용자에게 알린다. playbook 없이 AI로 개발할 수 없다.
- 파일 수정, 커밋, 푸시, 이슈·PR 생성, 댓글·리뷰 게시를 하지 않는 읽기·리뷰·질문 답변은 위 확인 없이 할 수 있다. 읽기 전용 환경에서는 받기 명령을 실행하지 않는다.
- 확인 없이 한 리뷰는 playbook 기준을 확인하지 못했음을 결과에 밝히고, playbook 규칙 위반 여부는 단정하지 않는다. 결과를 댓글로 올리거나 파일을 고치려면 먼저 위 확인 기준을 만족해야 한다.
<!-- playbook-block:end -->

<!-- playbook-block:start 2026-11-29e -->
## 작업별로 먼저 읽을 playbook 문서

공통 규칙은 아래 문서에만 있고 이 파일에 복사하지 않는다. 이 저장소 고유 규칙은 아래 "협업 규칙" 절에만 둔다. 해당 작업을 하기 전에 표의 문서와 "협업 규칙" 절을 함께 읽고 따른다.

| 작업 | 먼저 읽을 곳(`../engineering-playbook/` 기준) |
|---|---|
| 이슈 만들기 | `conventions/issue-pr.md` "이슈", "분류 방식", "분류 기준". 이슈는 `gh issue create`가 아니라 `tools/new-issue.sh`로 만든다 |
| 브랜치·커밋 | `conventions/git.md`, 이 저장소 값은 `conventions/repos.md`의 이 저장소 행 |
| PR 올리기·머지 | `conventions/issue-pr.md` "PR 제목과 이슈 연결", "PR", "체크리스트 완료와 머지·종료" |
| 리뷰 | `conventions/code-review.md` |
| 문서 작성(README, 주석, 이슈·PR 본문 포함) | `conventions/doc-writing.md` |
| AI 도구 사용 | `conventions/ai-usage.md` |

- 이 저장소의 Project 기본값: Terraform Migration(Phase 5 인수 판정 OPS-07 뒤에는 SRE & 장애 대응)
<!-- playbook-block:end -->

## 협업 규칙

이 저장소에만 있는 규칙이다. 공통 규칙은 위 "작업별로 먼저 읽을 playbook 문서"를 따른다.
- 커밋: `type: 설명 (#이슈번호)`, 훅 있음(`commit-msg`, `pre-commit`)
- 커밋 훅: 클론한 뒤 `git config core.hooksPath .githooks`를 한 번 실행해 켠다. AI 도구는 커밋하기 전에 `git config core.hooksPath`가 `.githooks`인지 확인하고, 아니면 이 명령을 실행한다. 훅은 건너뛰지 않는다.
- PR 전 검사: `terraform fmt -recursive`, `terraform -chdir=envs/prod validate`, `bash scripts/check-sensitive.sh`, `python -m pytest`. 준비와 plan 절차는 `CONTRIBUTING.md` "개발 환경과 PR 전 확인"을 본다
- PR 저장소별 확인: 자기 그룹 파일만 수정, plan의 교체·삭제 0건, 보호 자원 `prevent_destroy`, 시크릿 없음, 계정·자원 ID는 `docs/records/`에만 있고 그 밖의 파일·PR 본문에는 없음
- 이 저장소 고유 규칙은 이 절 말고도 아래 "공개 저장소 보안 규칙", "GitHub Milestone·이슈 생성 규칙", "이 저장소 고유 문서 규칙" 절에 있다. 작업 전에 함께 읽는다

## 공개 저장소 보안 규칙 (반드시 지킬 것)

이 저장소는 공개 저장소다. 문서·코드·커밋 메시지·PR 본문·이슈·코멘트를 작성할 때 아래를 지킨다.

- **절대 적지 않는다:** 공인 IP 주소(개인·사무실·서버 모두, `ec2-x-x-x-x` 형태의 EC2 퍼블릭 DNS 포함), SSH 허용 IP, 비밀번호·토큰·시크릿 값, AWS 액세스 키, 개인 키, 개인 계정명(IAM 사용자명 등)
- **`docs/records/`에만 적는다:** AWS 계정 ID, 계정 ID가 들어간 ARN, 자원 ID(VPC·서브넷·보안 그룹·인스턴스·EIP·CloudFront 배포·Route53 영역 등), IAM 고유 ID, ELB·RDS·CloudFront 엔드포인트 주소, KMS 키 ID
- 그 밖의 문서에는 역할명으로 쓴다. 예: "EC2-A", "api CloudFront 배포", "운영진 개인 IP 2개"
- AWS 조사 결과를 문서로 옮길 때도 위 규칙을 적용한다. 조회한 값을 그대로 붙여 넣지 않는다.
- 시크릿은 조회 자체를 하지 않는다(SSM 복호화, RDS 비밀번호 조회 금지).
- 커밋 전 `scripts/check-sensitive.sh`를 실행하거나 `.githooks/pre-commit` 훅을 켠다("커밋 훅" 항목의 명령). 검사를 건너뛰지 않는다(`--no-verify` 금지).
- push protection에 막히면 우회(bypass)하지 말고 값을 지운 뒤 커밋을 다시 만든다. CI의 gitleaks가 실패해도 같다.
- `scripts/check-sensitive.sh`의 검사식을 바꾸면 `scripts/test-check-sensitive.sh`에 사례를 추가하고 함께 통과시킨다.
- 식별자(계정 ID·ARN·자원 ID·CloudFront·Route53 ID·IAM 고유 ID·ELB·RDS·CloudFront 엔드포인트·UUID·액세스 키·공인 IP) 검사식은 `scripts/plan_summary.py`의 `_REDACT_PATTERNS`(PR·이슈 댓글 마스킹)와 같은 기준이다. 한쪽을 바꾸면 다른 쪽도 함께 바꾸고, 새 식별자 범주는 `tests/static/test_sensitive_redact_parity.py` 표본에도 추가해 통과시킨다(이 테스트는 자원 ID 접두어 목록과 표본 판정이 같은지만 봄).
- 규칙 원문: README.md "보안 정보 공개 금지"

## GitHub Milestone·이슈 생성 규칙

- 승인 없이 Milestone·이슈를 만들지 않는다(AI 도구 포함). 만드는 방법과 시점은 playbook `conventions/issue-pr.md` "마일스톤"을 따른다.
- Phase 구분과 티켓 목록: `docs/wbs/01-schedule.md`. 규칙 원문: README.md "Milestone / 이슈 생성"

## 이 저장소 고유 문서 규칙

- 완료 항목(`docs/records/decisions.md`의 `완료` 행, `docs/wbs/*.md`의 완료 티켓)은 확정된 결과만 적는다. "~ 회의에서 ~로 결정함" 같은 경과 대신 "~ 채택", "~로 확정"으로 쓰고, "예정", "대응" 같은 진행형 표현을 남기지 않는다.

## 문서 위치

- 문서 지도와 읽기 순서: `docs/README.md`
- 작업 목록·명세서(기준 문서, 저장소가 정본이고 노션은 사본): `docs/wbs/`
- 그룹 import 공통 절차: `docs/guides/import-procedure.md`
- 조사·결정·import 기록: `docs/records/`
