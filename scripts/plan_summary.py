#!/usr/bin/env python3
"""PR plan CI용 plan 요약·로그 마스킹 도구 (STA-05).

공개 저장소라 Actions 로그·PR 코멘트는 누구나 볼 수 있다. plan 원문과
`terraform show -json` 결과에는 자원 ID·IP·sensitive 값이 평문으로 들어가므로
이 도구가 만든 요약만 밖으로 내보낸다.

  python3 scripts/plan_summary.py summary plan.json   # 마크다운 요약(값 없음, 주소·action·update 속성 이름만)
  python3 scripts/plan_summary.py redact < plan.log   # 오류 로그에서 계정 ID·자원 ID·IP 마스킹
  python3 scripts/plan_summary.py drift plan.json     # refresh-only plan의 resource_drift 요약(값 없음)
  python3 scripts/plan_summary.py drift-status plan.json  # 종료 코드 2인 refresh-only plan 판정(drift 또는 clean)

외부 패키지 없이 표준 라이브러리만 사용한다.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter

MASK = "<redacted>"
MAX_ADDRESSES = 50
MAX_ATTRIBUTES = 10

# scripts/check-sensitive.sh와 같은 기준의 식별자 패턴. 한쪽을 고치면 다른 쪽도 함께 고친다
# 두 기준이 같은지는 tests/static/test_sensitive_redact_parity.py가 검사한다(#194)
_REDACT_PATTERNS = [
    # 계정 ID가 들어간 ARN(ARN 전체)
    re.compile(r"arn:aws[a-z-]*:[a-z0-9-]+:[a-z0-9-]*:\d{12}:[^\s\"',)\]}]*"),
    # 공인 IP가 들어간 EC2 DNS
    re.compile(r"ec2-\d{1,3}-\d{1,3}-\d{1,3}-\d{1,3}\.[A-Za-z0-9.-]+"),
    # ELB DNS(…elb.amazonaws.com·…elb.<리전>.amazonaws.com), RDS·Aurora 엔드포인트(12자리 고유 문자열 포함), CloudFront 도메인
    re.compile(
        r"[A-Za-z0-9.-]+\.elb\.(?:[a-z0-9-]+\.)?amazonaws\.com|[a-z0-9-]+\.(?:cluster-(?:ro-)?)?[a-z0-9]{12}\.[a-z0-9-]+\.rds\.amazonaws\.com"
        r"|\bd[a-z0-9]{12,14}\.cloudfront\.net"
    ),
    # UUID(KMS 키 ID 등). 마지막 12자리가 숫자뿐이어도 통째로 가리도록 계정 ID 패턴보다 먼저 둠.
    # 앞뒤에 _가 붙어도 잡도록 \b 대신 영숫자 경계를 씀
    re.compile(r"(?<![0-9A-Za-z])[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?![0-9A-Za-z])"),
    # AWS 자원 ID
    re.compile(
        r"\b(?:vpc|subnet|sg|sgr|igw|eigw|rtb|rtbassoc|acl|aclassoc|eipalloc|eipassoc|pl|i|ami|vol|snap"
        r"|eni|nat|vpce|tgw|tgw-attach|pcx|dopt|lt|cgw|vgw|vpn|fl|fs|fsap|vpce-svc|ipam|ipam-pool)-[0-9a-f]{8,17}\b"
    ),
    # CloudFront 배포 ID·Route53 영역 ID
    re.compile(r"\b(?=[A-Z0-9]*\d)(?:E[0-9A-Z]{11,13}|Z[0-9A-Z]{10,21})\b"),
    # 액세스 키(check-sensitive.sh처럼 단어 경계 없이 잡음. 앞뒤에 _·영숫자가 붙어도 가림)
    re.compile(r"(?:AKIA|ASIA)[0-9A-Z]{16}"),
    # IAM 고유 ID(사용자·역할·그룹 등, 접두어 뒤 16~17자)
    re.compile(r"(?:AIDA|AROA|AIPA|ANPA|ANVA|AGPA|ASCA|APKA)[0-9A-Z]{16,17}"),
    # 계정 ID(12자리 숫자)
    re.compile(r"(?<!\d)\d{12}(?!\d)"),
    # IPv4 주소
    re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])"),
]


def _env_literals() -> list[str]:
    """환경 변수 PLAN_SUMMARY_REDACT(줄바꿈 구분)의 값. CI가 state 버킷 이름 등 secret을 넘김."""
    raw = os.environ.get("PLAN_SUMMARY_REDACT", "")
    # 너무 짧은 값은 일반 단어를 지울 수 있어 제외
    return sorted({v.strip() for v in raw.splitlines() if len(v.strip()) >= 4}, key=len, reverse=True)


def redact(text: str, literals: list[str] | None = None) -> str:
    """식별자·IP와 지정한 문자열(literals, 기본값은 PLAN_SUMMARY_REDACT)을 MASK로 바꾼 문자열을 돌려준다."""
    for literal in _env_literals() if literals is None else literals:
        text = text.replace(literal, MASK)
    for pattern in _REDACT_PATTERNS:
        text = pattern.sub(MASK, text)
    return text


def classify(actions: list[str]) -> str:
    """resource_changes[].change.actions를 하나의 분류로 바꾼다."""
    # removed 블록(Terraform 1.7+): 자원은 남기고 state에서만 뺌. 관리 대상에서 빠지므로 따로 표시
    if "forget" in actions:
        return "forget"
    if "delete" in actions and "create" in actions:
        return "replace"
    if actions == ["delete"]:
        return "delete"
    if actions == ["create"]:
        return "create"
    if actions == ["update"]:
        return "update"
    if actions == ["read"]:
        return "read"
    return "no-op"


def _has_unknown(value) -> bool:
    """after_unknown 값(중첩 dict·list 가능)에 true가 하나라도 있는지."""
    if isinstance(value, dict):
        return any(_has_unknown(v) for v in value.values())
    if isinstance(value, list):
        return any(_has_unknown(v) for v in value)
    return value is True


def changed_attributes(change: dict) -> list[str]:
    """update에서 바뀌는 최상위 속성 이름. 값이 아니라 provider 스키마의 속성 이름만 돌려준다."""
    before = change.get("before") or {}
    after = change.get("after") or {}
    unknown = change.get("after_unknown")
    unknown = unknown if isinstance(unknown, dict) else {}
    names = {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
    names |= {k for k, v in unknown.items() if _has_unknown(v)}
    return sorted(names)


def summarize(plan: dict, key: str = "resource_changes") -> dict:
    """plan JSON에서 값은 버리고 주소·action 분류·import 여부·update 속성 이름만 모은다.

    key가 "resource_drift"면 refresh-only plan이 기록한 원격 차이(drift)를 요약한다.
    """
    counts: Counter[str] = Counter()
    changed: list[tuple[str, str, list[str]]] = []
    imports = 0
    for rc in plan.get(key, []):
        change = rc.get("change", {})
        kind = classify(change.get("actions", []))
        if change.get("importing") is not None:
            imports += 1
        counts[kind] += 1
        if kind not in ("no-op", "read"):
            # 속성 이름은 update만 표시함. create·delete는 모든 속성이 바뀌어 의미가 없음
            attrs = changed_attributes(change) if kind == "update" else []
            changed.append((kind, rc.get("address", "?"), attrs))
    output_changes = sum(
        1 for oc in plan.get("output_changes", {}).values() if oc.get("actions") != ["no-op"]
    )
    return {
        "counts": counts,
        "changed": changed,
        "imports": imports,
        "output_changes": output_changes,
    }


def render(result: dict) -> str:
    counts = result["counts"]
    lines = [
        "| import | create | update | replace | delete | forget | output 변경 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
        "| {imp} | {c} | {u} | {r} | {d} | {f} | {o} |".format(
            imp=result["imports"],
            c=counts["create"],
            u=counts["update"],
            r=counts["replace"],
            d=counts["delete"],
            f=counts["forget"],
            o=result["output_changes"],
        ),
    ]
    changed = result["changed"]
    if changed:
        lines += ["", "변경 대상(값은 표시하지 않음):", ""]
        for kind, address, attrs in changed[:MAX_ADDRESSES]:
            shown = attrs[:MAX_ATTRIBUTES] + ([f"외 {len(attrs) - MAX_ATTRIBUTES}개"] if len(attrs) > MAX_ATTRIBUTES else [])
            suffix = f" ({redact(', '.join(shown))})" if attrs else ""
            lines.append(f"- `{kind}` {redact(address)}{suffix}")
        if len(changed) > MAX_ADDRESSES:
            lines.append(f"- 외 {len(changed) - MAX_ADDRESSES}건")
    if counts["replace"] or counts["delete"]:
        lines += ["", "⚠️ 교체·삭제가 있습니다. 보호 자원이면 apply하지 않습니다(안전 게이트 STA-07)."]
    if counts["forget"]:
        lines += ["", "⚠️ state에서 빼는(forget) 자원이 있습니다. 자원은 남지만 Terraform 관리에서 빠집니다."]
    return "\n".join(lines)


# CI plan 역할은 kms:Decrypt가 거부돼 이 Lambda의 환경 변수를 빈 값으로 읽는다(docs/guides/import-procedure.md 문제 해결 표)
_UNREADABLE_ENV = frozenset(
    f"module.obs.aws_lambda_function.{name}" for name in ("discord_notify", "health_check")
)


def _is_unreadable_env(rc: dict) -> bool:
    """권한 때문에 environment만 빈 값으로 읽힌 알려진 차이인지. 값이 읽혔거나 다른 속성도 바뀌면 False."""
    change = rc.get("change", {})
    if rc.get("address") not in _UNREADABLE_ENV or classify(change.get("actions", [])) != "update":
        return False
    after = (change.get("after") or {}).get("environment") or []
    return changed_attributes(change) == ["environment"] and not any((e or {}).get("variables") for e in after)


def _is_restorable_time(rc: dict) -> bool:
    """RDS가 5분 안팎마다 스스로 올리는 복원 가능 시각만 바뀌었는지. 값이 없어지거나 다른 속성도 바뀌면 False."""
    change = rc.get("change", {})
    if rc.get("address") != "module.database.aws_db_instance.main" or classify(change.get("actions", [])) != "update":
        return False
    after = (change.get("after") or {}).get("latest_restorable_time")
    return changed_attributes(change) == ["latest_restorable_time"] and bool(after)


def real_drift(plan: dict) -> list[dict]:
    """resource_drift에서 설정 변경이 아닌 알려진 차이를 뺀 목록."""
    return [rc for rc in plan.get("resource_drift", []) if not _is_unreadable_env(rc) and not _is_restorable_time(rc)]


def drift_status(plan: dict) -> str:
    """종료 코드 2인 refresh-only plan이 실제 drift인지("drift") 아닌지("clean") 판정한다.

    data source가 있거나 코드의 root output이 state에 없으면 자원이 같아도 종료 코드 2가 나온다.
    data source의 변화(관리 밖 SSM 파라미터 추가 등)는 resource_drift에 없고 output update나 조건 실패로만 나온다.
    """
    outputs_same = all(oc.get("actions") in (["no-op"], ["create"]) for oc in plan.get("output_changes", {}).values())
    failed = any(check.get("status") in ("fail", "error") for check in plan.get("checks", []))
    return "clean" if outputs_same and not failed and not real_drift(plan) else "drift"


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[1] == "summary":
        with open(argv[2], encoding="utf-8") as f:
            plan = json.load(f)
        print(render(summarize(plan)))
        return 0
    if len(argv) == 3 and argv[1] == "drift":
        with open(argv[2], encoding="utf-8") as f:
            plan = json.load(f)
        print(render(summarize({**plan, "resource_drift": real_drift(plan)}, key="resource_drift")))
        return 0
    if len(argv) == 3 and argv[1] == "drift-status":
        with open(argv[2], encoding="utf-8") as f:
            print(drift_status(json.load(f)))
        return 0
    if len(argv) == 2 and argv[1] == "redact":
        sys.stdout.write(redact(sys.stdin.read()))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
