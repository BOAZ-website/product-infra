#!/usr/bin/env python3
"""apply workflow가 적용할 그룹 판정 (STA-11, #387).

plan JSON에서 바뀌는 그룹을 골라 한 줄로 출력한다. 바뀌는 것이 없으면 빈 줄을 출력한다.
관리자가 직접 적용해야 하는 변경이 하나라도 있으면 그 목록을 stderr에 쓰고 exit 3으로 멈춘다.

  python3 scripts/apply_targets.py plan.json          # 적용할 plan(-target). 예: "network cdn". 입력 오류 exit 2
  python3 scripts/apply_targets.py --full plan.json   # 전체 plan. obs Lambda 환경 변수의 가짜 차이를 무시함

외부 패키지 없이 표준 라이브러리만 사용한다. 값은 출력하지 않는다(공개 저장소).
"""

from __future__ import annotations

import json
import sys

try:  # CI·로컬: python3 scripts/apply_targets.py / pytest: from scripts import apply_targets
    from plan_summary import _UNREADABLE_ENV, changed_attributes, redact
except ImportError:  # pragma: no cover
    from scripts.plan_summary import _UNREADABLE_ENV, changed_attributes, redact

# apply.yml의 group 선택 항목과 같아야 함(tests/static/test_apply_workflow.py가 검사)
CD_GROUPS = ("network", "params", "storage", "compute", "cdn", "deploy")

# apply 역할에 쓰기 권한이 없어 승인해도 중간에 실패하는 변경(docs/wbs/11-sta.md STA-11).
# ponytail: 버킷별 예외(지원서·WAF 로그·출결 버킷 설정)는 넣지 않음. 승인자가 STA-11 목록으로 확인하고, 놓치면 권한 부족으로 실패함
_SEASON_TYPES = ("aws_lb", "aws_lb_listener")
_ADMIN_CREATE_TYPES = (
    "aws_s3_bucket",
    "aws_cloudfront_distribution",
    "aws_cloudfront_function",
    "aws_cloudfront_origin_access_control",
    "aws_cloudfront_response_headers_policy",
)
_ADMIN_INSTANCE_ATTRS = {"instance_type", "vpc_security_group_ids"}


def _is_changed(rc: dict) -> bool:
    change = rc.get("change", {})
    moved = rc.get("previous_address") not in (None, rc.get("address"))
    return change.get("actions") != ["no-op"] or change.get("importing") is not None or moved


def _is_unreadable_env(rc: dict) -> bool:
    """plan 역할이 환경 변수를 빈 값으로 읽어 항상 나오는 obs Lambda의 가짜 차이인지.

    실제로 환경 변수를 바꾼 변경도 똑같이 보이므로 그 변경은 관리자가 로컬 plan으로 확인해 적용한다.
    """
    change = rc.get("change", {})
    if rc.get("address") not in _UNREADABLE_ENV or change.get("actions") != ["update"]:
        return False
    before = (change.get("before") or {}).get("environment") or []
    return changed_attributes(change) == ["environment"] and not any((e or {}).get("variables") for e in before)


def _admin_reason(rc: dict, group: str) -> str | None:
    change, rtype = rc.get("change", {}), rc.get("type")
    if group not in CD_GROUPS:
        return "관리자가 직접 적용하는 그룹"
    if rtype in _SEASON_TYPES:
        return "시즌 전환 변경"
    if rtype in _ADMIN_CREATE_TYPES and "create" in change.get("actions", []):
        return "새 버킷·CloudFront 자원 생성"
    if rtype == "aws_instance" and _ADMIN_INSTANCE_ATTRS & set(changed_attributes(change)):
        return "인스턴스 타입·보안 그룹 연결 변경"
    return None


def evaluate(plan: dict, full: bool = False) -> tuple[list[str], list[tuple[str, str]]]:
    """(적용할 그룹 목록, 관리자 적용이 필요한 (주소, 이유) 목록)."""
    groups, admin = set(), []
    for rc in plan.get("resource_changes") or []:
        if rc.get("mode", "managed") != "managed" or not _is_changed(rc):
            continue
        if full and _is_unreadable_env(rc):
            print(f"- {rc['address']}: 환경 변수 차이는 판정하지 못해 제외함. 바꾼 PR이 있으면 관리자가 적용해야 함", file=sys.stderr)
            continue
        address = rc.get("address", "?")
        parts = address.split(".")
        group = parts[1] if parts[0] == "module" and len(parts) > 2 else ""
        reason = _admin_reason(rc, group)
        if reason:
            admin.append((address, reason))
        else:
            groups.add(group)
    return [g for g in CD_GROUPS if g in groups], admin


def main(argv: list[str]) -> int:
    full = argv[1:2] == ["--full"]
    if len(argv) != 2 + full:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        with open(argv[-1], encoding="utf-8") as f:
            plan = json.load(f)
        if "format_version" not in plan:
            raise ValueError("terraform show -json 형식이 아님")
        groups, admin = evaluate(plan, full)
    except (OSError, ValueError, AttributeError, TypeError) as exc:
        # 예외 메시지에 plan 값이 섞일 수 있어 종류만 출력
        print(f"plan JSON을 읽지 못함({type(exc).__name__})", file=sys.stderr)
        return 2
    if admin:
        for address, reason in admin:
            print(f"- {redact(address)}: {reason}", file=sys.stderr)
        return 3
    print(" ".join(groups))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
