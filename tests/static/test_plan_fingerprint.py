"""scripts/plan_fingerprint.py 고정 입력 검사 (STA-11). 승인한 plan과 apply 직전 plan의 동일성 판정."""

from scripts import plan_fingerprint


def _plan(after="a", actions=("update",), outputs=None):
    return {
        "resource_changes": [
            {"address": "module.iam.aws_iam_role.x", "change": {"actions": list(actions), "before": {"v": "b"}, "after": {"v": after}}},
            {"address": "module.iam.aws_iam_role.y", "change": {"actions": ["no-op"], "before": {}, "after": {}}},
        ],
        "output_changes": outputs or {},
    }


def test_same_changes_same_fingerprint_regardless_of_order():
    a = _plan()
    b = {**a, "resource_changes": list(reversed(a["resource_changes"]))}
    assert plan_fingerprint.fingerprint(a) == plan_fingerprint.fingerprint(b)


def test_value_action_or_output_change_alters_fingerprint():
    base = plan_fingerprint.fingerprint(_plan())
    assert plan_fingerprint.fingerprint(_plan(after="other")) != base
    assert plan_fingerprint.fingerprint(_plan(actions=("delete", "create"))) != base
    assert plan_fingerprint.fingerprint(_plan(outputs={"o": {"actions": ["update"], "after": "z"}})) != base


def test_no_op_resources_do_not_affect_fingerprint():
    a = _plan()
    b = {**a, "resource_changes": a["resource_changes"][:1]}
    assert plan_fingerprint.fingerprint(a) == plan_fingerprint.fingerprint(b)
