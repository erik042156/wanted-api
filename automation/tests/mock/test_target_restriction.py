"""대상 제한과 리다이렉트 차단의 Mock 검증.

전송은 fakeTransport가 대신하며 Requests의 실제 리다이렉트 처리 경로를 거친다. 대상은 예약
도메인(.invalid)과 문서용 주소만 사용하므로 차단이 실패해도 실제 서비스에 도달하지 않는다.
"""

import logging

import pytest
import requests

from clients.base_client import (
  BaseApiClient,
  CallLimiter,
  RequestFailureCause,
  TargetBlockedError,
  parseOrigin,
)

BASE_URL = "https://api.invalid"
OTHER = "https://other.invalid"
TEST_TIMEOUT_SECONDS = 1  # 시험 값(실행 설정 아님)
SECRET = "FakeSecret0123456789"
API_ID = "API-000"


def injectFakeAuth(request) -> None:
  request.headers["Authorization"] = f"Bearer {SECRET}"
  request.headers["X-Session-Token"] = SECRET


@pytest.fixture
def injectedUrls():
  return []


@pytest.fixture
def client(injectedUrls):
  def injector(request):
    injectedUrls.append(request.url)
    injectFakeAuth(request)

  with BaseApiClient(
    BASE_URL, TEST_TIMEOUT_SECONDS, isExecutionEnabled=True, authInjector=injector,
    callLimiter=CallLimiter(100, 0),  # 활성 Client에 필요한 호출 제한의 시험 값(실행값 아님)
  ) as instance:
    yield instance


def sentTargets(transport) -> list[tuple]:
  return [(sent.scheme, sent.host, sent.port) for sent in transport.sent]


ALLOWED_TARGET = ("https", "api.invalid", 443)


def describeUrl(url: str) -> str:
  """테스트 ID는 마스킹되지 않으므로 userinfo 형식으로 보이지 않게 표기한다."""
  return url.replace("@", "(at)")


@pytest.mark.parametrize(
  "url",
  [
    f"{OTHER}/a",
    "https://sub.api.invalid/a",
    "https://api.invalid.other.invalid/a",
    "https://api.invalid./a",
    "http://api.invalid/a",
    "http://api.invalid:443/a",
    "https://api.invalid:80/a",
    "https://api.invalid:8443/a",
    "https://user:pass@api.invalid/a",
    "https://api.invalid@other.invalid/a",
    "https://other.invalid@api.invalid/a",
    "https://other.invalid\\@api.invalid/a",
    "https://192.0.2.1/a",
    "https://[2001:db8::1]/a",
  ],
  ids=describeUrl,
)
def test_otherTargetIsBlockedBeforeSend(client, fakeTransport, injectedUrls, url):
  with pytest.raises(TargetBlockedError) as errorInfo:
    client.session.get(url)
  assert errorInfo.value.isRedirect is False
  assert fakeTransport.sent == []
  assert injectedUrls == []


@pytest.mark.parametrize(
  "url", ["HTTPS://API.INVALID/a", "https://Api.Invalid:443/a", "https://api.invalid:443/a?b=1#c"]
)
def test_caseAndDefaultPortAreSameTarget(client, fakeTransport, url):
  fakeTransport.reply()
  client.session.get(url)
  assert sentTargets(fakeTransport) == [ALLOWED_TARGET]


@pytest.mark.parametrize(
  "url", ["https://api.invalid:0/a", "https://api.invalid\\@other.invalid/a"], ids=describeUrl
)
def test_urlNormalizedByRequestsStaysOnTarget(client, fakeTransport, url):
  """Requests가 전송 전에 대상 URL로 정규화하는 형식은 설정한 대상으로만 전송된다."""
  fakeTransport.reply()
  client.session.get(url)
  assert sentTargets(fakeTransport) == [ALLOWED_TARGET]


@pytest.mark.parametrize(
  ("baseUrl", "port"),
  [
    ("https://API.invalid:443/", 443),
    ("http://api.invalid", 80),
    ("https://api.invalid:8443", 8443),
  ],
)
def test_configuredPortIsUsed(fakeTransport, baseUrl, port):
  fakeTransport.reply()
  with BaseApiClient(
    baseUrl, TEST_TIMEOUT_SECONDS, isExecutionEnabled=True, callLimiter=CallLimiter(100, 0)
  ) as client:
    client.get(API_ID, "/a")
  assert [(sent.host, sent.port, sent.path) for sent in fakeTransport.sent] == [
    ("api.invalid", port, "/a")
  ]


@pytest.mark.parametrize(
  "path",
  [
    f"{OTHER}/a", f"{BASE_URL}/a", "//other.invalid/a", "/\\other.invalid/a", "@other.invalid/a",
    ".other.invalid/a", ":8443/a", "a/b", "", " /a", None,
  ],
)
def test_pathCannotChangeTarget(client, fakeTransport, injectedUrls, path):
  with pytest.raises(TargetBlockedError):
    client.get(API_ID, path)
  assert fakeTransport.sent == []
  assert injectedUrls == []


@pytest.mark.parametrize(
  "path", ["/redirect?to=https://other.invalid/a", "/@other.invalid", "/a/../b"]
)
def test_pathContentStaysOnTarget(client, fakeTransport, path):
  fakeTransport.reply()
  client.get(API_ID, path)
  assert sentTargets(fakeTransport) == [ALLOWED_TARGET]


@pytest.mark.parametrize(
  "headers",
  [
    {"Host": "other.invalid"},
    {"host": "other.invalid"},
    {"HOST": "api.invalid:8443"},
    {"Host": "api.invalid@other.invalid"},
    {"Host": "other.invalid@api.invalid"},
    {"Host": "api.invalid/path"},
    {"Host": ""},
    {b"Host": "other.invalid"},
    {"Host ": "other.invalid"},
  ],
)
def test_otherHostHeaderIsBlocked(client, fakeTransport, injectedUrls, headers):
  with pytest.raises(TargetBlockedError):
    client.get(API_ID, "/a", headers=headers)
  assert fakeTransport.sent == []
  assert injectedUrls == []


@pytest.mark.parametrize("value", ["api.invalid", "API.INVALID", "api.invalid:443"])
def test_matchingHostHeaderIsAllowed(client, fakeTransport, value):
  fakeTransport.reply()
  client.get(API_ID, "/a", headers={"Host": value})
  assert fakeTransport.sent[0].headers["Host"] == value


def test_sessionHostHeaderIsChecked(client, fakeTransport):
  client.session.headers["Host"] = "other.invalid"
  with pytest.raises(TargetBlockedError):
    client.get(API_ID, "/a")
  assert fakeTransport.sent == []


@pytest.mark.parametrize(
  "tamper",
  [
    lambda request: setattr(request, "url", f"{OTHER}/a"),
    lambda request: request.headers.__setitem__("Host", "other.invalid"),
  ],
  ids=["url", "hostHeader"],
)
def test_authInjectorCannotChangeTarget(fakeTransport, tamper):
  with BaseApiClient(
    BASE_URL, TEST_TIMEOUT_SECONDS, isExecutionEnabled=True, authInjector=tamper,
    callLimiter=CallLimiter(100, 0),
  ) as client, pytest.raises(TargetBlockedError):
    client.get(API_ID, "/a")
  assert fakeTransport.sent == []


@pytest.mark.parametrize(
  "name",
  ["HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"],
)
def test_environmentProxyIsIgnored(client, fakeTransport, monkeypatch, name):
  monkeypatch.setenv(name, "http://proxy.invalid:3128")
  monkeypatch.delenv("NO_PROXY", raising=False)
  monkeypatch.delenv("no_proxy", raising=False)
  fakeTransport.reply()
  client.get(API_ID, "/a")
  assert sentTargets(fakeTransport) == [ALLOWED_TARGET]


@pytest.mark.parametrize("key", ["https", "all", "https://api.invalid"])
@pytest.mark.parametrize("where", ["session", "request"])
def test_explicitProxyIsBlocked(client, fakeTransport, key, where):
  proxies = {key: "http://proxy.invalid:3128"}
  with pytest.raises(TargetBlockedError):
    if where == "session":
      client.session.proxies.update(proxies)
      client.get(API_ID, "/a")
    else:
      client.session.get(f"{BASE_URL}/a", proxies=proxies)
  assert fakeTransport.sent == []


CROSS_TARGET_LOCATIONS = [
  f"{OTHER}/b",
  "//other.invalid/b",
  "http://api.invalid/b",
  "https://api.invalid:8443/b",
  "https://sub.api.invalid/b",
  "https://api.invalid./b",
  "https://api.invalid@other.invalid/b",
  "https://other.invalid@api.invalid/b",
  "https://user:pass@api.invalid/b",
  "https://other.invalid\\@api.invalid/b",
  "https://api.invalid\\@other.invalid/b",
  "https://api.invalid%2f@other.invalid/b",
  "https://192.0.2.1/b",
  "https://[2001:db8::1]/b",
  "https://api.invalid:99999/b",
  "https://api.invalid:port/b",
  "https://[broken/b",
  "ftp://other.invalid/b",
  "file:///etc/hosts",
  "HTTPS://OTHER.INVALID/b",
]


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
@pytest.mark.parametrize("location", [f"{OTHER}/b", "//other.invalid/b"])
def test_everyRedirectStatusIsChecked(client, fakeTransport, status, location):
  fakeTransport.redirect(location, status)
  fakeTransport.reply()
  with pytest.raises(TargetBlockedError) as errorInfo:
    client.get(API_ID, "/a")
  assert errorInfo.value.isRedirect is True
  assert sentTargets(fakeTransport) == [ALLOWED_TARGET]


@pytest.mark.parametrize("location", CROSS_TARGET_LOCATIONS, ids=describeUrl)
def test_crossTargetRedirectIsNotSent(client, fakeTransport, injectedUrls, location):
  fakeTransport.redirect(location)
  fakeTransport.reply()
  with pytest.raises(TargetBlockedError) as errorInfo:
    client.get(API_ID, "/a")
  assert errorInfo.value.isRedirect is True
  assert sentTargets(fakeTransport) == [ALLOWED_TARGET]
  assert len(fakeTransport.outcomes) == 1
  # 인증 주입은 대상을 확인한 첫 요청에만 수행했다.
  assert injectedUrls == [f"{BASE_URL}/a"]


@pytest.mark.parametrize(
  "locations",
  [
    ["/b", f"{OTHER}/c"],
    ["b", "/c", "//other.invalid/d"],
    [f"{BASE_URL}/b", "c", "http://api.invalid/d"],
  ],
  ids=["relativeThenAbsolute", "thenSchemeRelative", "thenDowngrade"],
)
def test_chainedRedirectStopsAtOtherTarget(client, fakeTransport, locations):
  for location in locations:
    fakeTransport.redirect(location)
  fakeTransport.reply()
  with pytest.raises(TargetBlockedError) as errorInfo:
    client.get(API_ID, "/a")
  assert errorInfo.value.isRedirect is True
  assert sentTargets(fakeTransport) == [ALLOWED_TARGET] * len(locations)


@pytest.mark.parametrize(
  ("location", "expectedPath"),
  [
    ("/b", "/b"),
    ("b", "/dir/b"),
    ("../b", "/b"),
    ("?page=2", "/dir/a?page=2"),
    (f"{BASE_URL}/b", "/b"),
    ("//api.invalid/b", "/b"),
    ("HTTPS://API.INVALID:443/b", "/b"),
    ("/\\other.invalid/b", "/%5Cother.invalid/b"),
  ],
)
def test_sameTargetRedirectIsFollowed(client, fakeTransport, injectedUrls, location, expectedPath):
  """같은 대상 안의 리다이렉트는 Requests 기본 동작대로 따라가며 전송이 늘어난다."""
  fakeTransport.redirect(location)
  fakeTransport.reply(200, b'{"ok": true}')
  result = client.get(API_ID, "/dir/a")
  assert result.statusCode == 200
  assert result.data == {"ok": True}
  assert result.redirectCount == 1
  assert sentTargets(fakeTransport) == [ALLOWED_TARGET] * 2
  assert fakeTransport.sent[1].path == expectedPath
  assert fakeTransport.sent[1].headers["Authorization"] == f"Bearer {SECRET}"
  assert len(injectedUrls) == 2


@pytest.mark.parametrize("location", ["https:///other.invalid/b", "https:other.invalid/b"])
def test_hostlessLocationStaysOnTarget(client, fakeTransport, location):
  """host가 없는 Location은 Requests가 상대 경로로 해석해 설정한 대상으로만 전송한다."""
  fakeTransport.redirect(location)
  fakeTransport.reply()
  client.get(API_ID, "/a")
  assert sentTargets(fakeTransport) == [ALLOWED_TARGET] * 2
  assert fakeTransport.sent[1].path == "/other.invalid/b"


def test_redirectLimitKeepsRequestsDefault(client, fakeTransport):
  limit = requests.Session().max_redirects
  assert client.session.max_redirects == limit
  for _ in range(limit + 1):
    fakeTransport.redirect("/again")
  result = client.get(API_ID, "/a")
  assert result.failureCause is RequestFailureCause.TOO_MANY_REDIRECTS
  assert result.hasResponse is False
  assert len(fakeTransport.sent) == limit + 1


def test_directSessionRedirectIsAlsoBlocked(client, fakeTransport):
  fakeTransport.redirect(f"{OTHER}/b")
  fakeTransport.reply()
  with pytest.raises(TargetBlockedError):
    client.session.get(f"{BASE_URL}/a")
  assert len(fakeTransport.sent) == 1


def test_unfollowedRedirectDoesNotSendNext(client, fakeTransport):
  fakeTransport.redirect(f"{OTHER}/b")
  response = client.session.get(f"{BASE_URL}/a", allow_redirects=False)
  assert response.status_code == 302
  assert len(fakeTransport.sent) == 1


def test_blockMessageAndLogHideLocationDetail(client, fakeTransport, caplog):
  caplog.set_level(logging.DEBUG)
  fakeTransport.redirect(f"https://user:{SECRET}@other.invalid/{SECRET}?token={SECRET}")
  with pytest.raises(TargetBlockedError) as errorInfo:
    client.get(API_ID, "/a")
  error = errorInfo.value
  assert error.target == "https://other.invalid"
  for text in (str(error), repr(error), caplog.text):
    assert SECRET not in text
  blockLogs = [record for record in caplog.records if record.getMessage().startswith("요청 차단")]
  assert [record.levelno for record in blockLogs] == [logging.ERROR]
  assert "리다이렉트" in blockLogs[0].getMessage()


def test_unparsableLocationDoesNotLeakValue(client, fakeTransport):
  fakeTransport.redirect(f"https://[{SECRET}/b")
  with pytest.raises(TargetBlockedError) as errorInfo:
    client.get(API_ID, "/a")
  assert SECRET not in str(errorInfo.value)
  assert errorInfo.value.__suppress_context__ is True


@pytest.mark.parametrize(
  "url",
  [
    "https://api.invalid\t/a", "https://api.invalid\n/a", "https://api.invalid /a",
    "https://Kpi.invalid/a", "https://api.invalid%2eother.invalid/a", "mailto:a", None, b"x",
  ],
)
def test_unverifiableUrlNeverMatchesTarget(url):
  assert parseOrigin(url) != parseOrigin(BASE_URL)
