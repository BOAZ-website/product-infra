"""api·홈페이지 헬스체크 Lambda (docs/wbs/20-obs.md OBS-01-08, 이슈 #118, 홈페이지는 #271).

- EventBridge 규칙이 1분마다 비동기로 호출함. Lambda 비동기 재시도는 0회
- 사용자와 같은 경로(api CloudFront 도메인)로 /actuator/health를 부르고, 200이고 status가 UP이면 성공
- 홈페이지는 /와 /apply가 200 HTML인지, HTML이 참조하는 /assets/ JS·CSS가 200인지 봄. api 결과를 먼저 기록하고 점검함
- 결과를 사용자 지정 지표(성공 1, 실패 0)로 남김. 지표를 남기지 못하면 예외를 내고, 경보는 비어 있는 지표도 실패로 봄
- User-Agent를 반드시 넣음(WAF 관리형 규칙이 User-Agent 없는 요청을 막음)
- 표준 라이브러리만 씀(boto3는 Lambda 런타임에 포함). boto3는 함수 안에서 import해 테스트가 AWS 없이 돌게 함
"""

import http.client
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

HTTP_TIMEOUT_SECONDS = 5
MAX_BODY_BYTES = 4096
MAX_HTML_BYTES = 65536  # index.html은 2026-12-24 기준 약 2KB
WWW_PATHS = ("/", "/apply")
ASSET_PATTERN = re.compile(r'(?:src|href)="(/assets/[^"]+\.(?:js|css))"')
USER_AGENT = "boaz-health-check"


def check(url: str, opener=urllib.request.urlopen) -> tuple[bool, str]:
    """헬스체크 주소를 한 번 부르고 (성공 여부, 사유)를 돌려줌. 네트워크 오류도 실패로 돌려줌(예외를 내지 않음)."""
    request = urllib.request.Request(url, method="GET", headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with opener(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
            status = response.status
            body = response.read(MAX_BODY_BYTES)
    except urllib.error.HTTPError as error:
        return False, f"HTTP {error.code}"
    except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as error:
        # HTTPException(BadStatusLine, IncompleteRead 등)은 OSError가 아님. 잡지 않으면 그 분 지표가 비고 사유가 남지 않음
        return False, f"연결 실패: {type(error).__name__}"

    if status != 200:
        return False, f"HTTP {status}"
    try:
        payload = json.loads(body)
    except ValueError:
        return False, "응답이 JSON이 아님"
    state = payload.get("status") if isinstance(payload, dict) else None
    if state != "UP":
        return False, f"status {state}"
    return True, "UP"


def _fetch(url: str, method: str, opener) -> tuple[str, str]:
    """홈페이지 주소를 한 번 부르고 (본문, 실패 사유)를 돌려줌. 성공이면 사유가 빈 문자열임. HEAD는 본문이 비어 있음."""
    request = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT})
    try:
        with opener(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
            status, final_url = response.status, response.url
            content_type = response.headers.get("Content-Type") or ""
            body = response.read(MAX_HTML_BYTES).decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return "", f"HTTP {error.code}"
    except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as error:
        return "", f"연결 실패: {type(error).__name__}"
    if status != 200:
        return "", f"HTTP {status}"
    # urlopen은 리디렉션을 따라감. /apply가 /로 넘어가도 200 HTML이라 주소를 비교해야 알 수 있음
    if final_url != url:
        return "", f"다른 주소로 이동함: {final_url}"
    # 페이지는 HTML이어야 하고, 화면 파일은 HTML이면 안 됨(없는 파일에 index.html을 주던 2026-11-29 장애)
    is_html = content_type.lower().startswith("text/html")
    if is_html != (method == "GET"):
        return "", f"Content-Type {content_type or '없음'}"
    return body, ""


def check_www(base_url: str, opener=urllib.request.urlopen) -> tuple[bool, str]:
    """홈페이지 화면과 화면 파일을 확인하고 (성공 여부, 사유)를 돌려줌. 처음 실패한 곳에서 멈춤."""
    assets = set()
    for path in WWW_PATHS:
        body, error = _fetch(base_url + path, "GET", opener)
        if error:
            return False, f"{path} {error}"
        found = set(ASSET_PATTERN.findall(body))
        if not any(asset.endswith(".js") for asset in found):
            return False, f"{path} HTML에 /assets/ JS 참조가 없음"
        assets |= found
    for asset in sorted(assets):
        # HEAD로 상태만 봄. 1분마다 파일을 받으면 CloudFront 요금제 전송량을 씀
        _, error = _fetch(base_url + urllib.parse.quote(asset, safe="/%"), "HEAD", opener)
        if error:
            return False, f"{asset} {error}"
    return True, "OK"


def put_metric(name: str, healthy: bool, client=None) -> None:
    if client is None:
        import boto3  # Lambda 런타임에만 있음

        client = boto3.client("cloudwatch")
    client.put_metric_data(
        Namespace=os.environ["METRIC_NAMESPACE"],
        MetricData=[{"MetricName": name, "Value": 1 if healthy else 0, "Unit": "Count"}],
    )


def lambda_handler(event, context):
    healthy, reason = check(os.environ["HEALTH_CHECK_URL"])
    put_metric(os.environ["METRIC_NAME"], healthy)
    result = {"healthy": healthy, "reason": reason}
    print(json.dumps(result, ensure_ascii=False))

    # api 지표를 남긴 뒤에 점검함. 홈페이지 점검이 느리거나 예외가 나도 api 경보에 영향이 없음
    www_healthy, www_reason = check_www(os.environ["WWW_BASE_URL"])
    put_metric(os.environ["WWW_METRIC_NAME"], www_healthy)
    www_result = {"target": "www", "healthy": www_healthy, "reason": www_reason}
    print(json.dumps(www_result, ensure_ascii=False))
    return {**result, "www": www_result}
