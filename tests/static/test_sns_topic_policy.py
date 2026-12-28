"""SNS 주제 정책의 action 검사(#325).

SNS는 주제 정책에서 아래 action만 받고 `SNS:*` 같은 와일드카드를 거부한다("Policy statement action out of service scope").
plan은 이 값을 검사하지 않아 apply에서야 실패하므로 여기서 잡는다.
"""

import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
# https://docs.aws.amazon.com/sns/latest/dg/sns-access-policy-language-api-permissions-reference.html
VALID_ACTIONS = {
    "sns:addpermission", "sns:deletetopic", "sns:getdataprotectionpolicy", "sns:gettopicattributes",
    "sns:listsubscriptionsbytopic", "sns:listtagsforresource", "sns:publish", "sns:putdataprotectionpolicy",
    "sns:removepermission", "sns:settopicattributes", "sns:subscribe",
}
POLICY = re.compile(r'resource "aws_sns_topic_policy" "(\w+)" \{(.*?)\n\}\n', re.S)


def _invalid_actions(body: str) -> list[str]:
    """허용되지 않는 action 목록. 참조처럼 값을 직접 읽을 수 없는 정책도 실패로 돌려준다."""
    # 문자열은 그대로 두고 주석만 뺌(줄 끝 주석 포함)
    body = re.sub(r'("(?:[^"\\]|\\.)*")|(?:#|//).*', lambda m: m.group(1) or "", body)
    keys = re.findall(r'\b(?:Not)?Action"?\s*[=:]', body)
    # 값 뒤에 연산·조건식이 이어지면 값으로 세지 않아 아래에서 읽을 수 없는 정책이 됨
    values = re.findall(r'\bAction"?\s*[=:]\s*("[^"]*"|\[[^\]]*\])[ \t]*(?=[,}\n]|$)', body)
    # 문자열·쉼표·대괄호를 뺀 나머지가 있으면 목록 안에 참조가 섞인 것임
    if not keys or len(keys) != len(values) or any(re.sub(r'"[^"]*"|[\s,\[\]]', "", v) for v in values):
        return ["읽을 수 없는 정책(Action을 aws_sns_topic_policy 안에 문자열로 직접 적어야 함)"]
    return [a for v in values for a in re.findall(r'"([^"]*)"', v) if a.lower() not in VALID_ACTIONS]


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


@pytest.mark.parametrize(
    "body",
    [
        'Action = "SNS:*"',
        'Action = "*"',
        'Action = ["SNS:Publish", "sqs:SendMessage"]',
        'NotAction = "SNS:Publish"',
        "Action = local.actions",
        'Action = ["SNS:Publish", local.action]',
        "policy = data.aws_iam_policy_document.x.json",
        'Action = "SNS:Publish" == "SNS:Publish" ? "SNS:*" : "SNS:Publish"',
        'Action = ["SNS:Publish"] == [] ? [] : ["SNS:*"]',
        'Action = "SNS:Publish"\n"Action" : "SNS:*"',
    ],
)
def test_invalid_or_unreadable_policy_is_rejected(body):
    assert _invalid_actions(body)


@pytest.mark.parametrize(
    "body",
    [
        '# "SNS:*"는 쓰지 않음\nAction = ["SNS:Publish", "sns:Subscribe"]',
        'Action = [\n  "SNS:Publish", # 알림 발행\n  "SNS:Subscribe", // 구독\n]',
        'Action = "SNS:Publish" # 알림 발행\nResource = "https://example.invalid/#a"',
        '{ Action = "SNS:Publish", Effect = "Allow" }',
    ],
)
def test_valid_actions_pass(body):
    assert _invalid_actions(body) == []
