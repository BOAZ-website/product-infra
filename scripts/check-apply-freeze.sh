#!/usr/bin/env bash
# apply 동결 기간 확인(apply.yml이 승인 전 precheck와 승인 뒤 apply에서 각각 실행)
# 입력 환경 변수: FREEZE_PERIOD(저장소 변수 APPLY_FREEZE_PERIOD), FREEZE_APPROVAL(승인 기록 이슈·PR 번호)
set -euo pipefail

# 형식: YYYY-MM-DD..YYYY-MM-DD(KST, 양 끝 포함) 또는 none
if [ -z "${FREEZE_PERIOD}" ]; then
  echo "::error::저장소 변수 APPLY_FREEZE_PERIOD 미설정(동결 기간이 없으면 none)."
  exit 1
fi
[ "${FREEZE_PERIOD}" = "none" ] && exit 0
if ! printf '%s' "${FREEZE_PERIOD}" | grep -Eq '^[0-9]{4}-[0-9]{2}-[0-9]{2}\.\.[0-9]{4}-[0-9]{2}-[0-9]{2}$'; then
  echo "::error::APPLY_FREEZE_PERIOD 형식 오류(YYYY-MM-DD..YYYY-MM-DD 또는 none)."
  exit 1
fi
from="${FREEZE_PERIOD%%..*}"
to="${FREEZE_PERIOD##*..}"
# 없는 날짜나 역순 범위는 동결이 아닌 것으로 판정되므로 막음. GNU·BSD date 차이를 피해 python3로 확인함
if ! python3 -c 'import sys; from datetime import date; a, b = map(date.fromisoformat, sys.argv[1:]); sys.exit(a > b)' "${from}" "${to}" 2>/dev/null; then
  echo "::error::APPLY_FREEZE_PERIOD 날짜 오류(없는 날짜이거나 시작일이 종료일보다 늦음)."
  exit 1
fi
today="$(TZ=Asia/Seoul date +%F)"
if [[ ! "${today}" < "${from}" && ! "${today}" > "${to}" ]]; then
  if ! printf '%s' "${FREEZE_APPROVAL}" | grep -Eq '^[0-9]+$'; then
    echo "::error::동결 기간(${from}~${to})임. operations.md 3절 승인(PM + 실행자 외 apply 권한자) 기록 이슈·PR 번호를 freeze_approval에 넣어야 함."
    exit 1
  fi
  echo "동결 기간 예외 apply(승인 기록 #${FREEZE_APPROVAL})" >> "$GITHUB_STEP_SUMMARY"
fi
