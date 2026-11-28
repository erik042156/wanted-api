"""요청 경로의 group_id·position_id 노출 검증(AUTOMATION_GUIDE 0.6절 19번, 13, 14.1절).

실제 TC 코드(tests/api)를 같은 프로세스에서 실행하고 터미널, HTML Report, JUnit XML에서 합성 ID를
원문과 복원한 형태(HTML escape, data-jsonblob, URL 인코딩)로 검색한다. urllib3의 실제 송신 코드가
남기는 로그를 재현하도록 _make_request는 대체하지 않고 그 아래의 연결·요청·응답 지점만 대체한다.
대상 지점이 대체되므로 외부 통신은 없고 바깥의 차단 장치도 유지된다. 모든 ID는 합성 값이다.
"""

import html
import io
import json
import logging
import re
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

import pytest
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.exceptions import ConnectTimeoutError, NewConnectionError, ReadTimeoutError
from urllib3.response import HTTPResponse

from clients.base_client import BaseApiClient, CallLimiter, TargetBlockedError
from clients.job_detail_client import buildJobDetailPath
from clients.recommended_group_positions_client import buildPositionsPath
from support.masking import MASK, maskData, maskText

pytestmark = pytest.mark.exposure

# 가짜 전송 fixture가 바꾸기 전의 실제 송신 함수
REAL_MAKE_REQUEST = HTTPConnectionPool._make_request
# 조합 확인의 대상: API-001·002와, 같은 상세 응답을 두 TC가 재사용하는 API-003
MATRIX_TARGETS = ("tests/api/test_api_linkage.py", "tests/api/test_job_detail_targets.py")

GROUP_PATH = "/api/chaos/recruit/v1/positions/recommended-group"
DETAIL_PREFIX = "/api/chaos/jobs/v5/"
# 합성 ID. 특수문자 group_id는 경로에서 percent-encoding된다. 짧은 값은 8자 미만이다.
PLAIN_GROUP_ID = "zqGroupPlain7f3a9c1e5b"
SPECIAL_GROUP_ID = "zqG 합성/식별?#%&\"'<9f8e7d>"
SHORT_GROUP_ID = "zQ7"
POSITION_IDS = (918273, 827364.5125, 736455)
OPTION_SETS = {
  "default": (),
  "levelInfo": ("--log-level=INFO",),
  "levelDebug": ("--log-level=DEBUG", "-rA"),
  "junitAll": ("-o", "junit_logging=all"),
  "junitAllDebug": ("-o", "junit_logging=all", "--log-level=DEBUG", "--tb=long", "-rA"),
}
SCENARIOS = (
  "pass", "positionsRefused", "detailRefused", "connectTimeout", "readTimeout", "guardBlocked",
  "redirectBlocked", "redirectLimit", "callLimit", "unexpectedError",
)
# 실행을 거부하는 live logging 지정
LIVE_LOG_OPTION_SETS = {
  "cliInfo": ("--log-cli-level=INFO",),
  "cliDebug": ("--log-cli-level=DEBUG",),
  "logCli": ("-o", "log_cli=true", "--log-level=DEBUG"),
}


class FakeNetwork:
  """urllib3 연결 객체의 연결·요청·응답 지점을 대신한다. 실패는 지정한 API 경로에서만 일으킨다."""

  def __init__(self, scenario: str, groupId: str, guardError: type) -> None:
    self.scenario = scenario
    self.groupId = groupId
    self.guardError = guardError
    self.paths: list[str] = []
    self.requestedPath = ""
    # Query를 포함한 전송 대상
    self.urls: list[str] = []
    # 상세 요청에 보낼 리다이렉트의 Location. 지정하면 한 번 보낸 뒤의 요청이 리다이렉트 대상이다.
    self.location = ""
    self.failsAfterRedirect = False
    self.isRedirected = False

  def isFailing(self, path: str) -> bool:
    if self.scenario == "positionsRefused":
      return path.endswith("/positions")
    return path.startswith(DETAIL_PREFIX)

  def validate(self, pool, conn) -> None:
    pass

  def request(self, conn, method, url, **kwargs) -> None:
    self.requestedPath = url
    path = urlsplit(url).path
    self.paths.append(path)
    self.urls.append(url)
    if self.isRedirected:
      if self.failsAfterRedirect:
        raise NewConnectionError(conn, f"Failed to establish a new connection: refused ({url})")
      return
    if not self.isFailing(path):
      return
    pool = HTTPSConnectionPool(conn.host)
    if self.scenario in ("positionsRefused", "detailRefused"):
      raise NewConnectionError(conn, f"Failed to establish a new connection: refused ({url})")
    if self.scenario == "connectTimeout":
      raise ConnectTimeoutError(
        conn, f"Connection to {conn.host} timed out. (connect timeout=1.0)"
      )
    if self.scenario == "readTimeout":
      raise ReadTimeoutError(pool, url, "Read timed out. (read timeout=1.0)")
    if self.scenario == "guardBlocked":
      raise self.guardError(f"외부 통신이 차단되었습니다: {url}")
    if self.scenario == "unexpectedError":
      raise RuntimeError(f"예상하지 못한 오류 url={url} path={path}")

  def respond(self, conn) -> HTTPResponse:
    url = self.requestedPath
    path = urlsplit(url).path
    status, headers = 200, {"Content-Type": "application/json"}
    if self.location and not self.isRedirected and path.startswith(DETAIL_PREFIX):
      self.isRedirected = True
      status, headers, body = 302, {"Location": self.location}, {}
    elif self.isRedirected:
      self.isRedirected = False
      body = {"error_code": None, "data": {"job": {}}}
    elif path == GROUP_PATH:
      body = {"error_code": None, "data": {"id": self.groupId}}
    elif path.endswith("/positions"):
      items = [
        {"id": positionId, "additional_apply_type": ["a"]} for positionId in POSITION_IDS
      ]
      body = {"error_code": None, "data": items, "links": {"next": None}, "total": len(items)}
    else:
      body = {"error_code": None, "data": {"job": {}}}
      if self.scenario == "redirectBlocked":
        status, headers = 302, {"Location": f"https://other.invalid{path}"}
      if self.scenario in ("redirectLimit", "callLimit"):
        status, headers = 302, {"Location": url}
    return HTTPResponse(
      body=io.BytesIO(json.dumps(body).encode("utf-8")), headers=headers, status=status,
      version=11, version_string="HTTP/1.1", preload_content=False, decode_content=False,
    )


@pytest.fixture
def installNetwork(monkeypatch, networkGuard):
  def install(scenario: str, groupId: str) -> FakeNetwork:
    network = FakeNetwork(scenario, groupId, networkGuard.blockedError)
    # runApiTests의 가짜 전송 대신 실제 송신 코드를 되돌리고 그 아래 지점을 대체한다.
    monkeypatch.setattr(HTTPConnectionPool, "_make_request", REAL_MAKE_REQUEST)
    monkeypatch.setattr(
      HTTPSConnectionPool, "_validate_conn", lambda pool, conn: network.validate(pool, conn)
    )
    for owner in (HTTPConnection, HTTPSConnection):
      monkeypatch.setattr(
        owner, "request", lambda conn, method, url, **kw: network.request(conn, method, url, **kw)
      )
      monkeypatch.setattr(owner, "getresponse", lambda conn: network.respond(conn))
    return network

  return install


def walkStrings(value):
  if isinstance(value, str):
    yield value
  elif isinstance(value, dict):
    for key, item in value.items():
      yield from walkStrings(key)
      yield from walkStrings(item)
  elif isinstance(value, list):
    for item in value:
      yield from walkStrings(item)


def expandText(text: str) -> str:
  found = [text]
  for blob in re.findall(r'data-jsonblob="([^"]*)"', text):
    found.extend(walkStrings(json.loads(html.unescape(blob))))
  expanded = []
  for item in found:
    unescaped = html.unescape(html.unescape(item))
    expanded.extend((item, unescaped, unquote(unescaped)))
  return "\n".join(expanded)


def findNeedles(groupId: str) -> list[str]:
  """출력에 없어야 하는 문자열. 특수문자 ID는 인코딩 형태와 그 조각도 확인한다.

  8자 미만 ID는 우연히 일치할 수 있어 경로 구간 형태로 찾는다.
  """
  if groupId == SHORT_GROUP_ID:
    return [f"/{groupId}", f"{groupId}/", "918273", "827364", "5125/details", "736455"]
  encoded = quote(groupId, safe="")
  needles = [groupId, encoded, encoded.lower()]
  if groupId == SPECIAL_GROUP_ID:
    needles.extend(("zqG", "9f8e7d", quote("합성"), quote("식별")))
  needles.extend(("918273", "827364", "5125/details", "736455"))
  return needles


def unquoteAll(text: str) -> str:
  return html.unescape(html.unescape(text))


def readOutputs(run, htmlPath: Path) -> dict:
  return {
    "terminal": expandText(run.result.stdout.str() + "\n" + run.result.stderr.str()),
    "html": expandText(htmlPath.read_text(encoding="utf-8")),
    "junit": expandText((run.reportDir / "junit.xml").read_text(encoding="utf-8")),
  }


def runScenario(pytester, runApiTests, installNetwork, scenario, options, groupId, targets):
  """시나리오를 실행하고 합성 ID가 어느 출력에도 없는지 확인한 뒤 전체 출력을 반환한다."""
  network = installNetwork(scenario, groupId)
  htmlPath = pytester.path / "report.html"
  # 시작 검사의 최소치와 같은 상한에서 상세 요청의 리다이렉트로 상한을 넘긴다.
  limits = (
    {"maxCallCount": 3, "compareTargetCount": 1, "allowsExtraCandidateCall": False}
    if scenario == "callLimit" else {}
  )
  run = runApiTests(
    f"--html={htmlPath}", "--self-contained-html", *options, targets=targets, **limits
  )
  # 합성 ID가 실제로 요청 경로에 쓰인 실행이어야 한다.
  assert buildPositionsPath(groupId) in network.paths
  if scenario != "positionsRefused":
    assert buildJobDetailPath(POSITION_IDS[0]) in network.paths
  outputs = readOutputs(run, htmlPath)
  needles = findNeedles(groupId)
  exposed = sorted(
    {(name, needle) for name, text in outputs.items() for needle in needles if needle in text}
  )
  assert exposed == []
  if scenario == "callLimit":
    assert len(network.paths) == 3
    assert "호출 상한" in outputs["junit"]
  return "\n".join(outputs.values())


@pytest.mark.parametrize("options", OPTION_SETS.values(), ids=OPTION_SETS.keys())
@pytest.mark.parametrize("scenario", SCENARIOS)
def test_pathIdentifiersAreNotExposed(pytester, runApiTests, installNetwork, scenario, options):
  combined = runScenario(
    pytester, runApiTests, installNetwork, scenario, options, SPECIAL_GROUP_ID, MATRIX_TARGETS
  )
  # 로그 레벨을 낮추면 경로가 반드시 남으므로, ID만 가리고 경로의 나머지는 유지하는지 확인한다. 그 밖의
  # 옵션은 상황에 따라 경로가 출력되지 않는다.
  if any("log-" in option for option in options):
    assert f"/{MASK}" in combined


@pytest.mark.parametrize("groupId", [PLAIN_GROUP_ID, SHORT_GROUP_ID], ids=["plain", "short"])
@pytest.mark.parametrize("scenario", ["pass", "positionsRefused", "detailRefused", "guardBlocked"])
def test_allTcsDoNotExposeIdentifiers(pytester, runApiTests, installNetwork, scenario, groupId):
  """36개 TC 전체를 가장 많은 출력을 남기는 옵션으로 실행한다."""
  combined = runScenario(
    pytester, runApiTests, installNetwork, scenario, OPTION_SETS["junitAllDebug"], groupId,
    ("tests/api",),
  )
  assert f"{GROUP_PATH}/{MASK}/positions" in combined


@pytest.mark.parametrize("options", LIVE_LOG_OPTION_SETS.values(), ids=LIVE_LOG_OPTION_SETS.keys())
def test_liveLoggingIsRefusedWithoutSendingOrExposing(runApiTests, installNetwork, options):
  """live logging은 요청하기 전에 거부하므로 요청 경로의 ID가 터미널에 나올 수 없다."""
  network = installNetwork("pass", PLAIN_GROUP_ID)
  run = runApiTests(*options)
  output = run.result.stdout.str() + run.result.stderr.str()
  assert run.result.ret == pytest.ExitCode.USAGE_ERROR
  assert "live logging" in output
  assert network.paths == [] and run.cases == {}
  assert [needle for needle in findNeedles(PLAIN_GROUP_ID) if needle in output] == []


def test_urllib3DebugLogIsReproducedAndMasked(pytester, runApiTests, installNetwork):
  """urllib3의 실제 DEBUG 로그가 출력에 있고 ID가 가려진 것을 확인한다."""
  installNetwork("pass", PLAIN_GROUP_ID)
  htmlPath = pytester.path / "report.html"
  run = runApiTests(
    f"--html={htmlPath}", "--self-contained-html", "--log-level=DEBUG", "-o", "junit_logging=all"
  )
  outputs = readOutputs(run, htmlPath)
  for name in ("html", "junit"):
    assert "urllib3.connectionpool" in outputs[name] or "connectionpool.py" in outputs[name], name
    # urllib3의 요청 라인은 경로를 형식과 관계없이 가리고 Method와 Status는 남긴다.
    assert f'"GET {MASK} HTTP/1.1" 200' in unquoteAll(outputs[name]), name


def test_judgementsAndPathCheckAreUnchanged(runApiTests, installNetwork):
  """마스킹은 출력에만 적용하며 요청 경로와 TC-API-030의 경로 확인은 원래 값을 쓴다."""
  network = installNetwork("pass", SPECIAL_GROUP_ID)
  run = runApiTests(targets=("tests/api/test_api_linkage.py",))
  outcome, properties, _ = run.cases["TC-API-030"]
  assert (outcome, properties["qaResult"]) == ("passed", ["Pass"])
  assert network.paths == [GROUP_PATH, buildPositionsPath(SPECIAL_GROUP_ID)]


@pytest.mark.parametrize(
  "groupId", [PLAIN_GROUP_ID, SPECIAL_GROUP_ID, SHORT_GROUP_ID], ids=["plain", "special", "short"]
)
def test_pathSegmentIsMaskedRegardlessOfLength(groupId):
  path = buildPositionsPath(groupId)
  masked = f"{GROUP_PATH}/{MASK}/positions"
  url = f"https://www.wanted.co.kr{path}?offset=0&limit=100"
  assert maskText(path) == masked
  assert maskText(url) == f"https://www.wanted.co.kr{masked}?offset=0&limit=100"
  assert maskText(f"url: {path} (Caused by X)") == f"url: {masked} (Caused by X)"
  assert maskText(maskText(path)) == masked
  assert maskData({"path": [path]}) == {"path": [masked]}
  assert maskText(json.dumps({"path": path})) == json.dumps({"path": masked})


@pytest.mark.parametrize("positionId", [1, 42, 918273, 827364.5125, -7])
def test_positionSegmentIsMasked(positionId):
  path = buildJobDetailPath(positionId)
  masked = f"{DETAIL_PREFIX}{MASK}/details"
  assert maskText(path) == masked
  assert maskText(f'"GET {path} HTTP/1.1" 200') == f'"GET {masked} HTTP/1.1" 200'
  # 접미 경로가 없는 형태도 가린다.
  assert maskText(path.removesuffix("/details")) == masked.removesuffix("/details")


def test_longTextIsMaskedBeforeTruncation():
  path = buildPositionsPath(PLAIN_GROUP_ID)
  for padding in range(0, len(path) + 1, 5):
    text = "x" * (500 - padding) + " " + path
    for keepEnd in (False, True):
      assert PLAIN_GROUP_ID[:4] not in maskText(text, 500, keepEnd=keepEnd)


@pytest.mark.parametrize(
  "text",
  [
    GROUP_PATH,
    f"{GROUP_PATH}?offset=0",
    "경로 /api/chaos/recruit/v1/positions/recommended-group/positions",
    "/api/chaos/jobs/v4/918273/details",
    "공고 918273",
  ],
)
def test_otherTextIsKept(text):
  assert maskText(text) == text


# 등록한 형식 밖의 리다이렉트 경로에 담긴 ID
REDIRECT_ID = "zqRedirect605040302"
ORIGIN = "https://www.wanted.co.kr"
REDIRECT_LOCATIONS = {
  "otherVersion": f"{ORIGIN}/api/chaos/jobs/v4/{REDIRECT_ID}/details",
  "encodedQuery": f"/login?next=%2Fapi%2Fchaos%2Fjobs%2Fv5%2F{REDIRECT_ID}%2Fdetails",
  "noTrailingSlash": f"{GROUP_PATH}/{REDIRECT_ID}",
  "noTrailingSlashQuery": f"{GROUP_PATH}/{REDIRECT_ID}?x=1",
  "doubleSlash": f"{ORIGIN}//api//chaos//jobs//v5//{REDIRECT_ID}//details",
  "pathParameter": f"/api/chaos/jobs/v5/;x/{REDIRECT_ID}/details",
  "queryOnly": f"/next?id={REDIRECT_ID}",
  "unparsable": f"https://www.wanted.co.kr:port/{REDIRECT_ID}",
  "otherOrigin": f"https://other.invalid/x/{REDIRECT_ID}",
}


@pytest.mark.parametrize("fails", [True, False], ids=["thenRefused", "thenSuccess"])
@pytest.mark.parametrize("name", REDIRECT_LOCATIONS)
def test_redirectTargetIsNotLogged(installNetwork, caplog, name, fails):
  network = installNetwork("pass", PLAIN_GROUP_ID)
  network.location = REDIRECT_LOCATIONS[name]
  network.failsAfterRedirect = fails
  caplog.set_level(logging.DEBUG)
  result, blocked = None, None
  with BaseApiClient(ORIGIN, 1.0, True, callLimiter=CallLimiter(10, 0)) as client:
    try:
      result = client.get("API-003", buildJobDetailPath(POSITION_IDS[0]))
    except TargetBlockedError as error:
      blocked = error
  records = "\n".join(f"{item.getMessage()}\n{item.exc_text}" for item in caplog.records)
  assert REDIRECT_ID not in f"{caplog.text}\n{records}\n{result!r}\n{blocked}"
  assert "API-003" in records
  if name in ("unparsable", "otherOrigin"):
    # 차단 동작은 그대로다.
    assert blocked.isRedirect is True
    assert len(network.paths) == 1
    return
  # 리다이렉트는 그대로 따라간다.
  assert len(network.paths) == 2
  assert REDIRECT_ID in network.urls[1]
  assert f'"GET {MASK} HTTP/1.1" 302' in records
  if fails:
    assert result.errorType == "ConnectionError"
    assert result.errorMessage == (
      "예외 타입: ConnectionError > MaxRetryError > NewConnectionError"
    )
    assert "원인=connectionError" in records
  else:
    assert (result.statusCode, result.redirectCount) == (200, 1)
    assert "status=200 redirects=1" in records


@pytest.mark.parametrize("fails", [True, False], ids=["thenRefused", "thenSuccess"])
@pytest.mark.parametrize("name", ["otherVersion", "encodedQuery", "doubleSlash"])
def test_redirectTargetIsNotInReports(pytester, runApiTests, installNetwork, name, fails):
  """실제 TC 코드의 터미널, HTML Report, JUnit XML에도 리다이렉트 대상의 ID가 없다."""
  network = installNetwork("pass", PLAIN_GROUP_ID)
  network.location = REDIRECT_LOCATIONS[name]
  network.failsAfterRedirect = fails
  htmlPath = pytester.path / "report.html"
  run = runApiTests(
    f"--html={htmlPath}", "--self-contained-html", *OPTION_SETS["junitAllDebug"],
    targets=("tests/api/test_job_detail_targets.py",),
  )
  assert any(REDIRECT_ID in url for url in network.urls)
  for outputName, text in readOutputs(run, htmlPath).items():
    assert REDIRECT_ID not in text, outputName
    assert "API-003" in text, outputName


def test_libraryLogKeepsNoTargetOrExceptionMessage(caplog):
  """urllib3의 다른 로그 형식(재시도 경고, 예외 정보)도 URL과 예외 메시지를 남기지 않는다."""
  caplog.set_level(logging.DEBUG)
  logger = logging.getLogger("urllib3.connection")
  try:
    raise ValueError(f"Location: /x/{REDIRECT_ID}")
  except ValueError as error:
    logger.warning(
      "Failed to parse headers (url=%s): %s", f"{ORIGIN}/x/{REDIRECT_ID}", error, exc_info=True
    )
  logger.debug("Incremented Retry for (url='%s'): %r", f"x/{REDIRECT_ID}", 3)
  logger.info("Redirecting %s -> %s", f"/{REDIRECT_ID}", f"next?id={REDIRECT_ID}")
  logger.debug("Starting new HTTPS connection (%d): %s:%s", 1, "www.wanted.co.kr", 443)
  records = [f"{item.getMessage()}\n{item.exc_text}" for item in caplog.records]
  assert len(records) == 4
  assert REDIRECT_ID not in "\n".join(records)
  assert "ValueError" in records[0]
  assert "www.wanted.co.kr:443" in records[3]
