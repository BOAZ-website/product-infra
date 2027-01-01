#!/usr/bin/env bash
# 관리자 로컬 apply 절차(docs/guides/import-procedure.md 2절 3~6단계)를 한 명령으로 실행한다.
#
#   scripts/apply-group.sh <그룹> [이슈 번호]
#   예: AWS_PROFILE=boaz scripts/apply-group.sh iam 51
#
# 순서: main 최신 확인 → plan -out → 로컬 게이트(plan_gate.py) → 요약 출력 → 확인 입력
#       → 같은 plan 파일로 apply → 다시 plan해 "No changes" 확인
#       → 요약을 그룹 이슈(이슈 번호가 있으면)와 main 최신 커밋을 머지한 PR에 코멘트로 남김
# 대상은 -target=module.<그룹>으로 그 그룹만 잡는다. plan에 다른 그룹 주소가 있으면 멈춘다.
# plan 파일·JSON에는 값이 평문으로 들어가므로 저장소 밖 임시 폴더에 두고 끝나면 지운다.
set -euo pipefail

GROUPS_ALLOWED="obs network iam params storage compute database cdn deploy"
group="${1:-}"
issue="${2:-}"
if [[ -z "${group}" || " ${GROUPS_ALLOWED} " != *" ${group} "* ]]; then
  echo "사용법: $0 <${GROUPS_ALLOWED// /|}> [이슈 번호]" >&2
  exit 2
fi
if [[ -n "${issue}" && ! "${issue}" =~ ^[0-9]+$ ]]; then
  echo "이슈 번호는 숫자여야 함: ${issue}" >&2
  exit 2
fi

# 동결 그룹: 시즌 전환(season-up.sh)이 Terraform 밖에서 바꾸는 자원을 가진 그룹은 동결 종료 전까지 apply하지 않는다
# (decisions.md "Phase 2 2차 apply 마감", "2026-12 시즌 apply 금지 유예"). compute를 import한 뒤 시즌 상태에서 apply하면
# EC2-B 정지·app 태그 제거가, database·cdn은 Multi-AZ 해제·api 원본 되돌림이 나온다.
# 동결 종료 뒤 착수하거나 승인된 동결 중 hotfix(operations.md 3절)일 때만 ALLOW_FROZEN_GROUP=1을 붙여 실행한다.
FROZEN_GROUPS="compute database cdn"
if [[ " ${FROZEN_GROUPS} " == *" ${group} "* && "${ALLOW_FROZEN_GROUP:-}" != "1" ]]; then
  echo "${group} 그룹은 동결 그룹이라 apply하지 않음. 동결 종료 뒤 착수나 승인된 동결 중 hotfix(operations.md 3절) 때만 ALLOW_FROZEN_GROUP=1로 실행" >&2
  exit 3
fi
# CI(apply.yml)는 그룹·동결 그룹 판정만 이 스크립트로 하고 나머지는 워크플로가 실행함(판정 기준을 한곳에 둠)
[[ "${APPLY_GROUP_CHECK_ONLY:-}" == "1" ]] && exit 0

root="$(git rev-parse --show-toplevel)"
cd "${root}"
tf=(terraform -chdir=envs/prod)
target="-target=module.${group}"

# 1. main 최신 커밋에서만 실행(2절: 머지 뒤 main에서 apply)
# 받을 브랜치를 refspec으로 명시해 fetch 설정과 관계없이 origin/main을 갱신(engineering-playbook conventions/git.md)
git fetch -q origin +refs/heads/main:refs/remotes/origin/main
[[ "$(git branch --show-current)" == "main" ]] || { echo "main 브랜치에서 실행해야 함" >&2; exit 1; }
[[ -z "$(git status --porcelain)" ]] || { echo "작업 트리에 변경이 있음. 정리 뒤 실행" >&2; exit 1; }
if [[ "$(git rev-parse HEAD)" != "$(git rev-parse origin/main)" ]]; then
  if git merge-base --is-ancestor HEAD origin/main; then
    echo "로컬 main이 origin/main보다 뒤처짐. git merge --ff-only origin/main 뒤 실행" >&2
  else
    echo "로컬 main에 origin/main에 없는 커밋이 있음(앞서거나 갈라짐). git log origin/main..HEAD 로 확인하고, 필요한 커밋은 작업 브랜치로 옮겨 PR로 올린 뒤 git switch -C main origin/main 로 맞추고 실행" >&2
  fi
  exit 1
fi

work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT

"${tf[@]}" init -input=false -lockfile=readonly -backend-config=backend.hcl >/dev/null
"${tf[@]}" validate >/dev/null

# 2. plan 파일 생성
"${tf[@]}" plan -input=false -lock-timeout=5m "${target}" -out="${work}/plan.bin" >/dev/null
"${tf[@]}" show -json "${work}/plan.bin" > "${work}/plan.json"

# 3. 로컬 게이트(위반 시 exit 1)
python3 scripts/plan_gate.py "${work}/plan.json"

# 4. 다른 그룹 자원이 섞였으면 중단(2절: 그 그룹의 import와 승인된 변경만)
others="$(python3 - "${work}/plan.json" "module.${group}." <<'EOF'
import json, sys
plan = json.load(open(sys.argv[1]))
prefix = sys.argv[2]
for rc in plan.get("resource_changes", []):
    if rc["change"]["actions"] != ["no-op"] or rc["change"].get("importing"):
        if not rc["address"].startswith(prefix):
            print(rc["address"])
EOF
)"
if [[ -n "${others}" ]]; then
  echo "다른 그룹 자원이 plan에 있음. main 최신 상태부터 다시 확인:" >&2
  echo "${others}" >&2
  exit 1
fi

python3 scripts/plan_summary.py summary "${work}/plan.json" > "${work}/summary.md"
cat "${work}/summary.md"

# 5. 사람 확인 뒤 같은 plan 파일로 apply
read -r -p "위 요약대로 ${group} 그룹을 apply하려면 yes 입력: " answer
[[ "${answer}" == "yes" ]] || { echo "중단함"; exit 1; }
# 시즌 종료 2단계(SEA-03): ALB를 지우는 plan이면 CloudFront 원본이 EC2-A로 돌아와 Deployed인지 확인(아니면 502가 남)
deletes_alb="$(python3 -c 'import json, sys
print(any(rc["type"] == "aws_lb" and "delete" in rc["change"]["actions"] for rc in json.load(open(sys.argv[1])).get("resource_changes", [])))' "${work}/plan.json")"
if [[ "${deletes_alb}" != "False" ]]; then
  python3 scripts/check_season_off_gate.py
fi
"${tf[@]}" apply -input=false "${work}/plan.bin"

# 6. 같은 커밋에서 다시 plan해 "No changes" 확인(-detailed-exitcode: 0 = 변경 없음, 2 = 변경 있음)
set +e
"${tf[@]}" plan -input=false -lock-timeout=5m "${target}" -detailed-exitcode >/dev/null
rc=$?
set -e
if [[ ${rc} -ne 0 ]]; then
  echo "apply 뒤 plan이 No changes가 아님(exit ${rc}). import-log에 기록하고 원인 확인" >&2
  exit 1
fi
echo "apply 완료, 다시 plan 결과 No changes"
echo "이어서 apply할 그룹이 없으면 state를 맞추고 정기 drift 점검의 기준 커밋을 갱신함(docs/guides/operations.md 4절):"
echo "  gh variable set LAST_APPLIED_SHA --body $(git rev-parse HEAD)"

# 7. 결과를 그룹 이슈와, main 최신 커밋을 머지한 PR에 남김(요약은 주소·action만 있어 공개 가능, PR CI 코멘트와 같은 형식)
{
  echo "$(date +%F) ${group} 그룹 apply 완료(\`main\` $(git rev-parse --short HEAD)). 다시 plan 결과 No changes."
  echo
  cat "${work}/summary.md"
} > "${work}/comment.md"
[[ -z "${issue}" ]] || gh issue comment "${issue}" -F "${work}/comment.md"
# main 최신 커밋이 PR 머지 커밋이 아니면(직접 push 등) PR을 찾지 못해 건너뜀
pr="$(gh api "repos/{owner}/{repo}/commits/$(git rev-parse HEAD)/pulls" --jq '.[0].number // empty' 2>/dev/null || true)"
if [[ -n "${pr}" && "${pr}" != "${issue}" ]]; then
  gh pr comment "${pr}" -F "${work}/comment.md"
else
  echo "main 최신 커밋에 연결된 PR이 없어 PR 코멘트는 건너뜀"
fi
