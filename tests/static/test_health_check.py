"""api 헬스체크 Lambda 단위 테스트(OBS-01-08). AWS·네트워크 없이 돈다."""

import http.client
import importlib.util
import io
import pathlib
import re
import urllib.error

import pytest

_PATH = pathlib.Path(__file__).resolve().parents[2] / "modules/obs/lambda/health_check/handler.py"
_spec = importlib.util.spec_from_file_location("health_check_handler", _PATH)
handler = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(handler)

URL = "https://api.example.invalid/actuator/health"


class FakeResponse:
    def __init__(self, status, body):
        self.status = status
        self._body = body

    def read(self, limit):
        return self._body[:limit]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _opener(result):
    """정해진 응답을 돌려주거나 예외를 던지는 가짜 urlopen. 받은 요청을 기록함."""
    calls = []

    def opener(request, timeout):
        calls.append((request, timeout))
        if isinstance(result, BaseException):
            raise result
        return result

    opener.calls = calls
    return opener


# --- 판정 ---


def test_up_is_healthy():
    assert handler.check(URL, opener=_opener(FakeResponse(200, b'{"status":"UP"}'))) == (True, "UP")


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        (b'{"status":"DOWN"}', "status DOWN"),
        (b'{"status":"OUT_OF_SERVICE"}', "status OUT_OF_SERVICE"),
        (b"{}", "status None"),
        (b"[]", "status None"),
        (b"<html>error</html>", "응답이 JSON이 아님"),
    ],
)
def test_non_up_body_is_unhealthy(body, reason):
    assert handler.check(URL, opener=_opener(FakeResponse(200, body))) == (False, reason)


def test_non_200_success_status_is_unhealthy():
    assert handler.check(URL, opener=_opener(FakeResponse(204, b""))) == (False, "HTTP 204")


@pytest.mark.parametrize("code", [403, 404, 500, 502, 503, 504])
def test_http_error_is_unhealthy(code):
    error = urllib.error.HTTPError(URL, code, "error", {}, io.BytesIO(b""))
    assert handler.check(URL, opener=_opener(error)) == (False, f"HTTP {code}")


@pytest.mark.parametrize(
    "error",
    [
        urllib.error.URLError("down"),
        TimeoutError(),
        ConnectionResetError(),
        http.client.RemoteDisconnected("closed"),
        http.client.BadStatusLine("x"),
    ],
)
def test_connection_error_is_unhealthy_without_raising(error):
    healthy, reason = handler.check(URL, opener=_opener(error))
    assert healthy is False
    assert reason.startswith("연결 실패: ")


def test_request_has_user_agent_and_timeout():
    # WAF 관리형 규칙(NoUserAgent)이 User-Agent 없는 요청을 막음
    opener = _opener(FakeResponse(200, b'{"status":"UP"}'))
    handler.check(URL, opener=opener)
    request, timeout = opener.calls[0]
    assert request.get_header("User-agent") == handler.USER_AGENT
    assert request.get_method() == "GET"
    assert timeout == handler.HTTP_TIMEOUT_SECONDS


# --- 홈페이지(#271) ---

WWW = "https://www.example.invalid"
HTML = b'<link href="/assets/a.css"><link href="/assets/icon.webp"><script src="/assets/a.js"></script>'
PAGE = (200, "text/html", HTML)
WWW_OK = {
    "/": PAGE,
    "/apply": PAGE,
    "/assets/a.css": (200, "text/css", b""),
    "/assets/a.js": (200, "text/javascript", b""),
}


def _site(routes=None, moved=None):
    """경로별 응답을 돌려주는 가짜 urlopen. 200이 아닌 4xx·5xx는 실제 urlopen처럼 HTTPError를 던짐."""
    routes, moved = {**WWW_OK, **(routes or {})}, moved or {}
    calls = []

    def opener(request, timeout):
        path = request.full_url.removeprefix(WWW)
        calls.append((request.get_method(), path, request.get_header("User-agent"), timeout))
        result = routes[path]
        if isinstance(result, BaseException):
            raise result
        status, content_type, body = result
        if status >= 400:
            raise urllib.error.HTTPError(request.full_url, status, "error", {}, io.BytesIO(b""))
        response = FakeResponse(status, body)
        response.headers = {"Content-Type": content_type}
        response.url = WWW + moved.get(path, path)
        return response

    opener.calls = calls
    return opener


def test_www_ok_checks_pages_and_each_asset_once():
    opener = _site()
    assert handler.check_www(WWW, opener=opener) == (True, "OK")
    ua, limit = handler.USER_AGENT, handler.HTTP_TIMEOUT_SECONDS
    assert opener.calls == [
        ("GET", "/", ua, limit),
        ("GET", "/apply", ua, limit),
        ("HEAD", "/assets/a.css", ua, limit),
        ("HEAD", "/assets/a.js", ua, limit),
    ]


@pytest.mark.parametrize(
    ("path", "response", "reason"),
    [
        ("/", (403, "text/html", b""), "/ HTTP 403"),
        ("/", (503, "text/html", b""), "/ HTTP 503"),
        ("/", (204, "text/html", b""), "/ HTTP 204"),
        ("/", (200, "application/xml", HTML), "/ Content-Type application/xml"),
        ("/", (200, None, HTML), "/ Content-Type 없음"),
        ("/", (200, "text/html", b""), "/ HTML에 /assets/ JS 참조가 없음"),
        ("/", (200, "text/html", b'<link href="/assets/a.css">'), "/ HTML에 /assets/ JS 참조가 없음"),
        ("/apply", (403, "application/xml", b""), "/apply HTTP 403"),
        ("/assets/a.js", (403, "application/xml", b""), "/assets/a.js HTTP 403"),
        ("/assets/a.js", (200, "text/html; charset=utf-8", b""), "/assets/a.js Content-Type text/html; charset=utf-8"),
        ("/assets/a.css", (404, "application/xml", b""), "/assets/a.css HTTP 404"),
        ("/", urllib.error.URLError("down"), "/ 연결 실패: URLError"),
        ("/apply", TimeoutError(), "/apply 연결 실패: TimeoutError"),
        ("/assets/a.js", http.client.BadStatusLine("x"), "/assets/a.js 연결 실패: BadStatusLine"),
    ],
)
def test_www_failure_reason(path, response, reason):
    assert handler.check_www(WWW, opener=_site(routes={path: response})) == (False, reason)


def test_www_redirect_is_failure():
    # 지원 화면이 첫 화면으로 넘어가면 200 HTML이어도 지원할 수 없음
    healthy, reason = handler.check_www(WWW, opener=_site(moved={"/apply": "/"}))
    assert (healthy, reason) == (False, f"/apply 다른 주소로 이동함: {WWW}/")


def test_www_non_ascii_asset_name_is_encoded():
    html = '<script src="/assets/가.js"></script>'.encode()
    page = (200, "text/html", html)
    routes = {"/": page, "/apply": page, "/assets/%EA%B0%80.js": (200, "text/javascript", b"")}
    assert handler.check_www(WWW, opener=_site(routes=routes)) == (True, "OK")


# --- 지표 ---


class FakeCloudWatch:
    def __init__(self):
        self.calls = []

    def put_metric_data(self, **kwargs):
        self.calls.append(kwargs)


@pytest.mark.parametrize(("healthy", "value"), [(True, 1), (False, 0)])
def test_put_metric_value(monkeypatch, healthy, value):
    monkeypatch.setenv("METRIC_NAMESPACE", "BOAZ/HealthCheck")
    client = FakeCloudWatch()
    handler.put_metric("ApiHealthy", healthy, client=client)
    assert client.calls == [
        {"Namespace": "BOAZ/HealthCheck", "MetricData": [{"MetricName": "ApiHealthy", "Value": value, "Unit": "Count"}]}
    ]


def _set_env(monkeypatch):
    monkeypatch.setenv("HEALTH_CHECK_URL", URL)
    monkeypatch.setenv("METRIC_NAME", "ApiHealthy")
    monkeypatch.setenv("WWW_BASE_URL", WWW)
    monkeypatch.setenv("WWW_METRIC_NAME", "WwwHealthy")


def test_handler_records_unhealthy_without_raising(monkeypatch):
    _set_env(monkeypatch)
    recorded = []
    monkeypatch.setattr(handler, "check", lambda url: (False, "HTTP 502"))
    monkeypatch.setattr(handler, "check_www", lambda url: (True, "OK"))
    monkeypatch.setattr(handler, "put_metric", lambda name, healthy: recorded.append((name, healthy)))
    result = handler.lambda_handler({}, None)
    assert (result["healthy"], result["reason"]) == (False, "HTTP 502")
    assert recorded == [("ApiHealthy", False), ("WwwHealthy", True)]


def test_api_metric_is_recorded_before_www_check(monkeypatch):
    # 홈페이지 점검에서 예외가 나도 api 지표는 이미 남아 있어야 함
    _set_env(monkeypatch)
    recorded = []
    monkeypatch.setattr(handler, "check", lambda url: (True, "UP"))
    monkeypatch.setattr(handler, "put_metric", lambda name, healthy: recorded.append((name, healthy)))

    def fail(url):
        raise RuntimeError("홈페이지 점검 오류")

    monkeypatch.setattr(handler, "check_www", fail)
    with pytest.raises(RuntimeError):
        handler.lambda_handler({}, None)
    assert recorded == [("ApiHealthy", True)]


def test_metric_failure_raises(monkeypatch):
    # 지표를 남기지 못하면 예외. 경보는 비어 있는 지표도 실패로 봄
    _set_env(monkeypatch)
    monkeypatch.setattr(handler, "check", lambda url: (True, "UP"))

    def fail(name, healthy):
        raise RuntimeError("PutMetricData 실패")

    monkeypatch.setattr(handler, "put_metric", fail)
    with pytest.raises(RuntimeError):
        handler.lambda_handler({}, None)


# --- Terraform과 맞추기 ---


def test_names_and_timeout_match_terraform():
    tf = (_PATH.parents[2] / "health_check.tf").read_text(encoding="utf-8")
    assert re.search(r'health_check_namespace\s*=\s*"BOAZ/HealthCheck"', tf)
    assert re.search(r'health_check_metric_name\s*=\s*"ApiHealthy"', tf)
    assert re.search(r'www_health_metric_name\s*=\s*"WwwHealthy"', tf)
    for name in re.findall(r'os\.environ\["(\w+)"\]', _PATH.read_text(encoding="utf-8")):
        assert re.search(rf"^\s*{name}\s*=", tf, re.M), f"환경 변수 {name}이 health_check.tf에 없음"
    timeout = int(re.search(r"^\s*timeout\s*=\s*(\d+)", tf, re.M).group(1))
    # HTTP 제한 + 지표 쓰기 여유가 Lambda timeout 안에 들어가고, 1분 주기보다 충분히 짧아야 함
    # 요청은 api 1번, 홈페이지 화면 2번, 화면 파일(JS·CSS) 2번
    assert handler.HTTP_TIMEOUT_SECONDS * (1 + len(handler.WWW_PATHS) + 2) + 3 <= timeout < 60
    assert 'schedule_expression = "rate(1 minute)"' in tf


class BrokenBodyResponse(FakeResponse):
    def read(self, limit):
        raise http.client.IncompleteRead(b"{")


def test_incomplete_body_is_unhealthy_without_raising():
    # 본문을 읽다 끊기면 IncompleteRead(HTTPException, OSError 아님)가 남
    healthy, reason = handler.check(URL, opener=_opener(BrokenBodyResponse(200, b"")))
    assert (healthy, reason) == (False, "연결 실패: IncompleteRead")
