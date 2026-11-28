"""Slack 발송 코드(reporting/slack_sender.py)의 Mock 검증. 실제 전송은 하지 않는다.

활성 상태는 상수를 바꾸거나 허용 인자(allowSend)를 전달해 확인하며 전송은 가짜 전송 객체나 가짜 송신
지점으로 대신한다.
"""

import ast
import inspect
import logging
from pathlib import Path

import pytest
import requests
from requests.adapters import HTTPAdapter
from urllib3.exceptions import NewConnectionError, ReadTimeoutError

from reporting import slack_sender
from reporting.slack_message import SlackMessage, main
from reporting.slack_sender import (
  RequestsSlackTransport,
  SendStatus,
  SlackSendBlockedError,
  isAllowedWebhookUrl,
  sendSlackMessage,
)
from support.masking import maskText
from support.secret_registry import SECRETS

pytestmark = pytest.mark.exposure

SOURCE_PATH = Path(slack_sender.__file__)
# 합성 값이며 실제 Webhook이 아니다.
SECRET_PART = "synthHookToken55abcd"
WEBHOOK_PATH = f"/services/T0SYNTH1/B0SYNTH2/{SECRET_PART}"
WEBHOOK_URL = f"https://hooks.slack.com{WEBHOOK_PATH}"
MESSAGE = SlackMessage(("합성 알림", "<!channel>"))
TIMEOUT = 2.5


@pytest.fixture(autouse=True)
def isolatedSecrets():
  snapshot = SECRETS.snapshot()
  yield
  SECRETS.restore(snapshot)


@pytest.fixture
def enabled(monkeypatch):
  monkeypatch.setattr(slack_sender, "SEND_ENABLED", True)


class RecordingTransport:
  """주입하는 가짜 전송 객체. outcome이 예외이면 발생시키고 아니면 Status Code로 반환한다."""

  def __init__(self, outcome: object = 200) -> None:
    self.outcome = outcome
    self.calls: list[tuple[str, dict, float]] = []

  def post(self, url: str, payload: dict, timeoutSeconds: float) -> int:
    self.calls.append((url, payload, timeoutSeconds))
    if isinstance(self.outcome, BaseException):
      raise self.outcome
    return self.outcome


def send(
  transport, url: object = WEBHOOK_URL, message: object = MESSAGE, timeout: object = TIMEOUT
):
  return sendSlackMessage(message, url, transport=transport, timeoutSeconds=timeout)


def assertNoSecret(*texts: str) -> None:
  for text in texts:
    assert SECRET_PART not in text and "T0SYNTH1/B0SYNTH2" not in text


def test_sendingIsDisabledByDefault():
  assert slack_sender.SEND_ENABLED is False
  transport = RecordingTransport()
  result = send(transport)
  assert result.status is SendStatus.DISABLED
  assert transport.calls == []


def test_disabledRealTransportSendsNothing(fakeTransport):
  assert send(RequestsSlackTransport()).status is SendStatus.DISABLED
  with pytest.raises(SlackSendBlockedError) as info:
    RequestsSlackTransport().post(WEBHOOK_URL, {"text": "x"}, TIMEOUT)
  assert fakeTransport.sent == []
  assertNoSecret(str(info.value), repr(info.value))


@pytest.mark.parametrize("value", [1, "True", "true", None], ids=["one", "text", "lower", "none"])
def test_onlyBooleanTrueEnables(monkeypatch, fakeTransport, value):
  monkeypatch.setattr(slack_sender, "SEND_ENABLED", value)
  transport = RecordingTransport()
  assert send(transport).status is SendStatus.DISABLED
  with pytest.raises(SlackSendBlockedError):
    RequestsSlackTransport().post(WEBHOOK_URL, {"text": "x"}, TIMEOUT)
  assert transport.calls == [] and fakeTransport.sent == []


def test_environmentAndArgumentsCannotEnable(monkeypatch):
  for name in ("SEND_ENABLED", "SLACK_SEND_ENABLED", "SLACK_ENABLED", "SLACK_WEBHOOK_URL"):
    monkeypatch.setenv(name, "true")
  monkeypatch.setattr("sys.argv", ["x", "--send", "--enable"])
  transport = RecordingTransport()
  assert send(transport).status is SendStatus.DISABLED
  assert transport.calls == []
  with pytest.raises(SystemExit):
    main(["--send"])


def test_senderSourceReadsNoExternalSwitch():
  tree = ast.parse(SOURCE_PATH.read_text(encoding="utf-8"))
  imported = set()
  for node in ast.walk(tree):
    if isinstance(node, ast.Import):
      imported.update(alias.name.split(".")[0] for alias in node.names)
    elif isinstance(node, ast.ImportFrom):
      imported.add(node.module.split(".")[0])
  assert not imported & {"os", "sys", "argparse", "dotenv", "config", "configparser", "json"}
  assigned = [
    node
    for node in ast.walk(tree)
    if isinstance(node, ast.Name) and node.id == "SEND_ENABLED" and isinstance(node.ctx, ast.Store)
  ]
  assert len(assigned) == 1
  declaration = next(
    node for node in tree.body
    if isinstance(node, ast.AnnAssign) and node.target.id == "SEND_ENABLED"
  )
  assert isinstance(declaration.value, ast.Constant) and declaration.value.value is False


def test_disabledCallRegistersWebhookAsSecret():
  send(RecordingTransport())
  assertNoSecret(maskText(f"값 {WEBHOOK_URL}"), maskText(f"token {SECRET_PART}"))


@pytest.mark.parametrize(
  "url", [None, "", "short", "\udcff" * 10], ids=["none", "empty", "short", "surrogate"]
)
def test_unregistrableUrlDoesNotRaise(url):
  assert send(RecordingTransport(), url).status is SendStatus.DISABLED


def test_enabledSendUsesInjectedTransportOnce(enabled):
  transport = RecordingTransport()
  result = send(transport)
  assert result.status is SendStatus.SENT
  assert transport.calls == [(WEBHOOK_URL, {"text": MESSAGE.text}, TIMEOUT)]
  assert "<" not in transport.calls[0][1]["text"]
  assertNoSecret(repr(result))


@pytest.mark.parametrize("status", [201, 204, 301, 302, 400, 403, 404, 429, 500, "200", None])
def test_nonSuccessStatusFailsWithoutRetry(enabled, status):
  transport = RecordingTransport(status)
  assert send(transport).status is SendStatus.FAILED
  assert len(transport.calls) == 1


@pytest.mark.parametrize(
  "errorType",
  [requests.ConnectionError, requests.Timeout, ValueError, RuntimeError],
  ids=["connection", "timeout", "value", "runtime"],
)
def test_transportErrorHidesUrl(enabled, caplog, capfd, errorType):
  caplog.set_level(logging.DEBUG)
  transport = RecordingTransport(errorType(f"실패 {WEBHOOK_URL}"))
  result = send(transport)
  assert result.status is SendStatus.FAILED
  assert errorType.__name__ in result.detail
  assert len(transport.calls) == 1
  assert errorType.__name__ in caplog.text
  captured = capfd.readouterr()
  assertNoSecret(repr(result), caplog.text, captured.out, captured.err)


@pytest.mark.parametrize(
  "template",
  [
    "http://hooks.slack.com{path}",
    "https://example.invalid{path}",
    "https://hooks.slack.com.example.invalid{path}",
    "https://sub.hooks.slack.com{path}",
    "https://hooks.slack.com@example.invalid{path}",
    "https://user:pass@hooks.slack.com{path}",
    "https://example.invalid\\@hooks.slack.com{path}",
    "https://hooks.slack.com:443{path}",
    "https://hooks.slack.com:8443{path}",
    "https://HOOKS.slack.com{path}",
    "https://hooks.slack.com.{path}",
    "https://hooks.slack.com{path}?a=1",
    "https://hooks.slack.com{path}#a",
    "https://hooks.slack.com{path}/",
    "https://hooks.slack.com{path}/extra",
    "https://hooks.slack.com{path}\n",
    " https://hooks.slack.com{path}",
    "https://hooks.slack.com/api{path}",
    "https://hooks.slack.com/services/T0SYNTH1/B0SYNTH2",
    "https://hooks.slack.com/services/T0SYNTH1/B0SYNTH2/..",
    "https://hooks.slack.com/services/T0SYNTH1/B0SYNTH2/a%2Fb",
    "https://hooks.slack.com/triggers/T0SYNTH1/B0SYNTH2/abc",
  ],
  ids=[
    "http", "otherHost", "suffixHost", "subdomain", "userinfoHost", "userinfo", "backslash",
    "defaultPort", "otherPort", "upperHost", "trailingDot", "query", "fragment", "trailingSlash",
    "extraSegment", "newline", "leadingSpace", "prefixPath", "twoSegments", "dotSegment",
    "encodedSlash", "triggerPath",
  ],
)
def test_disallowedUrlIsRejected(enabled, caplog, fakeTransport, template):
  url = template.format(path=WEBHOOK_PATH)
  assert not isAllowedWebhookUrl(url)
  transport = RecordingTransport()
  result = send(transport, url)
  assert result.status is SendStatus.REJECTED
  assert transport.calls == []
  with pytest.raises(SlackSendBlockedError):
    RequestsSlackTransport().post(url, {"text": "x"}, TIMEOUT)
  assert fakeTransport.sent == []
  assertNoSecret(repr(result), caplog.text)


@pytest.mark.parametrize(
  "options",
  [
    {"url": None}, {"url": b"https://hooks.slack.com/services/a/b/c"}, {"message": "원문"},
    {"message": None}, {"timeout": None}, {"timeout": 0}, {"timeout": -1},
    {"timeout": float("nan")}, {"timeout": float("inf")}, {"timeout": True}, {"timeout": "1"},
  ],
  ids=[
    "noUrl", "bytesUrl", "rawText", "noMessage", "noTimeout", "zero", "negative", "nan",
    "infinite", "boolean", "string",
  ],
)
def test_invalidArgumentIsRejected(enabled, options):
  transport = RecordingTransport()
  assert send(transport, **options).status is SendStatus.REJECTED
  assert transport.calls == []


@pytest.fixture
def adapterCalls(monkeypatch) -> list:
  """Adapter에 전달되는 Proxy, 인증서 확인 설정과 재시도 설정을 기록한다."""
  calls: list = []
  original = HTTPAdapter.send

  def record(self, request, **options):
    calls.append((dict(options.get("proxies") or {}), options["verify"], self.max_retries.total))
    return original(self, request, **options)

  monkeypatch.setattr(HTTPAdapter, "send", record)
  return calls


def test_realTransportSendsOnceWithoutEnvironment(
  enabled, fakeTransport, adapterCalls, monkeypatch, tmp_path
):
  netrc = tmp_path / "netrc"
  netrc.write_text("machine hooks.slack.com login synthuser password synthpass99\n", "utf-8")
  netrc.chmod(0o600)
  monkeypatch.setenv("NETRC", str(netrc))
  for name in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY"):
    monkeypatch.setenv(name, "http://proxy.example.invalid:3128")
  monkeypatch.setenv("REQUESTS_CA_BUNDLE", str(tmp_path / "ca.pem"))
  fakeTransport.reply(200, b"ok")
  assert send(RequestsSlackTransport()).status is SendStatus.SENT
  [sent] = fakeTransport.sent
  assert (sent.scheme, sent.host, sent.port, sent.method, sent.path) == (
    "https", "hooks.slack.com", 443, "POST", WEBHOOK_PATH,
  )
  assert (sent.connectTimeout, sent.readTimeout) == (TIMEOUT, TIMEOUT)
  assert "Authorization" not in sent.headers
  assert adapterCalls == [({}, True, 0)]


@pytest.mark.parametrize(
  "status, headers",
  [
    (302, {"Location": "https://example.invalid/next"}),
    (307, {"Location": WEBHOOK_URL}),
    (429, {"Retry-After": "0"}),
    (503, {"Retry-After": "0"}),
    (500, {}),
  ],
  ids=["redirect", "sameRedirect", "rateLimit", "unavailable", "serverError"],
)
def test_realTransportDoesNotFollowOrRetry(enabled, fakeTransport, caplog, capfd, status, headers):
  caplog.set_level(logging.DEBUG)
  fakeTransport.reply(status, b"", headers)
  result = send(RequestsSlackTransport())
  assert result.status is SendStatus.FAILED and result.detail == f"Status {status}"
  assert len(fakeTransport.sent) == 1
  captured = capfd.readouterr()
  assertNoSecret(repr(result), caplog.text, captured.out, captured.err)


@pytest.mark.parametrize(
  "factory",
  [
    lambda pool, conn, path: NewConnectionError(conn, f"실패 {path}"),
    lambda pool, conn, path: ReadTimeoutError(pool, path, f"시간 초과 {path}"),
    lambda pool, conn, path: ConnectionResetError(f"끊김 {path}"),
  ],
  ids=["connection", "readTimeout", "reset"],
)
def test_realTransportErrorIsNotRetriedOrExposed(enabled, fakeTransport, caplog, capfd, factory):
  caplog.set_level(logging.DEBUG)
  fakeTransport.fail(factory)
  result = send(RequestsSlackTransport())
  assert result.status is SendStatus.FAILED
  assert len(fakeTransport.sent) == 1
  captured = capfd.readouterr()
  assertNoSecret(repr(result), caplog.text, captured.out, captured.err)


class LoggingTransport(RecordingTransport):
  """urllib3의 요청 로그와 같은 형태(요청 대상 경로를 인자로 전달)를 전송 중에 남긴다.

  가짜 송신 지점은 urllib3가 경로를 기록하는 함수를 대신하므로 그 로그를 여기에서 만든다.
  """

  def post(self, url: str, payload: dict, timeoutSeconds: float) -> int:
    logging.getLogger("urllib3.connectionpool").debug(
      '%s://%s:%s "%s %s" %s', "https", "hooks.slack.com", 443, "POST", WEBHOOK_PATH, self.outcome
    )
    return super().post(url, payload, timeoutSeconds)


@pytest.mark.parametrize("status", [200, 500])
def test_sendInstallsLogMaskingAndRestoresIt(enabled, unmaskedFactory, caplog, status):
  """바깥 실행의 마스킹이 없어도 전송 중의 urllib3 로그에 대상 경로가 남지 않는다."""
  caplog.set_level(logging.DEBUG)
  send(LoggingTransport(status))
  assert logging.getLogRecordFactory() is unmaskedFactory
  assert any(record.name.startswith("urllib3") for record in caplog.records)
  assertNoSecret(caplog.text)


def sendAllowed(transport, url: object = WEBHOOK_URL, allowSend: object = True):
  return sendSlackMessage(
    MESSAGE, url, transport=transport, timeoutSeconds=TIMEOUT, allowSend=allowSend
  )


@pytest.mark.parametrize(
  "function", [sendSlackMessage, RequestsSlackTransport.__init__], ids=["send", "transport"]
)
def test_allowSendIsKeywordOnlyAndOffByDefault(function):
  parameter = inspect.signature(function).parameters["allowSend"]
  assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
  assert parameter.default is False
  with pytest.raises(TypeError):
    RequestsSlackTransport(True)


def test_allowSendUsesInjectedTransportWithoutGlobalSwitch():
  transport = RecordingTransport()
  assert sendAllowed(transport).status is SendStatus.SENT
  assert transport.calls == [(WEBHOOK_URL, {"text": MESSAGE.text}, TIMEOUT)]
  assert slack_sender.SEND_ENABLED is False


@pytest.mark.parametrize(
  "value", [False, 1, "True", "true", None], ids=["false", "one", "text", "lower", "none"]
)
def test_onlyBooleanTrueAllowSend(fakeTransport, value):
  transport = RecordingTransport()
  assert sendAllowed(transport, allowSend=value).status is SendStatus.DISABLED
  with pytest.raises(SlackSendBlockedError):
    RequestsSlackTransport(allowSend=value).post(WEBHOOK_URL, {"text": "x"}, TIMEOUT)
  assert transport.calls == [] and fakeTransport.sent == []


def test_allowedRealTransportSendsOnce(fakeTransport):
  fakeTransport.reply(200, b"ok")
  assert sendAllowed(RequestsSlackTransport(allowSend=True)).status is SendStatus.SENT
  [sent] = fakeTransport.sent
  assert (sent.scheme, sent.host, sent.port, sent.path) == (
    "https", "hooks.slack.com", 443, WEBHOOK_PATH,
  )
  assert slack_sender.SEND_ENABLED is False


def test_senderAllowanceDoesNotEnableTransport(fakeTransport):
  result = sendAllowed(RequestsSlackTransport())
  assert result.status is SendStatus.FAILED
  assert "SlackSendBlockedError" in result.detail
  assert fakeTransport.sent == []


def test_transportAllowanceDoesNotEnableSender(fakeTransport):
  assert send(RequestsSlackTransport(allowSend=True)).status is SendStatus.DISABLED
  assert fakeTransport.sent == []


@pytest.mark.parametrize(
  "url",
  [
    f"https://example.invalid{WEBHOOK_PATH}",
    f"{WEBHOOK_URL}?a=1",
    f"http://hooks.slack.com{WEBHOOK_PATH}",
  ],
  ids=["otherHost", "query", "http"],
)
def test_allowSendKeepsTargetRestriction(fakeTransport, caplog, url):
  assert sendAllowed(RequestsSlackTransport(allowSend=True), url).status is SendStatus.REJECTED
  with pytest.raises(SlackSendBlockedError):
    RequestsSlackTransport(allowSend=True).post(url, {"text": "x"}, TIMEOUT)
  assert fakeTransport.sent == []
  assertNoSecret(caplog.text)


@pytest.mark.parametrize("status", [302, 429, 503])
def test_allowSendDoesNotFollowOrRetry(fakeTransport, caplog, capfd, status):
  caplog.set_level(logging.DEBUG)
  fakeTransport.reply(status, b"", {"Retry-After": "0", "Location": WEBHOOK_URL})
  result = sendAllowed(RequestsSlackTransport(allowSend=True))
  assert result.status is SendStatus.FAILED and len(fakeTransport.sent) == 1
  captured = capfd.readouterr()
  assertNoSecret(repr(result), caplog.text, captured.out, captured.err)


def test_allowSendErrorHidesUrl(caplog, capfd):
  caplog.set_level(logging.DEBUG)
  result = sendAllowed(RecordingTransport(requests.ConnectionError(f"실패 {WEBHOOK_URL}")))
  assert result.status is SendStatus.FAILED
  captured = capfd.readouterr()
  assertNoSecret(repr(result), caplog.text, captured.out, captured.err)
