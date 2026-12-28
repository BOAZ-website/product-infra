"""최종 일치 확인 통합 테스트 (STA-09, Property 2).

- P2: plan JSON의 resource_changes가 비었거나(No changes) 승인된 신규 자원만 있을 때만 통과
- update·delete·replace·미승인 create·미적용 import(post-apply 모드)·누락 관리 그룹은 모두 실패
- 보고서 출력 시 공개 금지 식별자(계정 ID·자원 ID)가 마스킹됨을 확인
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import check_import_convergence as conv


def _rc(address: str, actions: list[str], importing: dict | None = None) -> dict:
    change: dict = {"actions": actions, "before": {}, "after": {}}
    if importing is not None:
        change["importing"] = importing
    return {
        "address": address,
        "mode": "managed",
        "type": "aws_s3_bucket",
        "name": "this",
        "change": change,
    }


def _plan_with_groups(groups: tuple[str, ...], changes: list[dict]) -> dict:
    return {
        "errored": False,
        "complete": True,
        "planned_values": {
            "root_module": {
                "child_modules": [
                    {"address": f"module.{g}", "resources": [{"address": f"module.{g}.x.y", "mode": "managed"}]}
                    for g in groups
                ]
            }
        },
        "resource_changes": changes,
    }


def test_P2_empty_and_noop_plan_passes():
    """Property 2: 변경이 없거나 no-op·read만 있는 plan은 통과한다."""
    plan = {
        "resource_changes": [
            _rc("module.network.aws_vpc.main", ["no-op"]),
            {"address": "data.aws_ssm_parameter.group_vars", "mode": "data", "change": {"actions": ["read"]}},
        ]
    }
    assert conv.evaluate_plan_convergence(plan) == []
    assert "통과" in conv.render_report([])


def test_P2_approved_create_passes_but_unapproved_create_fails():
    """Property 2: 승인 목록에 있는 신규 생성만 통과하고, 미승인 생성은 차단한다."""
    approved_addr = "module.obs.aws_cloudwatch_metric_alarm.extra"
    unapproved_addr = "module.compute.aws_lb.unexpected"

    ok_plan = {"resource_changes": [_rc(approved_addr, ["create"])]}
    assert conv.evaluate_plan_convergence(ok_plan, approved_creates=[approved_addr]) == []

    bad_plan = {"resource_changes": [_rc(approved_addr, ["create"]), _rc(unapproved_addr, ["create"])]}
    violations = conv.evaluate_plan_convergence(bad_plan, approved_creates=[approved_addr])
    assert [(v.code, v.address) for v in violations] == [("C3", unapproved_addr)]


@pytest.mark.parametrize(
    ("actions", "expected_code"),
    [
        (["update"], "C4"),
        (["delete"], "C2"),
        (["delete", "create"], "C2"),
        (["create", "delete"], "C2"),
    ],
)
def test_P2_update_delete_or_replace_fails(actions: list[str], expected_code: str):
    """Property 2: update·delete·replace가 하나라도 있으면 수렴 검증에 실패한다."""
    plan = {"resource_changes": [_rc("module.database.aws_db_instance.main", actions)]}
    violations = conv.evaluate_plan_convergence(plan)
    assert len(violations) == 1
    assert violations[0].code == expected_code


def test_P2_post_apply_mode_rejects_unapplied_import_blocks():
    """apply 이후 최종 판정 모드에서는 미적용 import 블록이 남아 있으면 실패한다."""
    plan = {
        "resource_changes": [
            _rc("module.compute.aws_instance.this[\"ec2_a\"]", ["no-op"], importing={"id": "fake-id"})
        ]
    }
    assert conv.evaluate_plan_convergence(plan, allow_importing_noop=True) == []
    violations = conv.evaluate_plan_convergence(plan, allow_importing_noop=False)
    assert [v.code for v in violations] == ["C1"]


@pytest.mark.parametrize(
    "broken",
    [
        {"errored": True},
        {"complete": False},
        {"errored": None},
        {"complete": None},
        {"deferred_changes": [{"reason": "resource_config_unknown"}]},
    ],
)
def test_P2_post_apply_cli_rejects_incomplete_plan(broken: dict, tmp_path: Path, capsys):
    """오류가 났거나 일부만 계산한 plan은 변경이 없어 보여도 최종 판정에서 실패한다."""
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(_plan_with_groups(conv.PHASE2_MANAGED_GROUPS, []) | broken), encoding="utf-8")
    assert conv.main([str(path), "--require-all-groups", "--post-apply"]) == 1
    assert "C6" in capsys.readouterr().out


def test_P2_requires_all_phase2_groups_for_final_convergence():
    """전체 완료 판정 시 Phase 2 관리 그룹 9개가 모두 state에 있어야 통과한다."""
    full_plan = _plan_with_groups(conv.PHASE2_MANAGED_GROUPS, [])
    assert conv.evaluate_plan_convergence(full_plan, required_groups=conv.PHASE2_MANAGED_GROUPS) == []

    partial_groups = tuple(g for g in conv.PHASE2_MANAGED_GROUPS if g not in {"database", "cdn"})
    partial_plan = _plan_with_groups(partial_groups, [])
    violations = conv.evaluate_plan_convergence(partial_plan, required_groups=conv.PHASE2_MANAGED_GROUPS)
    assert {v.address for v in violations} == {"module.database", "module.cdn"}
    assert all(v.code == "C5" for v in violations)


def test_P2_report_redacts_sensitive_identifiers():
    """실패 보고서 출력에서 AWS 계정 ID와 자원 ID가 마스킹된다."""
    fake_acct = "1111" + "2222" + "3333"
    fake_vpc = "vpc-" + "a1b2c3d4"
    addr = f'module.network.aws_vpc.this["{fake_vpc}"]'
    violations = [conv.ConvergenceViolation("C4", addr, f"계정 {fake_acct} 변경 감지")]
    report = conv.render_report(violations)
    assert fake_acct not in report
    assert fake_vpc not in report


def test_P2_cli_exit_codes(tmp_path: Path, capsys):
    """CLI는 수렴 시 0, 불일치 시 1을 반환한다."""
    ok_path = tmp_path / "ok.json"
    ok_path.write_text(json.dumps(_plan_with_groups(conv.PHASE2_MANAGED_GROUPS, [])), encoding="utf-8")
    assert conv.main([str(ok_path), "--require-all-groups", "--post-apply"]) == 0
    assert "통과" in capsys.readouterr().out

    bad_path = tmp_path / "bad.json"
    bad_path.write_text(
        json.dumps(_plan_with_groups(conv.PHASE2_MANAGED_GROUPS, [_rc("module.cdn.aws_cloudfront_distribution.api", ["update"])])),
        encoding="utf-8",
    )
    assert conv.main([str(bad_path), "--require-all-groups", "--post-apply"]) == 1
    assert "실패" in capsys.readouterr().out


def test_P2_group_with_only_data_sources_is_not_imported():
    """Property 2: data source만 있는 모듈은 편입된 그룹으로 보지 않고, 하위 모듈의 관리 자원은 인정한다."""
    plan = _plan_with_groups(conv.PHASE2_MANAGED_GROUPS, [])
    database = next(m for m in plan["planned_values"]["root_module"]["child_modules"] if m["address"] == "module.database")

    def codes() -> list[tuple[str, str]]:
        found = conv.evaluate_plan_convergence(plan, required_groups=conv.PHASE2_MANAGED_GROUPS, require_complete=True)
        return [(v.code, v.address) for v in found]

    database["resources"] = [{"address": "module.database.data.x.y", "mode": "data"}]
    assert codes() == [("C5", "module.database")]
    database["child_modules"] = [{"address": "module.database.module.a", "resources": [{"mode": "managed"}]}]
    assert codes() == []
