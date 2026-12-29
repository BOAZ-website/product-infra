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

EXPECTED_SEASON_EXPR = """merge(
  local.season_capacity_model[var.season_capacity],
  {
    capacity   = var.season_capacity
    api_origin = local.api_origin_model[var.api_origin]
  },
)"""

# 값 전체가 false인 nullable 선언만 인정함(false || true 같은 식은 불일치)
NULLABLE_FALSE = re.compile(r"^[ \t]*nullable[ \t]*=[ \t]*false[ \t\r]*$", re.MULTILINE)


def _strip_hcl_comments(text: str) -> str:
    """문자열 리터럴 내부를 보존하면서 HCL 주석(#, //, /* ... */)을 제거한다."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_str = False
    escaped = False

    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            i += 1
            continue

        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
        elif ch == "#" or text[i : i + 2] == "//":
            while i < n and text[i] != "\n":
                i += 1
        elif text[i : i + 2] == "/*":
            i += 2
            while i < n and text[i : i + 2] != "*/":
                if text[i] == "\n":
                    out.append("\n")
                i += 1
            if i < n:
                i += 2
            out.append(" ")
        else:
            out.append(ch)
            i += 1

    return "".join(out)


def _extract_braced_block(text: str, anchor: str, start_pos: int = 0) -> tuple[str, int]:
    """start_pos 이후 anchor 뒤에 나오는 첫 번째 `{ ... }` 블록과 종료 인덱스를 반환한다."""
    match = re.search(anchor, text[start_pos:])
    assert match is not None, f"블록을 찾지 못함: {anchor}"
    start = text.index("{", start_pos + match.end() - 1)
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
                return text[start : idx + 1], idx + 1
    raise AssertionError(f"닫히지 않은 블록: {anchor}")


def _mask_hcl_strings(text: str) -> str:
    """문자열 리터럴 내부 문자를 공백으로 가려 구문 스캔 시 오탐을 막는다."""
    out: list[str] = []
    in_str = False
    escaped = False
    for ch in text:
        if in_str:
            if escaped:
                escaped = False
                out.append(" ")
            elif ch == "\\":
                escaped = True
                out.append(" ")
            elif ch == '"':
                in_str = False
                out.append('"')
            else:
                out.append("\n" if ch == "\n" else " ")
        else:
            if ch == '"':
                in_str = True
            out.append(ch)
    return "".join(out)


def _top_level_attribute_names(block: str) -> set[str]:
    """`{ ... }` 블록의 최상위(depth 1) 속성 이름 집합을 반환한다(문자열·하위 블록 제외)."""
    cleaned = _mask_hcl_strings(_strip_hcl_comments(block))
    depth = 0
    top_chunks: list[str] = []
    for ch in cleaned:
        if ch == "{":
            depth += 1
            if depth == 2:
                top_chunks.append(" ")
            continue
        if ch == "}":
            depth -= 1
            continue
        if depth == 1:
            top_chunks.append(ch)
    top_text = "".join(top_chunks)
    return set(re.findall(r"(?:^|\n)\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(?!=)", top_text))


def _normalize_hcl_expr(expr: str) -> str:
    """문자열 리터럴은 보존하고 공백·줄바꿈과 마지막 쉼표 차이를 없앤 한 줄 표기로 바꾼다."""
    parts = re.split(r'("(?:\\.|[^"\\])*")', expr.strip())
    for i in range(0, len(parts), 2):  # 짝수 번째만 문자열 밖
        code = re.sub(r"\s+", " ", parts[i])
        code = re.sub(r",? ?(?=[)\]}])", "", code)
        parts[i] = re.sub(r"(?<=[(\[{]) ", "", code)
    return "".join(parts)


def _extract_expression(text: str, name: str) -> str:
    """`name = <식>`의 식 전체를 반환한다(괄호가 모두 닫힌 첫 줄 끝까지)."""
    match = re.search(rf"(?m)^\s*{name}\s*=", text)
    assert match is not None, f"속성을 찾지 못함: {name}"
    depth = 0
    for idx, ch in enumerate(_mask_hcl_strings(text)[match.end() :], match.end()):
        depth += (ch in "([{") - (ch in ")]}")
        if ch == "\n" and depth == 0:
            return text[match.end() : idx]
    raise AssertionError(f"식이 끝나지 않음: {name}")


def _typed(value: object) -> str:
    """False == 0처럼 bool과 숫자가 같다고 비교되지 않도록 JSON 문자열로 바꾼다."""
    return json.dumps(value, sort_keys=True)


def _extract_validation_conditions(var_block: str) -> list[str]:
    """variable 블록 안의 모든 `validation { ... }`에서 정규화한 condition 전체 식을 추출한다."""
    cleaned = _strip_hcl_comments(var_block)
    conditions: list[str] = []
    pos = 0
    while True:
        m = re.search(r"\bvalidation\s*\{", cleaned[pos:])
        if not m:
            break
        val_block, next_pos = _extract_braced_block(cleaned, r"\bvalidation\s*\{", pos)
        pos = next_pos
        inner = val_block[1:-1]
        cond_m = re.search(
            r"(?:^|\n)\s*condition\s*=(?!=)\s*(.+?)(?=\n\s*(?:error_message|[A-Za-z_][A-Za-z0-9_]*\s*=)|\s*$)",
            inner,
            re.DOTALL,
        )
        assert cond_m is not None, f"validation 블록에 condition 없음: {val_block}"
        conditions.append(_normalize_hcl_expr(cond_m.group(1)))
    return conditions


def _extract_top_level_run_names(hcl_text: str) -> set[str]:
    """주석·문자열·중첩 블록을 제외하고 실제 최상위 `run "<이름>" {` 블록 이름만 추출한다."""
    cleaned = _strip_hcl_comments(hcl_text)
    names: set[str] = set()
    i = 0
    n = len(cleaned)
    depth = 0
    in_str = False
    escaped = False

    while i < n:
        ch = cleaned[i]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            i += 1
            continue
        if depth == 0:
            m = re.match(r'\brun\s+"([^"]+)"\s*\{', cleaned[i:])
            if m and (i == 0 or not (cleaned[i - 1].isalnum() or cleaned[i - 1] == "_")):
                names.add(m.group(1))
                depth += 1
                i += m.end()
                continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        i += 1
    return names


def _hcl_object_to_python(block: str) -> dict:
    """단순 HCL 객체 리터럴(`key = value`)을 Python dict로 변환한다."""
    body = _strip_hcl_comments(block)
    # 식별자 = 값, "식별자" = 값 -> "식별자": 값 (문자열을 통째로 먼저 소비해 값 안의 내용은 바꾸지 않음)
    body = re.sub(
        r'("(?:\\.|[^"\\])*")(\s*=)?|([A-Za-z_][A-Za-z0-9_]*)\s*=',
        lambda m: f'"{m[3]}":' if m[3] else m[1] + (":" if m[2] else ""),
        body,
    )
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
    text = _strip_hcl_comments(LOCALS_TF.read_text(encoding="utf-8"))
    cap_block, _ = _extract_braced_block(text, r"season_capacity_model\s*=\s*\{")
    ori_block, _ = _extract_braced_block(text, r"api_origin_model\s*=\s*\{")
    return _hcl_object_to_python(cap_block), _hcl_object_to_python(ori_block)


def resolve_season_state(season_capacity: str, api_origin: str) -> dict:
    """locals.tf의 매핑 표를 읽어 조합별 상태를 만든다.

    입력 검사는 variables.tf의 validation 규칙을 Python으로 다시 적은 것이며 .tf의 식을 평가하지 않는다.
    validation 변경은 test_P3_variables_tf_enforces_allowed_values_and_forbids_off_alb와 terraform test가 확인한다.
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
    assert _typed(cap_model) == _typed(EXPECTED_CAPACITY_MODEL)
    assert _typed(ori_model) == _typed(EXPECTED_ORIGIN_MODEL)


def test_P3_locals_season_expression_uses_input_variables():
    """locals.tf의 season 조립식이 두 입력 변수로 매핑 표를 참조하는 기대식과 정확히 일치한다."""
    text = _strip_hcl_comments(LOCALS_TF.read_text(encoding="utf-8"))
    assert _normalize_hcl_expr(_extract_expression(text, "season")) == _normalize_hcl_expr(EXPECTED_SEASON_EXPR)


def test_P3_variables_tf_enforces_allowed_values_and_forbids_off_alb():
    """envs/prod/variables.tf에 기본값 없음, nullable=false, 허용값·금지조합 condition 전체가 일치한다."""
    text = _strip_hcl_comments(VARIABLES_TF.read_text(encoding="utf-8"))

    cap_var, _ = _extract_braced_block(text, r'variable\s+"season_capacity"\s*\{')
    assert "default" not in _top_level_attribute_names(cap_var)
    assert NULLABLE_FALSE.search(cap_var)
    assert _extract_validation_conditions(cap_var) == [
        'contains(["off", "on"], var.season_capacity)',
    ]

    ori_var, _ = _extract_braced_block(text, r'variable\s+"api_origin"\s*\{')
    assert "default" not in _top_level_attribute_names(ori_var)
    assert NULLABLE_FALSE.search(ori_var)
    assert _extract_validation_conditions(ori_var) == [
        'contains(["ec2", "alb"], var.api_origin)',
        '!(var.api_origin == "alb" && var.season_capacity == "off")',
    ]


def test_P3_terraform_test_file_covers_all_combinations():
    """envs/prod/tests/season.tftest.hcl에 허용 3조합과 거부 3유형의 활성 최상위 run 블록이 모두 있다."""
    runs = _extract_top_level_run_names(SEASON_TFTEST.read_text(encoding="utf-8"))
    required = {
        "off_ec2_is_offseason",
        "on_ec2_is_transition",
        "on_alb_is_season",
        "off_alb_is_rejected",
        "invalid_capacity_is_rejected",
        "invalid_origin_is_rejected",
    }
    assert required.issubset(runs), f"누락된 terraform test run: {sorted(required - runs)}"


def test_P3_hcl_parser_handles_block_comments_strings_and_exact_conditions():
    """HCL 파서가 블록 주석, description의 default 문자열, 주석 처리된 run, condition 변조를 정확히 구분한다."""
    # 블록 주석 /* ... */이 있어도 객체 파싱이 깨지지 않음(문자열 안 /* 는 보존)
    sample_obj = """{
      target_keys = ["ec2_a"] /* EC2-A only */
      note = "keep /* literal */ and # hash"
    }"""
    assert _hcl_object_to_python(sample_obj) == {
        "target_keys": ["ec2_a"],
        "note": "keep /* literal */ and # hash",
    }

    # description 안의 'default' 단어는 속성으로 오인하지 않고, 실제 default = ... 만 잡음
    no_default_var = '{ description = "No default value."\n type = string }'
    with_default_var = '{ description = "desc"\n default = "off" }'
    assert "default" not in _top_level_attribute_names(no_default_var)
    assert "default" in _top_level_attribute_names(with_default_var)

    # 주석 처리되거나 문자열 안에 적힌 run 블록은 세지 않음
    sample_tftest = """
    # run "commented_out" { }
    /* run "block_commented" { } */
    run "active_run" {
      assert { error_message = "run \\"inside_string\\" {}" }
    }
    """
    assert _extract_top_level_run_names(sample_tftest) == {"active_run"}

    # condition 끝에 || true가 붙으면 전체 식 비교에서 정확히 감지됨
    weakened_var = """{
      validation {
        condition     = !(var.api_origin == "alb" && var.season_capacity == "off") || true
        error_message = "err"
      }
    }"""
    assert _extract_validation_conditions(weakened_var) != [
        '!(var.api_origin == "alb" && var.season_capacity == "off")'
    ]

    # nullable은 값 전체가 false여야 함
    assert NULLABLE_FALSE.search("  nullable    = false\n")
    assert not NULLABLE_FALSE.search("  nullable = false || true\n")

    # 따옴표 키도 파싱하고, 문자열 값 안의 내용은 바꾸지 않음
    assert _hcl_object_to_python('{\n "off" = {\n note = "a, b = c"\n }\n }') == {"off": {"note": "a, b = c"}}

    # 여러 줄 표기와 마지막 쉼표는 한 줄 표기와 같고, 문자열 안의 공백은 보존함
    multiline_var = """{
      validation {
        condition = contains([
          "off",
          " on  ",
        ], var.season_capacity)
        error_message = "err"
      }
    }"""
    assert _extract_validation_conditions(multiline_var) == ['contains(["off", " on  "], var.season_capacity)']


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
    assert _typed(resolve_season_state(season_capacity, api_origin)) == _typed(expected)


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
