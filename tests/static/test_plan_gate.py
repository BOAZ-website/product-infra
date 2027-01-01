"""scripts/plan_gate.py 고정 입력 검사 (STA-07-01~03, CDN-01-02).

보호 자원마다 일부러 교체·삭제를 일으킨 plan에서 게이트가 실패하는지, 그 외 변경은 통과하는지 확인한다.
공개 저장소 검사에 걸리지 않도록 식별자·값 표본은 코드에서 조립한다.
"""

import json
from pathlib import Path

import pytest

from scripts import plan_gate

ROOT = Path(__file__).resolve().parents[2]

# 명세(STA-07-01) 기준 보호 자원 목록. 구현의 PROTECTED_TYPES에서 빠지면 테스트가 실패해야 함
REQUIRED_PROTECTED = [
    "aws_db_instance",  # RDS
    "aws_instance",  # EC2
    "aws_eip",  # EIP
    "aws_eip_association",  # EIP 연결
    "aws_cloudfront_distribution",  # CloudFront
    "aws_route53_record",  # Route53 레코드
    "aws_route53_zone",  # Route53 영역
    "aws_s3_bucket",  # S3
]
OPEN4 = ".".join(["0"] * 4) + "/0"
OPEN6 = "::/0"
VAL = "hidden-" + "v" * 8


def rc(rtype, actions, after=None, before=None, name="x", mode="managed", after_unknown=None):
    return {
        "address": f"module.g.{rtype}.{name}",
        "mode": mode,
        "type": rtype,
        "name": name,
        "change": {
            "actions": actions,
            "before": before,
            "after": after if after is not None else {},
            "after_unknown": after_unknown or {},
        },
    }


def plan(*changes, outputs=None):
    return {"resource_changes": list(changes), "output_changes": outputs or {}}


def rules(violations):
    return [v.rule for v in violations]


# ------------------------------------------------------------ G1


@pytest.mark.parametrize("rtype", REQUIRED_PROTECTED)
@pytest.mark.parametrize("actions", [["delete"], ["delete", "create"], ["create", "delete"]])
def test_G1_protected_delete_or_replace_is_blocked(rtype, actions):
    assert rules(plan_gate.evaluate(plan(rc(rtype, actions)))) == ["G1"]


@pytest.mark.parametrize("rtype", REQUIRED_PROTECTED)
@pytest.mark.parametrize("actions", [["no-op"], ["update"], ["create"], ["read"]])
def test_G1_protected_other_actions_pass(rtype, actions):
    assert plan_gate.evaluate(plan(rc(rtype, actions))) == []


def test_G1_import_only_passes():
    change = rc("aws_instance", ["no-op"])
    change["change"]["importing"] = {"id": "placeholder"}
    assert plan_gate.evaluate(plan(change)) == []


def test_G1_unprotected_delete_is_not_G1():
    assert plan_gate.check_protected(plan(rc("aws_lb", ["delete"]), rc("aws_ec2_instance_state", ["delete"]))) == []


# ------------------------------------------------------------ G4


UNPROTECTED = ["aws_security_group", "aws_subnet", "aws_iam_role", "aws_ssm_parameter", "aws_lb", "aws_lb_target_group_attachment"]


@pytest.mark.parametrize("rtype", UNPROTECTED)
@pytest.mark.parametrize("actions", [["delete"], ["delete", "create"], ["create", "delete"]])
def test_G4_unprotected_delete_or_replace_is_blocked(rtype, actions):
    assert rules(plan_gate.evaluate(plan(rc(rtype, actions)))) == ["G4"]


def test_G4_reason_explains_missing_config():
    change = rc("aws_security_group", ["delete"])
    change["action_reason"] = "delete_because_no_resource_config"
    (v,) = plan_gate.evaluate(plan(change))
    assert "main 최신" in v.reason


@pytest.mark.parametrize("actions", [["forget"], ["no-op"], ["update"], ["create"], ["read"]])
def test_G4_forget_and_non_delete_pass(actions):
    # removed { lifecycle { destroy = false } }는 forget으로 나옴(state에서만 빠지고 실제 자원은 남음)
    assert plan_gate.evaluate(plan(rc("aws_iam_role", actions))) == []


def test_G4_moved_resource_passes():
    change = rc("aws_security_group", ["no-op"])
    change["previous_address"] = "module.old.aws_security_group.x"
    assert plan_gate.evaluate(plan(change)) == []


def obs_subscription(actions, reason=None, address=None):
    change = rc("aws_sns_topic_subscription", actions, name='email["ops_1"]')
    change["address"] = address or 'module.obs.aws_sns_topic_subscription.email["ops_1"]'
    if reason:
        change["action_reason"] = reason
    return change


def test_G4_obs_subscription_key_removal_passes():
    # 수신자 정리: alert_emails 키를 빼서 SNS 이메일 구독만 삭제하는 plan은 통과
    change = obs_subscription(["delete"], "delete_because_each_key")
    assert plan_gate.evaluate(plan(change)) == []


@pytest.mark.parametrize(
    "change",
    [
        obs_subscription(["delete", "create"], "replace_because_cannot_update"),  # 교체(수신 주소 변경)
        obs_subscription(["create", "delete"], "delete_because_each_key"),  # create가 함께 있으면 교체
        obs_subscription(["delete"]),  # 사유 없음
        obs_subscription(["delete"], "delete_because_no_resource_config"),  # 코드에서 사라진 경우
        obs_subscription(["delete"], "delete_because_each_key", address='module.net.aws_sns_topic_subscription.email["ops_1"]'),  # 다른 모듈
    ],
)
def test_G4_obs_subscription_other_delete_or_replace_is_blocked(change):
    assert rules(plan_gate.evaluate(plan(change))) == ["G4"]


def test_G4_obs_exception_does_not_cover_other_obs_resources():
    change = rc("aws_sns_topic", ["delete"], name="alerts")
    change["address"] = "module.obs.aws_sns_topic.alerts"
    change["action_reason"] = "delete_because_each_key"
    assert rules(plan_gate.evaluate(plan(change))) == ["G4"]


def season_alb(rtype="aws_lb", actions=None, reason="delete_because_count_index", address=None):
    change = rc(rtype, actions or ["delete"], name="api[0]")
    change["address"] = address or f"module.compute.{rtype}.api[0]"
    change["action_reason"] = reason
    return change


def season_plan(*changes, capacity="off", origin="ec2"):
    p = plan(*changes)
    p["variables"] = {"season_capacity": {"value": capacity}, "api_origin": {"value": origin}}
    return p


def season_off_delete(address, reason):
    return season_alb(address.split(".")[2], reason=reason, address=address)


def test_G4_season_off_deletes_pass():
    # SEA-03 2단계: off·ec2 최종 상태에서 ALB·리스너·EC2-B 등록과 시즌 경보만 지우는 plan은 통과
    # 기대값은 구현의 표를 쓰지 않고 직접 적음(표의 주소·사유가 틀리면 실패해야 함)
    count, each = "delete_because_count_index", "delete_because_each_key"
    deletes = [
        season_off_delete("module.compute.aws_lb.api[0]", count),
        season_off_delete("module.compute.aws_lb_listener.http[0]", count),
        season_off_delete('module.compute.aws_lb_target_group_attachment.api["ec2_b"]', each),
        season_off_delete("module.obs.aws_cloudwatch_metric_alarm.alb_healthy_hosts_low[0]", count),
        season_off_delete("module.obs.aws_cloudwatch_metric_alarm.alb_5xx_count[0]", count),
        season_off_delete("module.obs.aws_cloudwatch_metric_alarm.ec2_b_agent_data_missing[0]", count),
    ]
    assert len(plan_gate._SEASON_OFF_DELETES) == len(deletes)
    assert plan_gate.evaluate(season_plan(*deletes)) == []


def test_G4_season_off_addresses_exist_in_code():
    # 자원 이름이 바뀌면 예외가 조용히 어긋나므로 코드와 대조
    for address in plan_gate._SEASON_OFF_DELETES:
        _, module, rtype, name = address.split("[")[0].split(".")
        code = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "modules" / module).glob("*.tf"))
        assert f'resource "{rtype}" "{name}"' in code, address


@pytest.mark.parametrize(
    "p",
    [
        season_plan(season_alb(), capacity="on"),  # 시즌 중
        season_plan(season_alb(), origin="alb"),  # origin이 아직 ALB
        plan(season_alb()),  # 변수 정보 없음
        season_plan(season_alb(actions=["delete", "create"])),  # 교체
        season_plan(season_alb(reason="delete_because_no_resource_config")),  # 다른 사유
        season_plan(season_alb(address="module.net.aws_lb.api[0]")),  # 다른 모듈
        season_plan(season_alb("aws_lb_target_group")),  # Target Group은 예외 아님
        season_plan(season_off_delete("module.compute.aws_lb_target_group.api", None)),  # 사유 없음
        season_plan(  # EC2-A 등록 해제
            season_off_delete('module.compute.aws_lb_target_group_attachment.api["ec2_a"]', "delete_because_each_key")
        ),
        season_plan(  # 시즌 전용이 아닌 경보
            season_off_delete("module.obs.aws_cloudwatch_metric_alarm.ec2_a_agent_data_missing", "delete_because_count_index")
        ),
    ],
)
def test_G4_season_alb_exception_is_narrow(p):
    assert rules(plan_gate.evaluate(p)) == ["G4"]


@pytest.mark.parametrize("workflow,expected", [("CD - Terraform Apply (Approved)", ["G4"]), ("CI", []), (None, [])])
def test_G4_season_off_exception_is_not_given_in_apply_workflow(monkeypatch, workflow, expected):
    # apply workflow에는 CloudFront 확인이 없어 예외를 주지 않음. PR plan 검사(CI)와 로컬은 통과
    if workflow is None:
        monkeypatch.delenv("GITHUB_WORKFLOW", raising=False)
    else:
        monkeypatch.setenv("GITHUB_WORKFLOW", workflow)
    assert rules(plan_gate.evaluate(season_plan(season_alb()))) == expected


def test_G1_data_source_ignored():
    assert plan_gate.evaluate(plan(rc("aws_instance", ["delete"], mode="data"))) == []


# ------------------------------------------------------------ G2


def test_G2_rds_password_change_is_blocked():
    p = plan(rc("aws_db_instance", ["update"], before={"password": None}, after={"password": VAL}))
    assert rules(plan_gate.evaluate(p)) == ["G2"]


def test_G2_rds_password_unknown_is_blocked():
    p = plan(rc("aws_db_instance", ["update"], after={"password": None}, after_unknown={"password": True}))
    assert rules(plan_gate.evaluate(p)) == ["G2"]


def test_G2_rds_without_password_passes():
    p = plan(rc("aws_db_instance", ["update"], before={"multi_az": False}, after={"multi_az": True, "password": None}))
    assert plan_gate.evaluate(p) == []


def test_G2_securestring_value_is_blocked():
    p = plan(rc("aws_ssm_parameter", ["create"], after={"type": "SecureString", "value": VAL}))
    assert rules(plan_gate.evaluate(p)) == ["G2"]


def test_G2_securestring_write_only_passes():
    p = plan(rc("aws_ssm_parameter", ["create"], after={"type": "SecureString", "value": None, "value_wo_version": 1}))
    assert plan_gate.evaluate(p) == []


def test_G2_plain_string_parameter_passes():
    p = plan(rc("aws_ssm_parameter", ["create"], after={"type": "String", "value": "ap-northeast-2"}))
    assert plan_gate.evaluate(p) == []


def test_G2_secrets_manager_value_is_blocked():
    p = plan(rc("aws_secretsmanager_secret_version", ["create"], after={"secret_string": VAL}))
    assert rules(plan_gate.evaluate(p)) == ["G2"]


def test_G2_sensitive_output_is_blocked():
    p = plan(outputs={"db": {"actions": ["create"], "after": VAL, "after_sensitive": True}})
    assert rules(plan_gate.evaluate(p)) == ["G2"]


def test_G2_plain_output_passes():
    p = plan(outputs={"db": {"actions": ["create"], "after": "name", "after_sensitive": False}})
    assert plan_gate.evaluate(p) == []


# ------------------------------------------------------------ G3


@pytest.mark.parametrize(
    "after",
    [
        {"cidr_ipv4": OPEN4, "ip_protocol": "tcp", "from_port": 22, "to_port": 22},
        {"cidr_ipv6": OPEN6, "ip_protocol": "tcp", "from_port": 3306, "to_port": 3306},
        {"cidr_ipv4": OPEN4, "ip_protocol": "-1", "from_port": None, "to_port": None},
        {"cidr_ipv4": OPEN4, "ip_protocol": "tcp", "from_port": 80, "to_port": 8080},
    ],
)
def test_G3_open_ingress_rule_is_blocked(after):
    assert rules(plan_gate.evaluate(plan(rc("aws_vpc_security_group_ingress_rule", ["create"], after=after)))) == ["G3"]


@pytest.mark.parametrize(
    "after",
    [
        {"cidr_ipv4": OPEN4, "ip_protocol": "tcp", "from_port": 443, "to_port": 443},
        {"cidr_ipv4": OPEN4, "ip_protocol": "tcp", "from_port": 80, "to_port": 80},
        {"cidr_ipv4": "10.0.0.0/16", "ip_protocol": "tcp", "from_port": 22, "to_port": 22},
        {"referenced_security_group_id": "placeholder", "ip_protocol": "tcp", "from_port": 8080, "to_port": 8080},
        {"cidr_ipv4": OPEN4, "ip_protocol": "icmp", "from_port": -1, "to_port": -1},
    ],
)
def test_G3_allowed_ingress_rule_passes(after):
    assert plan_gate.evaluate(plan(rc("aws_vpc_security_group_ingress_rule", ["create"], after=after))) == []


def test_G3_open_egress_passes():
    after = {"cidr_ipv4": OPEN4, "ip_protocol": "-1"}
    assert plan_gate.evaluate(plan(rc("aws_vpc_security_group_egress_rule", ["create"], after=after))) == []


def test_G3_existing_rule_import_passes():
    after = {"cidr_ipv4": OPEN4, "ip_protocol": "tcp", "from_port": 22, "to_port": 22}
    assert plan_gate.evaluate(plan(rc("aws_vpc_security_group_ingress_rule", ["no-op"], after=after))) == []


def test_G3_legacy_rule_and_inline_block_are_checked():
    legacy = rc("aws_security_group_rule", ["create"], after={"type": "ingress", "cidr_blocks": [OPEN4], "protocol": "tcp", "from_port": 22, "to_port": 22})
    inline = rc("aws_security_group", ["update"], after={"ingress": [{"cidr_blocks": [], "ipv6_cidr_blocks": [OPEN6], "protocol": "tcp", "from_port": 5432, "to_port": 5432}]})
    legacy_egress = rc("aws_security_group_rule", ["create"], after={"type": "egress", "cidr_blocks": [OPEN4], "protocol": "-1", "from_port": 0, "to_port": 0})
    assert rules(plan_gate.evaluate(plan(legacy, inline, legacy_egress))) == ["G3", "G3"]


def test_G3_only_security_group_is_blocked_in_mixed_plan():
    bad = rc("aws_vpc_security_group_ingress_rule", ["create"], after={"cidr_ipv4": OPEN4, "ip_protocol": "tcp", "from_port": 22, "to_port": 22})
    others = [rc("aws_s3_bucket", ["update"]), rc("aws_lb", ["create"]), rc("aws_instance", ["update"])]
    violations = plan_gate.evaluate(plan(bad, *others))
    assert [(v.rule, v.address) for v in violations] == [("G3", bad["address"])]



# ------------------------------------------------------------ G5


# after_unknown 모양은 Terraform 1.15.8·AWS provider 6의 실제 plan JSON과 같음
@pytest.mark.parametrize("actions", [["create"], ["update"]])
@pytest.mark.parametrize("origin", [[{"domain_name": True, "origin_shield": []}], [{"origin_shield": []}, {"domain_name": True}], [True], True])
def test_G5_unknown_origin_is_blocked(actions, origin):
    p = plan(rc("aws_cloudfront_distribution", actions, after_unknown={"origin": origin}))
    assert rules(plan_gate.evaluate(p)) == ["G5"]


@pytest.mark.parametrize("origin", [[{"response_completion_timeout": True, "origin_shield": []}], [], None])
def test_G5_known_origin_passes(origin):
    p = plan(rc("aws_cloudfront_distribution", ["update"], after_unknown={"origin": origin, "etag": True}))
    assert plan_gate.evaluate(p) == []


def test_G5_unchanged_or_other_resource_passes():
    unknown = {"origin": [{"domain_name": True}]}
    p = plan(rc("aws_cloudfront_distribution", ["no-op"], after_unknown=unknown), rc("aws_lb", ["create"], after_unknown=unknown))
    assert plan_gate.evaluate(p) == []


# ------------------------------------------------------------ 출력·CLI


def test_render_has_no_values():
    p = plan(
        rc("aws_db_instance", ["update"], after={"password": VAL}),
        rc("aws_ssm_parameter", ["create"], after={"type": "SecureString", "value": VAL}),
        outputs={"o": {"actions": ["create"], "after": VAL, "after_sensitive": True}},
    )
    out = plan_gate.render(plan_gate.evaluate(p))
    assert VAL not in out
    assert "차단 (3건)" in out


def test_render_redacts_identifiers_in_address():
    instance_id = "i-" + "0a" * 8 + "1"
    change = rc("aws_instance", ["delete"])
    change["address"] = f'module.compute.aws_instance.this["{instance_id}"]'
    out = plan_gate.render(plan_gate.evaluate(plan(change)))
    assert instance_id not in out
    assert "module.compute.aws_instance.this" in out


def test_cli_exit_codes(tmp_path, capsys):
    ok, bad, broken = tmp_path / "ok.json", tmp_path / "bad.json", tmp_path / "broken.json"
    ok.write_text(json.dumps(plan(rc("aws_s3_bucket", ["update"]))))
    bad.write_text(json.dumps(plan(rc("aws_s3_bucket", ["delete"]))))
    broken.write_text("{" + VAL)
    assert plan_gate.main(["plan_gate", str(ok)]) == 0
    assert plan_gate.main(["plan_gate", str(bad)]) == 1
    assert plan_gate.main(["plan_gate", str(broken)]) == 2
    assert VAL not in capsys.readouterr().out
