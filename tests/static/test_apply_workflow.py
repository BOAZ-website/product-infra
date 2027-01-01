"""승인 후 apply 워크플로 및 OIDC apply 역할 정적 검증 (STA-11).

- apply.yml이 production environment 승인을 거치는지 확인
- plan용 역할(AWS_PLAN_ROLE_ARN)과 분리된 AWS_APPLY_ROLE_ARN을 쓰는지 확인
- scripts/plan_gate.py 실행 뒤에만 저장된 plan 파일을 terraform apply 하는지 확인
- bootstrap/ci_apply_role.tf의 OIDC sub가 :environment:production 하나로 고정(와일드카드 없음)됐는지 확인
- kms:Decrypt·secretsmanager:GetSecretValue 명시 거부 확인
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from scripts.apply_targets import CD_GROUPS

ROOT = Path(__file__).resolve().parents[2]
APPLY_YML = ROOT / ".github" / "workflows" / "apply.yml"
CI_APPLY_ROLE_TF = ROOT / "bootstrap" / "ci_apply_role.tf"
CI_APPLY_WRITE_TF = ROOT / "bootstrap" / "ci_apply_write.tf"


def test_apply_workflow_requires_environment_approval_and_separate_role():
    """apply.yml은 production environment 승인과 분리된 apply OIDC 역할을 사용한다."""
    text = APPLY_YML.read_text(encoding="utf-8")
    assert re.search(r"environment:\s*production\b", text)
    assert "secrets.AWS_APPLY_ROLE_ARN" in text
    # 승인 대기 실행이 새 실행을 막거나, 적용 중인 실행이 취소되지 않도록 concurrency를 두지 않음
    assert "concurrency:" not in _code(text)
    assert re.search(r"id-token:\s*write", text)
    assert re.search(r"mask-aws-account-id:\s*true", text)
    assert "pull_request_target" not in text


def _code(text: str) -> str:
    """YAML 주석 줄을 뺀 본문(주석 속 문자열로 순서 검사가 통과하지 않게 함)."""
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


def test_apply_workflow_runs_plan_gate_before_saved_plan_apply():
    """apply 잡은 지문 비교와 plan_gate.py를 먼저 통과시킨 뒤 저장된 plan.bin만 apply한다."""
    code = _code(APPLY_YML.read_text(encoding="utf-8"))
    apply_job = code[code.index("\n  apply:"):]
    fp_pos = apply_job.find('"${now}" != "${APPROVED_FINGERPRINT}"')
    gate_pos = apply_job.find("python3 scripts/plan_gate.py")
    apply_pos = apply_job.find('apply -input=false -no-color -lock-timeout=5m "${work}/plan.bin"')
    assert -1 not in (fp_pos, gate_pos, apply_pos), "지문 비교·게이트·저장 plan 적용 중 누락"
    assert fp_pos < gate_pos < apply_pos, "지문 비교 → 게이트 → apply 순서여야 함"
    assert "-auto-approve" not in code, "저장 plan 없이 -auto-approve를 쓰지 않음"


def test_approval_waits_after_plan_summary():
    """승인 전 plan 잡이 요약·게이트·지문을 만들고, 승인(environment)은 apply 잡에만 있다."""
    code = _code(APPLY_YML.read_text(encoding="utf-8"))
    plan_job = code[code.index("\n  plan:"):code.index("\n  apply:")]
    apply_job = code[code.index("\n  apply:"):]
    assert "environment:" not in plan_job
    assert "secrets.AWS_PLAN_ROLE_ARN" in plan_job and "secrets.AWS_APPLY_ROLE_ARN" not in plan_job
    assert "plan_summary.py summary" in plan_job and "plan_gate.py" in plan_job
    assert "plan_fingerprint.py" in plan_job and "fingerprint:" in plan_job
    assert re.search(r"environment:\s*production\b", apply_job)
    assert "needs: [precheck, plan]" in apply_job


def test_apply_workflow_enforces_main_branch_group_and_freeze():
    """main만 허용, -target 그룹 하나, apply-group.sh 동결 그룹 판정, 동결 기간 승인 기록 필요."""
    code = _code(APPLY_YML.read_text(encoding="utf-8"))
    assert '"${GITHUB_REF}" != "refs/heads/main"' in code
    assert "refs/heads/dev" not in code
    script = (APPLY_YML.parents[2] / "scripts" / "apply-group.sh").read_text(encoding="utf-8")
    assert '"$(git branch --show-current)" == "main"' in script and "origin/dev" not in script
    assert "APPLY_GROUP_CHECK_ONLY=1 bash scripts/apply-group.sh" in code
    assert code.count('targets+=("-target=module.${g}")') == 2
    assert code.count('"${targets[@]}"') == 3, "plan 잡·apply 잡·사후 plan 모두 같은 대상"
    assert code.count("GROUPS_TO_APPLY: ${{ needs.plan.outputs.groups }}") == 1
    # 승인 대기 중 동결이 시작될 수 있어 precheck와 승인 뒤 apply 잡에서 모두 확인
    step = (
        "          FREEZE_PERIOD: ${{ vars.APPLY_FREEZE_PERIOD }}\n"
        "          FREEZE_APPROVAL: ${{ inputs.freeze_approval }}\n"
        "        run: bash scripts/check-apply-freeze.sh\n"
    )
    precheck, apply_job = code[: code.index("\n  plan:")], code[code.index("\n  apply:"):]
    assert step in precheck and step in apply_job
    assert apply_job.index(step) < apply_job.index("aws-actions/configure-aws-credentials")
    # init·재plan 중에 동결이 시작될 수 있어 게이트 뒤 apply 명령 직전에도 확인
    gate_pos = apply_job.index("python3 scripts/plan_gate.py")
    recheck = apply_job.index("bash scripts/check-apply-freeze.sh", gate_pos)
    assert recheck < apply_job.index('apply -input=false -no-color -lock-timeout=5m "${work}/plan.bin"')
    step_env = apply_job[apply_job.index("재plan · 지문 비교") : gate_pos]
    assert "FREEZE_PERIOD:" in step_env and "FREEZE_APPROVAL:" in step_env


@pytest.mark.parametrize(
    ("period", "approval", "today", "ok"),
    [
        ("none", "", "2026-11-30", True),
        ("", "", "2026-11-30", False),  # 변수 미설정
        ("2026-11-30", "", "2026-11-30", False),  # 형식 오류
        ("2026-11-30..2026-12-27", "", "2026-11-29", True),  # 시작 전날(precheck 통과)
        ("2026-11-30..2026-12-27", "", "2026-11-30", False),  # 승인 대기 중 동결 시작
        ("2026-11-30..2026-12-27", "", "2026-12-27", False),
        ("2026-11-30..2026-12-27", "", "2026-12-28", True),
        ("2026-11-30..2026-12-27", "123", "2026-12-01", True),  # 승인 기록 있음
        ("2026-11-30..2026-12-27", "승인함", "2026-12-01", False),
        ("2026-13-01..2026-13-31", "", "2026-12-01", False),  # 없는 월
        ("2026-02-01..2026-02-30", "", "2026-12-01", False),  # 없는 날짜
        ("2026-12-27..2026-11-30", "", "2026-12-01", False),  # 역순 범위
    ],
)
def test_freeze_check_script(period, approval, today, ok, tmp_path):
    """동결 기간에는 승인 기록 번호가 있어야만 통과한다(date를 가짜 명령으로 바꿔 실행)."""
    fake = tmp_path / "date"
    fake.write_text(f"#!/bin/sh\necho {today}\n", encoding="utf-8")
    fake.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        "FREEZE_PERIOD": period,
        "FREEZE_APPROVAL": approval,
        "GITHUB_STEP_SUMMARY": str(tmp_path / "summary.md"),
    }
    script = ROOT / "scripts" / "check-apply-freeze.sh"
    result = subprocess.run(["bash", str(script)], env=env, capture_output=True, text=True)
    assert (result.returncode == 0) is ok, result.stdout + result.stderr


def test_ci_apply_role_pins_production_environment_without_wildcard():
    """bootstrap/ci_apply_role.tf는 :environment:production 단일 sub만 허용하고 와일드카드를 금지한다."""
    text = CI_APPLY_ROLE_TF.read_text(encoding="utf-8")
    assert 'name                 = "role-terraform-apply-ci"' in text
    assert 'values   = ["${local.github_oidc_sub_prefix}:environment:production"]' in text
    assert "StringLike" not in text, "OIDC 신뢰 조건에 StringLike(와일드카드) 금지"
    assert '"kms:Decrypt"' in text
    assert '"secretsmanager:GetSecretValue"' in text


def test_apply_workflow_rejects_stale_revision_and_unconverged_post_plan():
    """승인 뒤 최신 커밋 재확인, 사후 plan 0 외 실패 처리, 실패 로그 마스킹 요약을 확인한다."""
    text = APPLY_YML.read_text(encoding="utf-8")
    code = _code(text)
    assert code.index("- name: 승인 시점 최신 커밋 확인") < code.index("- name: AWS 자격 증명(OIDC apply 전용 역할)")
    assert "적용 후에도 변경이 남음" in text and "exit 1 ;;" in text, "사후 plan 종료 코드 2 실패 처리 누락"
    assert apply_warns_after_post_plan(text), "적용 중 머지된 인프라 변경 경고 누락"
    assert text.count("if: failure() || cancelled()") == 2 and "plan_summary.py redact" in text, "실패 로그 마스킹 요약 누락"


def apply_warns_after_post_plan(text: str) -> bool:
    step = text.split("- name: 적용 중 머지된 인프라 변경 확인\n")[1].split("- name:")[0]
    return "if: always()" in step and text.find("사후 plan 점검 실패") < text.find(step)


def test_apply_role_can_plan_and_denies_data_plane_like_plan_role():
    """apply 역할은 plan을 위해 ReadOnlyAccess를 갖되, plan 역할과 같은 데이터 영역 거부를 둔다."""
    text = CI_APPLY_ROLE_TF.read_text(encoding="utf-8")
    assert "arn:aws:iam::aws:policy/ReadOnlyAccess" in text
    for action in ("kms:GenerateDataKey*", "logs:StartQuery", "ec2:GetConsoleOutput", "dynamodb:Scan"):
        assert f'"{action}"' in text, f"Deny 누락: {action}"
    assert "DenyObjectReadOutsideState" in text


def test_apply_group_check_only_mode_shares_frozen_rule(tmp_path):
    """apply.yml이 쓰는 check-only 모드가 동결 그룹을 막고 일반 그룹은 통과시킨다."""
    script = ROOT / "scripts" / "apply-group.sh"
    env = {**os.environ, "APPLY_GROUP_CHECK_ONLY": "1"}
    env.pop("ALLOW_FROZEN_GROUP", None)
    run = lambda g, **e: subprocess.run(["bash", str(script), g], env={**env, **e}, capture_output=True).returncode  # noqa: E731
    assert run("iam") == 0
    assert run("compute") == 3
    assert run("compute", ALLOW_FROZEN_GROUP="1") == 0
    assert run("unknown") == 2


WRITE_ACTIONS = {
    "Network": "ec2:ModifyVpcAttribute ec2:ModifySubnetAttribute ec2:CreateRoute ec2:ReplaceRoute "
    "ec2:ReplaceRouteTableAssociation ec2:CreateNetworkAclEntry ec2:ReplaceNetworkAclEntry ec2:DeleteNetworkAclEntry "
    "ec2:ReplaceNetworkAclAssociation ec2:AuthorizeSecurityGroupIngress ec2:AuthorizeSecurityGroupEgress "
    "ec2:ModifySecurityGroupRules",
    "Compute": "ec2:ModifyInstanceMetadataOptions ec2:ModifyInstanceCreditSpecification ec2:ModifyVolume "
    "ec2:StartInstances ec2:StopInstances ec2:AssociateAddress ec2:CreateTags ec2:DeleteTags",
    "TargetGroup": "elasticloadbalancing:ModifyTargetGroup elasticloadbalancing:ModifyTargetGroupAttributes "
    "elasticloadbalancing:RegisterTargets elasticloadbalancing:DeregisterTargets elasticloadbalancing:AddTags "
    "elasticloadbalancing:RemoveTags",
    "InfraParameters": "ssm:PutParameter ssm:AddTagsToResource ssm:RemoveTagsFromResource",
    "BucketEncryptionAndTags": "s3:PutEncryptionConfiguration s3:PutBucketTagging",
    "BucketPublicAccessBlock": "s3:PutBucketPublicAccessBlock",
    "BucketPolicy": "s3:PutBucketPolicy",
    "WafLogBucket": "s3:PutLifecycleConfiguration s3:PutBucketOwnershipControls",
    "CloudFront": "cloudfront:UpdateDistribution cloudfront:UpdateOriginAccessControl "
    "cloudfront:UpdateResponseHeadersPolicy cloudfront:UpdateFunction cloudfront:PublishFunction cloudfront:TagResource cloudfront:UntagResource",
    "DnsRecords": "route53:ChangeResourceRecordSets",
    "DnsZoneSettings": "route53:ChangeTagsForResource route53:UpdateHostedZoneComment",
    "Certificate": "acm:UpdateCertificateOptions acm:AddTagsToCertificate acm:RemoveTagsFromCertificate",
    "CodeDeploy": "codedeploy:UpdateDeploymentGroup codedeploy:TagResource codedeploy:UntagResource",
    "PassCodeDeployServiceRole": "iam:PassRole",
}


def _write_statements() -> dict[str, str]:
    code = _code(CI_APPLY_WRITE_TF.read_text(encoding="utf-8"))
    blocks = re.findall(r"^  statement \{\n(.*?)^  \}\n", code, re.S | re.M)
    assert len(blocks) == code.count("statement {")
    return {re.search(r'sid\s*=\s*"(\w+)"', b)[1]: b for b in blocks}


def test_apply_write_policy_allows_only_listed_actions():
    """문장별 허용 동작이 목록과 정확히 같아야 한다. IAM 쓰기·삭제·와일드카드가 늘면 실패한다."""
    actual = {
        sid: set(re.findall(r'"([^"]+)"', re.search(r"\bactions\s*=\s*\[(.*?)\]", block, re.S)[1]))
        for sid, block in _write_statements().items()
    }
    assert actual == {sid: set(actions.split()) for sid, actions in WRITE_ACTIONS.items()}


def test_apply_write_policy_limits_sensitive_resources():
    """전체 자원 허용이 없고, 지원서 버킷·DNS·PassRole 범위가 좁게 유지된다."""
    st = _write_statements()
    for sid, block in st.items():
        resources = re.search(r"\bresources\s*=\s*\[(.*?)\]", block, re.S)[1]
        assert '"*"' not in resources and ":::*" not in resources and "role/*" not in resources, sid
    assert 'if !contains(["boaz-recruitment", "boaz-prod-attendance", "aws-waf-logs-boaz-prod-api"], name)' in st["BucketPublicAccessBlock"]
    assert "boaz-recruitment" not in st["BucketPolicy"] + st["WafLogBucket"]
    assert "local." not in st["BucketPolicy"] + st["WafLogBucket"]
    values = [re.findall(r'"([^"]+)"', v) for v in re.findall(r"values\s*=\s*\[(.*?)\]", st["DnsRecords"])]
    # 배포를 추가하면 레코드 허용 목록도 함께 고쳐야 함
    dns = (ROOT / "modules" / "cdn" / "dns.tf").read_text(encoding="utf-8")
    hosts = re.findall(r"^    (\w+)\s*=\s*aws_cloudfront_distribution\.", dns, re.M)
    assert "static" in hosts
    assert values == [["CREATE", "UPSERT"], [f"{h}.bigdataboaz.com" for h in hosts], ["A"]]
    assert "response-headers-policy/*" in st["CloudFront"]
    pass_role = st["PassCodeDeployServiceRole"]
    assert re.findall(r"role/[^\"]+", pass_role) == ["role/role-prod-codedeploy"]
    assert re.findall(r'values\s*=\s*\["([^"]+)"\]', pass_role) == ["codedeploy.amazonaws.com"]


def test_apply_write_policy_covers_storage_buckets_except_state():
    """쓰기 정책의 버킷 목록이 envs/prod/storage.tf와 같다(새 버킷을 추가하면 함께 고쳐야 함)."""
    storage = (ROOT / "envs" / "prod" / "storage.tf").read_text(encoding="utf-8")
    managed = set(re.findall(r'\{ name = "([^"]+)"', storage)) | set(re.findall(r'waf_log_bucket_name\s*=\s*"([^"]+)"', storage))
    code = CI_APPLY_WRITE_TF.read_text(encoding="utf-8")
    block = code[code.index("apply_bucket_names"):]
    assert set(re.findall(r'"([^"]+)"', block[: block.index("]")])) == managed


def test_apply_workflow_excludes_admin_only_groups():
    """apply 역할에 쓰기 권한이 없는 iam·obs·database 그룹은 선택 항목에 없어야 한다."""
    options = re.search(r"options: \[(.*?)\]", APPLY_YML.read_text(encoding="utf-8"))[1].split(", ")
    assert tuple(options) == CD_GROUPS


def _run_step(name: str) -> str:
    """apply.yml에서 이름이 같은 첫 단계의 run 스크립트."""
    step = APPLY_YML.read_text(encoding="utf-8").split(f"- name: {name}\n")[1].split("\n      - name:")[0]
    return textwrap.dedent(step.split("run: |\n")[1].split("\n\n      #")[0])


def test_auto_start_only_for_infra_merge_and_when_enabled():
    """main에 인프라 코드가 머지될 때만, 저장소 변수를 켠 뒤에만 자동 시작하고, 바뀌는 것이 없으면 승인 요청이 없다."""
    code = _code(APPLY_YML.read_text(encoding="utf-8"))
    paths = re.search(r"  push:\n    branches: \[main\]\n    paths: \[(.*?)\]\n", code)[1]
    started = [p.removesuffix("/**") for p in re.findall(r'"([^"]+)"', paths)]
    compared = re.search(r'git diff --quiet "\$\{GITHUB_SHA\}" FETCH_HEAD -- (.*?); then', code)[1].split()
    assert started == compared == ["envs/prod", "modules", "scripts", ".github/workflows/apply.yml"]
    precheck, apply_job = code[: code.index("\n  plan:")], code[code.index("\n  apply:"):]
    assert "if: github.event_name == 'workflow_dispatch' || vars.APPLY_AUTO_START == 'true'" in precheck
    assert "if: needs.plan.outputs.groups != ''" in apply_job
    assert "always()" not in apply_job[: apply_job.index("steps:")]


@pytest.mark.parametrize(
    ("path", "ok"),
    [("docs/a.md", True), ("envs/prod/a.tf", False), ("modules/cdn/a.tf", False), ("scripts/plan_gate.py", False)],
)
def test_latest_commit_check_ignores_docs_only_merge(path, ok, tmp_path):
    """승인 대기 중 문서만 머지되면 통과하고, 인프라·게이트 코드가 머지되면 멈춘다."""
    git = lambda *a, cwd: subprocess.run(  # noqa: E731
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.hooksPath=/dev/null", *a],
        cwd=cwd, check=True, capture_output=True, text=True,
    ).stdout.strip()
    origin, clone = tmp_path / "origin", tmp_path / "clone"
    origin.mkdir()
    git("init", "-q", "-b", "main", cwd=origin)
    git("commit", "-q", "--allow-empty", "-m", "a", cwd=origin)
    git("clone", "-q", "--depth=1", origin.as_uri(), str(clone), cwd=tmp_path)
    sha = git("rev-parse", "HEAD", cwd=clone)
    (origin / path).parent.mkdir(parents=True, exist_ok=True)
    (origin / path).write_text("x", encoding="utf-8")
    git("add", "-A", cwd=origin)
    git("commit", "-q", "-m", "b", cwd=origin)
    result = subprocess.run(
        ["bash", "-e", "-c", _run_step("승인 시점 최신 커밋 확인")],
        cwd=clone, env={**os.environ, "GITHUB_SHA": sha}, capture_output=True, text=True,
    )
    assert (result.returncode == 0) is ok, result.stdout + result.stderr


FAKE_TERRAFORM = """#!/bin/sh
case "$*" in
  *" plan "*) echo LEAK; echo "$*" >> "$LOG"; case "$*" in *-detailed-exitcode*) exit "$POST_RC";; esac; for a; do case $a in -out=*) case "$*" in *-target=*) echo target;; *) echo full;; esac > "${a#-out=}";; esac; done ;;
  *" apply "*) echo LEAK; echo "$*" >> "$LOG" ;;
  *" show "*) for last; do :; done; cat "$PLANS/$(cat "$last").json" ;;
esac
"""


def _change(address, rtype="x", actions=("update",)):
    return {"address": address, "type": rtype, "mode": "managed", "change": {"actions": list(actions), "before": {}, "after": {}}}


@pytest.mark.parametrize(
    ("group", "full", "target", "rc", "out", "summary"),
    [
        ("", ["module.cdn.a.b", "module.network.a.b"], None, 0, "groups=network cdn", "승인 대상 plan: `network cdn`"),
        ("", [], None, 0, "", "승인 요청 없이 끝냄"),
        ("", ["module.cdn.a.b", "module.iam.a.b"], None, 1, "", "관리자 적용 필요"),
        ("cdn", None, ["module.cdn.a.b"], 0, "groups=cdn", "승인 대상 plan: `cdn`"),
        ("cdn", None, [], 0, "", "승인 요청 없이 끝냄"),
        ("cdn", None, ["module.cdn.a.b", "module.storage.a.b"], 1, "", ""),
    ],
    ids=["auto-two-groups", "auto-none", "auto-admin", "manual", "manual-none", "manual-other-group"],
)
def test_plan_step_picks_groups(group, full, target, rc, out, summary, tmp_path):
    """가짜 terraform으로 plan 단계를 실행해 대상 그룹, 승인 요청 여부, 중단을 확인한다."""
    fake = tmp_path / "terraform"
    fake.write_text(FAKE_TERRAFORM, encoding="utf-8")
    fake.chmod(0o755)
    for name, addresses in {"full": full or [], "target": full if target is None else target}.items():
        (tmp_path / f"{name}.json").write_text(json.dumps({"format_version": "1.2", "resource_changes": [_change(a) for a in addresses]}), encoding="utf-8")
    files = {k: tmp_path / k for k in ("out", "summary", "log")}
    for f in files.values():
        f.touch()
    (tmp_path / "tf").mkdir()
    env = {
        **os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}", "PLANS": str(tmp_path), "LOG": str(files["log"]),
        "RUNNER_TEMP": str(tmp_path), "TF_DIR": str(tmp_path / "tf"), "STATE_BUCKET": "b", "ACCOUNT_ID": "1", "GROUP": group,
        "REASON": "r", "LAST_APPLIED_SHA": "", "GITHUB_REPOSITORY": "o/r", "GITHUB_SHA": "a" * 40,
        "GITHUB_OUTPUT": str(files["out"]), "GITHUB_STEP_SUMMARY": str(files["summary"]),
    }
    result = subprocess.run(["bash", "-e", "-c", _run_step("plan · 요약 · 안전 게이트 · 지문")], cwd=ROOT, env=env, capture_output=True, text=True)
    assert result.returncode == rc, result.stdout + result.stderr
    output = files["out"].read_text(encoding="utf-8")
    assert output.splitlines()[:1] == ([out] if out else [])
    assert ("fingerprint=" in output) is bool(out)
    assert "LEAK" not in result.stdout + result.stderr + files["summary"].read_text(encoding="utf-8"), "plan 원문이 공개 로그에 나옴"
    assert not (tmp_path / "tfapply" / "plan.log").exists(), "성공한 plan 원문이 실패 로그 요약에 섞이지 않아야 함"
    assert summary in files["summary"].read_text(encoding="utf-8")
    plans = files["log"].read_text(encoding="utf-8").splitlines()
    assert ("-target=" not in plans[0]) is (group == ""), "자동 시작만 전체 plan으로 그룹을 정함"
    if out:
        assert re.findall(r"-target=module\.(\w+)", plans[-1]) == out.removeprefix("groups=").split()


@pytest.mark.parametrize(
    ("actions", "approved", "post_rc", "applied", "ok"),
    [("update", True, 0, True, True), ("update", False, 0, False, False), ("delete", True, 0, False, False), ("update", True, 2, True, False)],
    ids=["approved", "fingerprint-differs", "gate-blocks", "not-converged"],
)
def test_apply_step_applies_only_approved_plan(actions, approved, post_rc, applied, ok, tmp_path):
    """가짜 terraform으로 apply 단계를 실행해 승인한 plan만 적용하고, plan 원문이 로그에 나오지 않는지 확인한다."""
    fake = tmp_path / "terraform"
    fake.write_text(FAKE_TERRAFORM, encoding="utf-8")
    fake.chmod(0o755)
    plan, log, summary = (tmp_path / n for n in ("target.json", "log", "summary"))
    plan.write_text(json.dumps({"format_version": "1.2", "resource_changes": [_change("module.cdn.a.b", actions=(actions,))]}), encoding="utf-8")
    summary.touch()
    (tmp_path / "tf").mkdir()
    fingerprint = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "plan_fingerprint.py"), str(plan)], check=True, capture_output=True, text=True
    ).stdout.strip()
    env = {
        **os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}", "PLANS": str(tmp_path), "LOG": str(log), "POST_RC": str(post_rc),
        "RUNNER_TEMP": str(tmp_path), "TF_DIR": str(tmp_path / "tf"), "STATE_BUCKET": "b", "ACCOUNT_ID": "1", "GROUPS_TO_APPLY": "cdn",
        "APPROVED_FINGERPRINT": fingerprint if approved else "0", "FREEZE_PERIOD": "none", "FREEZE_APPROVAL": "",
        "GITHUB_SHA": "a" * 40, "GITHUB_STEP_SUMMARY": str(summary),
    }
    script = _run_step("재plan · 지문 비교 · 안전 게이트 · 저장 plan 적용")
    result = subprocess.run(["bash", "-e", "-c", script], cwd=ROOT, env=env, capture_output=True, text=True)
    assert (result.returncode == 0) is ok, result.stdout + result.stderr
    assert (" apply " in log.read_text(encoding="utf-8")) is applied
    assert "LEAK" not in result.stdout + result.stderr + summary.read_text(encoding="utf-8"), "plan 원문이 공개 로그에 나옴"


@pytest.mark.parametrize("job", [0, 1], ids=["plan", "apply"])
@pytest.mark.parametrize("grep_error", [False, True], ids=["no-match", "grep-error"])
def test_failure_log_summary_continues_after_log_without_match(job, grep_error, tmp_path):
    """실패 요약은 일치 줄이 없는 첫 로그를 넘어 다음 로그까지 처리하고, grep 오류(2)는 실패로 전파한다."""
    step = APPLY_YML.read_text(encoding="utf-8").split("- name: 실패 로그 마스킹 요약")[1 + job]
    script = textwrap.dedent(step.split("run: |\n")[1].split("\n      - name:")[0])
    work = tmp_path / "tfapply"
    work.mkdir()
    (work / "init.log").write_text("ok\n", encoding="utf-8")
    (work / "plan.log").write_text("Error: boom\n", encoding="utf-8")
    env = {**os.environ, "RUNNER_TEMP": str(tmp_path), "GITHUB_STEP_SUMMARY": str(tmp_path / "summary.md")}
    if grep_error:
        fake = tmp_path / "grep"
        fake.write_text("#!/bin/sh\nexit 2\n", encoding="utf-8")
        fake.chmod(0o755)
        env["PATH"] = f"{tmp_path}{os.pathsep}{env['PATH']}"
    result = subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=ROOT, env=env, capture_output=True, text=True)
    if grep_error:
        assert result.returncode != 0
    else:
        assert result.returncode == 0, result.stderr
        assert "Error: boom" in (tmp_path / "summary.md").read_text(encoding="utf-8")


def test_apply_role_deletes_only_state_lock_file():
    """apply 역할의 s3:DeleteObject는 잠금 파일에만 있고 state 본문에는 없다."""
    code = _code(CI_APPLY_ROLE_TF.read_text(encoding="utf-8"))
    blocks = [b for b in re.findall(r"^  statement \{\n(.*?)^  \}\n", code, re.S | re.M) if "s3:DeleteObject" in b]
    assert len(blocks) == 1
    resources = re.search(r"\bresources\s*=\s*\[(.*?)\]", blocks[0], re.S)[1]
    assert re.findall(r'"([^"]+)"', resources) == ["${aws_s3_bucket.state.arn}/${local.prod_state_key}.tflock"]


def test_apply_workflow_pins_same_actions_as_ci_and_one_hour_apply_session():
    """apply.yml의 액션 SHA·주석은 ci.yml과 같고, 역할 시간은 plan 1800초·apply 3600초다."""
    apply_yml = APPLY_YML.read_text(encoding="utf-8")
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    pattern = r"uses: (\S+@\S+ # \S+)"
    assert set(re.findall(pattern, apply_yml)) <= set(re.findall(pattern, ci))
    assert re.findall(r"role-duration-seconds: (\d+)", apply_yml) == ["1800", "3600"]


def test_apply_workflow_name_matches_plan_gate():
    """plan_gate.py가 workflow 이름으로 시즌 종료 예외를 막으므로 두 이름이 같아야 한다."""
    gate = (ROOT / "scripts" / "plan_gate.py").read_text(encoding="utf-8")
    name = re.search(r'^_APPLY_WORKFLOW = "(.+)"$', gate, re.M)
    assert name
    assert APPLY_YML.read_text(encoding="utf-8").startswith(f"name: {name.group(1)}\n")
