"""CI 보안 불변식(Property 9) 및 drift 감지 워크플로 정적 검증 (STA-12).

- 모든 .github/workflows/*.yml에서 장기 AWS 액세스 키 사용 금지 확인
- pull_request_target은 조직 재사용 워크플로만 호출하는 파일에서만 허용(PR 코드 실행 금지, STA-05-04)
- 외부 액션 uses: 커밋 SHA(40자리 16진수) 고정 확인(조직 .github 재사용 워크플로 @v1 호출 제외)
- actions/checkout의 persist-credentials: false 확인
- AWS OIDC 인증 설정(id-token: write, role-to-assume, mask-aws-account-id: true) 확인
- drift.yml의 -refresh-only, -detailed-exitcode, concurrency 공유, 마스킹 요약 확인
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS_DIR = ROOT / ".github" / "workflows"
DRIFT_YML = WORKFLOWS_DIR / "drift.yml"
CI_PLAN_ROLE_TF = ROOT / "bootstrap" / "ci_plan_role.tf"

SHA_USES_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*@[0-9a-f]{40}$")
ALLOWED_ORG_REUSABLE_RE = re.compile(
    r"^BOAZ-website/\.github/\.github/workflows/"
    r"(?:repo-rule-keeper(?:-issue)?|docs-approve|dependabot-approve)\.yml@v1$"
)

LONG_LIVED_AWS_CRED_PATTERNS = [
    re.compile(r"\bAWS_ACCESS_KEY_ID\b"),
    re.compile(r"\bAWS_SECRET_ACCESS_KEY\b"),
    re.compile(r"\baws-access-key-id\b"),
    re.compile(r"\baws-secret-access-key\b"),
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
]


def _workflow_files() -> list[Path]:
    return sorted(WORKFLOWS_DIR.glob("*.yml"))


def _strip_yaml_comment(line: str) -> str:
    in_single = False
    in_double = False
    for i, ch in enumerate(line):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            return line[:i]
    return line


@pytest.mark.parametrize("wf", _workflow_files(), ids=lambda p: p.name)
def test_P9_no_long_lived_aws_credentials_in_workflows(wf: Path):
    """모든 GitHub Actions 워크플로에 장기 AWS 액세스 키 설정이 없다."""
    text = wf.read_text(encoding="utf-8")
    for pattern in LONG_LIVED_AWS_CRED_PATTERNS:
        assert not pattern.search(text), f"{wf.name}에 장기 AWS 자격 증명 패턴 발견: {pattern.pattern}"


def _unsafe_pull_request_target(text: str) -> bool:
    """pull_request_target을 쓰면서 허용한 조직 재사용 워크플로 호출 말고 다른 작업을 하면 True."""
    code = "\n".join(_strip_yaml_comment(line) for line in text.splitlines())
    if "pull_request_target" not in code:
        return False
    uses = [u.strip("'\"") for u in re.findall(r"\buses:\s*(\S+)", code)]
    only_org_calls = bool(uses) and all(ALLOWED_ORG_REUSABLE_RE.match(u) for u in uses)
    return not only_org_calls or bool(re.search(r"\b(?:run|steps):", code))


@pytest.mark.parametrize("wf", _workflow_files(), ids=lambda p: p.name)
def test_P9_pull_request_target_never_runs_pr_code(wf: Path):
    """pull_request_target 워크플로는 PR 코드를 받거나 실행하지 않는다(STA-05-04, playbook 결정 0035)."""
    assert not _unsafe_pull_request_target(wf.read_text(encoding="utf-8")), (
        f"{wf.name}: pull_request_target에서는 허용한 조직 재사용 워크플로 호출만 쓸 수 있음"
    )


def test_P9_pull_request_target_check_rejects_unsafe():
    """허용한 호출만 통과하고 checkout·run·다른 저장소 호출은 막는다(회귀)."""
    head = "on:\n  pull_request_target:\njobs:\n  a:\n"
    call = "    uses: BOAZ-website/.github/.github/workflows/docs-approve.yml@v1\n"
    assert not _unsafe_pull_request_target(head + call)
    assert not _unsafe_pull_request_target("# pull_request_target\non: push\n")
    assert _unsafe_pull_request_target(head + "    steps:\n      - run: make\n")
    assert _unsafe_pull_request_target(head + call + "  b:\n    steps:\n      - run: make\n")
    assert _unsafe_pull_request_target(head + f"    steps:\n      - uses: actions/checkout@{'a' * 40}\n")
    assert _unsafe_pull_request_target(head + "    uses: other/repo/.github/workflows/x.yml@v1\n")


@pytest.mark.parametrize("wf", _workflow_files(), ids=lambda p: p.name)
def test_P9_external_actions_pinned_to_commit_sha(wf: Path):
    """외부 액션 uses는 40자 커밋 SHA로 고정하고 latest 태그를 쓰지 않는다."""
    for lineno, line in enumerate(wf.read_text(encoding="utf-8").splitlines(), start=1):
        code = _strip_yaml_comment(line)
        m = re.search(r"\buses:\s*(\S+)", code)
        if not m:
            continue
        target = m.group(1).strip("'\"")
        if target.startswith("./"):
            continue
        assert "@latest" not in target, f"{wf.name}:{lineno}에 @latest 사용 금지: {target}"
        if ALLOWED_ORG_REUSABLE_RE.match(target):
            continue
        assert SHA_USES_RE.match(target), f"{wf.name}:{lineno}의 외부 액션이 커밋 SHA로 고정되지 않음: {target}"


def _steps_using(code: str, action: str) -> list[str]:
    """action을 쓰는 단계의 본문(주석을 뺀 코드 기준). uses 값의 따옴표는 무시한다."""
    lines = code.splitlines()
    steps = []
    for idx, line in enumerate(lines):
        m = re.search(r"\buses:\s*(\S+)", line)
        if not m or not m.group(1).strip("'\"").startswith(f"{action}@"):
            continue
        start = next(i for i in range(idx, -1, -1) if lines[i].lstrip().startswith("- "))
        indent = len(lines[start]) - len(lines[start].lstrip())
        # 같은 단계 안(들여쓰기가 "- "보다 깊은 줄)만 잘라 다음 단계의 설정으로 통과하지 않게 함
        end = next(
            (j for j in range(start + 1, len(lines))
             if lines[j].strip() and len(lines[j]) - len(lines[j].lstrip()) <= indent),
            len(lines),
        )
        steps.append("\n".join(lines[start:end]))
    return steps


def _checkouts_keeping_credentials(text: str) -> int:
    """persist-credentials: false가 없는 actions/checkout 단계 수(주석 제외)."""
    code = "\n".join(_strip_yaml_comment(line) for line in text.splitlines())
    return sum(
        not re.search(r"persist-credentials:\s*false", step) for step in _steps_using(code, "actions/checkout")
    )


@pytest.mark.parametrize("wf", _workflow_files(), ids=lambda p: p.name)
def test_P9_checkout_disables_persist_credentials(wf: Path):
    """actions/checkout을 쓰는 모든 스텝은 persist-credentials: false를 지정한다."""
    count = _checkouts_keeping_credentials(wf.read_text(encoding="utf-8"))
    assert count == 0, f"{wf.name}의 actions/checkout {count}곳에 persist-credentials: false 누락"


@pytest.mark.parametrize("quote", ["", "'", '"'])
def test_P9_checkout_check_handles_quotes(quote: str):
    """uses 값에 따옴표가 있어도 누락을 찾고, 다음 단계의 설정으로 통과하지 않는다(회귀)."""
    step = f"    steps:\n      - uses: {quote}actions/checkout@{'a' * 40}{quote}\n"
    setting = "        with:\n          persist-credentials: false\n"
    assert _checkouts_keeping_credentials(step + setting) == 0
    assert _checkouts_keeping_credentials(step) == 1
    assert _checkouts_keeping_credentials(step + "      - uses: other/action@v1\n" + setting) == 1


def _missing_oidc_settings(text: str) -> list[str]:
    """AWS 인증 단계마다 확인한, 빠진 OIDC·마스킹 설정(주석 제외). id-token은 그 단계가 속한 작업의 권한을 본다."""
    code = "\n".join(_strip_yaml_comment(line) for line in text.splitlines())
    head, _, jobs = code.partition("\njobs:")
    missing = []
    for job in re.split(r"\n(?=  [\w-]+:\s*(?:\n|$))", jobs):
        steps = _steps_using(job, "aws-actions/configure-aws-credentials")
        # 작업에 permissions가 있으면 워크플로 전체 권한 대신 그 값만 적용됨
        permissions = job if re.search(r"^    permissions:", job, re.M) else head
        if steps and not re.search(r"id-token:\s*write", permissions):
            missing.append("id-token: write")
        for step in steps:
            if not re.search(r"role-to-assume:\s*\$\{\{\s*(?:env|secrets)\.", step):
                missing.append("role-to-assume")
            if not re.search(r"mask-aws-account-id:\s*true", step):
                missing.append("mask-aws-account-id: true")
    return missing


@pytest.mark.parametrize("wf", _workflow_files(), ids=lambda p: p.name)
def test_P9_aws_workflows_use_oidc_and_account_masking(wf: Path):
    """AWS 자격 증명을 사용하는 워크플로는 OIDC(id-token: write, role-to-assume)와 계정 마스킹을 쓴다."""
    missing = _missing_oidc_settings(wf.read_text(encoding="utf-8"))
    assert not missing, f"{wf.name}에 필수 설정 누락: {missing}"


@pytest.mark.parametrize("setting", ["id-token: write", "role-to-assume", "mask-aws-account-id: true"])
def test_P9_oidc_check_ignores_comments(setting: str):
    """설정이 주석에만 있으면 누락으로 판정한다(회귀)."""
    text = DRIFT_YML.read_text(encoding="utf-8")
    assert _missing_oidc_settings(text) == []
    commented = "\n".join(f"# {line}" if setting in line else line for line in text.splitlines())
    assert _missing_oidc_settings(commented) == [setting]


def test_P9_oidc_check_covers_each_step_and_job():
    """앞 단계나 다른 작업의 설정이 뒤 단계의 누락을 가리지 않는다(회귀)."""
    auth = f"      - uses: 'aws-actions/configure-aws-credentials@{'a' * 40}'\n        with:\n          role-to-assume: ${{{{ env.R }}}}\n"
    mask = "          mask-aws-account-id: true\n"
    allowed = "    permissions:\n      id-token: write\n    steps:\n"
    job_a = "on: push\njobs:\n  a:\n" + allowed + auth + mask
    assert _missing_oidc_settings(job_a) == []
    assert _missing_oidc_settings(job_a + auth) == ["mask-aws-account-id: true"]
    assert _missing_oidc_settings(job_a + "  b:\n    steps:\n" + auth + mask) == ["id-token: write"]
    assert _missing_oidc_settings("permissions:\n  id-token: write\njobs:\n  a:\n    steps:\n" + auth + mask) == []


def _plan_sub_values(tf_text: str) -> list[str]:
    """ci_plan_trust의 sub 조건 values에 실제로 적힌 값(주석 제외)."""
    code = "\n".join(line.split("#", 1)[0] for line in tf_text.splitlines())
    m = re.search(r'variable\s*=\s*"token\.actions\.githubusercontent\.com:sub"\s*values\s*=\s*\[(.*?)\]', code, re.S)
    assert m, "sub 조건 values를 찾지 못함"
    return re.findall(r'"([^"]+)"', m.group(1))


def test_P9_plan_sub_values_ignore_comments():
    """주석에만 main 참조가 있으면 실패하고, values에 있으면 통과한다(회귀)."""
    real = 'variable = "token.actions.githubusercontent.com:sub"\n values = [\n "p:pull_request",\n "p:ref:refs/heads/main",\n ]'
    commented = 'variable = "token.actions.githubusercontent.com:sub"\n values = [\n "p:pull_request",\n # "p:ref:refs/heads/main",\n ]'
    assert any(v.endswith(":ref:refs/heads/main") for v in _plan_sub_values(real))
    assert not any(v.endswith(":ref:refs/heads/main") for v in _plan_sub_values(commented))


def test_P9_drift_workflow_meets_sta12_and_operations_contract():
    """drift.yml이 STA-12 및 operations.md 4절의 기준을 모두 충족한다."""
    assert DRIFT_YML.is_file(), "drift.yml 파일이 없음"
    # 주석에 적힌 문자열로 통과하지 않도록 주석을 뺀 본문만 검사함
    text = "\n".join(_strip_yaml_comment(line) for line in DRIFT_YML.read_text(encoding="utf-8").splitlines())
    assert re.search(r"plan -refresh-only -detailed-exitcode[^\n]*-lock-timeout=5m", text), "drift plan 명령에 필수 옵션 누락"

    required_snippets = [
        "schedule:",
        "workflow_dispatch:",
        "group: terraform-drift-envs-prod",
        "cancel-in-progress: false",
        "-refresh-only",
        "-detailed-exitcode",
        "-lock-timeout=5m",
        "-lockfile=readonly",
        'reporter/plan_summary.py" drift-status "',
        'reporter/plan_summary.py" drift "',
        '"${result}" = "clean"',
        "ref: main",
        '"${GITHUB_REF}" != "refs/heads/main"',
        "git rev-list --first-parent origin/main",
        "failure()",
        'reporter/plan_summary.py" redact',
        "<!-- terraform-drift-envs-prod -->",
    ]
    for snippet in required_snippets:
        assert snippet in text, f"drift.yml에 필수 요소 누락: {snippet}"

    # 요약기는 기준 커밋 checkout 전에 보존한 main 최신 버전을 씀
    assert text.index('cp scripts/plan_summary.py') < text.index('git checkout --quiet --detach'), "요약기 보존이 checkout보다 먼저여야 함"

    # drift 감지는 읽기 전용이어야 하며 apply를 호출하지 않음
    for line in text.splitlines():
        code = _strip_yaml_comment(line)
        assert "terraform" not in code or " apply" not in code, f"drift.yml에 terraform apply 호출 금지: {line}"

    # bootstrap/ci_plan_role.tf가 main 기준 OIDC 토큰(schedule·workflow_dispatch)을 허용하는지 확인
    role_text = CI_PLAN_ROLE_TF.read_text(encoding="utf-8")
    values = _plan_sub_values(role_text)
    assert any(v.endswith(":ref:refs/heads/main") for v in values), "ci_plan_role.tf sub values에 main 기준 조건 누락"
    assert all(v.endswith((":pull_request", ":ref:refs/heads/main")) for v in values), f"허용 밖 sub 값: {values}"
