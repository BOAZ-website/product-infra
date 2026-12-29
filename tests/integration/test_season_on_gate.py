"""시즌 시작(on) 순서 제어 및 대기 조건 통합 테스트 (SEA-02, Property 4).

- SEA-02-01: 사전 조건(api_origin=alb는 season_capacity=on에서만)과 런북 단계 순서 확인
- SEA-02-02: describe-target-health 15초 간격·최대 900초(60회) 대기 및 미정상 시 origin 교체 중단 확인
- SEA-02-03: Property 4 통합 테스트(재배포 게이트 R1~R7 → Target Group 등록 → 대상 healthy 대기 → origin 교체)
- SEA-02-04: 런북의 1·2단계 분리 및 전환 중 apply 금지 경고 존재 확인
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from scripts import check_ec2b_redeploy as gate

ROOT = Path(__file__).resolve().parents[2]
RUNBOOK = ROOT / "docs" / "guides" / "season-runbook.md"
VARIABLES_TF = ROOT / "envs" / "prod" / "variables.tf"

FAKE_EC2_A = "fake-ec2-a"
FAKE_EC2_B = "fake-ec2-b"
FAKE_TG_ARN = "arn:aws:elasticloadbalancing:ap-northeast-2:aws:targetgroup/fake-tg/0"


def _make_healthy_facts() -> gate.Facts:
    launch = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    return gate.Facts(
        ec2b_state="running",
        ec2b_launch=launch,
        ec2b_tags={"app": "boaz-api"},
        deployments=[gate.Deployment(launch + timedelta(minutes=5), "Succeeded", ("Succeeded", "Succeeded"))],
        ec2b_registered=False,
        active_deployments=0,
        deployment_list_changed=False,
    )


def _fake_health_runner(health_sequence: list[list[dict]]):
    """SSM 파라미터·group-vars와 순차적인 describe-target-health 응답을 반환하는 mock runner."""
    idx = {"n": 0}

    def run(args: list[str]) -> dict:
        if args[:2] == ["ssm", "get-parameters"]:
            return {
                "Parameters": [
                    {"Name": "/boaz/infra/EC2_B_ID", "Type": "String", "Value": FAKE_EC2_B},
                    {"Name": "/boaz/infra/TARGET_GROUP_ARN", "Type": "String", "Value": FAKE_TG_ARN},
                    {"Name": "/boaz/infra/EC2_A_PORT", "Type": "String", "Value": "8080"},
                ]
            }
        if args[:2] == ["ssm", "get-parameter"]:
            return {
                "Parameter": {
                    "Type": "String",
                    "Value": json.dumps(
                        {
                            "compute": {
                                "instance_ids": {"ec2_a": FAKE_EC2_A, "ec2_b": FAKE_EC2_B},
                                "target_group_arn": FAKE_TG_ARN,
                            }
                        }
                    ),
                }
            }
        if args[:2] == ["elbv2", "describe-target-health"]:
            pos = min(idx["n"], len(health_sequence) - 1)
            idx["n"] += 1
            return {"TargetHealthDescriptions": health_sequence[pos]}
        raise AssertionError(f"예상하지 못한 AWS CLI 호출: {args}")

    return run, idx


def test_P4_wait_target_health_constants_match_sea02_spec():
    """SEA-02-02: 대기 간격은 15초, 최대 대기 시간은 900초(60회)다."""
    assert gate.HEALTH_POLL_SECONDS == 15
    assert gate.HEALTH_TIMEOUT_SECONDS == 900
    assert gate.HEALTH_TIMEOUT_SECONDS // gate.HEALTH_POLL_SECONDS == 60


def test_P4_season_on_redeploy_gate_blocks_premature_registration():
    """Property 4: 재배포 전 선등록·미기동·태그 누락·배포 실패는 Target Group 등록을 차단한다."""
    ok = _make_healthy_facts()
    assert gate.evaluate(ok) == []

    premature = gate.Facts(**{**ok.__dict__, "ec2b_registered": True})
    assert [v.rule for v in gate.evaluate(premature)] == ["R7"]

    stopped = gate.Facts(**{**ok.__dict__, "ec2b_state": "stopped"})
    assert "R1" in [v.rule for v in gate.evaluate(stopped)]

    no_tag = gate.Facts(**{**ok.__dict__, "ec2b_tags": {}})
    assert "R2" in [v.rule for v in gate.evaluate(no_tag)]

    b_failed = gate.Facts(
        **{
            **ok.__dict__,
            "deployments": [gate.Deployment(ok.ec2b_launch + timedelta(minutes=5), "Succeeded", ("Succeeded", "Failed"))],
        }
    )
    assert "R6" in [v.rule for v in gate.evaluate(b_failed)]


def test_P4_wait_target_health_passes_once_both_targets_become_healthy(monkeypatch):
    """Property 4: 초기 initial 상태를 거쳐 EC2-A·B 둘 다 healthy가 되면 exit 0으로 통과한다."""
    clock = {"now": 0.0}
    sleeps: list[float] = []

    def fake_monotonic() -> float:
        return clock["now"]

    def fake_sleep(sec: float) -> None:
        sleeps.append(sec)
        clock["now"] += sec

    monkeypatch.setattr(gate.time, "monotonic", fake_monotonic)
    monkeypatch.setattr(gate.time, "sleep", fake_sleep)

    initial_rows = [
        {"Target": {"Id": FAKE_EC2_A, "Port": 8080}, "TargetHealth": {"State": "healthy"}},
        {"Target": {"Id": FAKE_EC2_B, "Port": 8080}, "TargetHealth": {"State": "initial"}},
    ]
    healthy_rows = [
        {"Target": {"Id": FAKE_EC2_A, "Port": 8080}, "TargetHealth": {"State": "healthy"}},
        {"Target": {"Id": FAKE_EC2_B, "Port": 8080}, "TargetHealth": {"State": "healthy"}},
    ]
    run, calls = _fake_health_runner([initial_rows, initial_rows, healthy_rows])

    rc = gate.wait_target_health(run)
    assert rc == 0
    assert calls["n"] == 3
    assert sleeps == [15, 15]


def test_P4_wait_target_health_aborts_origin_switch_after_900s_timeout(monkeypatch):
    """Property 4: 900초 동안 대상이 모두 healthy가 되지 않으면 exit 1로 origin 교체를 중단한다."""
    clock = {"now": 0.0}
    sleeps: list[float] = []

    def fake_monotonic() -> float:
        return clock["now"]

    def fake_sleep(sec: float) -> None:
        sleeps.append(sec)
        clock["now"] += sec

    monkeypatch.setattr(gate.time, "monotonic", fake_monotonic)
    monkeypatch.setattr(gate.time, "sleep", fake_sleep)

    unhealthy_rows = [
        {"Target": {"Id": FAKE_EC2_A, "Port": 8080}, "TargetHealth": {"State": "healthy"}},
        {"Target": {"Id": FAKE_EC2_B, "Port": 8080}, "TargetHealth": {"State": "unhealthy"}},
    ]
    run, calls = _fake_health_runner([unhealthy_rows])

    rc = gate.wait_target_health(run)
    assert rc == 1
    assert calls["n"] == 61  # t=0 최초 조회 + 15초 간격 60회 재시도(총 900초)
    assert len(sleeps) == 60
    assert sum(sleeps) == 900


def test_P4_runbook_and_variables_enforce_season_on_preconditions():
    """SEA-02-01·SEA-02-04: 변수 사전 조건과 런북 1·2단계 분리 및 전환 중 apply 금지 경고가 존재한다."""
    var_text = VARIABLES_TF.read_text(encoding="utf-8")
    assert re.search(r'!\(var\.api_origin\s*==\s*"alb"\s*&&\s*var\.season_capacity\s*==\s*"off"\)', var_text)

    rb_text = RUNBOOK.read_text(encoding="utf-8")
    assert "SEA-02-04" in rb_text
    assert "전환 중 `envs/prod` apply 금지" in rb_text
    assert "scripts/check_ec2b_redeploy.py" in rb_text
    assert "--wait-target-health" in rb_text
