"""홈페이지·관리자 CloudFront Function 시험: 경로 재작성과 로그 대상."""

import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CODE = (ROOT / "modules/cdn/functions/www-spa-rewrite.js").read_text(encoding="utf-8")
ADMIN_CODE = (ROOT / "modules/cdn/functions/admin-spa-rewrite.js").read_text(encoding="utf-8")
HEALTH_CHECK = (ROOT / "modules/obs/lambda/health_check/handler.py").read_text(encoding="utf-8")
HEALTH_CHECK_UA = re.search(r'^USER_AGENT = "(.+)"$', HEALTH_CHECK, re.M).group(1)


def run(uri, ua, code=CODE):
    headers = {} if ua is None else {"user-agent": {"value": ua}}
    event = json.dumps({"request": {"uri": uri, "headers": headers}})
    script = (
        "const logs = []; console.log = (m) => logs.push(m);\n"
        f"{code}\n"
        f"const uri = handler({event}).uri;\n"
        "process.stdout.write(JSON.stringify([uri, logs]));"
    )
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@pytest.mark.parametrize(
    ("uri", "ua", "expected_uri", "expected_logs"),
    [
        ("/", "browser", "/index.html", []),
        ("/auth/callback", "browser", "/index.html", []),
        ("/assets/a.js", "browser", "/assets/a.js", ["dot assets /assets/a.js ua=browser"]),
        ("/.env", None, "/.env", ["dot other /.env ua=-"]),
        ("/a.sql", "x" * 300, "/a.sql", ["dot other /a.sql ua=" + "x" * 200]),
        ("/assets/a.js", HEALTH_CHECK_UA, "/assets/a.js", []),
        ("/a.sql", HEALTH_CHECK_UA + "-2", "/a.sql", [f"dot other /a.sql ua={HEALTH_CHECK_UA}-2"]),
    ],
)
def test_handler(uri, ua, expected_uri, expected_logs):
    assert run(uri, ua) == [expected_uri, expected_logs]


@pytest.mark.parametrize(
    ("uri", "expected_uri"),
    [("/", "/index.html"), ("/login", "/index.html"), ("/a.b/c", "/index.html"), ("/assets/a.js", "/assets/a.js")],
)
def test_admin_handler(uri, expected_uri):
    """관리자 함수는 www와 같은 규칙으로 경로를 바꾸고 로그를 남기지 않는다."""
    assert run(uri, "browser", ADMIN_CODE) == [expected_uri, []]
