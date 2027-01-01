"""scripts/apply_targets.py 고정 입력 검사 (STA-11, #387). 적용할 그룹과 관리자 적용이 필요한 변경 판정."""

from __future__ import annotations

import json

import pytest

from scripts.apply_targets import evaluate, main


def rc(address, rtype="x", actions=("update",), before=None, after=None, **extra):
    change = {"actions": list(actions), "before": before or {}, "after": after or {}}
    change.update(extra.pop("change", {}))
    return {"address": address, "type": rtype, "mode": "managed", "change": change, **extra}


NOISE = rc(
    "module.obs.aws_lambda_function.health_check", "aws_lambda_function",
    before={"environment": []}, after={"environment": [{"variables": {"A": "1"}}]},
)


def test_groups_in_fixed_order_and_no_op_skipped():
    plan = {"resource_changes": [
        rc("module.deploy.a.b"), rc("module.network.a.b"), rc('module.cdn.a.b["x.y"]'),
        rc("module.params.a.b", actions=["no-op"]), rc("module.storage.data.a.b", actions=["read"], mode="data"),
    ]}
    assert evaluate(plan) == (["network", "cdn", "deploy"], [])
    assert evaluate({}) == ([], [])


def test_state_only_changes_count():
    plan = {"resource_changes": [
        rc("module.params.a.b", actions=["no-op"], change={"importing": {"id": "x"}}),
        rc("module.cdn.a.new", actions=["no-op"], previous_address="module.cdn.a.old"),
        rc("module.storage.a.b", actions=["forget"]),
    ]}
    assert evaluate(plan) == (["params", "storage", "cdn"], [])


@pytest.mark.parametrize(
    "change",
    [
        rc("module.iam.a.b"), rc("module.database.a.b"), rc("module.obs.a.b"), rc("aws_x.root"), rc("module.new_group.a.b"),
        rc("module.compute.aws_lb.api[0]", "aws_lb", ["create"]),
        rc("module.compute.aws_lb_listener.http[0]", "aws_lb_listener", ["delete"]),
        rc("module.storage.aws_s3_bucket.b", "aws_s3_bucket", ["create"]),
        rc("module.cdn.aws_cloudfront_distribution.d", "aws_cloudfront_distribution", ["create"]),
        rc("module.cdn.aws_cloudfront_function.f", "aws_cloudfront_function", ["create"]),
        rc("module.cdn.aws_cloudfront_origin_access_control.o", "aws_cloudfront_origin_access_control", ["create"]),
        rc("module.cdn.aws_cloudfront_response_headers_policy.p", "aws_cloudfront_response_headers_policy", ["create"]),
        rc("module.compute.aws_instance.sg", "aws_instance", before={"vpc_security_group_ids": []}, after={"vpc_security_group_ids": ["x"]}),
        rc("module.compute.aws_instance.a", "aws_instance", before={"instance_type": "a"}, after={"instance_type": "b"}),
    ],
    ids=lambda c: c["address"],
)
def test_admin_only_changes_are_reported(change):
    _, admin = evaluate({"resource_changes": [change, rc("module.cdn.a.b")]}, full=True)
    assert [a for a, _ in admin] == [change["address"]]


def test_updates_allowed_for_same_types():
    plan = {"resource_changes": [
        rc("module.cdn.aws_cloudfront_distribution.d", "aws_cloudfront_distribution"),
        rc("module.compute.aws_instance.a", "aws_instance", before={"tags": 1}, after={"tags": 2}),
    ]}
    assert evaluate(plan) == (["compute", "cdn"], [])


def test_lambda_env_noise_ignored_only_in_full_plan():
    plan = {"resource_changes": [NOISE]}
    assert evaluate(plan, full=True) == ([], [])
    assert len(evaluate(plan)[1]) == 1, "적용할 plan에 섞이면 막아야 함"
    readable = rc(NOISE["address"], before={"environment": [{"variables": {"A": "0"}}]}, after=NOISE["change"]["after"])
    more = rc(NOISE["address"], before={"environment": [], "timeout": 1}, after={**NOISE["change"]["after"], "timeout": 2})
    for change in (readable, more):
        assert len(evaluate({"resource_changes": [change]}, full=True)[1]) == 1


def test_cli_exit_codes_and_redaction(tmp_path, capsys):
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"format_version": "1.2", "resource_changes": [rc("module.cdn.a.b"), NOISE]}), encoding="utf-8")
    assert main(["x", "--full", str(path)]) == 0
    captured = capsys.readouterr()
    assert captured.out == "cdn\n" and NOISE["address"] in captured.err, "제외한 자원은 알려야 함"
    assert main(["x", str(path)]) == 3
    path.write_text(json.dumps({"format_version": "1.2", "resource_changes": [rc('module.iam.a.b["' + "1" * 12 + '"]')]}), encoding="utf-8")
    assert main(["x", str(path)]) == 3
    captured = capsys.readouterr()
    assert "1" * 12 not in captured.err and captured.out == ""
    for broken in ("not json", "{}", "[]", "null"):
        path.write_text(broken, encoding="utf-8")
        assert main(["x", str(path)]) == 2
    assert main(["x"]) == 2
