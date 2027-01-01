"""시즌 종료(off) 2단계 apply 순서 제어 통합 테스트 (SEA-03, Property 5).

- SEA-03-01: 1단계(origin EC2-A 복귀) 완료 및 CloudFront Deployed 확인 전 2단계(ALB 삭제) 차단
- SEA-03-02: 최종 off 상태가 SEA-01 모델(EC2-B stopped·기능 태그 없음·EC2-A만 대상·Multi-AZ 꺼짐)과 일치
- SEA-03-04: Property 5 통합 테스트 및 출력 마스킹 검증
"""

from __future__ import annotations

from pathlib import Path

import subprocess

import pytest
from test_season_on_gate import _commands, _runbook_sections

from scripts import check_season_off_gate as off_gate

ROOT = Path(__file__).resolve().parents[2]
LOCALS_TF = ROOT / "envs" / "prod" / "locals.tf"

FAKE_EC2_DOMAIN = "fake-ec2-origin.example.invalid"
FAKE_ALB_DOMAIN = "fake-alb-origin.example.invalid"
FAKE_DIST_ID = "fake-dist-id"


def _ready_facts() -> off_gate.OffGateFacts:
    return off_gate.OffGateFacts(
        configured_api_origin="ec2",
        distribution_status="Deployed",
        origin_domains=(FAKE_EC2_DOMAIN,),
        origin_ports=(8080,),
        origin_protocols=("http-only",),
        expected_ec2_domain=FAKE_EC2_DOMAIN,
        expected_ec2_port=8080,
    )


def test_P5_stage2_passes_only_after_ec2_origin_and_deployed_status():
    """Property 5: origin이 EC2-A:8080으로 복귀하고 CloudFront가 Deployed일 때만 2단계가 통과한다."""
    violations = off_gate.evaluate(_ready_facts())
    assert violations == []
    assert "통과" in off_gate.render(violations)


@pytest.mark.parametrize("status", ["InProgress", "", "Pending"])
def test_P5_stage2_is_blocked_before_cloudfront_deployed(status: str):
    """Property 5: CloudFront 배포가 Deployed가 아니면(InProgress 등) ALB 삭제 2단계를 차단한다."""
    facts = off_gate.OffGateFacts(**{**_ready_facts().__dict__, "distribution_status": status})
    violations = off_gate.evaluate(facts)
    assert [v.rule for v in violations] == ["O2"]
    assert "502" in off_gate.render(violations)


def test_P5_stage2_is_blocked_if_api_origin_variable_is_still_alb():
    """Property 5: season.auto.tfvars의 api_origin이 아직 alb이면 2단계를 차단한다."""
    facts = off_gate.OffGateFacts(**{**_ready_facts().__dict__, "configured_api_origin": "alb"})
    violations = off_gate.evaluate(facts)
    assert [v.rule for v in violations] == ["O1"]


def test_P5_stage2_is_blocked_if_live_origin_still_points_to_alb_or_wrong_port():
    """Property 5: 실제 CloudFront origin이 ALB이거나 포트가 8080이 아니면 2단계를 차단한다."""
    alb_origin = off_gate.OffGateFacts(
        **{**_ready_facts().__dict__, "origin_domains": (FAKE_ALB_DOMAIN,), "origin_ports": (80,), "origin_protocols": ("http-only",)}
    )
    violations = off_gate.evaluate(alb_origin)
    assert [v.rule for v in violations] == ["O3"]
    rendered = off_gate.render(violations)
    assert FAKE_ALB_DOMAIN not in rendered
    assert FAKE_EC2_DOMAIN not in rendered

    multi_origin = off_gate.OffGateFacts(
        **{**_ready_facts().__dict__, "origin_domains": (FAKE_EC2_DOMAIN, FAKE_ALB_DOMAIN), "origin_ports": (8080, 80),
           "origin_protocols": ("http-only", "http-only")}
    )
    assert [v.rule for v in off_gate.evaluate(multi_origin)] == ["O3"]


def test_P5_collect_reads_ssm_and_cloudfront_status(tmp_path: Path):
    """collect()가 season.auto.tfvars·SSM·CloudFront get-distribution을 조합해 OffGateFacts를 만든다."""
    tfvars = tmp_path / "season.auto.tfvars"
    tfvars.write_text('season_capacity = "on"\napi_origin      = "ec2"\n', encoding="utf-8")

    def fake_run(args: list[str]) -> dict:
        if args[:2] == ["ssm", "get-parameters"]:
            return {
                "Parameters": [
                    {"Name": "/boaz/infra/CLOUDFRONT_DIST_ID", "Type": "String", "Value": FAKE_DIST_ID},
                    {"Name": "/boaz/infra/EC2_A_DOMAIN", "Type": "String", "Value": FAKE_EC2_DOMAIN},
                    {"Name": "/boaz/infra/EC2_A_PORT", "Type": "String", "Value": "8080"},
                ]
            }
        if args[:2] == ["cloudfront", "get-distribution"]:
            return {
                "Distribution": {
                    "Status": "Deployed",
                    "DistributionConfig": {
                        "Origins": {
                            "Items": [
                                {
                                    "DomainName": FAKE_EC2_DOMAIN,
                                    "CustomOriginConfig": {"HTTPPort": 8080, "OriginProtocolPolicy": "http-only"},
                                }
                            ]
                        }
                    },
                }
            }
        raise AssertionError(f"예상하지 못한 호출: {args}")

    facts = off_gate.collect(run=fake_run, tfvars_path=tfvars)
    assert off_gate.evaluate(facts) == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('/*\napi_origin = "alb"\n*/\napi_origin = "ec2"\n', "ec2"),
        ('/*\napi_origin = "ec2"\n*/\napi_origin = "alb"\n', "alb"),
        ('# api_origin = "alb"\n// api_origin = "alb"\napi_origin = "ec2" # 이전 값 "alb"\n', "ec2"),
        ('# 경로 /* 예시\napi_origin = "ec2"\n# 끝 */\n', "ec2"),
        ('note = "a /* b"\napi_origin = "ec2"\nmemo = "c */ d"\n', "ec2"),
    ],
)
def test_P5_api_origin_ignores_commented_values(tmp_path: Path, text: str, expected: str):
    """Property 5: 주석에 남은 예전 api_origin이 아니라 실제 할당값을 읽는다."""
    tfvars = tmp_path / "season.auto.tfvars"
    tfvars.write_text(text, encoding="utf-8")
    assert off_gate.read_configured_api_origin(tfvars) == expected


def test_P5_api_origin_only_in_comment_is_an_error(tmp_path: Path):
    """Property 5: 실제 할당이 없고 주석에만 값이 있으면 통과시키지 않고 오류로 멈춘다."""
    tfvars = tmp_path / "season.auto.tfvars"
    tfvars.write_text('/*\napi_origin = "ec2"\n*/\n', encoding="utf-8")
    with pytest.raises(off_gate.CollectError):
        off_gate.read_configured_api_origin(tfvars)


def test_P5_locals_off_state_matches_sea03_final_state():
    """SEA-03-02: envs/prod/locals.tf의 off 상태 정의가 최종 평시 기대 상태와 일치한다."""
    text = LOCALS_TF.read_text(encoding="utf-8")
    assert "alb_enabled           = false" in text
    assert 'ec2_b_state           = "stopped"' in text
    assert "ec2_b_functional_tags = {}" in text
    assert 'target_keys           = ["ec2_a"]' in text
    assert "rds_multi_az          = false" in text


@pytest.mark.parametrize("policy", ["https-only", "match-viewer", None])
def test_P5_stage2_is_blocked_if_origin_protocol_is_not_http_only(policy):
    """Property 5: 도메인·HTTPPort가 맞아도 http-only가 아니면 CloudFront가 HTTPSPort로 붙으므로 2단계를 차단한다."""
    facts = off_gate.OffGateFacts(**{**_ready_facts().__dict__, "origin_protocols": (policy,)})
    assert [v.rule for v in off_gate.evaluate(facts)] == ["O3"]


def test_P5_ec2b_attachment_depends_on_power_state():
    """SEA-03-03: 등록과 전원 상태가 같은 인스턴스를 참조해 끌 때 등록 삭제 → 태그 제거 → 중지, 켤 때 running 뒤 등록이 된다."""
    text = (ROOT / "modules" / "compute" / "lb.tf").read_text(encoding="utf-8")
    block = text.split('resource "aws_lb_target_group_attachment" "api"')[1].split("\n}\n")[0]
    assert "depends_on = [aws_ec2_instance_state.ec2_b]" in block
    assert "target_id        = aws_instance.this[each.key].id" in block
    instances = (ROOT / "modules" / "compute" / "instances.tf").read_text(encoding="utf-8")
    state = instances.split('resource "aws_ec2_instance_state" "ec2_b"')[1].split("\n}\n")[0]
    assert 'instance_id = aws_instance.this["ec2_b"].id' in state


def test_P5_apply_script_runs_gate_before_alb_delete():
    """SEA-03-01: apply-group.sh가 ALB 삭제 plan에서 apply 전에 2단계 게이트를 실행한다."""
    text = (ROOT / "scripts" / "apply-group.sh").read_text(encoding="utf-8")
    block = 'if [[ "${deletes_alb}" != "False" ]]; then\n  python3 scripts/check_season_off_gate.py\nfi\n'
    # yes 확인 뒤, 같은 plan 파일을 apply하기 바로 앞
    assert block + '"${tf[@]}" apply -input=false "${work}/plan.bin"' in text
    assert text.index('[[ "${answer}" == "yes" ]]') < text.index(block)


@pytest.mark.parametrize("failure", ["error", "timeout"])
def test_P5_gate_exits_2_when_aws_query_fails_or_times_out(monkeypatch, capsys, failure):
    """SEA-03-01: 조회 실패·시간 초과는 exit 2로 2단계를 중단한다."""

    def fake_run(cmd, **kwargs):
        if failure == "timeout":
            raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])
        return subprocess.CompletedProcess(cmd, 255, stdout="", stderr="AccessDenied")

    monkeypatch.setattr(off_gate.subprocess, "run", fake_run)
    assert off_gate.main([]) == 2
    assert "조회 실패" in capsys.readouterr().out


def test_P5_runbook_applies_compute_database_obs_in_one_chain():
    """SEA-03: 7절의 apply는 compute → database → obs 순서이고 앞 그룹이 실패하면 멈춘다."""
    commands = _commands(dict(_runbook_sections())[7])
    chain = (
        "ALLOW_FROZEN_GROUP=1 scripts/apply-group.sh compute <이슈 번호> &&\n"
        "ALLOW_FROZEN_GROUP=1 scripts/apply-group.sh database <이슈 번호> &&\n"
        "scripts/apply-group.sh obs <이슈 번호>"
    )
    assert chain in commands
    assert commands.count("apply-group.sh") == 3
    assert commands.index("python3 scripts/check_season_off_gate.py") < commands.index(chain)
