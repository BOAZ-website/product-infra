"""Discord 경보 전달 Lambda 핸들러 단위 테스트(OBS-01-06). AWS·네트워크 없이 돈다."""

import importlib.util
import http.client
import json
import pathlib
import re
import urllib.error

import pytest

_PATH = pathlib.Path(__file__).resolve().parents[2] / "modules/obs/lambda/discord_notify/handler.py"
_spec = importlib.util.spec_from_file_location("discord_notify_handler", _PATH)
handler = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(handler)

URL = "https://discord.invalid/webhook"


def _alarm_event(**overrides):
    alarm = {
        "AlarmName": "EC2-A-CPU 과부하",
        "AlarmArn": "arn:aws:cloudwatch:ap-northeast-2:fake-account:alarm:EC2-A-CPU 과부하",
        "AlarmDescription": "EC2-A 서버 CPU 사용률이 높음",
        "NewStateValue": "ALARM",
        "OldStateValue": "OK",
        "NewStateReason": "Threshold Crossed: 2 datapoints [85.2 (25/11/25 02:55:00), 83.1 (25/11/25 02:50:00)] were greater than or equal to the threshold (80.0).",
        "Region": "Asia Pacific (Seoul)",
        "StateChangeTime": "2026-11-25T03:00:00.000+0000",
        "Trigger": {
            "MetricName": "CPUUtilization",
            "Statistic": "AVERAGE",
            "Period": 300,
            "EvaluationPeriods": 2,
            "DatapointsToAlarm": 2,
            "ComparisonOperator": "GreaterThanOrEqualToThreshold",
            "Threshold": 80.0,
        },
    }
    alarm.update(overrides)
    return {"Records": [{"Sns": {"Subject": "ALARM", "Message": json.dumps(alarm)}}]}


def _format(**overrides):
    return handler.format_message(handler.parse_sns_records(_alarm_event(**overrides))[0])


class FakePost:
    """응답을 차례로 돌려주는 가짜 전송 함수. 값이 예외면 던짐."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = 0

    def __call__(self, url, content):
        self.calls += 1
        value = self.responses.pop(0)
        if isinstance(value, BaseException):
            raise value
        return value


# --- 이벤트 형식 ---


@pytest.mark.parametrize(
    "event",
    [None, "text", {}, {"Records": []}, {"Records": [{}]}, {"Records": [{"Sns": {"Message": 1}}]}, {"foo": "bar"}],
)
def test_malformed_event_raises(event):
    with pytest.raises(ValueError):
        handler.parse_sns_records(event)


def test_malformed_event_fails_before_reading_webhook(monkeypatch):
    def fail():
        raise AssertionError("웹훅을 읽으면 안 됨")

    monkeypatch.setattr(handler, "_webhook_url", fail)
    with pytest.raises(ValueError):
        handler.lambda_handler({"foo": "bar"}, None)


# --- 메시지 ---


def test_alarm_message_layout():
    text = _format(AlarmDescription="EC2-A 서버 CPU 사용률이 높음\n앱 로그 그룹 확인\n2. WAF 차단 수 확인")
    assert text.splitlines() == [
        "### 🔴 경보 · EC2-A-CPU 과부하",
        "EC2-A 서버 CPU 사용률이 높음",
        "- 현재 값: 85.2%",
        "- 조건: 5분 평균 CPUUtilization ≥ 80%, 2번 연속",
        "- 상태 변화: 정상 → 경보",
        "- 리전: 서울",
        "- 시각: 2026-11-25 12:00 KST",
        "- 먼저 볼 것",
        "    1. 앱 로그 그룹 확인",
        "    2. WAF 차단 수 확인",
        "",
        "[경보 보기](https://ap-northeast-2.console.aws.amazon.com/cloudwatch/home?region=ap-northeast-2#alarmsV2:alarm/EC2-A-CPU%20%EA%B3%BC%EB%B6%80%ED%95%98)",
    ]


WWW_DOWN = "장애 · 홈페이지가 열리지 않음 (영향 확인 필요, 심각도 높음)"
WWW_4XX = "참고 · 홈페이지 4xx 오류 응답 증가 (영향 확인 필요, 심각도 낮음)"
API_502_504 = "확인 필요 · API 서버가 502·504로 응답함 (영향 확인 필요, 심각도 중간)"
RESPONDER_NOTE = "대응하는 사람은 이 메시지에 ✅ 반응을 남깁니다"
# 수식 경보: Trigger에 MetricName이 없고 Metrics 배열이 있음. 실제 수신 메시지로 바꾸는 일은 2026-12-29 수신 시험 뒤 후속 커밋에서 함
FORMULA_TRIGGER = {
    "Metrics": [
        {"Id": "count", "Expression": "(rate502 + rate504) / 100 * requests", "Label": "502·504 건수", "ReturnData": True},
        {"Id": "requests", "MetricStat": {"Metric": {"Namespace": "AWS/CloudFront", "MetricName": "Requests"}, "Period": 60, "Stat": "Sum"}, "ReturnData": False},
    ],
    "EvaluationPeriods": 5,
    "DatapointsToAlarm": 1,
    "ComparisonOperator": "GreaterThanOrEqualToThreshold",
    "Threshold": 0.5,
}


@pytest.mark.parametrize(
    ("description", "title", "summary"),
    [
        (WWW_DOWN, "### 🔴 장애 · 홈페이지가 열리지 않음", WWW_DOWN.removeprefix("장애 · ")),
        (WWW_4XX, "### 🔵 참고 · 홈페이지 4xx 오류 응답 증가", WWW_4XX.removeprefix("참고 · ")),
        (API_502_504, "### 🟡 확인 필요 · API 서버가 502·504로 응답함", API_502_504.removeprefix("확인 필요 · ")),
    ],
)
def test_severity_line_becomes_title(description, title, summary):
    text = _format(AlarmDescription=f"{description}\n화면 확인")
    assert text.splitlines()[:3] == [title, summary, "- 경보 이름: EC2-A-CPU 과부하"]
    assert "    1. 화면 확인" in text


def test_severity_alarm_recovery_title():
    text = _format(NewStateValue="OK", OldStateValue="ALARM", AlarmDescription=WWW_DOWN)
    assert text.splitlines()[:2] == ["### 🟢 복구 · '홈페이지가 열리지 않음' 해제", "- 경보 이름: EC2-A-CPU 과부하"]


@pytest.mark.parametrize("state", ["OK", "INSUFFICIENT_DATA"])
def test_severity_line_is_not_title_without_alarm(state):
    # 새 경보 생성 직후(데이터 부족 → 정상)나 데이터 부족은 장애·복구로 표시하지 않음
    text = _format(NewStateValue=state, OldStateValue="INSUFFICIENT_DATA", AlarmDescription=WWW_DOWN)
    assert text.splitlines()[0].endswith(" · EC2-A-CPU 과부하")


@pytest.mark.parametrize(("file", "first_line"), [("health_check.tf", WWW_DOWN), ("www_cdn.tf", WWW_4XX), ("alarms.tf", API_502_504)])
def test_description_matches_title_format(file, first_line):
    tf = (_PATH.parents[2] / file).read_text(encoding="utf-8")
    assert f'"{first_line}"' in tf


def test_responder_note_only_for_alarm_of_incident():
    # 장애 경보에만 끝줄이 붙음. 복구·참고·확인 필요·데이터 부족·구분 없는 설명에는 없음
    assert _format(AlarmDescription=WWW_DOWN).splitlines()[-1] == RESPONDER_NOTE
    for overrides in (
        {"AlarmDescription": WWW_4XX},
        {"AlarmDescription": API_502_504},
        {"AlarmDescription": WWW_DOWN, "NewStateValue": "OK", "OldStateValue": "ALARM"},
        {"AlarmDescription": WWW_DOWN, "NewStateValue": "INSUFFICIENT_DATA"},
        {"AlarmDescription": "EC2-A 서버 CPU 사용률이 높음"},
    ):
        assert RESPONDER_NOTE not in _format(**overrides), overrides


@pytest.mark.parametrize("tail", ["(메모)", "(영향 확인 필요)", "(메모, 심각도 낮음)", "(영향 확인 필요, 심각도 모름)"])
def test_other_parentheses_are_not_severity_line(tail):
    # 접두어와 괄호가 우연히 같은 콘솔 경보는 영문 이름을 제목에 씀
    text = _format(AlarmDescription=f"참고 · 콘솔에서 만든 경보 {tail}")
    assert text.splitlines()[0] == "### 🔴 경보 · EC2-A-CPU 과부하"


def test_responder_note_survives_truncation():
    # 마크다운 이스케이프로 본문이 2000자를 넘어도 대응 안내는 남음
    text = _format(AlarmDescription=WWW_DOWN + "\n" + "*" * 950)
    assert len(text) == handler.DISCORD_CONTENT_LIMIT
    assert text.endswith(f"...\n\n{RESPONDER_NOTE}")


def test_responder_note_follows_link_without_region():
    # 리전이 없어 링크가 없어도 끝줄이 붙음
    text = _format(AlarmDescription=WWW_DOWN, AlarmArn="", Region="")
    assert "경보 보기" not in text and text.splitlines()[-1] == RESPONDER_NOTE


def test_insufficient_data_summary_drops_severity_prefix():
    text = _format(NewStateValue="INSUFFICIENT_DATA", OldStateValue="OK", AlarmDescription=WWW_DOWN)
    assert text.splitlines()[:2] == ["### ⚪ 데이터 부족 · EC2-A-CPU 과부하", "홈페이지가 열리지 않음 (영향 확인 필요, 심각도 높음)"]


def test_description_without_prefix_keeps_summary_in_insufficient_data():
    text = _format(NewStateValue="INSUFFICIENT_DATA", AlarmDescription="EC2-A 서버 CPU 사용률이 높음")
    assert text.splitlines()[1] == "EC2-A 서버 CPU 사용률이 높음"


@pytest.mark.parametrize("state", ["ALARM", "INSUFFICIENT_DATA"])
def test_formula_alarm_omits_value_reason_and_condition(state):
    text = _format(
        AlarmDescription=API_502_504,
        NewStateValue=state,
        NewStateReason="Threshold Crossed: 1 datapoint [1.0 (25/11/25 03:00:00)] was greater than or equal to the threshold (0.5).",
        Trigger=FORMULA_TRIGGER,
    )
    assert "현재 값" not in text and "사유" not in text and "조건" not in text
    assert "- 상태 변화: 정상 → " in text


def test_metric_alarm_keeps_value_and_reason():
    # Trigger가 아예 없는 경보(수식으로 판별할 수 없음)는 예전처럼 사유를 보임
    text = _format(Trigger={}, NewStateReason="Threshold Crossed: no value")
    assert "- 사유: Threshold Crossed: no value" in text


def test_ok_message_is_short():
    text = _format(
        NewStateValue="OK",
        OldStateValue="ALARM",
        AlarmDescription="요약\n대처",
        NewStateReason="Threshold Crossed: 1 datapoint [12.4 (25/11/25 03:10:00)] was not greater than or equal to the threshold (80.0).",
    )
    assert text.startswith("### 🟢 복구 · EC2-A-CPU 과부하\n- 현재 값: 12.4%")
    assert "- 상태 변화: 경보 → 정상" in text
    assert "조건" not in text and "먼저 볼 것" not in text and "요약" not in text


@pytest.mark.parametrize("old", ["INSUFFICIENT_DATA", None])
def test_ok_not_from_alarm_is_normal_not_recovery(old):
    # 새 경보 생성·데이터 재개(데이터 부족 → 정상)는 장애 복구가 아님
    text = _format(NewStateValue="OK", OldStateValue=old)
    assert text.startswith("### 🟢 정상 · EC2-A-CPU 과부하")


def test_insufficient_data_label():
    text = _format(NewStateValue="INSUFFICIENT_DATA", NewStateReason="Insufficient Data: 1 datapoint was unknown.")
    assert text.startswith("### ⚪ 데이터 부족 · ")
    assert "- 사유: Insufficient Data: 1 datapoint was unknown." in text


def test_us_east_1_region_and_link():
    text = _format(AlarmArn="arn:aws:cloudwatch:us-east-1:fake-account:alarm:x")
    assert "- 리전: 버지니아 북부(us-east-1)" in text
    assert "https://us-east-1.console.aws.amazon.com/cloudwatch/home?region=us-east-1#" in text


def test_missing_optional_fields_still_formats():
    alarm = {"AlarmName": "x", "NewStateValue": "ALARM", "NewStateReason": "사유"}
    text = handler.format_message({"Message": json.dumps(alarm)})
    assert text == "### 🔴 경보 · x\n- 사유: 사유"


@pytest.mark.parametrize(
    ("statistic", "name", "threshold", "current"),
    [
        ("SAMPLE_COUNT", "개수", "1", "0"),
        ("SampleCount", "개수", "1", "0"),
        ("AVERAGE", "평균", "1%", "0%"),
    ],
)
def test_sample_count_has_no_metric_unit(statistic, name, threshold, current):
    trigger = {"MetricName": "mem_used_percent", "Statistic": statistic, "Period": 300, "EvaluationPeriods": 2,
               "ComparisonOperator": "LessThanThreshold", "Threshold": 1.0}
    text = _format(Trigger=trigger, NewStateReason="Threshold Crossed: 1 datapoint [0.0 (25/11/25 02:55:00)]")
    assert f"- 조건: 5분 {name} mem_used_percent < {threshold}, 2번 연속" in text
    assert f"- 현재 값: {current}\n" in text


@pytest.mark.parametrize(
    ("metric", "threshold", "expected"),
    [
        ("FreeStorageSpace", 4 * 1024**3, "FreeStorageSpace < 4.0GiB"),
        ("FreeableMemory", 80 * 1024**2, "FreeableMemory < 80MiB"),
        ("DatabaseConnections", 50, "DatabaseConnections < 50"),
    ],
)
def test_condition_units(metric, threshold, expected):
    trigger = {"MetricName": metric, "Statistic": "MINIMUM", "Period": 300, "EvaluationPeriods": 3, "DatapointsToAlarm": 2,
               "ComparisonOperator": "LessThanThreshold", "Threshold": threshold}
    assert handler._condition(trigger) == f"5분 최소 {expected}, 3번 중 2번"


def test_markdown_in_names_is_escaped():
    text = _format(AlarmName="a*b_c", AlarmDescription="[링크](x) **굵게**")
    assert r"a\*b\_c" in text
    assert r"\[링크\](x) \*\*굵게\*\*" in text


def test_kst_conversion_falls_back_to_raw():
    assert handler._kst("2026-11-25T15:30:00.000+0000") == "2026-11-26 00:30 KST"
    assert handler._kst("이상한 값") == "이상한 값"


def test_plain_message_uses_subject():
    text = handler.format_message({"Subject": "테스트", "Message": "본문"})
    assert text == "**테스트**\n본문"


@pytest.mark.parametrize(
    "body",
    [
        {"AlarmName": "deployment", "NewStateValue": {"status": "failed"}},
        {"AlarmName": "x", "NewStateValue": "ALARM", "OldStateValue": ["OK"]},
        {"AlarmName": 1, "NewStateValue": "ALARM"},
    ],
)
def test_non_alarm_shaped_json_is_sent_as_plain_message(body):
    # 경보처럼 보이지만 상태 값 형식이 다르면 Lambda 실패 대신 제목·본문 그대로 보냄
    raw = json.dumps(body)
    text = handler.format_message({"Subject": "배포", "Message": raw})
    assert text.startswith("**배포**\n")


@pytest.mark.parametrize(
    "sns",
    [{"Subject": None, "Message": "가" * 5000}, {"Message": json.dumps({"AlarmName": "x", "NewStateValue": "ALARM", "AlarmDescription": "요약\n" + "가" * 5000})}],
)
def test_message_is_truncated_to_discord_limit(sns):
    text = handler.format_message(sns)
    assert len(text) == handler.DISCORD_CONTENT_LIMIT
    assert text.endswith("...")


# --- 전송·재시도 ---


@pytest.mark.parametrize("status", [200, 204])
def test_2xx_succeeds_without_retry(status):
    post = FakePost((status, None))
    handler.send("x", URL, post=post, sleep=lambda s: None)
    assert post.calls == 1


@pytest.mark.parametrize("status", [400, 401, 404, 500, 503])
def test_non_2xx_retries_once_then_raises(status):
    post = FakePost((status, None), (status, None))
    with pytest.raises(handler.DeliveryError):
        handler.send("x", URL, post=post, sleep=lambda s: None)
    assert post.calls == 2


def test_retry_success_after_failure():
    post = FakePost((500, None), (204, None))
    handler.send("x", URL, post=post, sleep=lambda s: None)
    assert post.calls == 2


def test_429_waits_retry_after_then_retries():
    waits = []
    post = FakePost((429, 2.5), (204, None))
    handler.send("x", URL, post=post, sleep=waits.append)
    assert waits == [2.5]


def test_429_without_header_waits_default():
    waits = []
    post = FakePost((429, None), (204, None))
    handler.send("x", URL, post=post, sleep=waits.append)
    assert waits == [handler.DEFAULT_RETRY_WAIT_SECONDS]


def test_429_over_cap_raises_immediately():
    waits = []
    post = FakePost((429, handler.RETRY_AFTER_CAP_SECONDS + 0.1))
    with pytest.raises(handler.DeliveryError):
        handler.send("x", URL, post=post, sleep=waits.append)
    assert post.calls == 1
    assert waits == []


def test_429_twice_raises():
    post = FakePost((429, 1.0), (429, 1.0))
    with pytest.raises(handler.DeliveryError):
        handler.send("x", URL, post=post, sleep=lambda s: None)


def test_connection_error_retries_then_raises():
    post = FakePost(urllib.error.URLError("down"), TimeoutError())
    with pytest.raises(handler.DeliveryError):
        handler.send("x", URL, post=post, sleep=lambda s: None)
    assert post.calls == 2


def test_error_message_does_not_contain_webhook_url():
    post = FakePost((500, None), (500, None))
    with pytest.raises(handler.DeliveryError) as info:
        handler.send("x", URL, post=post, sleep=lambda s: None)
    assert URL not in str(info.value)


def test_handler_sends_each_record(monkeypatch):
    sent = []
    monkeypatch.setattr(handler, "_webhook_url", lambda: URL)
    monkeypatch.setattr(handler, "send", lambda content, url: sent.append((content, url)))
    event = _alarm_event()
    event["Records"].append({"Sns": {"Subject": "두 번째", "Message": "본문"}})
    assert handler.lambda_handler(event, None) == {"delivered": 2}
    assert len(sent) == 2 and all(url == URL + "?wait=true" for _, url in sent)


def test_handler_reads_webhook_every_invocation(monkeypatch):
    # 캐시하지 않아 시즌 중 SSM의 웹훅을 바꾸면 다음 호출부터 바로 반영됨
    urls = iter(["https://discord.invalid/old", "https://discord.invalid/new"])
    sent = []
    monkeypatch.setattr(handler, "_webhook_url", lambda: next(urls))
    monkeypatch.setattr(handler, "send", lambda content, url: sent.append(url))
    handler.lambda_handler(_alarm_event(), None)
    handler.lambda_handler(_alarm_event(), None)
    assert sent == ["https://discord.invalid/old?wait=true", "https://discord.invalid/new?wait=true"]


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://discord.invalid/api/webhooks/1/t", "https://discord.invalid/api/webhooks/1/t?wait=true"),
        ("https://discord.invalid/w?thread_id=9", "https://discord.invalid/w?thread_id=9&wait=true"),
        ("https://discord.invalid/w?wait=false", "https://discord.invalid/w?wait=true"),
    ],
)
def test_with_wait_keeps_existing_query(url, expected):
    assert handler.with_wait(url) == expected


SECRET_URL = "discord.com/api/webhooks/1/fake-secret-token"


@pytest.mark.parametrize(
    "value",
    [
        SECRET_URL,
        "http://discord.com/api/webhooks/1/fake-secret-token",
        "https://evil.invalid/api/webhooks/1/fake-secret-token",
        "https://discord.com/api/webhooks/1/fake secret-token",
        "https://discord.com/api/webhooks/1/fake-secret-token\n",
        "https://discord.com/api/webhooks/1/fake\x7fsecret-token",
        "https://discord.com/api/webhooks/1/토큰fake-secret-token",
        "",
        None,
    ],
)
def test_check_webhook_url_rejects_without_leaking(value):
    with pytest.raises(handler.DeliveryError) as info:
        handler.check_webhook_url(value)
    assert "fake-secret-token" not in str(info.value)


@pytest.mark.parametrize("value", ["https://discord.com/api/webhooks/1/t", "https://discordapp.com/api/webhooks/1/t"])
def test_check_webhook_url_accepts_discord(value):
    assert handler.check_webhook_url(value) == value


def test_send_hides_url_when_urllib_rejects_it():
    # 스킴이 빠진 URL이면 urllib.request.Request가 URL 원문이 든 ValueError를 냄(네트워크 호출 전)
    with pytest.raises(handler.DeliveryError) as info:
        handler.send("x", SECRET_URL, sleep=lambda s: None)
    assert "fake-secret-token" not in str(info.value)
    assert info.value.__cause__ is None and info.value.__suppress_context__


@pytest.mark.parametrize(
    "error",
    [http.client.RemoteDisconnected("Remote end closed connection without response"), http.client.BadStatusLine("x")],
)
def test_send_retries_after_connection_drop(error):
    # RemoteDisconnected는 OSError이자 HTTPException. URL 오류로 보고 바로 실패시키면 경보가 빠짐
    post = FakePost(error, (204, None))
    handler.send("x", URL, post=post, sleep=lambda s: None)
    assert post.calls == 2


def test_send_hides_url_when_non_ascii_reaches_urllib():
    # 형식 검사를 거치지 않은 비 ASCII URL은 http.client 인코딩에서 UnicodeEncodeError(ValueError)가 남(.invalid 주소, 연결 전에 실패)
    with pytest.raises(handler.DeliveryError) as info:
        handler.send("x", "https://discord.invalid/api/webhooks/1/토큰fake-secret-token", sleep=lambda s: None)
    assert "fake-secret-token" not in str(info.value)
    assert info.value.__cause__ is None and info.value.__suppress_context__


def test_send_hides_url_when_http_client_rejects_it():
    # 접두사는 맞지만 공백이 있으면 http.client가 토큰이 든 경로로 InvalidURL을 냄(.invalid 주소, 연결 전에 실패)
    with pytest.raises(handler.DeliveryError) as info:
        handler.send("x", "https://discord.invalid/api/webhooks/1/fake secret-token", sleep=lambda s: None)
    assert "secret-token" not in str(info.value)
    assert info.value.__cause__ is None and info.value.__suppress_context__


def test_timeout_budget_fits_lambda_timeout():
    # Lambda timeout(modules/obs/discord.tf) 안에 SSM 조회 최악 + HTTP 2번 + 최대 대기가 들어가야 함
    # SSM_MAX_ATTEMPTS는 첫 요청을 포함한 총 시도 횟수(total_max_attempts)
    assert re.search(r'"total_max_attempts":\s*SSM_MAX_ATTEMPTS', _PATH.read_text(encoding="utf-8"))
    ssm_worst = handler.SSM_TIMEOUT_SECONDS * 2 * handler.SSM_MAX_ATTEMPTS + handler.SSM_RETRY_WAIT_MAX_SECONDS
    worst = ssm_worst + handler.HTTP_TIMEOUT_SECONDS * handler.MAX_ATTEMPTS + handler.RETRY_AFTER_CAP_SECONDS
    tf = (_PATH.parents[2] / "discord.tf").read_text(encoding="utf-8")
    timeout = int(re.search(r"^\s*timeout\s*=\s*(\d+)", tf, re.M).group(1))
    assert timeout == 30
    # 콜드 스타트(boto3 import 등) 여유로 5초 이상 남김
    assert worst + 5 <= timeout


def test_send_retries_ssl_error_that_is_also_value_error():
    # SSLCertVerificationError는 OSError이자 ValueError. URL 오류로 보고 바로 실패시키지 않고 연결 오류처럼 다시 보냄
    import ssl

    post = FakePost(ssl.SSLCertVerificationError("cert"), (204, None))
    handler.send("x", URL, post=post, sleep=lambda s: None)
    assert post.calls == 2


def test_send_wraps_unexpected_exception_without_message():
    post = FakePost(RuntimeError("https://discord.com/api/webhooks/1/fake-secret-token"))
    with pytest.raises(handler.DeliveryError) as info:
        handler.send("x", URL, post=post, sleep=lambda s: None)
    assert "fake-secret-token" not in str(info.value) and "RuntimeError" in str(info.value)
    assert info.value.__cause__ is None and info.value.__suppress_context__


@pytest.mark.parametrize(("value", "expected"), [("1.5", 1.5), ("0", 0.0), ("nan", None), ("-1", None), ("inf", None), ("abc", None), (None, None)])
def test_retry_after_seconds(value, expected):
    assert handler._retry_after_seconds(value) == expected


def test_send_waits_default_when_retry_after_is_invalid():
    # nan·음수 Retry-After를 그대로 time.sleep에 넘기면 ValueError가 남. 기본 대기 시간으로 바꿈
    waits = []
    post = FakePost((429, handler._retry_after_seconds("nan")), (204, None))
    handler.send("x", URL, post=post, sleep=waits.append)
    assert waits == [handler.DEFAULT_RETRY_WAIT_SECONDS]


@pytest.mark.parametrize(
    "overrides",
    [
        {"Trigger": {"MetricName": {"x": 1}, "ComparisonOperator": "GreaterThanThreshold", "Threshold": 1}},
        {"Trigger": {"MetricName": "CPUUtilization", "ComparisonOperator": ["GreaterThanThreshold"], "Threshold": 1}},
        {"AlarmArn": 123},
        {"NewStateReason": {"x": 1}},
    ],
)
def test_alarm_with_unexpected_field_types_falls_back_to_plain_message(overrides):
    event = _alarm_event(**overrides)
    sns = event["Records"][0]["Sns"]
    text = handler.format_message(sns)
    assert text.startswith("**ALARM**\n")


def test_first_line_without_trailing_parentheses_is_not_severity_line():
    # "참고 · "로 시작해도 끝에 "(…)"가 없으면 구분 줄이 아님(콘솔에서 만든 경보 오인 방지)
    text = _format(AlarmDescription="참고 · 콘솔에서 만든 경보\n확인")
    assert text.splitlines()[0] == "### 🔴 경보 · EC2-A-CPU 과부하"
    assert RESPONDER_NOTE not in text


# --- 비용 알림(Budgets·Cost Anomaly Detection) ---

ACCOUNT_ID = "1" * 12  # 가짜 값(12자리 숫자를 소스에 적지 않음)


def _budget_sns(kind="ACTUAL", threshold="> 80.00%", drop=None):
    lines = [
        "AWS Budget Notification December 25, 2026",
        f"AWS Account {ACCOUNT_ID}",
        "Dear AWS Customer,",
        f"You requested that we alert you when the {kind} costs associated with your boaz_monthly budget are greater than $64.00.",
        "Budget Name: boaz_monthly",
        "Budget Type: Cost",
        "Budgeted Amount: $80.00",
        f"Alert Type: {kind}",
        f"Alert Threshold: {threshold}",
        f"{kind} Amount: $65.10",
    ]
    text = "\n".join(line for line in lines if not (drop and line.startswith(drop)))
    return {"Subject": "AWS Budgets: boaz_monthly has exceeded your alert threshold", "Message": text}


def _anomaly_sns(**overrides):
    obj = {
        "accountId": ACCOUNT_ID,
        "anomalyId": "anomaly-test-1",
        "anomalyStartDate": "2026-12-24T00:00:00Z",
        "monitorName": "boaz-services",
        "impact": {"maxImpact": 51.2, "totalImpact": 1234.5, "totalImpactPercentage": 333.67},
        "rootCauses": [
            {"linkedAccount": ACCOUNT_ID, "region": "ap-northeast-2", "service": "Amazon EC2", "usageType": "BoxUsage"},
            {"linkedAccount": ACCOUNT_ID, "region": "us-east-1", "service": "Amazon S3"},
            {"linkedAccount": ACCOUNT_ID, "service": "AWS Lambda"},
            {"linkedAccount": ACCOUNT_ID, "region": "ap-northeast-2", "service": "Amazon RDS"},
        ],
        "anomalyDetailsLink": "https://console.aws.amazon.com/cost-management/home#/anomaly-detection/monitors/m/anomalies/a",
    }
    obj.update(overrides)
    return {"Subject": "AWS Cost Anomaly Detection Alert", "Message": json.dumps(obj)}


def test_budget_actual_is_formatted():
    text = handler.format_message(_budget_sns())
    assert text.splitlines() == [
        "### 🔵 참고 · 비용 예산(boaz\\_monthly)",
        "- 알림 종류: 실제 비용",
        "- 기준: > 80.00%",
        "- 예산 금액: $80.00",
        "- 실제 금액: $65.10",
    ]
    assert ACCOUNT_ID not in text


def test_budget_with_crlf_is_formatted_like_lf():
    # 줄바꿈이 CRLF로 와도 원문(계정 ID 포함)으로 대체하지 않음
    sns = _budget_sns()
    crlf = {**sns, "Message": sns["Message"].replace("\n", "\r\n")}
    assert handler.format_message(crlf) == handler.format_message(sns)


def test_budget_forecasted_is_formatted():
    text = handler.format_message(_budget_sns("FORECASTED", "> 100.00%"))
    assert "- 알림 종류: 예측 비용" in text and "- 예측 금액: $65.10" in text


@pytest.mark.parametrize("drop", ["Budget Name", "Alert Type", "ACTUAL Amount"])
def test_budget_missing_field_falls_back_to_plain_message(drop):
    text = handler.format_message(_budget_sns(drop=drop))
    assert text.startswith("**AWS Budgets: boaz\\_monthly has exceeded")
    assert ACCOUNT_ID not in text and "AWS Account (계정 ID)" in text


def test_plain_message_masks_only_account_id():
    arn = f"arn:aws:sns:us-east-1:{ACCOUNT_ID}:topic"
    text = handler.format_message({"Subject": f"계정 {ACCOUNT_ID}", "Message": f"{arn} {ACCOUNT_ID}3"})
    assert text == f"**계정 (계정 ID)**\narn:aws:sns:us-east-1:(계정 ID):topic {ACCOUNT_ID}3"


def test_anomaly_is_formatted_without_account_id():
    text = handler.format_message(_anomaly_sns())
    lines = text.splitlines()
    assert lines[0] == "### 🔵 참고 · 비용 이상(boaz-services)"
    assert "- 영향 금액: $1,234.50 (+333.7%)" in lines
    assert "- 원인: Amazon EC2 · 서울" in lines
    assert "- 원인: Amazon S3 · 버지니아 북부(us-east-1)" in lines
    assert "- 원인: AWS Lambda" in lines
    assert "- 원인 외 1건" in lines and "Amazon RDS" not in text
    assert "- 시작일: 2026-12-24" in lines
    assert lines[-1].startswith("[이상 비용 보기](https://console.aws.amazon.com/cost-management/")
    assert ACCOUNT_ID not in text


@pytest.mark.parametrize(
    "overrides",
    [{"impact": {}}, {"impact": "x"}, {"monitorName": None}, {"anomalyId": 1}, {"impact": {"totalImpact": "abc"}}, {"rootCauses": [1]},
     # 유한하지 않은 수치·불리언·범위를 넘는 정수는 $nan·$inf로 쓰거나 전송을 멈추지 않고 원문으로 대체함
     {"impact": {"totalImpact": float("nan")}}, {"impact": {"totalImpact": "Infinity"}}, {"impact": {"totalImpact": True}},
     {"impact": {"totalImpact": 10**309}}, {"impact": {"totalImpact": 1.0, "totalImpactPercentage": float("inf")}},
     {"impact": {"totalImpact": 1.0, "totalImpactPercentage": False}}, {"impact": {"totalImpact": 1.0, "totalImpactPercentage": 10**309}}],
)
def test_anomaly_missing_or_bad_field_falls_back_to_plain_message(overrides):
    text = handler.format_message(_anomaly_sns(**overrides))
    assert text.startswith("**AWS Cost Anomaly Detection Alert**\n")
    assert ACCOUNT_ID not in text
