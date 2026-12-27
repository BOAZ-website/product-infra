"""Terraform이 관리하는 경보 21개의 설명 형식 검사(#206).

- 첫 줄: `<구분> · <신호> (<사용자 영향>, 심각도 <높음|중간|낮음>)`. Discord 알림 제목과 요약이 이 줄에서 나옴
- 구분과 심각도는 짝이 맞아야 함: 장애=높음, 확인 필요=중간, 참고=낮음
- 길이 상한 1024자(CloudWatch). `${...}` 보간은 치환하지 않고 적힌 글자 수로만 셈(실제 값이 길면 plan이 알려 줌)
- HCL 파서를 쓰지 않고 정규식으로 뽑음. 한계: 설명 안에 `])`가 있거나 따옴표 안에 따옴표가 든 보간(`"${f("x")}"`)이 있으면 잘못 읽음. 경보 개수를 고정해 설명을 빠뜨린 경보를 잡음(for_each 경보는 1로 셈)
"""

import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
EXPECTED_COUNT = 21
MAX_LENGTH = 1024
FIRST_LINE = re.compile(r"(장애|확인 필요|참고) · [^(]+ \((사용자 영향 있음|사용자 영향 없음|영향 확인 필요), 심각도 (높음|중간|낮음)\)")
SEVERITY_OF_KIND = {"장애": "높음", "확인 필요": "중간", "참고": "낮음"}
STRING = re.compile(r'"((?:[^"\\]|\\.)*)"')
JOIN = r'join\("\\n",\s*\[(.*?)\]\)'


def _lines(join_body: str) -> list[str]:
    return STRING.findall(join_body)


def _collect() -> dict[str, list[str]]:
    """경보 키 또는 파일:리소스 → 설명 줄 목록."""
    found = {}
    obs = (ROOT / "envs/prod/obs.tf").read_text(encoding="utf-8")
    block = obs[obs.index("obs_alarm_descriptions = {") :]
    block = block[: block.index("\n  }\n")]
    for key, body in re.findall(r"^    (\w+) = " + JOIN, block, flags=re.M | re.S):
        found[f"obs.tf:{key}"] = _lines(body)
    for path in sorted((ROOT / "modules/obs").glob("*.tf")):
        text = path.read_text(encoding="utf-8")
        for resource, rest in re.findall(r'resource "aws_cloudwatch_metric_alarm" "(\w+)" \{(.*?)\n\}\n', text, flags=re.S):
            if "each.value.description" in rest:  # existing 경보. 설명은 root에서 넘어옴
                continue
            assert "alarm_description" in rest, f"{path.name}:{resource}에 alarm_description이 없음"
            match = re.search(r"alarm_description\s*=\s*(?:" + JOIN + r'|"((?:[^"\\]|\\.)*)")', rest, flags=re.S)
            assert match, f"{path.name}:{resource}의 alarm_description을 읽지 못함"
            found[f"{path.name}:{resource}"] = _lines(match.group(1)) if match.group(1) is not None else [match.group(2)]
    return found


DESCRIPTIONS = _collect()


def test_alarm_count():
    assert len(DESCRIPTIONS) == EXPECTED_COUNT, sorted(DESCRIPTIONS)


def test_every_existing_alarm_uses_a_description():
    obs = (ROOT / "envs/prod/obs.tf").read_text(encoding="utf-8")
    keys = {k.split(":")[1] for k in DESCRIPTIONS if k.startswith("obs.tf:")}
    used = re.findall(r"^    (\w+)\s*= \{.*description = local\.obs_alarm_descriptions\.(\w+)", obs, flags=re.M)
    # 경보 키와 설명 키가 같아야 다른 서버의 안내가 붙지 않음
    assert used and all(alarm == description for alarm, description in used), used
    assert {description for _, description in used} == keys


@pytest.mark.parametrize("alarm", sorted(DESCRIPTIONS))
def test_first_line_format(alarm):
    first = DESCRIPTIONS[alarm][0]
    match = FIRST_LINE.fullmatch(first)
    assert match, first
    assert SEVERITY_OF_KIND[match.group(1)] == match.group(3), first


@pytest.mark.parametrize("alarm", sorted(DESCRIPTIONS))
def test_description_length_and_guide(alarm):
    lines = DESCRIPTIONS[alarm]
    assert len("\n".join(lines)) <= MAX_LENGTH
    assert len([line for line in lines if line.strip()]) >= 2, "먼저 볼 것이 없음"
    assert not re.search(r"OBS-\d|#\d", "\n".join(lines)), "내부 표기는 HCL 주석으로 옮김"
