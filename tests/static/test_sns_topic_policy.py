"""SNS 주제 정책의 action 검사(#325).

SNS는 주제 정책에서 아래 action만 받고 `SNS:*` 같은 와일드카드를 거부한다("Policy statement action out of service scope").
plan은 이 값을 검사하지 않아 apply에서야 실패하므로 여기서 잡는다.
"""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
# https://docs.aws.amazon.com/sns/latest/dg/sns-access-policy-language-api-permissions-reference.html
VALID_ACTIONS = {
    "sns:addpermission", "sns:deletetopic", "sns:getdataprotectionpolicy", "sns:gettopicattributes",
    "sns:listsubscriptionsbytopic", "sns:listtagsforresource", "sns:publish", "sns:putdataprotectionpolicy",
    "sns:removepermission", "sns:settopicattributes", "sns:subscribe",
}
POLICY = re.compile(r'resource "aws_sns_topic_policy" "(\w+)" \{(.*?)\n\}\n', re.S)


def _invalid_actions(body: str) -> list[str]:
    return [a for a in re.findall(r'"(sns:[^"]*)"', body, re.I) if a.lower() not in VALID_ACTIONS]


def test_sns_topic_policy_uses_valid_actions():
    policies = {
        f"{path.relative_to(ROOT)}:{name}": body
        for base in ("modules", "envs", "bootstrap")
        for path in (ROOT / base).rglob("*.tf")
        if ".terraform" not in path.parts
        for name, body in POLICY.findall(path.read_text(encoding="utf-8"))
    }
    assert policies, "aws_sns_topic_policy를 찾지 못함"
    invalid = {name: bad for name, body in policies.items() if (bad := _invalid_actions(body))}
    assert not invalid, f"SNS 주제 정책에 쓸 수 없는 action: {invalid}"


def test_wildcard_is_rejected():
    assert _invalid_actions('Action = "SNS:*"') == ["SNS:*"]
