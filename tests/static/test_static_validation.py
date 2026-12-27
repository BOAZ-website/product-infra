"""정적·통합 검증 구성 검사 (STA-13).

- root 모듈(bootstrap, envs/*)의 .terraform.lock.hcl 존재, 버전·제약 일치,
  h1 체크섬 최소 3개(3개 플랫폼 기준 하한)·zh 체크섬·중복 없음 검증
- modules/*에 잠금 파일이 혼입되지 않았는지 검증
- CI 워크플로(.github/workflows/ci.yml)의 실제 실행 단계(run)와 apply-ready.needs가
  fmt, init(-backend=false), -lockfile=readonly, validate, tflint, 민감 정보·직접 ID 검사,
  pytest를 모두 포함하는지 검증하고, pyproject.toml의 testpaths를 tomllib로 확인
- 코드(.tf)에 AWS 계정 ID·자원 ID가 직접 입력되지 않았는지 검증
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CI_YML = ROOT / ".github" / "workflows" / "ci.yml"
PYPROJECT_TOML = ROOT / "pyproject.toml"

# 지원 대상 플랫폼 3종(linux_amd64, darwin_arm64, darwin_amd64)에 대한 오프라인 하한 개수.
# 잠금 파일은 플랫폼 이름을 저장하지 않으므로, 정확한 플랫폼별 대조는 terraform providers lock으로 갱신하고
# linux_amd64는 CI validate 잡의 -lockfile=readonly init이 검증한다.
MIN_H1_HASHES = 3

# 공개 저장소 코드(.tf)에 직접 입력을 금지하는 AWS 식별자 패턴
HARDCODED_ID_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("AWS 계정 ID(12자리 숫자)", re.compile(r"(?<![0-9A-Za-z_])[0-9]{12}(?![0-9A-Za-z_])")),
    (
        "AWS 자원 ID",
        re.compile(
            r"\b(?:vpc|subnet|sg|sgr|rtb|rtbassoc|igw|acl|eni|i|vol|snap|ami|eipalloc|eipassoc|pl|lt|nat)-[0-9a-f]{8,17}\b"
        ),
    ),
    ("CloudFront 배포 ID", re.compile(r"\bE[A-Z0-9]{13}\b")),
    ("Route53 호스팅 영역 ID", re.compile(r"\bZ[0-9A-Z]{13,32}\b")),
]


def _strip_hcl_comments(text: str) -> str:
    """문자열 리터럴 내부를 보존하면서 HCL 주석(#, //, /* ... */)을 제거한다."""
    out: list[str] = []
    i, n = 0, len(text)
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


def _extract_braced_block(text: str, start_brace: int) -> tuple[str, int]:
    """start_brace 위치의 `{`에 대응하는 `{ ... }` 블록과 종료 다음 인덱스를 반환한다."""
    depth = 0
    in_str = False
    escaped = False
    for idx in range(start_brace, len(text)):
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
                return text[start_brace : idx + 1], idx + 1
    raise AssertionError("닫히지 않은 HCL 블록")


def _root_dirs() -> list[Path]:
    dirs = [ROOT / "bootstrap"]
    envs_dir = ROOT / "envs"
    if envs_dir.is_dir():
        for child in sorted(envs_dir.iterdir()):
            if child.is_dir() and any(child.glob("*.tf")):
                dirs.append(child)
    return dirs


def _parse_lockfile(path: Path) -> dict[str, dict]:
    """`.terraform.lock.hcl`에서 provider별 version, constraints, hashes를 추출한다."""
    text = _strip_hcl_comments(path.read_text(encoding="utf-8"))
    providers: dict[str, dict] = {}
    pos = 0
    while True:
        m = re.search(r'\bprovider\s+"([^"]+)"\s*\{', text[pos:])
        if not m:
            break
        name = m.group(1)
        brace = text.index("{", pos + m.end() - 1)
        block, pos = _extract_braced_block(text, brace)
        ver_m = re.search(r'(?:^|\n)\s*version\s*=\s*"([^"]+)"', block)
        con_m = re.search(r'(?:^|\n)\s*constraints\s*=\s*"([^"]+)"', block)
        hashes_m = re.search(r"hashes\s*=\s*\[(.*?)\]", block, re.DOTALL)
        hashes = re.findall(r'"([^"]+)"', hashes_m.group(1)) if hashes_m else []
        providers[name] = {
            "version": ver_m.group(1) if ver_m else None,
            "constraints": con_m.group(1) if con_m else None,
            "hashes": hashes,
        }
    return providers


def _parse_required_providers_text(text: str) -> dict[str, str]:
    """주석·속성 순서와 무관하게 `required_providers` 블록의 provider별 version 제약을 추출한다."""
    cleaned = _strip_hcl_comments(text)
    result: dict[str, str] = {}
    pos = 0
    while True:
        m = re.search(r"\brequired_providers\s*\{", cleaned[pos:])
        if not m:
            break
        brace = cleaned.index("{", pos + m.end() - 1)
        rp_block, pos = _extract_braced_block(cleaned, brace)
        inner = rp_block[1:-1]
        p_pos = 0
        while True:
            pm = re.search(r"\b([A-Za-z_][A-Za-z0-9_-]*)\s*=\s*\{", inner[p_pos:])
            if not pm:
                break
            p_brace = inner.index("{", p_pos + pm.end() - 1)
            entry_block, p_pos = _extract_braced_block(inner, p_brace)
            src_m = re.search(r'(?:^|\n)\s*source\s*=\s*"([^"]+)"', entry_block)
            ver_m = re.search(r'(?:^|\n)\s*version\s*=\s*"([^"]+)"', entry_block)
            if src_m and ver_m:
                source = src_m.group(1)
                full_source = (
                    source if "/" in source and "." in source.split("/")[0] else f"registry.terraform.io/{source}"
                )
                result[full_source] = ver_m.group(1)
    return result


def _parse_required_providers(versions_tf: Path) -> dict[str, str]:
    return _parse_required_providers_text(versions_tf.read_text(encoding="utf-8"))


def _extract_yaml_run_commands(yml_text: str) -> list[str]:
    """YAML 워크플로에서 주석이 아닌 실제 step `run:` 명령 문자열 목록만 추출한다."""
    lines = yml_text.splitlines()
    commands: list[str] = []
    i = 0
    while i < len(lines):
        raw = lines[i]
        stripped = raw.lstrip()
        if stripped.startswith("#"):
            i += 1
            continue
        m = re.match(r"^(\s*(?:-\s*)?)run:\s*(.*)$", raw)
        if not m:
            i += 1
            continue
        base_indent = len(m.group(1))
        rest = m.group(2).strip()
        if rest in ("|", "|-", "|+", ">", ">-", ">+"):
            block_lines: list[str] = []
            i += 1
            while i < len(lines):
                nxt = lines[i]
                if nxt.strip() == "":
                    block_lines.append("")
                    i += 1
                    continue
                indent = len(nxt) - len(nxt.lstrip())
                if indent <= base_indent:
                    break
                # 셸 주석 줄(#)은 실행 명령에서 제외
                if not nxt.lstrip().startswith("#"):
                    block_lines.append(nxt.strip())
                i += 1
            commands.append("\n".join(block_lines))
        else:
            # 한 줄 run: 명령에서 인라인 주석 제거
            cmd = rest.split(" #", 1)[0].strip()
            if cmd:
                commands.append(cmd)
            i += 1
    return commands


@pytest.mark.parametrize("root_dir", _root_dirs(), ids=lambda p: str(p.relative_to(ROOT)))
def test_lockfile_exists_and_has_checksums(root_dir: Path):
    """각 root 모듈의 잠금 파일이 존재하고 버전 제약·h1(최소 3개)·zh 체크섬을 충족한다."""
    lockfile = root_dir / ".terraform.lock.hcl"
    assert lockfile.is_file(), f"잠금 파일 없음: {lockfile.relative_to(ROOT)}"

    required = _parse_required_providers(root_dir / "versions.tf")
    locked = _parse_lockfile(lockfile)
    assert required, f"required_providers 파싱 실패: {root_dir.relative_to(ROOT)}"

    for source, constraint in required.items():
        assert source in locked, f"{lockfile.relative_to(ROOT)}에 provider 누락: {source}"
        entry = locked[source]
        assert entry["version"], f"version 누락: {source}"
        assert entry["constraints"] == constraint, (
            f"constraints 불일치({source}): lock={entry['constraints']!r}, versions.tf={constraint!r}"
        )

        hashes = entry["hashes"]
        assert len(hashes) == len(set(hashes)), f"중복 체크섬 존재: {source}"

        h1_hashes = [h for h in hashes if h.startswith("h1:")]
        zh_hashes = [h for h in hashes if h.startswith("zh:")]
        assert len(h1_hashes) >= MIN_H1_HASHES, (
            f"{source}의 h1 체크섬이 {len(h1_hashes)}개뿐임(최소 {MIN_H1_HASHES}개 이상 필요; "
            "플랫폼 갱신은 terraform providers lock 실행)"
        )
        assert len(zh_hashes) >= 1, f"{source}의 zh 체크섬이 없음"


def test_required_providers_parser_handles_comments_and_attribute_order():
    """HCL 주석(#, //, /* ... */)이 끼어 있거나 version·source 순서가 바뀌어도 provider를 인식한다."""
    sample = """
    terraform {
      required_providers {
        aws = {
          version = ">= 6.0.0, < 7.0.0" # 버전 먼저
          /* 중간 블록 주석 */
          source  = "hashicorp/aws" // 소스 나중
        }
      }
    }
    """
    assert _parse_required_providers_text(sample) == {
        "registry.terraform.io/hashicorp/aws": ">= 6.0.0, < 7.0.0"
    }


def test_modules_do_not_commit_lockfiles():
    """재사용 모듈(modules/*)에는 .terraform.lock.hcl을 커밋하지 않는다."""
    found = sorted(p.relative_to(ROOT) for p in (ROOT / "modules").rglob(".terraform.lock.hcl"))
    assert found == [], f"modules 아래에 잠금 파일이 있음: {found}"


def test_terraform_files_have_no_hardcoded_aws_ids():
    """bootstrap·envs·modules의 .tf 파일에 AWS 계정 ID나 자원 ID가 직접 적혀 있지 않다."""
    violations: list[str] = []
    for base in ("bootstrap", "envs", "modules"):
        for tf_file in sorted((ROOT / base).rglob("*.tf")):
            rel = tf_file.relative_to(ROOT)
            cleaned = _strip_hcl_comments(tf_file.read_text(encoding="utf-8"))
            for lineno, line in enumerate(cleaned.splitlines(), start=1):
                for label, pattern in HARDCODED_ID_PATTERNS:
                    if pattern.search(line):
                        violations.append(f"{rel}:{lineno}: {label} 패턴 감지")
    assert violations == [], "하드코딩된 AWS 식별자 발견:\n" + "\n".join(violations)


def test_ci_and_pytest_include_all_sta13_checks():
    """CI 워크플로의 실제 run 명령과 pyproject.toml testpaths가 STA-13 필수 검증을 모두 포함한다."""
    ci_text = CI_YML.read_text(encoding="utf-8")
    run_blob = "\n".join(_extract_yaml_run_commands(ci_text))

    required_commands = [
        "scripts/check-sensitive.sh",
        "scripts/test-check-sensitive.sh",
        "gitleaks git",
        "terraform fmt -check -recursive",
        "init -backend=false",
        "-lockfile=readonly",
        "validate -no-color",
        "tflint --recursive",
        "python -m pytest",
    ]
    for snippet in required_commands:
        assert snippet in run_blob, f"ci.yml의 실행(run) 단계에 필수 명령 누락: {snippet}"

    # 주석에만 명령이 있고 실제 실행이 빠진 경우를 걸러내는지 자체 검증
    commented_only = "jobs:\n  x:\n    steps:\n      # - run: terraform fmt -check -recursive\n      - run: echo skipped\n"
    assert "terraform fmt -check -recursive" not in "\n".join(_extract_yaml_run_commands(commented_only))

    # Apply Ready 잡의 실제 needs 목록(주석 제외)에 모든 정적·테스트·plan 잡이 포함되는지 확인
    non_comment_ci = "\n".join(l for l in ci_text.splitlines() if not l.lstrip().startswith("#"))
    jobs = re.split(r"^  (?=[\w-]+:)", non_comment_ci, flags=re.MULTILINE)
    apply_ready = next(job for job in jobs if job.startswith("apply-ready:"))
    needs_m = re.search(r"^    needs: *\[([^\]]+)\]", apply_ready, re.MULTILINE)
    assert needs_m is not None
    needs = {item.strip() for item in needs_m.group(1).split(",")}
    assert {"sensitive", "gitleaks", "fmt", "validate", "tflint", "python-tests", "plan"}.issubset(needs)

    # pyproject.toml은 tomllib로 실제 testpaths 필드를 파싱해 검증
    pyproject = tomllib.loads(PYPROJECT_TOML.read_text(encoding="utf-8"))
    testpaths = pyproject["tool"]["pytest"]["ini_options"]["testpaths"]
    for test_dir in ("tests/static", "tests/property", "tests/integration"):
        assert test_dir in testpaths, f"pyproject.toml testpaths에 누락: {test_dir}"
