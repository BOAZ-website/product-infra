#!/usr/bin/env python3
"""최종 일치 확인 및 import 수렴 검증 (STA-09, Property 2).

`terraform show -json` 결과에서 다음 조건을 검증한다.
- STA-09-01: resource_changes가 비었거나(No changes) 승인된 신규 생성 목록과 일치할 때만 통과
- STA-09-02: update·delete·replace 또는 미승인 create가 하나라도 있으면 실패,
  최종 완료 판정 시 Phase 2 관리 대상 그룹 전체가 state에 편입됐는지 확인

출력에는 scripts/plan_summary.py의 redact()를 적용해 공개 금지 식별자를 마스킹한다.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

try:
    from plan_summary import redact
except ImportError:  # pragma: no cover
    from scripts.plan_summary import redact

PHASE2_MANAGED_GROUPS = (
    "network",
    "iam",
    "params",
    "storage",
    "compute",
    "database",
    "cdn",
    "deploy",
    "obs",
)


@dataclass(frozen=True)
class ConvergenceViolation:
    code: str
    address: str
    reason: str

    def render(self) -> str:
        return f"- `{self.code}` `{redact(self.address)}`: {redact(self.reason)}"


def _managed_module_names(plan: dict) -> set[str]:
    """관리 자원(mode: managed)이 하나라도 있는 최상위 모듈 이름을 추출한다. data source만 있는 모듈은 세지 않는다."""

    def has_managed(mod: dict) -> bool:
        return any(r.get("mode") == "managed" for r in mod.get("resources", [])) or any(
            has_managed(child) for child in mod.get("child_modules", [])
        )

    root = plan.get("planned_values", {}).get("root_module", {})
    names: set[str] = set()
    for mod in root.get("child_modules", []):
        addr = mod.get("address", "")
        if addr.startswith("module.") and has_managed(mod):
            names.add(addr.removeprefix("module.").split(".")[0].split("[")[0])
    return names


def evaluate_plan_convergence(
    plan: dict,
    approved_creates: Iterable[str] = (),
    required_groups: Iterable[str] = (),
    allow_importing_noop: bool = True,
    require_complete: bool = False,
) -> list[ConvergenceViolation]:
    """plan JSON이 최종 수렴 조건(STA-09-01·STA-09-02)을 만족하는지 판정한다."""
    approved = set(approved_creates)
    violations: list[ConvergenceViolation] = []

    # 오류가 났거나 일부만 계산한 plan(-target, 지연된 변경)은 변경이 없어 보여도 근거가 되지 않음. 값이 없어도 실패로 봄
    if require_complete and (
        plan.get("errored") is not False or plan.get("complete") is not True or plan.get("deferred_changes")
    ):
        violations.append(ConvergenceViolation("C6", "plan", "전체를 끝까지 계산한 plan이 아님(오류, -target, 지연된 변경)"))

    for rc in plan.get("resource_changes", []):
        if rc.get("mode") != "managed":
            continue
        addr = rc.get("address", "<unknown>")
        change = rc.get("change", {})
        actions = list(change.get("actions", []))
        importing = change.get("importing")

        if actions == ["no-op"] or actions == ["read"]:
            if importing and not allow_importing_noop:
                violations.append(
                    ConvergenceViolation("C1", addr, "아직 apply되지 않은 import 대상이 남아 있음")
                )
            continue

        if "delete" in actions:
            kind = "replace" if "create" in actions else "delete"
            violations.append(ConvergenceViolation("C2", addr, f"수렴 실패: {kind} 동작이 포함됨"))
        elif actions == ["create"]:
            if addr not in approved:
                violations.append(ConvergenceViolation("C3", addr, "승인 목록에 없는 신규 생성(create)이 포함됨"))
        else:
            violations.append(
                ConvergenceViolation("C4", addr, f"수렴 실패: 변경 동작({', '.join(actions)})이 남아 있음")
            )

    req_groups = list(required_groups)
    if req_groups:
        present = _managed_module_names(plan)
        for grp in req_groups:
            if grp not in present:
                violations.append(
                    ConvergenceViolation("C5", f"module.{grp}", "최종 state에 편입되지 않은 필수 관리 그룹")
                )

    return violations


def render_report(violations: list[ConvergenceViolation]) -> str:
    if not violations:
        return "최종 일치 확인(P2): 통과 (No changes 또는 승인된 신규 자원만 존재)"
    lines = [f"최종 일치 확인(P2): 실패 ({len(violations)}건)"]
    lines.extend(v.render() for v in violations)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Terraform import 최종 수렴 확인 (STA-09)")
    parser.add_argument("plan_json", type=Path, help="terraform show -json 출력 파일")
    parser.add_argument(
        "--approved-create",
        action="append",
        default=[],
        help="승인된 신규 생성 리소스 주소(여러 번 지정 가능)",
    )
    parser.add_argument(
        "--require-all-groups",
        action="store_true",
        help="Phase 2 전체 관리 그룹(9개)의 state 편입 여부까지 함께 검증",
    )
    parser.add_argument(
        "--post-apply",
        action="store_true",
        help="apply 이후 최종 검증 모드(미적용 import 블록과 불완전한 plan도 실패로 처리)",
    )
    args = parser.parse_args(argv)

    plan = json.loads(args.plan_json.read_text(encoding="utf-8"))
    required = PHASE2_MANAGED_GROUPS if args.require_all_groups else ()
    violations = evaluate_plan_convergence(
        plan,
        approved_creates=args.approved_create,
        required_groups=required,
        allow_importing_noop=not args.post_apply,
        require_complete=args.post_apply,
    )
    print(render_report(violations))
    return 0 if not violations else 1


if __name__ == "__main__":
    sys.exit(main())
