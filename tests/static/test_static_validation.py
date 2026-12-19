"""정적·통합 검증 구성 검사 (STA-13).

- root 모듈(bootstrap, envs/*)의 .terraform.lock.hcl 존재, 버전·제약 일치,
  멀티플랫폼(linux_amd64, darwin_arm64, darwin_amd64) 체크섬(h1·zh) 포함 여부 검증
- modules/*에 잠금 파일이 혼입되지 않았는지 검증
- CI 워크플로(.github/workflows/ci.yml)가 fmt, init(-backend=false), -lockfile=readonly,
  validate, tflint, 민감 정보·직접 ID 검사, pytest(정적·property·통합)를 모두 실행하는지 검증
- 코드(.tf)에 AWS 계정 ID·자원 ID가 직접 입력되지 않았는지 검증
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CI_YML = ROOT / ".github" / "workflows" / "ci.yml"
PYPROJECT_TOML = ROOT / "pyproject.toml"

# 지원 대상 플랫폼 3종(linux_amd64, darwin_arm64, darwin_amd64) -> h1 해시 최소 3개
MIN_H1_HASHES = 3

# 공개 저장소 코드(.tf)에 직접 입력을 금지하는 AWS 식별자 패턴
HARDCODED_ID_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("AWS 계정 ID(12자리 숫자)", re.compile(r'(?<![0-9A-Za-z_])[0-9]{12}(?![0-9A-Za-z_])')),
    (
        "AWS 자원 ID",
        re.compile(
            r"\b(?:vpc|subnet|sg|sgr|rtb|rtbassoc|igw|acl|eni|i|vol|snap|ami|eipalloc|eipassoc|pl|lt|nat)-[0-9a-f]{8,17}\b"
        ),
    ),
    ("CloudFront 배포 ID", re.compile(r"\bE[A-Z0-9]{13}\b")),
    ("Route53 호스팅 영역 ID", re.compile(r"\bZ[0-9A-Z]{13,32}\b")),
]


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
    text = path.read_text(encoding="utf-8")
    providers: dict[str, dict] = {}
    block_re = re.compile(r'provider\s+"([^"]+)"\s*\{(.*?)\n\}', re.DOTALL)
    for match in block_re.finditer(text):
        name, body = match.group(1), match.group(2)
        ver_m = re.search(r'version\s*=\s*"([^"]+)"', body)
        con_m = re.search(r'constraints\s*=\s*"([^"]+)"', body)
        hashes_m = re.search(r"hashes\s*=\s*\[(.*?)\]", body, re.DOTALL)
        hashes = re.findall(r'"([^"]+)"', hashes_m.group(1)) if hashes_m else []
        providers[name] = {
            "version": ver_m.group(1) if ver_m else None,
            "constraints": con_m.group(1) if con_m else None,
            "hashes": hashes,
        }
    return providers


def _parse_required_providers(versions_tf: Path) -> dict[str, str]:
    """`versions.tf`에서 `registry.terraform.io/<source>` -> `version` 제약 매핑을 추출한다."""
    text = versions_tf.read_text(encoding="utf-8")
    result: dict[str, str] = {}
    for match in re.finditer(
        r'source\s*=\s*"([^"]+)"\s+version\s*=\s*"([^"]+)"',
        text,
    ):
        source, constraint = match.group(1), match.group(2)
        full_source = source if "/" in source and "." in source.split("/")[0] else f"registry.terraform.io/{source}"
        result[full_source] = constraint
    return result


@pytest.mark.parametrize("root_dir", _root_dirs(), ids=lambda p: str(p.relative_to(ROOT)))
def test_lockfile_exists_and_has_multiplatform_checksums(root_dir: Path):
    """각 root 모듈의 잠금 파일이 존재하고 멀티플랫폼 h1·zh 체크섬과 버전 제약을 충족한다."""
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
            f"{source}의 h1 체크섬이 {len(h1_hashes)}개뿐임(최소 {MIN_H1_HASHES}개: "
            "linux_amd64, darwin_arm64, darwin_amd64 필요)"
        )
        assert len(zh_hashes) >= 1, f"{source}의 zh 체크섬이 없음"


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
            for lineno, line in enumerate(tf_file.read_text(encoding="utf-8").splitlines(), start=1):
                # 주석 줄은 설명용 표기(예: 패턴 예시)를 제외하되 코드 영역은 엄격히 검사
                code_part = line.split("#", 1)[0]
                for label, pattern in HARDCODED_ID_PATTERNS:
                    if pattern.search(code_part):
                        violations.append(f"{rel}:{lineno}: {label} 패턴 감지")
    assert violations == [], "하드코딩된 AWS 식별자 발견:\n" + "\n".join(violations)


def test_ci_and_pytest_include_all_sta13_checks():
    """CI 워크플로와 pyproject.toml이 STA-13의 정적·통합 검증 항목을 모두 포함한다."""
    ci_text = CI_YML.read_text(encoding="utf-8")
    required_snippets = [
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
    for snippet in required_snippets:
        assert snippet in ci_text, f"ci.yml에 필수 검증 항목 누락: {snippet}"

    # Apply Ready가 모든 정적·테스트 잡을 포함하는지 확인
    needs_m = re.search(r"apply-ready:.*?needs:\s*\[([^\]]+)\]", ci_text, re.DOTALL)
    assert needs_m is not None
    needs = {item.strip() for item in needs_m.group(1).split(",")}
    assert {"sensitive", "gitleaks", "fmt", "validate", "tflint", "python-tests", "plan"}.issubset(needs)

    pyproject_text = PYPROJECT_TOML.read_text(encoding="utf-8")
    for test_dir in ("tests/static", "tests/property", "tests/integration"):
        assert f'"{test_dir}"' in pyproject_text, f"pyproject.toml testpaths에 누락: {test_dir}"
