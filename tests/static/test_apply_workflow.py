"""승인 후 apply 워크플로 및 OIDC apply 역할 정적 검증 (STA-11).

- apply.yml이 production environment 승인을 거치는지 확인
- plan용 역할(AWS_PLAN_ROLE_ARN)과 분리된 AWS_APPLY_ROLE_ARN을 쓰는지 확인
- scripts/plan_gate.py 실행 뒤에만 저장된 plan 파일을 terraform apply 하는지 확인
- bootstrap/ci_apply_role.tf의 OIDC sub가 :environment:production 하나로 고정(와일드카드 없음)됐는지 확인
- kms:Decrypt·secretsmanager:GetSecretValue 명시 거부 확인
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APPLY_YML = ROOT / ".github" / "workflows" / "apply.yml"
CI_APPLY_ROLE_TF = ROOT / "bootstrap" / "ci_apply_role.tf"


def test_apply_workflow_requires_environment_approval_and_separate_role():
    """apply.yml은 production environment 승인과 분리된 apply OIDC 역할을 사용한다."""
    text = APPLY_YML.read_text(encoding="utf-8")
    assert re.search(r"environment:\s*production\b", text)
    assert "secrets.AWS_APPLY_ROLE_ARN" in text
    assert "secrets.AWS_PLAN_ROLE_ARN" not in text
    assert "group: terraform-plan-envs-prod" in text
    assert "cancel-in-progress: false" in text
    assert re.search(r"id-token:\s*write", text)
    assert re.search(r"mask-aws-account-id:\s*true", text)
    assert "pull_request_target" not in text


def test_apply_workflow_runs_plan_gate_before_saved_plan_apply():
    """apply.yml은 plan_gate.py를 먼저 통과시킨 뒤 저장된 plan.bin만 apply한다."""
    text = APPLY_YML.read_text(encoding="utf-8")
    gate_pos = text.find("scripts/plan_gate.py")
    apply_pos = text.find('apply -input=false -no-color -lock-timeout=5m "${work}/plan.bin"')
    assert gate_pos != -1, "plan_gate.py 호출 누락"
    assert apply_pos != -1, "저장된 plan.bin 적용 명령 누락"
    assert gate_pos < apply_pos, "plan_gate.py는 terraform apply보다 먼저 실행돼야 함"
    non_comment = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
    assert "-auto-approve" not in non_comment, "저장 plan 없이 -auto-approve를 쓰지 않음"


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
    assert '"${tip}" != "${GITHUB_SHA}"' in text, "승인 뒤 최신 커밋 재확인 누락"
    assert text.find("승인 시점 최신 커밋 확인") < text.find("AWS 자격 증명(OIDC apply 전용 역할)"), "최신 커밋 확인은 자격 증명 전에 있어야 함"
    assert "적용 후에도 변경이 남음" in text and "exit 1 ;;" in text, "사후 plan 종료 코드 2 실패 처리 누락"
    assert "if: failure()" in text and "plan_summary.py redact" in text, "실패 로그 마스킹 요약 누락"


def test_apply_role_can_plan_and_denies_data_plane_like_plan_role():
    """apply 역할은 plan을 위해 ReadOnlyAccess를 갖되, plan 역할과 같은 데이터 영역 거부를 둔다."""
    text = CI_APPLY_ROLE_TF.read_text(encoding="utf-8")
    assert "arn:aws:iam::aws:policy/ReadOnlyAccess" in text
    for action in ("kms:GenerateDataKey*", "logs:StartQuery", "ec2:GetConsoleOutput", "dynamodb:Scan"):
        assert f'"{action}"' in text, f"Deny 누락: {action}"
    assert "DenyObjectReadOutsideState" in text
