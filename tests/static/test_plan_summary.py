"""scripts/plan_summary.py 검사 (STA-05). 일부 테스트가 pytest 기능을 쓰므로 pytest로 실행한다.

  python3 -m pytest tests/static/test_plan_summary.py

공개 저장소 검사(check-sensitive.sh)에 걸리지 않도록 계정 ID·자원 ID·IP 표본은 코드에서 조립한다.
"""

import importlib.util
import os
import pathlib
import unittest

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("plan_summary", _ROOT / "scripts" / "plan_summary.py")
plan_summary = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(plan_summary)

ACCOUNT = "1" * 12
INSTANCE_ID = "i-" + "0a" * 8 + "1"
SG_ID = "sg-" + "0f" * 8
IP = ".".join(["203", "0", "113", "7"])
ARN = "arn:aws:iam::" + ACCOUNT + ":role/example"
DISTRIBUTION_ID = "E" + "2ABCDEF3GHIJ"
VAL = "hidden-" + "v" * 8  # plan 값 표본(요약에 나오면 안 됨)


def _rc(address, actions, importing=None, after=None):
    change = {"actions": actions, "before": None, "after": after or {}}
    if importing is not None:
        change["importing"] = importing
    return {"address": address, "change": change}


class RedactTest(unittest.TestCase):
    def test_masks_identifiers(self):
        text = f"error reading {INSTANCE_ID} in {SG_ID} from {IP} via {ARN} on {DISTRIBUTION_ID} acct {ACCOUNT}"
        out = plan_summary.redact(text)
        for raw in (INSTANCE_ID, SG_ID, IP, ARN, DISTRIBUTION_ID, ACCOUNT):
            self.assertNotIn(raw, out)
        self.assertIn("error reading", out)

    def test_masks_env_literals(self):
        bucket = "example-state-" + "bucket"
        os.environ["PLAN_SUMMARY_REDACT"] = f"{bucket}\n\nab\n"
        try:
            out = plan_summary.redact(f"Error: failed to read s3://{bucket}/key ab")
        finally:
            del os.environ["PLAN_SUMMARY_REDACT"]
        self.assertNotIn(bucket, out)
        self.assertIn(" ab", out)  # 4자 미만 값은 가리지 않음

    def test_keeps_plain_text(self):
        text = "Error: Invalid value for variable api_origin"
        self.assertEqual(plan_summary.redact(text), text)


class ClassifyTest(unittest.TestCase):
    def test_replace_both_orders(self):
        self.assertEqual(plan_summary.classify(["delete", "create"]), "replace")
        self.assertEqual(plan_summary.classify(["create", "delete"]), "replace")

    def test_forget_is_separate(self):
        self.assertEqual(plan_summary.classify(["forget"]), "forget")

    def test_single_actions(self):
        self.assertEqual(plan_summary.classify(["delete"]), "delete")
        self.assertEqual(plan_summary.classify(["create"]), "create")
        self.assertEqual(plan_summary.classify(["update"]), "update")
        self.assertEqual(plan_summary.classify(["no-op"]), "no-op")


class SummaryTest(unittest.TestCase):
    def setUp(self):
        self.plan = {
            "resource_changes": [
                _rc("module.network.aws_vpc.main", ["no-op"], importing={"id": "x"}),
                _rc("module.compute.aws_instance.ec2_b", ["delete", "create"], after={"password": VAL}),
                _rc("module.storage.aws_s3_bucket.app", ["update"], after={"tags": {"k": VAL}}),
                _rc("module.cdn.aws_route53_record.api", ["delete"]),
                _rc("module.params.aws_ssm_parameter.x", ["create"], after={"value": VAL}),
            ],
            "output_changes": {"a": {"actions": ["create"]}, "b": {"actions": ["no-op"]}},
        }

    def test_counts(self):
        result = plan_summary.summarize(self.plan)
        self.assertEqual(result["imports"], 1)
        self.assertEqual(result["counts"]["replace"], 1)
        self.assertEqual(result["counts"]["delete"], 1)
        self.assertEqual(result["counts"]["update"], 1)
        self.assertEqual(result["counts"]["create"], 1)
        self.assertEqual(result["output_changes"], 1)

    def test_render_has_no_values_and_warns(self):
        out = plan_summary.render(plan_summary.summarize(self.plan))
        self.assertNotIn(VAL, out)
        self.assertIn("module.compute.aws_instance.ec2_b", out)
        self.assertNotIn("module.network.aws_vpc.main", out)  # import-only no-op은 변경 목록에 없음
        self.assertIn("교체·삭제", out)

    def test_no_changes(self):
        out = plan_summary.render(plan_summary.summarize({"resource_changes": []}))
        self.assertIn("| 0 | 0 | 0 | 0 | 0 | 0 | 0 |", out)
        self.assertNotIn("교체·삭제", out)
        self.assertNotIn("forget", out.split("\n", 2)[2])

    def test_forget_is_listed_and_warned(self):
        plan = {"resource_changes": [_rc("module.compute.aws_instance.ec2_b", ["forget"])]}
        out = plan_summary.render(plan_summary.summarize(plan))
        self.assertIn("`forget` module.compute.aws_instance.ec2_b", out)
        self.assertIn("state에서 빼는(forget)", out)

    def test_address_is_redacted(self):
        plan = {"resource_changes": [_rc(f'module.x.aws_instance.y["{INSTANCE_ID}"]', ["update"])]}
        out = plan_summary.render(plan_summary.summarize(plan))
        self.assertNotIn(INSTANCE_ID, out)

    def test_update_lists_attribute_names_without_values(self):
        rc = {
            "address": "module.obs.aws_lambda_function.f",
            "change": {
                "actions": ["update"],
                "before": {"source_code_hash": VAL, "environment": [{"variables": {"K": VAL}}], "timeout": 10},
                "after": {"source_code_hash": VAL + "x", "environment": [{"variables": {"K": VAL}}], "timeout": 10},
                "after_unknown": {"last_modified": True, "environment": [{"variables": {}}]},
            },
        }
        out = plan_summary.render(plan_summary.summarize({"resource_changes": [rc]}))
        self.assertIn("`update` module.obs.aws_lambda_function.f (last_modified, source_code_hash)", out)
        self.assertNotIn(VAL, out)

    def test_attribute_list_is_capped(self):
        after = {f"a{i:02d}": i for i in range(12)}
        rc = {"address": "module.x.aws_s3_bucket.y", "change": {"actions": ["update"], "before": {}, "after": after}}
        out = plan_summary.render(plan_summary.summarize({"resource_changes": [rc]}))
        self.assertIn("a09, 외 2개)", out)
        self.assertNotIn("a10", out)

    def test_non_dict_after_unknown_is_ignored(self):
        rc = {"address": "module.x.aws_s3_bucket.y", "change": {"actions": ["update"], "before": None, "after": {"k": 1}, "after_unknown": True}}
        out = plan_summary.render(plan_summary.summarize({"resource_changes": [rc]}))
        self.assertIn("`update` module.x.aws_s3_bucket.y (k)", out)

    def test_create_has_no_attribute_names(self):
        plan = {"resource_changes": [_rc("module.params.aws_ssm_parameter.x", ["create"], after={"value": VAL})]}
        out = plan_summary.render(plan_summary.summarize(plan))
        self.assertIn("- `create` module.params.aws_ssm_parameter.x\n", out + "\n")


if __name__ == "__main__":
    unittest.main()


def test_drift_mode_summarizes_resource_drift_not_resource_changes(tmp_path):
    """refresh-only plan은 차이를 resource_drift에 기록하므로 drift 모드가 그 주소를 요약한다."""
    import json
    import subprocess
    import sys

    plan = {
        "resource_changes": [],
        "resource_drift": [
            {
                "address": "module.compute.aws_instance.ec2_b",
                "change": {"actions": ["update"], "before": {"instance_state": "stopped"}, "after": {"instance_state": "running"}},
            }
        ],
    }
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    out = subprocess.run(
        [sys.executable, str(_ROOT / "scripts" / "plan_summary.py"), "drift", str(path)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "module.compute.aws_instance.ec2_b" in out
    assert "instance_state" in out
    assert "running" not in out


def test_drift_status_ignores_differences_without_drift():
    """output이 그대로이거나 추가만 되면 정상이고, 그 밖의 차이나 조건 실패는 모두 drift로 본다."""
    drift_status = plan_summary.drift_status
    drift = [{"address": "a.b", "change": {"actions": ["update"]}}]
    added = {"new": {"actions": ["create"]}}
    same = {"old": {"actions": ["no-op"]}}
    assert drift_status({}) == "clean"
    assert drift_status({"output_changes": same}) == "clean"
    assert drift_status({"output_changes": {**added, **same}, "checks": [{"status": "pass"}]}) == "clean"
    assert drift_status({"resource_drift": drift, "output_changes": added}) == "drift"
    assert drift_status({"resource_drift": drift}) == "drift"
    assert drift_status({"output_changes": {**added, "old": {"actions": ["update"]}}}) == "drift"
    assert drift_status({"output_changes": {"old": {"actions": ["delete"]}}}) == "drift"
    assert drift_status({"output_changes": same, "checks": [{"status": "fail"}]}) == "drift"


def test_drift_ignores_only_unreadable_lambda_environment():
    """권한 때문에 빈 값으로 읽힌 Lambda 2개의 environment만 빼고, 다른 차이는 drift로 남긴다."""
    old = {"environment": [{"variables": {"K": VAL}}], "timeout": 10}

    def status(after, name="discord_notify", actions=("update",)):
        change = {"actions": list(actions), "before": old, "after": after}
        rc = {"address": f"module.obs.aws_lambda_function.{name}", "change": change}
        return plan_summary.drift_status({"resource_drift": [rc]})

    for empty in ([], None, [{"variables": {}}], [{"variables": None}]):
        assert status({**old, "environment": empty}) == "clean"
    assert status({**old, "environment": []}, name="health_check") == "clean"
    assert status({**old, "environment": []}, name="other") == "drift"
    assert status({**old, "environment": [{"variables": {"K": "changed"}}]}) == "drift"
    assert status({"environment": [], "timeout": 20}) == "drift"
    assert status(None, actions=("delete",)) == "drift"


def test_drift_ignores_only_rds_restorable_time():
    """RDS 복원 가능 시각만 바뀐 차이를 빼고, 값이 없어지거나 다른 속성·자원이 바뀌면 drift로 남긴다."""
    old = {"latest_restorable_time": "2026-12-28T05:31:07Z", "backup_retention_period": 7}
    new = {**old, "latest_restorable_time": "2026-12-29T06:36:07Z"}

    def rc(after, address="module.database.aws_db_instance.main", actions=("update",)):
        return {"address": address, "change": {"actions": list(actions), "before": old, "after": after}}

    def status(*changes):
        return plan_summary.drift_status({"resource_drift": list(changes)})

    assert status(rc(new)) == "clean"
    assert status(rc({**new, "backup_retention_period": 1})) == "drift"
    assert status(rc({**old, "latest_restorable_time": None})) == "drift"
    assert status(rc(new, address="module.other.aws_db_instance.main")) == "drift"
    assert status(rc(None, actions=("delete",))) == "drift"
    policy = {"address": "a.b", "change": {"actions": ["update"], "before": {"n": 2}, "after": {"n": 1}}}
    assert status(rc(new), policy) == "drift"
