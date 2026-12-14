"""check-sensitive.sh와 plan_summary.redact()의 식별자 기준이 같은지 검사 (#194). 표준 라이브러리 unittest만 사용.

  python3 -m unittest tests/static/test_sensitive_redact_parity.py -v

두 도구는 같은 식별자(계정 ID, 계정 ID가 든 ARN, 자원 ID, CloudFront·Route53 ID, 액세스 키, IAM 고유 ID,
ELB·RDS·CloudFront 엔드포인트, UUID(KMS 키 ID 등), 공인 IP, EC2 퍼블릭 DNS)를
다른 곳에서 막는다. check-sensitive.sh는 커밋·CI에서 파일을, redact()는 PR·이슈 댓글로 나가는 plan 요약·오류를 가린다.
한쪽만 고치면 커밋은 막혀도 댓글에는 공개되므로, 같은 표본을 두 도구에 넣어 판정이 같은지 본다.

의도된 차이(테스트에서 예외로 둠):
  - redact()는 사설 IP·0.0.0.0도 가림. 출력은 넓게 가려도 무방하고, 파일에는 사설 대역 표기(10.0.0.0/16 등)가 흔함
  - redact()는 개인 키·IAM 사용자명·키=값 비밀·서비스 토큰을 보지 않음. 입력이 값 없는 plan 요약과 오류 로그라 범위 밖
  - check-sensitive.sh는 docs/records/ 안의 계정 ID·자원 ID를 허용하고, redact()는 항상 가림
  - check-sensitive.sh는 Kiro 명세 설정(.config.kiro)의 UUID를 허용하고, redact()는 UUID를 항상 가림
  - 계정 ID 없는 S3 ARN·버킷명은 두 도구 모두 보지 않음. README에서 자원 이름은 공개 허용(버킷명은 CI가 PLAN_SUMMARY_REDACT로 따로 가림)

보장 범위: 자원 ID 접두어 목록 일치, 아래 표본(경계 길이 포함)의 판정 일치. 정규식 전체가 같다는 뜻은 아님

표본은 이 파일 자체가 check-sensitive.sh에 걸리지 않도록 실행할 때 조립한다.
"""

import importlib.util
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_CHECK = _ROOT / "scripts" / "check-sensitive.sh"
_spec = importlib.util.spec_from_file_location("plan_summary", _ROOT / "scripts" / "plan_summary.py")
plan_summary = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(plan_summary)

_HEX = "0fc2b553b2bbfaee0"
ACCOUNT = "1234567" + "89012"

# 두 도구가 모두 잡아야 하는 식별자. 새 식별자 범주를 한쪽에 추가하면 여기에도 표본을 추가한다
_KEY_BODY = "IOSFODNN7EXAMPLE"
IDENTIFIERS = {
    "계정 ID": "계정 " + ACCOUNT,
    "ARN": "arn:aws:iam::" + ACCOUNT + ":role/example",
    "공인 IP": "서버 " + ".".join(["203", "0", "113", "7"]),
    "EC2 퍼블릭 DNS": "ec2-3-34-" + "120-7.ap-northeast-2.compute.amazonaws.com",
    "액세스 키": "AKIA" + _KEY_BODY,
    "임시 액세스 키": "ASIA" + _KEY_BODY,
    "앞뒤에 _가 붙은 액세스 키": "x_" + "AKIA" + _KEY_BODY + "_y",
    "앞뒤에 영숫자가 붙은 임시 액세스 키": "a" + "ASIA" + _KEY_BODY + "9",
    "다른 파티션 ARN": "arn:aws-us-gov:iam::" + ACCOUNT + ":role/example",
    "Z2로 시작하는 Route53 ID": "영역 Z2" + "ABCDEFGHIJ3K",
    "IAM 사용자 고유 ID": "AIDA" + _KEY_BODY,
    "IAM 역할 고유 ID": "x_" + "AROA" + _KEY_BODY + "_y",
    "ELB DNS": "api-alb-1234567890.ap-northeast-2.elb" + ".amazonaws.com",
    "리전이 elb 뒤에 오는 ALB DNS": "my-alb-1234567890.elb.ap-northeast-2" + ".amazonaws.com",
    "리전이 elb 뒤에 오는 NLB DNS": "my-nlb-0123456789abcdef.elb.ap-northeast-2" + ".amazonaws.com",
    "Aurora 클러스터 엔드포인트": "boaz.cluster-abcdefgh" + "ijkl.ap-northeast-2.rds.amazonaws.com",
    "Aurora 읽기 엔드포인트": "boaz.cluster-ro-abcdefgh" + "ijkl.ap-northeast-2.rds.amazonaws.com",
    "21자 IAM 고유 ID": "AIDA" + "JQABLZS4A3QDU576Q",
    "RDS 엔드포인트": "boaz-db.abcdefgh" + "ijkl.ap-northeast-2.rds.amazonaws.com",
    "CloudFront 도메인": "d1abcdefgh" + "2345.cloudfront.net",
    "KMS 키 ID(UUID)": "키 1234abcd-12ab-34cd-56ef-" + ACCOUNT,
    "CloudFront ID": "배포 E" + "2ABCDEF3GHIJ",
    "Route53 ID": "영역 Z0" + "1234567ABCDEFGH",
}

# 두 도구가 모두 통과시켜야 하는 값(자원 ID 길이 경계 밖)
NEITHER = {
    "7자리 자원 ID": "vpc-" + _HEX[:7],
    "18자리 자원 ID": "vpc-" + _HEX + "a",
    "IAM 서비스 주체": "monitoring.rds.amazonaws.com",
}

# redact()만 가리는 값(의도된 차이)
REDACT_ONLY = {
    "사설 IP": "사설 대역 " + ".".join(["10", "0", "0", "0"]) + "/16",
    "0.0.0.0": "전체 허용 " + ".".join(["0"] * 4) + "/0",
}


def _resource_prefixes_in_check() -> set[str]:
    """check-sensitive.sh의 자원 ID 검사식에 든 접두어 목록."""
    text = _CHECK.read_text(encoding="utf-8")
    m = re.search(r"\\b\(([a-z|-]+)\)-\[0-9a-f\]\{8,17\}", text)
    assert m, "check-sensitive.sh에서 자원 ID 검사식을 찾지 못함(검사식 모양이 바뀌었으면 이 추출식도 함께 고침)"
    return set(m.group(1).split("|"))


def _resource_prefixes_in_redact() -> set[str]:
    """redact() 자원 ID 패턴에 든 접두어 목록."""
    for pattern in plan_summary._REDACT_PATTERNS:
        m = re.search(r"\(\?:([a-z|-]+)\)-\[0-9a-f\]\{8,17\}", pattern.pattern)
        if m:
            return set(m.group(1).split("|"))
    raise AssertionError("_REDACT_PATTERNS에서 자원 ID 패턴을 찾지 못함")


def _check_flags(content: str) -> bool:
    """content를 docs/records/ 밖 파일로 둔 임시 저장소에서 check-sensitive.sh가 실패하면 True."""
    tmp = tempfile.mkdtemp()
    try:
        # 커밋 훅 안에서 실행돼도 바깥 저장소를 건드리지 않도록 GIT_DIR 등을 빼고, 전역 설정·HOME을 격리
        env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE")}
        env.update(HOME=tmp, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        subprocess.run(["git", "init", "-q"], cwd=tmp, check=True, env=env)
        pathlib.Path(tmp, "sample.md").write_text(content + "\n", encoding="utf-8")
        subprocess.run(["git", "add", "sample.md"], cwd=tmp, check=True, env=env)
        rc = subprocess.run(["bash", str(_CHECK)], cwd=tmp, env=env, capture_output=True).returncode
        # 검사 실패는 1, 통과는 0. 그 밖의 값은 스크립트 오류라 판정하지 않고 테스트를 실패시킴
        assert rc in (0, 1), f"check-sensitive.sh 실행 오류(종료 코드 {rc})"
        return rc == 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _redact_masks(content: str) -> bool:
    return plan_summary.redact(content, literals=[]) != content


class ResourcePrefixParityTest(unittest.TestCase):
    def test_same_resource_id_prefixes(self):
        check, redact = _resource_prefixes_in_check(), _resource_prefixes_in_redact()
        self.assertEqual(
            check,
            redact,
            f"자원 ID 접두어가 다름. check-sensitive.sh에만: {sorted(check - redact)}, redact()에만: {sorted(redact - check)}",
        )


class IdentifierParityTest(unittest.TestCase):
    def test_resource_ids_caught_by_both(self):
        for prefix in sorted(_resource_prefixes_in_check()):
            for hex_part in (_HEX[:8], _HEX):  # 길이 경계 8자리·17자리
                sample = f"{prefix}-{hex_part}"
                with self.subTest(sample=sample):
                    self.assertTrue(_check_flags(sample), "check-sensitive.sh가 놓침")
                    self.assertTrue(_redact_masks(sample), "redact()가 놓침")

    def test_identifiers_caught_by_both(self):
        for name, sample in IDENTIFIERS.items():
            with self.subTest(name=name):
                self.assertTrue(_check_flags(sample), "check-sensitive.sh가 놓침")
                self.assertTrue(_redact_masks(sample), "redact()가 놓침")

    def test_outside_length_boundary_passed_by_both(self):
        for name, sample in NEITHER.items():
            with self.subTest(name=name):
                self.assertFalse(_check_flags(sample), "check-sensitive.sh가 잡음")
                self.assertFalse(_redact_masks(sample), "redact()가 가림")

    def test_identifiers_fully_masked(self):
        # 일부만 가려지면 나머지가 댓글에 남음. 앞뒤에 _가 붙어도 식별자 전체가 MASK 하나로 바뀌어야 함
        for name, raw in (
            ("액세스 키", "AKIA" + _KEY_BODY),
            ("임시 액세스 키", "ASIA" + _KEY_BODY),
            ("IAM 역할 고유 ID", "AROA" + _KEY_BODY),
            ("21자 IAM 고유 ID", "AIDA" + "JQABLZS4A3QDU576Q"),
            ("끝이 숫자 12자리인 KMS 키 ID", "1234abcd-12ab-34cd-56ef-" + ACCOUNT),
            ("끝에 영문이 섞인 KMS 키 ID", "1234abcd-12ab-34cd-56ef-" + "1234567890ab"),
        ):
            with self.subTest(name=name):
                self.assertEqual(plan_summary.redact("x_" + raw + "_y", literals=[]), "x_" + plan_summary.MASK + "_y")
                self.assertTrue(_check_flags("x_" + raw + "_y"), "check-sensitive.sh가 놓침")

    def test_intended_difference_redact_only(self):
        for name, sample in REDACT_ONLY.items():
            with self.subTest(name=name):
                self.assertFalse(_check_flags(sample), "check-sensitive.sh는 사설 IP·0.0.0.0을 통과시켜야 함")
                self.assertTrue(_redact_masks(sample), "redact()는 사설 IP·0.0.0.0도 가려야 함")


if __name__ == "__main__":
    unittest.main()
