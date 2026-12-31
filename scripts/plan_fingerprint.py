#!/usr/bin/env python3
"""plan 변경 지문 (STA-11). 승인한 plan과 apply 직전 plan이 같은 변경인지 비교한다.

공개 저장소라 plan 파일을 Actions artifact로 넘기지 않는다. 대신 승인 전 plan 잡과 승인 뒤 apply 잡이 각각 plan을
만들고, 변경 내용(주소·action·before·after·unknown·import, output 변경)의 SHA-256이 같을 때만 apply한다.
값은 출력하지 않고 지문만 출력한다.

  python3 scripts/plan_fingerprint.py plan.json   # 64자리 16진수 한 줄
"""

from __future__ import annotations

import hashlib
import json
import sys


def fingerprint(plan: dict) -> str:
    changes = [
        [
            rc.get("address"),
            rc.get("change", {}).get("actions"),
            rc.get("change", {}).get("before"),
            rc.get("change", {}).get("after"),
            rc.get("change", {}).get("after_unknown"),
            rc.get("change", {}).get("importing"),
        ]
        for rc in plan.get("resource_changes", []) or []
        if rc.get("change", {}).get("actions") != ["no-op"] or rc.get("change", {}).get("importing")
    ]
    outputs = {
        name: [oc.get("actions"), oc.get("after")]
        for name, oc in (plan.get("output_changes", {}) or {}).items()
        if oc.get("actions") != ["no-op"]
    }
    canonical = json.dumps({"changes": sorted(changes, key=lambda c: str(c[0])), "outputs": outputs}, sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    with open(argv[1], encoding="utf-8") as f:
        print(fingerprint(json.load(f)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
