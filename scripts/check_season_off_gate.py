#!/usr/bin/env python3
"""시즌 종료(off) 2단계 apply 사전 게이트 (SEA-03-01, Property 5).

시즌 종료 시 2단계 apply(season_capacity = off, ALB 삭제)를 실행하기 전에
1단계(api_origin = ec2 복귀)가 CloudFront에 완전히 반영됐는지 검증한다.
CloudFront 반영 완료(Deployed) 전에 ALB를 삭제하면 502 오류가 발생하므로
아래 규칙이 모두 충족될 때만 통과(exit 0)한다.

  O1 envs/prod/season.auto.tfvars의 api_origin이 ec2
  O2 api CloudFront 배포 상태가 Deployed (InProgress 등은 차단)
  O3 api CloudFront 배포의 활성 origin이 1개이며 EC2-A 도메인·포트(8080)와 일치

AWS 조회는 읽기 전용이며 출력에는 규칙과 사유만 쓰고 배포 ID·공인 호스트명은 쓰지 않는다(공개 저장소).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

try:
    from plan_summary import redact
except ImportError:  # pragma: no cover
    from scripts.plan_summary import redact

ROOT = Path(__file__).resolve().parents[1]
SEASON_TFVARS = ROOT / "envs" / "prod" / "season.auto.tfvars"

REGION = "ap-northeast-2"
PARAM_PREFIX = "/boaz/infra/"
PARAM_KEYS = ("CLOUDFRONT_DIST_ID", "EC2_A_DOMAIN", "EC2_A_PORT")


@dataclass(frozen=True)
class OffGateFacts:
    configured_api_origin: str
    distribution_status: str
    origin_domains: tuple[str, ...]
    origin_ports: tuple[int | None, ...]
    origin_protocols: tuple[str | None, ...]
    expected_ec2_domain: str
    expected_ec2_port: int


@dataclass(frozen=True)
class Violation:
    rule: str
    reason: str

    def render(self) -> str:
        return f"- `{self.rule}` {self.reason}"


class CollectError(Exception):
    """AWS 조회 실패나 입력 누락. 메시지에는 식별자를 넣지 않는다."""


Runner = Callable[[list[str]], dict]


def aws_cli(args: list[str]) -> dict:
    """AWS CLI를 읽기 전용 JSON 출력으로 실행한다."""
    cmd = ["aws", *args, "--region", os.environ.get("AWS_REGION", REGION), "--output", "json"]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=30)
    if proc.returncode != 0:
        detail = redact(proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else "")
        raise CollectError(f"`aws {args[0]} {args[1]}` 실패: {detail}")
    return json.loads(proc.stdout or "{}")


def read_configured_api_origin(tfvars_path: Path = SEASON_TFVARS) -> str:
    """envs/prod/season.auto.tfvars에서 현재 설정된 api_origin 값을 읽는다."""
    text = tfvars_path.read_text(encoding="utf-8")
    # 주석에 남은 예전 값을 읽지 않도록 주석을 지운다. 문자열 안의 #, //, /*는 주석이 아니므로 그대로 둔다
    text = re.sub(
        r'("(?:\\.|[^"\\\n])*")|(?:#|//)[^\n]*|/\*.*?\*/',
        lambda c: c.group(1) or " ",
        text,
        flags=re.DOTALL,
    )
    m = re.search(r'^\s*api_origin\s*=\s*"([^"]+)"', text, re.MULTILINE)
    if not m:
        raise CollectError("season.auto.tfvars에서 api_origin 값을 찾지 못함")
    return m.group(1)


def read_parameters(run: Runner) -> dict[str, str]:
    names = [PARAM_PREFIX + key for key in PARAM_KEYS]
    resp = run(["ssm", "get-parameters", "--names", *names])
    params = {p["Name"].removeprefix(PARAM_PREFIX): p for p in resp["Parameters"]}
    missing = [key for key in PARAM_KEYS if key not in params]
    if missing:
        raise CollectError(f"SSM 파라미터 없음: {', '.join(missing)}")
    if any(params[key].get("Type") != "String" for key in PARAM_KEYS):
        raise CollectError("SSM 파라미터가 String 유형이 아님(SecureString은 복호화하지 않음)")
    return {key: params[key]["Value"] for key in PARAM_KEYS}


def collect(run: Runner = aws_cli, tfvars_path: Path = SEASON_TFVARS) -> OffGateFacts:
    """읽기 전용 AWS 조회와 season.auto.tfvars에서 2단계 apply 가능 여부를 판정할 값을 수집한다."""
    configured_origin = read_configured_api_origin(tfvars_path)
    params = read_parameters(run)
    dist = run(["cloudfront", "get-distribution", "--id", params["CLOUDFRONT_DIST_ID"]])["Distribution"]
    status = dist.get("Status", "")
    items = dist.get("DistributionConfig", {}).get("Origins", {}).get("Items", [])

    domains = tuple(item.get("DomainName", "") for item in items)
    ports = tuple(
        item.get("CustomOriginConfig", {}).get("HTTPPort")
        for item in items
    )
    # HTTPPort는 http-only일 때만 실제 접속 포트임. https-only·match-viewer면 HTTPSPort로 붙어 EC2-A:8080 경로가 아님
    protocols = tuple(
        item.get("CustomOriginConfig", {}).get("OriginProtocolPolicy")
        for item in items
    )
    return OffGateFacts(
        configured_api_origin=configured_origin,
        distribution_status=status,
        origin_domains=domains,
        origin_ports=ports,
        origin_protocols=protocols,
        expected_ec2_domain=params["EC2_A_DOMAIN"],
        expected_ec2_port=int(params["EC2_A_PORT"]),
    )


def evaluate(facts: OffGateFacts) -> list[Violation]:
    """규칙 O1~O3을 판정해 위반 목록을 반환한다. 빈 목록이면 2단계(ALB 삭제) apply 가능."""
    violations: list[Violation] = []

    if facts.configured_api_origin != "ec2":
        violations.append(
            Violation(
                "O1",
                f"season.auto.tfvars의 api_origin이 ec2가 아님(현재 {facts.configured_api_origin}). "
                "1단계 apply로 origin을 먼저 EC2-A로 복귀함",
            )
        )

    if facts.distribution_status != "Deployed":
        violations.append(
            Violation(
                "O2",
                f"api CloudFront 배포가 아직 Deployed 상태가 아님(현재 {facts.distribution_status}). "
                "반영 완료 전에 ALB를 삭제하면 502 오류가 발생함",
            )
        )

    if len(facts.origin_domains) != 1:
        violations.append(
            Violation(
                "O3",
                f"api CloudFront origin 수가 1개가 아님(현재 {len(facts.origin_domains)}개). "
                "origin 구성을 확인하기 전에는 ALB를 삭제하지 않음",
            )
        )
    else:
        domain = facts.origin_domains[0]
        port = facts.origin_ports[0]
        protocol = facts.origin_protocols[0]
        if domain != facts.expected_ec2_domain or port != facts.expected_ec2_port or protocol != "http-only":
            violations.append(
                Violation(
                    "O3",
                    f"api CloudFront origin이 EC2-A:{facts.expected_ec2_port}와 일치하지 않음"
                    f"(현재 포트 {port}, 프로토콜 {protocol}, 기대 http-only). ALB를 가리키는 상태에서 삭제하면 502 오류가 발생함",
                )
            )

    return violations


def render(violations: list[Violation]) -> str:
    if not violations:
        return (
            "#### 시즌 종료(off) 2단계 게이트: ✅ 통과\n\n"
            "api CloudFront origin의 EC2-A 복귀와 Deployed 상태가 확인됨. 2단계(season_capacity = off) apply 진행 가능"
        )
    lines = ["#### 시즌 종료(off) 2단계 게이트: ❌ 차단", "", "2단계(ALB 삭제) apply로 진행하지 않음", ""]
    lines += [v.render() for v in violations]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    _ = argv
    try:
        facts = collect()
    except (CollectError, KeyError, OSError, TypeError, ValueError, subprocess.TimeoutExpired) as exc:
        reason = str(exc) if isinstance(exc, CollectError) else f"응답 형식 오류({type(exc).__name__})"
        print(f"#### 시즌 종료(off) 2단계 게이트: ❌ 조회 실패\n\n{redact(reason)}")
        return 2
    violations = evaluate(facts)
    print(render(violations))
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
