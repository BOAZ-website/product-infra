"""배포 workflow 계약 검사 스크립트 (STA-10, Property 8).

backend·frontend·frontend_admin 배포 workflow가 참조하는 AWS 자원 이름·ARN이
Terraform 구성(또는 terraform output -json)과 일치하는지 비교한다.

- 비교 대상은 자원 이름·ARN으로 한정한다(배포 방식 변경과 충돌 방지, STA-10-01).
- backend cd.yml은 번들 버킷 참조(s3:// 업로드, --s3-location bucket=)를 전부 추출해 각각 비교함. 서로 다르면 값이 쉼표로 합쳐져 불일치로 보고됨.
- 배포 역할은 이름과 ARN의 계정 ID를 따로 비교함. 계정 ID는 공개 저장소에 적을 수 없어 Terraform 구성에는 없으므로
  --expected-account-id(또는 환경 변수 EXPECTED_ACCOUNT_ID)로 외부에서 받음. 지정하지 않으면 계정 ID 비교는 건너뜀(경고 출력).
- 공개 저장소 규칙에 따라 출력 시 scripts/plan_summary.py의 redact()로 민감 식별자를 마스킹한다.
- cdn(CloudFront 배포 ID) 항목은 CDN-02 완료 후 output과 연결한다.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

# `python3 scripts/check_deploy_contract.py` 직접 실행과 `from scripts import ...` 둘 다 지원함
try:
    import plan_summary
except ImportError:  # pragma: no cover
    from scripts import plan_summary

ROOT = Path(__file__).resolve().parents[1]
PROD_DIR = ROOT / "envs" / "prod"

# 현재 import 완료된 iam·storage·deploy 그룹 기준 배포 계약 키(자원 이름·ARN만 비교)
CONTRACT_KEYS = (
    "backend_codedeploy_app",
    "backend_codedeploy_group",
    "backend_bundle_bucket",
    "backend_deploy_role_name",
    "frontend_www_bucket",
    "frontend_deploy_role_name",
    "frontend_admin_bucket",
    "frontend_admin_deploy_role_name",
)

# backend cd.yml에서 직접 읽을 수 있는 키. frontend workflow는 버킷·역할을 secrets로 참조해 문자열 비교가 불가능함
BACKEND_CONTRACT_KEYS = CONTRACT_KEYS[:4]

# CDN-02 완료 뒤 추가되는 선택 계약 키(output/workflow 양쪽에 모두 있을 때 비교)
OPTIONAL_CONTRACT_KEYS = (
    "frontend_www_distribution_id",
    "frontend_admin_distribution_id",
    "backend_deploy_role_arn",
    "frontend_deploy_role_arn",
    "frontend_admin_deploy_role_arn",
)


@dataclass(frozen=True)
class ContractMismatch:
    key: str
    expected: str | None
    actual: str | None
    reason: str


def _extract_hcl_string(text: str, pattern: str, label: str) -> str:
    m = re.search(pattern, text)
    if not m:
        raise ValueError(f"Terraform 구성에서 {label} 값을 찾지 못함")
    return m.group(1)


def load_terraform_contract_from_code(prod_dir: Path = PROD_DIR) -> dict[str, str]:
    """envs/prod/{deploy,storage,iam}.tf에서 현재 배포 계약 자원 이름을 추출한다."""
    deploy_tf = (prod_dir / "deploy.tf").read_text(encoding="utf-8")
    storage_tf = (prod_dir / "storage.tf").read_text(encoding="utf-8")
    iam_tf = (prod_dir / "iam.tf").read_text(encoding="utf-8")

    return {
        "backend_codedeploy_app": _extract_hcl_string(
            deploy_tf, r'application\s*=\s*"([^"]+)"', "deploy.application"
        ),
        "backend_codedeploy_group": _extract_hcl_string(
            deploy_tf, r'deployment_group\s*=\s*"([^"]+)"', "deploy.deployment_group"
        ),
        "backend_bundle_bucket": _extract_hcl_string(
            storage_tf, r'bundle\s*=\s*\{\s*name\s*=\s*"([^"]+)"', "storage.bundle.name"
        ),
        "frontend_www_bucket": _extract_hcl_string(
            storage_tf, r'www\s*=\s*\{\s*name\s*=\s*"([^"]+)"', "storage.www.name"
        ),
        "frontend_admin_bucket": _extract_hcl_string(
            storage_tf, r'admin\s*=\s*\{\s*name\s*=\s*"([^"]+)"', "storage.admin.name"
        ),
        "backend_deploy_role_name": _extract_hcl_string(
            iam_tf, r'backend\s*=\s*"([^"]+)"', "iam.roles.backend"
        ),
        "frontend_deploy_role_name": _extract_hcl_string(
            iam_tf, r'frontend\s*=\s*"([^"]+)"', "iam.roles.frontend"
        ),
        "frontend_admin_deploy_role_name": _extract_hcl_string(
            iam_tf, r'frontend_admin\s*=\s*"([^"]+)"', "iam.roles.frontend_admin"
        ),
    }


def _join_unique(values: list[str]) -> str:
    """같은 값이면 그대로, 서로 다른 값이 섞여 있으면 쉼표로 합쳐 어떤 비교와도 일치하지 않게 한다."""
    return ",".join(sorted(set(values)))


def extract_backend_cd_contract(cd_yml_text: str) -> dict[str, str]:
    """backend/.github/workflows/cd.yml 본문에서 이름·ARN 참조 값만 추출한다.

    배포 방식(--deployment-config-name 등)은 비교 대상에서 제외한다(STA-10-01).
    """
    result: dict[str, str] = {}
    # 주석 줄과 줄 끝 주석(공백 뒤 #)을 지운 본문에서만 읽음. 주석 속 값이 실제 실행 값을 가리지 않게 함
    text = "\n".join(re.sub(r"(^|\s)#.*$", "", line) for line in cd_yml_text.splitlines())

    # 같은 인자가 여러 번 나오면 모두 읽고, 서로 다르면 쉼표로 합쳐 불일치로 드러냄
    apps = re.findall(r"--application-name\s+[\"']?([A-Za-z0-9._-]+)", text)
    if apps:
        result["backend_codedeploy_app"] = _join_unique(apps)
    groups = re.findall(r"--deployment-group-name\s+[\"']?([A-Za-z0-9._-]+)", text)
    if groups:
        result["backend_codedeploy_group"] = _join_unique(groups)
    # 번들 버킷 참조는 업로드(s3://)와 --s3-location bucket= 모두 읽음(따옴표로 감싼 인자 포함)
    buckets = re.findall(r"s3://([a-z0-9.-]+)/", text) + re.findall(
        r"--s3-location\s+[\"']?bucket=([a-z0-9.-]+)", text
    )
    if buckets:
        result["backend_bundle_bucket"] = _join_unique(buckets)
    # 역할 이름은 경로(role/ci/...)가 있어도 마지막 / 뒤 이름을 씀
    roles = re.findall(
        r"role-to-assume:\s*[\"']?(arn:aws:iam::([0-9]{12}):role/(?:[A-Za-z0-9+=,.@_-]+/)*([A-Za-z0-9+=,.@_-]+))", text
    )
    if roles:
        result["backend_deploy_role_arn"] = _join_unique([r[0] for r in roles])
        result["backend_deploy_account_id"] = _join_unique([r[1] for r in roles])
        result["backend_deploy_role_name"] = _join_unique([r[2] for r in roles])

    return result


def normalize_tf_outputs(raw_outputs: dict[str, object]) -> dict[str, str]:
    """`terraform output -json` 형식({"key": {"value": ...}}) 또는 평탄한 dict를 표준화한다."""
    normalized: dict[str, str] = {}
    for key, val in raw_outputs.items():
        if isinstance(val, dict) and "value" in val:
            val = val["value"]
        if isinstance(val, str):
            normalized[key] = val
    return normalized


def compare_contracts(
    terraform_values: dict[str, str],
    workflow_values: dict[str, str],
    required_keys: tuple[str, ...] = CONTRACT_KEYS,
) -> list[ContractMismatch]:
    """Terraform 기준 값과 workflow 참조 값을 비교해 불일치 목록을 반환한다."""
    mismatches: list[ContractMismatch] = []

    for key in required_keys:
        tf_val = terraform_values.get(key)
        wf_val = workflow_values.get(key)
        if tf_val is None:
            mismatches.append(ContractMismatch(key, None, wf_val, "Terraform 기준 값 누락"))
        elif wf_val is None:
            mismatches.append(ContractMismatch(key, tf_val, None, "workflow 참조 값 누락"))
        elif tf_val != wf_val:
            mismatches.append(ContractMismatch(key, tf_val, wf_val, "값 불일치"))

    # 선택 계약 키는 양쪽 중 하나라도 ARN/ID가 지정돼 비교 가능한 경우에만 검증
    for key in OPTIONAL_CONTRACT_KEYS:
        if key in terraform_values and key in workflow_values:
            if terraform_values[key] != workflow_values[key]:
                mismatches.append(
                    ContractMismatch(key, terraform_values[key], workflow_values[key], "선택 계약 값 불일치")
                )

    return mismatches


def render_report(mismatches: list[ContractMismatch]) -> str:
    """불일치 보고서를 공개 저장소 마스킹 규칙에 맞춰 문자열로 만든다."""
    if not mismatches:
        return "배포 workflow 계약 검사 통과: 불일치 0건"
    lines = [f"배포 workflow 계약 불일치 {len(mismatches)}건:"]
    for item in mismatches:
        exp = plan_summary.redact(str(item.expected)) if item.expected is not None else "<없음>"
        act = plan_summary.redact(str(item.actual)) if item.actual is not None else "<없음>"
        lines.append(f"- {item.key}: {item.reason} (terraform={exp}, workflow={act})")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Terraform 배포 workflow 계약 검사 (STA-10)")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--workflow-json", type=Path, help="workflow 참조 값 JSON 파일")
    source.add_argument(
        "--backend-cd-yml",
        type=Path,
        help="backend 저장소의 .github/workflows/cd.yml(실제 배포 workflow에서 계약 값을 추출해 비교)",
    )
    parser.add_argument(
        "--expected-account-id",
        default=os.environ.get("EXPECTED_ACCOUNT_ID") or None,
        help="배포 역할 ARN의 기대 계정 ID(12자리, 저장소에 적지 않고 CI secret 등으로 전달). 생략 시 계정 비교 건너뜀",
    )
    parser.add_argument(
        "--tf-output-json",
        type=Path,
        help="terraform output -json 파일(생략 시 envs/prod/*.tf에서 추출)",
    )
    args = parser.parse_args(argv)

    tf_values = (
        normalize_tf_outputs(json.loads(args.tf_output_json.read_text(encoding="utf-8")))
        if args.tf_output_json
        else load_terraform_contract_from_code()
    )
    if args.backend_cd_yml:
        wf_values = extract_backend_cd_contract(args.backend_cd_yml.read_text(encoding="utf-8"))
        keys = BACKEND_CONTRACT_KEYS
        if args.expected_account_id:
            tf_values = {**tf_values, "backend_deploy_account_id": args.expected_account_id}
            keys = (*keys, "backend_deploy_account_id")
        else:
            print("경고: --expected-account-id 미지정, 배포 역할 ARN의 계정 ID 비교를 건너뜀", file=sys.stderr)
        mismatches = compare_contracts(tf_values, wf_values, keys)
    else:
        wf_values = json.loads(args.workflow_json.read_text(encoding="utf-8"))
        mismatches = compare_contracts(tf_values, wf_values)
    print(render_report(mismatches))
    return 0 if not mismatches else 1


if __name__ == "__main__":
    sys.exit(main())
