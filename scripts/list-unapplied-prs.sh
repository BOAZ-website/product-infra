#!/usr/bin/env bash
# 마지막 운영 apply 커밋 뒤 main에 머지된 인프라 PR 링크(apply.yml 승인 화면용). 전체 이력 checkout이 필요함
# 입력 환경 변수: LAST_APPLIED_SHA(저장소 변수), GITHUB_REPOSITORY
set -euo pipefail

if ! [[ "${LAST_APPLIED_SHA:-}" =~ ^[0-9a-f]{40}$ ]] || ! git merge-base --is-ancestor "${LAST_APPLIED_SHA}" HEAD 2>/dev/null; then
  echo "- 목록을 만들지 못함(LAST_APPLIED_SHA가 없거나 main 이력에 없음). 커밋 이력에서 직접 확인해야 함"
  exit 0
fi
prs="$(git log --first-parent --format=%s "${LAST_APPLIED_SHA}..HEAD" \
  -- envs/prod modules scripts .github/workflows/apply.yml \
  | sed -nE "s|^Merge pull request #([0-9]+) .*|- https://github.com/${GITHUB_REPOSITORY}/pull/\1|p")"
echo "${prs:-- 없음(코드 변경이 아닌 차이일 수 있으므로 원인을 확인해야 함)}"
