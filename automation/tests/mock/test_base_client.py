"""Base API Client의 Mock 검증: 요청 구성, 결과 객체, 실패 처리, 실행 비활성, 마스킹 로그.

대상은 예약 도메인(.invalid)이며 전송은 fakeTransport가 대신한다. 모든 비밀값은 가짜 시험 값이다.
"""

import ast
import logging
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest
import requests
from urllib3.exceptions import ConnectTimeoutError, NewConnectionError, ReadTimeoutError

from clients.base_client import (
  NO_DATA,
  BaseApiClient,
  CallLimiter,
  ClientConfigurationError,
  ExecutionDisabledError,
  JsonParseStatus,
  RequestBlockedError,
  RequestFailureCause,
)
from support.masking import MASK

BASE_URL = "https://api.invalid"
TEST_TIMEOUT_SECONDS = 1.5  # 시험 값(실행 설정 아님)
SECRET = "FakeSecret0123456789"
API_ID = "API-000"
CLIENT_DIR = Path(__file__).resolve().parents[2] / "clients"


def makeClient(**kwargs) -> BaseApiClient:
  options = {"timeoutSeconds": TEST_TIMEOUT_SECONDS, "isExecutionEnabled": True}
  options["callLimiter"] = CallLimiter(100, 0)  # 시험 값(실행값 아님)
  options.update(kwargs)
  return BaseApiClient(BASE_URL, **options)


def injectFakeAuth(request) -> None:
  request.headers["Authorization"] = f"Bearer {SECRET}"


@pytest.fixture
def client():
  with makeClient() as instance:
    yield instance


def test_successResultCarriesResponse(client, fakeTransport):
  fakeTransport.reply(200, b'{"data": [1]}', {"X-Probe": "value"})
  result = client.get(
    API_ID, "/items/7", params={"offset": 0, "100": ""}, headers={"Accept": "application/json"}
  )
  assert result.apiId == API_ID
  assert result.hasResponse is True
  assert result.statusCode == 200
  assert result.headers["x-probe"] == "value"
  assert result.body == b'{"data": [1]}'
  assert result.parseStatus is JsonParseStatus.PARSED
  assert result.data == {"data": [1]}
  assert result.failureCause is None
  assert result.errorType is None
  assert result.redirectCount == 0
  assert result.elapsedSeconds >= 0
  [sent] = fakeTransport.sent
  assert (sent.scheme, sent.host, sent.port, sent.method) == ("https", "api.invalid", 443, "GET")
  assert sent.path == "/items/7?offset=0&100="
  assert sent.headers["Accept"] == "application/json"


def test_timeoutIsAlwaysPassed(client, fakeTransport):
  fakeTransport.reply()
  fakeTransport.reply()
  client.get(API_ID, "/a")
  # Session을 직접 사용해 다른 값을 넘겨도 설정값을 적용한다.
  client.session.get(f"{BASE_URL}/b", timeout=None)
  assert [(sent.connectTimeout, sent.readTimeout) for sent in fakeTransport.sent] == [
    (TEST_TIMEOUT_SECONDS, TEST_TIMEOUT_SECONDS)
  ] * 2


@pytest.mark.parametrize("value", [None, 0, -1, True, "5", float("inf"), float("nan"), (1, 2)])
def test_invalidTimeoutIsRejected(value):
  with pytest.raises(ClientConfigurationError):
    BaseApiClient(BASE_URL, value)


@pytest.mark.parametrize(
  "baseUrl",
  [
    "", "api.invalid", "//api.invalid", "ftp://api.invalid", "https://",
    "https://user@api.invalid", "https://api.invalid/base", "https://api.invalid?x=1",
    "https://api.invalid#part", "https://api.invalid:port", "https://api.invalid\\@other.invalid",
    " https://api.invalid", None,
  ],
  # 테스트 ID는 마스킹되지 않으므로 userinfo 형식으로 보이지 않게 표기한다.
  ids=lambda value: str(value).replace("@", "(at)"),
)
def test_invalidBaseUrlIsRejected(baseUrl):
  with pytest.raises(ClientConfigurationError):
    BaseApiClient(baseUrl, TEST_TIMEOUT_SECONDS)


@pytest.mark.parametrize("status", [400, 401, 403, 404, 429, 500, 503])
def test_errorStatusIsResponseNotException(client, fakeTransport, status):
  fakeTransport.reply(status, b'{"error_code": 1}', {"Retry-After": "0"})
  result = client.get(API_ID, "/a")
  assert result.statusCode == status
  assert result.failureCause is None
  assert result.data == {"error_code": 1}
  assert len(fakeTransport.sent) == 1


@pytest.mark.parametrize(
  ("errorFactory", "cause", "errorType"),
  [
    pytest.param(
      lambda pool, conn, url: ReadTimeoutError(pool, url, "timed out"),
      RequestFailureCause.TIMEOUT, "ReadTimeout", id="readTimeout",
    ),
    pytest.param(
      lambda pool, conn, url: ConnectTimeoutError(conn, "timed out"),
      RequestFailureCause.TIMEOUT, "ConnectTimeout", id="connectTimeout",
    ),
    pytest.param(
      lambda pool, conn, url: NewConnectionError(conn, "refused"),
      RequestFailureCause.CONNECTION_ERROR, "ConnectionError", id="newConnection",
    ),
    pytest.param(
      lambda pool, conn, url: ConnectionResetError("reset"),
      RequestFailureCause.CONNECTION_ERROR, "ConnectionError", id="reset",
    ),
  ],
)
def test_requestErrorBecomesResultWithoutRetry(
  client, fakeTransport, errorFactory, cause, errorType
):
  fakeTransport.fail(errorFactory)
  fakeTransport.reply()  # 재시도가 있다면 이 응답을 소비한다.
  result = client.get(API_ID, "/a")
  assert result.hasResponse is False
  assert result.statusCode is None
  assert result.headers is None
  assert result.data is NO_DATA
  assert result.parseStatus is JsonParseStatus.NOT_ATTEMPTED
  assert result.failureCause is cause
  assert result.errorType == errorType
  assert len(fakeTransport.sent) == 1
  assert len(fakeTransport.outcomes) == 1


def test_otherRequestExceptionBecomesResult(client, monkeypatch):
  def raiseDecodingError(self, request, **kwargs):
    raise requests.exceptions.ContentDecodingError(f"token={SECRET}")

  monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", raiseDecodingError)
  result = client.get(API_ID, "/a")
  assert result.failureCause is RequestFailureCause.REQUEST_ERROR
  assert result.errorType == "ContentDecodingError"
  assert SECRET not in result.errorMessage


def test_adapterDoesNotRetry(client):
  for adapter in client.session.adapters.values():
    assert adapter.max_retries.total == 0


@pytest.mark.parametrize(
  "body", [b"", b"<html></html>", b'{"data": ', b"\xff\xfe\x00"],
  ids=["empty", "html", "truncated", "binary"],
)
def test_jsonParseFailureIsNotReplaced(client, fakeTransport, body):
  fakeTransport.reply(200, body)
  result = client.get(API_ID, "/a")
  assert result.hasResponse is True
  assert result.parseStatus is JsonParseStatus.FAILED
  assert result.data is NO_DATA
  assert result.body == body
  assert result.failureCause is None
  with pytest.raises(TypeError):
    bool(result.data)


@pytest.mark.parametrize(
  ("body", "expected"),
  [(b"null", None), (b"[]", []), (b"{}", {}), (b"false", False), (b"0", 0), (b'""', "")],
)
def test_emptyJsonValuesAreKept(client, fakeTransport, body, expected):
  fakeTransport.reply(200, body)
  result = client.get(API_ID, "/a")
  assert result.parseStatus is JsonParseStatus.PARSED
  assert type(result.data) is type(expected)
  assert result.data == expected


def test_resultIsReadOnlyAndReprHidesResponse(client, fakeTransport):
  body = f'{{"value": "{SECRET}"}}'.encode()
  fakeTransport.reply(200, body, {"Set-Cookie": f"sid={SECRET}"})
  result = client.get(API_ID, "/a")
  assert SECRET not in repr(result)
  with pytest.raises(FrozenInstanceError):
    result.statusCode = 201


@pytest.mark.parametrize("enabled", [None, False, "true", 1])
def test_disabledExecutionStopsBeforeSend(fakeTransport, enabled):
  options = {} if enabled is None else {"isExecutionEnabled": enabled}
  injected = []
  with BaseApiClient(
    BASE_URL, TEST_TIMEOUT_SECONDS, authInjector=injected.append, **options
  ) as client:
    with pytest.raises(ExecutionDisabledError):
      client.get(API_ID, "/a")
    with pytest.raises(ExecutionDisabledError):
      client.session.get(f"{BASE_URL}/a")
  assert fakeTransport.sent == []
  assert injected == []


def test_enabledClientIsStillStoppedByNetworkGuard(client, networkGuard):
  """실제 Adapter를 사용하면 Mock 차단 장치의 예외가 결과 객체로 바뀌지 않고 전달된다."""
  with pytest.raises(networkGuard.blockedError):
    client.get(API_ID, "/a")
  assert [item.target for item in networkGuard.consumeAttempts()] == ["api.invalid:443"]


def test_blockedErrorIsNotNetworkError():
  assert not issubclass(RequestBlockedError, (OSError, requests.exceptions.RequestException))


def test_requestBuildErrorIsNotHidden(client, fakeTransport):
  with pytest.raises(requests.exceptions.InvalidHeader):
    client.get(API_ID, "/a", headers={"X-Probe": "line\nbreak"})
  assert fakeTransport.sent == []


def test_authIsInjectedWithoutChangingCallerData(fakeTransport):
  headers = {"Accept": "application/json"}
  fakeTransport.reply()
  with makeClient(authInjector=injectFakeAuth) as client:
    client.get(API_ID, "/a", headers=headers)
    assert "Authorization" not in client.session.headers
  assert fakeTransport.sent[0].headers["Authorization"] == f"Bearer {SECRET}"
  assert headers == {"Accept": "application/json"}


def test_withoutInjectorNoAuthIsSent(client, fakeTransport, monkeypatch, tmp_path):
  """환경의 netrc 인증을 붙이지 않는다."""
  netrcFile = tmp_path / "netrc"
  netrcFile.write_text(f"machine api.invalid login user password {SECRET}\n", encoding="utf-8")
  netrcFile.chmod(0o600)
  monkeypatch.setenv("NETRC", str(netrcFile))
  fakeTransport.reply()
  client.get(API_ID, "/a")
  assert "Authorization" not in fakeTransport.sent[0].headers


def test_requestLogsAreMasked(fakeTransport, caplog):
  caplog.set_level(logging.DEBUG)
  fakeTransport.reply(200, f'{{"value": "{SECRET}Body"}}'.encode(), {"Set-Cookie": SECRET})
  with makeClient(authInjector=injectFakeAuth) as client:
    client.get(
      API_ID,
      f"/a?access_token={SECRET}",
      params={"token": SECRET},
      headers={"Cookie": f"sid={SECRET}", "X-Api-Key": SECRET},
    )
  assert SECRET not in caplog.text
  assert MASK in caplog.text
  levels = {record.levelname for record in caplog.records if record.name == "clients.base_client"}
  assert levels == {"INFO", "DEBUG"}
  assert API_ID in caplog.text
  assert "status=200" in caplog.text


@pytest.mark.parametrize("kind", ["connection", "parse"])
def test_failureLogsAreMaskedErrors(client, fakeTransport, caplog, kind):
  if kind == "connection":
    fakeTransport.fail(lambda pool, conn, url: NewConnectionError(conn, f"token={SECRET}"))
  else:
    fakeTransport.reply(200, f"not json {SECRET}".encode())
  result = client.get(API_ID, f"/a?token={SECRET}")
  errors = [record for record in caplog.records if record.levelno == logging.ERROR]
  assert errors
  assert SECRET not in caplog.text
  assert result.errorMessage is None or SECRET not in result.errorMessage


def test_longValuesAreMaskedBeforeTruncation(client, fakeTransport, caplog):
  """자르는 위치(500자)에 비밀값이 걸려도 일부가 남지 않는다."""
  caplog.set_level(logging.DEBUG)
  fakeTransport.reply()
  # 먼저 자르면 '@'가 사라져 URL의 userinfo로 알아볼 수 없는 형식이다.
  longValue = "x" * 480 + f" https://user:{SECRET}@host.invalid/ " + "y" * 600
  client.get(API_ID, "/a", headers={"X-Long": longValue}, params={"q": longValue})
  [record] = [item for item in caplog.records if item.getMessage().startswith("요청 구성")]
  message = record.getMessage()
  assert "Fake" not in caplog.text
  assert MASK in message
  assert "자 중 일부" in message


def test_clientCodeHasNoJudgementOrRetry():
  """clients/에 Assertion, raise_for_status 판정, Retry 설정, QA Result, 서비스 전용 값이 없다."""
  sources = {path.name: path.read_text(encoding="utf-8") for path in CLIENT_DIR.glob("*.py")}
  assert "base_client.py" in sources
  for source in sources.values():
    nodes = list(ast.walk(ast.parse(source)))
    assert not [node for node in nodes if isinstance(node, ast.Assert)]
    names = {node.attr for node in nodes if isinstance(node, ast.Attribute)}
    names |= {node.id for node in nodes if isinstance(node, ast.Name)}
    names |= {node.arg for node in nodes if isinstance(node, ast.keyword)}
    imports = [node for node in nodes if isinstance(node, ast.ImportFrom)]
    names |= {alias.name for node in imports for alias in node.names}
    assert not names & {"raise_for_status", "Retry", "max_retries", "skip", "pytest"}
    assert "wanted" not in source.lower()


def test_clientCodeWaitsOnlyForCallInterval():
  """대기는 승인된 호출 간격(7, 20.5절)을 위해 base_client.py의 CallLimiter 한 곳에만 있다."""
  found = []
  for path in CLIENT_DIR.glob("*.py"):
    for statement in ast.parse(path.read_text(encoding="utf-8")).body:
      for node in ast.walk(statement):
        names = [getattr(node, "attr", None), getattr(node, "id", None)]
        names.extend(alias.name for alias in getattr(node, "names", []) if hasattr(alias, "name"))
        if any(name and "sleep" in name.lower() for name in names):
          found.append((path.name, getattr(statement, "name", type(statement).__name__)))
  assert set(found) == {("base_client.py", "CallLimiter")}
