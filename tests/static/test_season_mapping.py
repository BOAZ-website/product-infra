"""시즌 변수 상태 매핑 정적 검증 (SEA-04, Property 3).

envs/prod/variables.tf의 입력 제약, envs/prod/locals.tf의 상태 매핑 표,
envs/prod/tests/season.tftest.hcl의 mock 테스트 구성을 직접 파싱해 검증한다.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VARIABLES_TF = ROOT / "envs" / "prod" / "variables.tf"
LOCALS_TF = ROOT / "envs" / "prod" / "locals.tf"
SEASON_TFTEST = ROOT / "envs" / "prod" / "tests" / "season.tftest.hcl"

ALLOWED_CAPACITIES = ("off", "on")
ALLOWED_ORIGINS = ("ec2", "alb")

EXPECTED_CAPACITY_MODEL = {
    "off": {
        "alb_enabled": False,
        "ec2_b_state": "stopped",
        "ec2_b_functional_tags": {},
        "target_keys": ["ec2_a"],
        "rds_multi_az": False,
    },
    "on": {
        "alb_enabled": True,
        "ec2_b_state": "running",
        "ec2_b_functional_tags": {"app": "boaz-api"},
        "target_keys": ["ec2_a", "ec2_b"],
        "rds_multi_az": True,
    },
}

EXPECTED_ORIGIN_MODEL = {
    "ec2": {"target": "ec2_a", "port": 8080},
    "alb": {"target": "alb", "port": 80},
}


def _strip_hcl_comments(text: str) -> str:
    """한 줄 주석(#, //)을 제거한다(문자열 리터럴 밖 기준)."""
    lines: list[str] = []
    for line in text.splitlines():
        in_str = False
        escaped = False
        cut = len(line)
        for i, ch in enumerate(line):
            if escaped:
                escaped = False
                continue
            if ch == "\\" and in_str:
                escaped = True
                continue
            if ch == '"':
                in_str = not in_str
                continue
            if not in_str and (ch == "#" or line[i : i + 2] == "//"):
                cut = i
                break
        lines.append(line[:cut])
    return "\n".join(lines)


def _extract_braced_block(text: str, anchor: str) -> str:
    """anchor 뒤에 나오는 첫 번째 `{ ... }` 블록 전체를 반환한다."""
    match = re.search(anchor, text)
    assert match is not None, f"블록을 찾지 못함: {anchor}"
    start = text.index("{", match.end() - 1)
    depth = 0
    in_str = False
    escaped = False
    for idx in range(start, len(text)):
        ch = text[idx]
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_str:
            escaped = True
            continue
        if ch == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : idx + 1]
    raise AssertionError(f"닫히지 않은 블록: {anchor}")


def _hcl_object_to_python(block: str) -> dict:
    """단순 HCL 객체 리터럴(`key = value`)을 Python dict로 변환한다."""
    body = _strip_hcl_comments(block)
    # 식별자 = 값 -> "식별자": 값
    body = re.sub(r'(^|[{,\n])\s*([A-Za-z_][A-Za-z0-9_]*)\s*=', r'\1 "\2":', body)
    # HCL 객체는 줄바꿈으로 항목을 구분하므로 값 뒤 줄바꿈에 쉼표 보강
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    joined: list[str] = []
    for i, line in enumerate(lines):
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        needs_comma = (
            line[-1] not in "{[,"
            and nxt != ""
            and not nxt.startswith(("}", "]"))
        )
        joined.append(line + ("," if needs_comma else ""))
    json_text = "\n".join(joined)
    # 배열/객체 닫기 직전 trailing comma 제거
    json_text = re.sub(r",\s*([}\]])", r"\1", json_text)
    return json.loads(json_text)


def load_season_models() -> tuple[dict, dict]:
    """envs/prod/locals.tf에서 실제 시즌 상태 매핑 표를 읽어 반환한다."""
    text = LOCALS_TF.read_text(encoding="utf-8")
    cap_block = _extract_braced_block(text, r"season_capacity_model\s*=\s*\{")
    ori_block = _extract_braced_block(text, r"api_origin_model\s*=\s*\{")
    return _hcl_object_to_python(cap_block), _hcl_object_to_python(ori_block)


def resolve_season_state(season_capacity: str, api_origin: str) -> dict:
    """envs/prod/variables.tf의 validation과 locals.tf 매핑을 그대로 평가한다.

    유효하지 않은 값 또는 금지 조합(off + alb)이면 ValueError를 낸다.
    """
    if season_capacity not in ALLOWED_CAPACITIES:
        raise ValueError(f"허용되지 않는 season_capacity: {season_capacity!r}")
    if api_origin not in ALLOWED_ORIGINS:
        raise ValueError(f"허용되지 않는 api_origin: {api_origin!r}")
    if season_capacity == "off" and api_origin == "alb":
        raise ValueError("api_origin = alb는 season_capacity = on일 때만 허용")

    cap_model, ori_model = load_season_models()
    return {
        **cap_model[season_capacity],
        "capacity": season_capacity,
        "api_origin": ori_model[api_origin],
    }


def test_P3_locals_models_match_specification():
    """envs/prod/locals.tf의 시즌 상태 모델이 SEA-01·SEA-04 명세와 정확히 일치한다."""
    cap_model, ori_model = load_season_models()
    assert cap_model == EXPECTED_CAPACITY_MODEL
    assert ori_model == EXPECTED_ORIGIN_MODEL


def test_P3_variables_tf_enforces_allowed_values_and_forbids_off_alb():
    """envs/prod/variables.tf에 기본값 없음, nullable=false, 허용값·금지조합 validation이 있다."""
    text = _strip_hcl_comments(VARIABLES_TF.read_text(encoding="utf-8"))

    cap_var = _extract_braced_block(text, r'variable\s+"season_capacity"\s*\{')
    assert "default" not in cap_var
    assert re.search(r"nullable\s*=\s*false", cap_var)
    assert re.search(r'contains\(\["off",\s*"on"\],\s*var\.season_capacity\)', cap_var)

    ori_var = _extract_braced_block(text, r'variable\s+"api_origin"\s*\{')
    assert "default" not in ori_var
    assert re.search(r"nullable\s*=\s*false", ori_var)
    assert re.search(r'contains\(\["ec2",\s*"alb"\],\s*var\.api_origin\)', ori_var)
    assert re.search(
        r'!\(var\.api_origin\s*==\s*"alb"\s*&&\s*var\.season_capacity\s*==\s*"off"\)',
        ori_var,
    )


def test_P3_terraform_test_file_covers_all_combinations():
    """envs/prod/tests/season.tftest.hcl에 허용 3조합과 거부 3유형 run 블록이 모두 있다."""
    text = SEASON_TFTEST.read_text(encoding="utf-8")
    runs = set(re.findall(r'run\s+"([^"]+)"\s*\{', text))
    required = {
        "off_ec2_is_offseason",
        "on_ec2_is_transition",
        "on_alb_is_season",
        "off_alb_is_rejected",
        "invalid_capacity_is_rejected",
        "invalid_origin_is_rejected",
    }
    assert required.issubset(runs), f"누락된 terraform test run: {sorted(required - runs)}"


@pytest.mark.parametrize(
    ("season_capacity", "api_origin", "expected"),
    [
        (
            "off",
            "ec2",
            {
                "capacity": "off",
                "alb_enabled": False,
                "ec2_b_state": "stopped",
                "ec2_b_functional_tags": {},
                "target_keys": ["ec2_a"],
                "rds_multi_az": False,
                "api_origin": {"target": "ec2_a", "port": 8080},
            },
        ),
        (
            "on",
            "ec2",
            {
                "capacity": "on",
                "alb_enabled": True,
                "ec2_b_state": "running",
                "ec2_b_functional_tags": {"app": "boaz-api"},
                "target_keys": ["ec2_a", "ec2_b"],
                "rds_multi_az": True,
                "api_origin": {"target": "ec2_a", "port": 8080},
            },
        ),
        (
            "on",
            "alb",
            {
                "capacity": "on",
                "alb_enabled": True,
                "ec2_b_state": "running",
                "ec2_b_functional_tags": {"app": "boaz-api"},
                "target_keys": ["ec2_a", "ec2_b"],
                "rds_multi_az": True,
                "api_origin": {"target": "alb", "port": 80},
            },
        ),
    ],
)
def test_P3_allowed_season_combinations(season_capacity, api_origin, expected):
    """허용 조합 3종(off+ec2, on+ec2, on+alb)이 기대 상태와 정확히 일치한다."""
    assert resolve_season_state(season_capacity, api_origin) == expected


@pytest.mark.parametrize(
    ("season_capacity", "api_origin"),
    [
        ("off", "alb"),
        ("OFF", "ec2"),
        ("On", "ec2"),
        ("on", "ALB"),
        ("on", "cloudfront"),
        ("season", "ec2"),
        ("", "ec2"),
        ("on", ""),
        ("off ", "ec2"),
        ("on", " alb"),
    ],
)
def test_P3_forbidden_and_invalid_season_combinations(season_capacity, api_origin):
    """금지 조합(off+alb)과 잘못된 문자열 입력은 모두 거부된다."""
    with pytest.raises(ValueError):
        resolve_season_state(season_capacity, api_origin)
