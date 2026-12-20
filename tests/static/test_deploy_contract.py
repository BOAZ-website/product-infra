"""배포 workflow 계약 검사 테스트 (STA-10, Property 8).

- envs/prod/{deploy,storage,iam}.tf에서 추출한 기준 값이 예상 계약과 일치하는지 검증
- P8: 계약 값 하나라도 다르면 즉시 실패함을 모든 필수 키에 대해 검증
- 배포 방식(deployment-config-name) 변경은 계약 검사에 영향을 주지 않음을 검증
- 불일치 보고서에서 AWS 계정 ID·CloudFront 배포 ID가 마스킹됨을 검증
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import check_deploy_contract as contract

EXPECTED_PROD_CONTRACT = {
    "backend_codedeploy_app": "boaz-backend",
    "backend_codedeploy_group": "codedeploy-prod",
    "backend_bundle_bucket": "boaz-codedeploy-bucket",
    "backend_deploy_role_name": "role-prod-github-actions",
    "frontend_www_bucket": "boaz-prod-frontend",
    "frontend_deploy_role_name": "role-prod-github-actions-frontend",
    "frontend_admin_bucket": "boaz-prod-frontend-admin",
    "frontend_admin_deploy_role_name": "role-prod-github-actions-frontend-admin",
}


def test_P8_terraform_code_matches_deploy_contract():
    """envs/prod의 iam·storage·deploy 선언이 현재 배포 계약과 불일치 0건으로 일치한다."""
    tf_values = contract.load_terraform_contract_from_code()
    mismatches = contract.compare_contracts(tf_values, EXPECTED_PROD_CONTRACT)
    assert mismatches == []
    assert "불일치 0건" in contract.render_report(mismatches)


@pytest.mark.parametrize("mutated_key", contract.CONTRACT_KEYS)
def test_P8_any_single_contract_value_mismatch_fails(mutated_key: str):
    """Property 8: 배포 계약 값 중 하나라도 다르면 검사가 반드시 실패한다."""
    tf_values = contract.load_terraform_contract_from_code()
    broken_wf = dict(EXPECTED_PROD_CONTRACT)
    broken_wf[mutated_key] = broken_wf[mutated_key] + "-drifted"

    mismatches = contract.compare_contracts(tf_values, broken_wf)
    assert len(mismatches) == 1
    assert mismatches[0].key == mutated_key
    assert mismatches[0].reason == "값 불일치"


@pytest.mark.parametrize("missing_key", contract.CONTRACT_KEYS)
def test_P8_missing_workflow_value_fails(missing_key: str):
    """필수 계약 키가 workflow 측에서 누락되면 검사가 실패한다."""
    tf_values = contract.load_terraform_contract_from_code()
    incomplete_wf = {k: v for k, v in EXPECTED_PROD_CONTRACT.items() if k != missing_key}

    mismatches = contract.compare_contracts(tf_values, incomplete_wf)
    assert len(mismatches) == 1
    assert mismatches[0].key == missing_key
    assert "누락" in mismatches[0].reason


def test_P8_deployment_method_change_does_not_fail_contract():
    """배포 방식(OneAtATime ↔ AllAtOnce) 변경은 이름·ARN 계약 검사에 영향을 주지 않는다."""
    fake_acct = "1111" + "2222" + "3333"
    sample_one_at_a_time = f"""
      - name: AWS
        with:
          role-to-assume: arn:aws:iam::{fake_acct}:role/role-prod-github-actions
      - name: Upload
        run: aws s3 cp bundle.zip s3://boaz-codedeploy-bucket/bundle.zip
      - name: Deploy
        run: |
          aws deploy create-deployment \\
            --application-name boaz-backend \\
            --deployment-group-name codedeploy-prod \\
            --deployment-config-name CodeDeployDefault.OneAtATime
    """
    sample_all_at_once = sample_one_at_a_time.replace("OneAtATime", "AllAtOnce")

    tf_values = contract.load_terraform_contract_from_code()
    backend_keys = (
        "backend_codedeploy_app",
        "backend_codedeploy_group",
        "backend_bundle_bucket",
        "backend_deploy_role_name",
    )
    assert contract.compare_contracts(tf_values, contract.extract_backend_cd_contract(sample_one_at_a_time), backend_keys) == []
    assert contract.compare_contracts(tf_values, contract.extract_backend_cd_contract(sample_all_at_once), backend_keys) == []


def test_P8_optional_arn_and_cdn_mismatch_is_detected_and_redacted():
    """선택 계약(ARN·CloudFront 배포 ID) 불일치를 탐지하되 보고서에서 계정 ID와 배포 ID를 마스킹한다."""
    fake_acct = "1111" + "2222" + "3333"
    fake_dist_a = "E" + "1234567890ABC"
    fake_dist_b = "E" + "9876543210XYZ"
    tf_values = {
        **EXPECTED_PROD_CONTRACT,
        "backend_deploy_role_arn": f"arn:aws:iam::{fake_acct}:role/role-prod-github-actions",
        "frontend_www_distribution_id": fake_dist_a,
    }
    wf_values = {
        **EXPECTED_PROD_CONTRACT,
        "backend_deploy_role_arn": f"arn:aws:iam::{fake_acct}:role/role-prod-github-actions-wrong",
        "frontend_www_distribution_id": fake_dist_b,
    }

    mismatches = contract.compare_contracts(tf_values, wf_values)
    assert {m.key for m in mismatches} == {"backend_deploy_role_arn", "frontend_www_distribution_id"}

    report = contract.render_report(mismatches)
    assert fake_acct not in report
    assert fake_dist_a not in report
    assert fake_dist_b not in report


def test_P8_cli_exit_codes(tmp_path: Path, capsys):
    """CLI는 일치 시 0, 불일치 시 1을 반환한다."""
    ok_file = tmp_path / "wf_ok.json"
    ok_file.write_text(json.dumps(EXPECTED_PROD_CONTRACT), encoding="utf-8")
    assert contract.main(["--workflow-json", str(ok_file)]) == 0
    assert "불일치 0건" in capsys.readouterr().out

    bad = dict(EXPECTED_PROD_CONTRACT)
    bad["frontend_www_bucket"] = "wrong-bucket"
    bad_file = tmp_path / "wf_bad.json"
    bad_file.write_text(json.dumps(bad), encoding="utf-8")
    assert contract.main(["--workflow-json", str(bad_file)]) == 1
    assert "frontend_www_bucket" in capsys.readouterr().out


FAKE_ACCT = "0" * 12


def _backend_cd_yml(
    values: dict[str, str],
    *,
    s3_location_bucket: str | None = None,
    account_id: str = FAKE_ACCT,
) -> str:
    """backend cd.yml과 같은 형태의 본문(계정 ID는 가짜 값). 업로드·--s3-location 버킷은 따로 바꿀 수 있다."""
    s3_location_bucket = s3_location_bucket or values["backend_bundle_bucket"]
    return (
        "      - uses: aws-actions/configure-aws-credentials@v4\n"
        "        with:\n"
        f"          role-to-assume: arn:aws:iam::{account_id}:role/{values['backend_deploy_role_name']}\n"
        f"      - run: aws s3 cp bundle.zip s3://{values['backend_bundle_bucket']}/deploy-bundle-x.zip\n"
        "      - run: |\n"
        "          aws deploy create-deployment \\\n"
        f"            --application-name {values['backend_codedeploy_app']} \\\n"
        f"            --deployment-group-name {values['backend_codedeploy_group']} \\\n"
        "            --deployment-config-name CodeDeployDefault.AllAtOnce \\\n"
        f"            --s3-location bucket={s3_location_bucket},key=deploy-bundle-x.zip,bundleType=zip\n"
    )


def _run_cli(cd_yml: Path, account_id: str | None = None) -> int:
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[2]
    # 직접 경로 실행(python3 scripts/...)이 ImportError 없이 동작하는지도 함께 확인함
    return subprocess.run(
        [sys.executable, str(root / "scripts" / "check_deploy_contract.py"), "--backend-cd-yml", str(cd_yml)]
        + (["--expected-account-id", account_id] if account_id else []),
        capture_output=True,
        text=True,
        cwd=root,
    ).returncode


def test_P8_cli_reads_backend_cd_yml_and_passes_when_matching(tmp_path):
    cd_yml = tmp_path / "cd.yml"
    cd_yml.write_text(_backend_cd_yml(contract.load_terraform_contract_from_code()), encoding="utf-8")
    assert _run_cli(cd_yml) == 0


@pytest.mark.parametrize("key", contract.BACKEND_CONTRACT_KEYS)
def test_P8_cli_fails_when_real_workflow_reference_changes(tmp_path, key):
    """P8: backend workflow 쪽 참조 값이 하나라도 바뀌면 CLI가 실패한다(dictionary가 아니라 workflow 본문 기준)."""
    values = {**contract.load_terraform_contract_from_code(), key: "changed-in-app-repo"}
    cd_yml = tmp_path / "cd.yml"
    cd_yml.write_text(_backend_cd_yml(values), encoding="utf-8")
    assert _run_cli(cd_yml) == 1


def test_P8_cli_fails_when_only_s3_location_bucket_differs(tmp_path):
    """업로드 버킷은 맞고 --s3-location 버킷만 다르면 실패한다."""
    cd_yml = tmp_path / "cd.yml"
    cd_yml.write_text(
        _backend_cd_yml(contract.load_terraform_contract_from_code(), s3_location_bucket="other-bucket"),
        encoding="utf-8",
    )
    assert _run_cli(cd_yml) == 1


def test_P8_cli_fails_when_only_upload_bucket_differs(tmp_path):
    """--s3-location 버킷은 맞고 업로드(s3://) 버킷만 다르면 실패한다."""
    values = contract.load_terraform_contract_from_code()
    text = _backend_cd_yml(values).replace(f"s3://{values['backend_bundle_bucket']}/", "s3://other-bucket/")
    cd_yml = tmp_path / "cd.yml"
    cd_yml.write_text(text, encoding="utf-8")
    assert _run_cli(cd_yml) == 1


def test_P8_extract_reports_all_distinct_buckets():
    values = contract.load_terraform_contract_from_code()
    got = contract.extract_backend_cd_contract(_backend_cd_yml(values, s3_location_bucket="other-bucket"))
    assert got["backend_bundle_bucket"] == f"{values['backend_bundle_bucket']},other-bucket"


def test_P8_cli_checks_role_arn_account(tmp_path):
    """기대 계정 ID와 ARN의 계정 ID가 같으면 통과, 다르면 실패한다."""
    values = contract.load_terraform_contract_from_code()
    cd_yml = tmp_path / "cd.yml"
    cd_yml.write_text(_backend_cd_yml(values), encoding="utf-8")
    assert _run_cli(cd_yml, account_id=FAKE_ACCT) == 0
    assert _run_cli(cd_yml, account_id="1" * 12) == 1

    cd_yml.write_text(_backend_cd_yml(values, account_id="9" * 12), encoding="utf-8")
    assert _run_cli(cd_yml, account_id=FAKE_ACCT) == 1


# --- CodeRabbit 지적(2026-12-20): 주석 값, 따옴표 인자, 경로 있는 역할 ARN ---


def test_P8_comment_value_does_not_hide_real_app_name(tmp_path):
    values = contract.load_terraform_contract_from_code()
    body = "      # --application-name " + values["backend_codedeploy_app"] + "\n" + _backend_cd_yml(
        {**values, "backend_codedeploy_app": "other-app"}
    )
    cd = tmp_path / "cd.yml"
    cd.write_text(body)
    assert _run_cli(cd) == 1


def test_P8_trailing_comment_value_does_not_hide_real_group(tmp_path):
    values = contract.load_terraform_contract_from_code()
    body = _backend_cd_yml({**values, "backend_codedeploy_group": "other-group"}).replace(
        "--deployment-group-name other-group \\",
        "--deployment-group-name other-group \\ # --deployment-group-name " + values["backend_codedeploy_group"],
    )
    cd = tmp_path / "cd.yml"
    cd.write_text(body)
    assert contract.extract_backend_cd_contract(body)["backend_codedeploy_group"] == "other-group"
    assert _run_cli(cd) == 1


@pytest.mark.parametrize("quote", ['"', "'"])
def test_P8_quoted_s3_location_bucket_mismatch_fails(tmp_path, quote):
    values = contract.load_terraform_contract_from_code()
    body = _backend_cd_yml(values).replace(
        f"--s3-location bucket={values['backend_bundle_bucket']},key=deploy-bundle-x.zip,bundleType=zip",
        f"--s3-location {quote}bucket=other-bucket,key=deploy-bundle-x.zip,bundleType=zip{quote}",
    )
    cd = tmp_path / "cd.yml"
    cd.write_text(body)
    assert "other-bucket" in contract.extract_backend_cd_contract(body)["backend_bundle_bucket"]
    assert _run_cli(cd) == 1


def test_P8_role_arn_with_path_uses_last_segment():
    values = contract.load_terraform_contract_from_code()
    body = _backend_cd_yml(values).replace(":role/", ":role/ci/")
    assert contract.extract_backend_cd_contract(body)["backend_deploy_role_name"] == values["backend_deploy_role_name"]
