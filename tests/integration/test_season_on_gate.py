"""시즌 시작(on) 순서 제어 및 대기 조건 통합 테스트 (SEA-02, Property 4).

- SEA-02-01: 사전 조건(api_origin=alb는 season_capacity=on에서만)과 런북 단계 순서 확인
  (허용값·조건 전체 일치는 tests/static/test_season_mapping.py)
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

    # 런북이 안내하는 명령(--wait-target-health)의 종료 코드까지 확인
    monkeypatch.setattr(gate.wait_target_health, "__defaults__", (run,))
    rc = gate.main(["check_ec2b_redeploy.py", "--wait-target-health"])
    assert rc == 1
    assert calls["n"] == 61  # t=0 최초 조회 + 15초 간격 60회 재시도(총 900초)
    assert len(sleeps) == 60
    assert sum(sleeps) == 900


def _runbook_sections() -> list[tuple[int, str]]:
    """런북의 `## N. 제목` 구역을 문서 순서대로 (N, 제목 포함 본문)으로 나눈다. HTML 주석은 뺀다."""
    text = re.sub(r"<!--.*?-->", "", RUNBOOK.read_text(encoding="utf-8"), flags=re.S)
    parts = re.split(r"^(?=## )", text, flags=re.M)
    return [(int(m[1]), part) for part in parts if (m := re.match(r"## (\d+)\. ", part))]


def _commands(section: str) -> str:
    """구역의 bash 코드 블록에서 주석 줄을 뺀 명령만 모은다."""
    blocks = re.findall(r"^```bash\n(.*?)^```", section, flags=re.M | re.S)
    return "\n".join(line.strip() for b in blocks for line in b.splitlines() if not line.lstrip().startswith("#"))


def test_P4_variables_forbid_alb_origin_while_season_off():
    """SEA-02-01: api_origin=alb는 season_capacity=off에서 거부한다(주석 줄·조건 약화는 불인정)."""
    var_text = VARIABLES_TF.read_text(encoding="utf-8")
    assert re.search(
        r'^\s*condition\s*=\s*!\(var\.api_origin\s*==\s*"alb"\s*&&\s*var\.season_capacity\s*==\s*"off"\)\s*$',
        var_text,
        flags=re.M,
    )


def test_P4_runbook_orders_redeploy_gate_apply_health_and_origin():
    """SEA-02-01: 태그·기동 → 재배포 → 게이트 → season_capacity=on apply → 대상 healthy → api_origin=alb."""
    sections = _runbook_sections()
    assert [n for n, _ in sections][:6] == [0, 1, 2, 3, 4, 5]
    body = dict(sections)

    assert "Key=app,Value=boaz-api" in _commands(body[1])
    assert "aws ec2 start-instances" in _commands(body[1])
    assert "aws deploy create-deployment" in _commands(body[2])
    assert "python3 scripts/check_ec2b_redeploy.py" in _commands(body[3]).splitlines()
    assert re.search(r"^.*통과\(exit 0\)한 경우에만 4단계", body[3], flags=re.M)
    assert re.match(r"## 4\. .*`season_capacity = on` apply", body[4])
    # 앞 그룹이 실패하거나 취소되면 다음 그룹이 실행되지 않게 &&로 이음
    chain = (
        "ALLOW_FROZEN_GROUP=1 scripts/apply-group.sh compute &&\n"
        "ALLOW_FROZEN_GROUP=1 scripts/apply-group.sh database &&\n"
        "scripts/apply-group.sh obs"
    )
    assert chain in _commands(body[4])
    assert _commands(body[4]).count("apply-group.sh") == 3
    assert "PendingModifiedValues" in _commands(body[4]).split(chain)[0]
    assert re.search(r"RDS에 대기 중인 변경: 조회된 DB마다 `\{\}`여야 합니다.*하나라도 다르면 apply하지 않습니다", body[4])
    assert _commands(body[5]).splitlines()[-1] == "ALLOW_FROZEN_GROUP=1 scripts/apply-group.sh cdn"
    assert "python3 scripts/check_ec2b_redeploy.py --wait-target-health" in _commands(body[5]).splitlines()
    switch = re.search(
        r"^- 대상 상태 확인이 통과\(exit 0\)하고 RDS·경보도 기대 값과 같은 경우에만 `api_origin`을 `alb`로", body[5], flags=re.M
    )
    assert switch
    before_switch = _commands(body[5][: switch.start()])
    for check in ("--wait-target-health", "MultiAZ", "boaz-prod-alb-healthy-hosts-low", "boaz-prod-alb-5xx-count", "boaz-prod-ec2-b-agent-data-missing"):
        assert check in before_switch
    assert "하나라도 다르면 origin 교체를 중단" in body[5]


def test_P4_runbook_separates_cli_steps_from_apply_and_forbids_apply_between():
    """SEA-02-04: 1·2단계는 CLI로 분리하고, 그동안 목표값 off와 전환 중 apply 금지를 경고한다."""
    body = dict(_runbook_sections())
    for n in (1, 2):
        assert "terraform" not in _commands(body[n])

    warning = re.search(r"^- \*\*전환 중 `envs/prod` apply 금지\*\*.*$", body[0], flags=re.M)
    assert warning
    for required in ("`season_capacity = off`", "태그가 지워지고", "중지"):
        assert required in warning[0]
