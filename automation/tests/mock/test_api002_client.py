"""API-002 Client, 선행 값 확보, fixture 연결의 Mock 검증(AUTOMATION_GUIDE 6, 8.6, 9절).

외부에 연결하지 않으며 합성 데이터와 합성 group_id만 사용한다. TC-API-9xx는 시험용 ID이며 승인된 TC가
아니다. 시험 테스트의 판정은 코드의 처리 경로 확인용이다.
"""

import json
from pathlib import Path
from urllib.parse import unquote

import pytest
from urllib3.exceptions import NewConnectionError, ReadTimeoutError

from clients.base_client import BaseApiClient, CallLimiter
from clients.recommended_group_positions_client import (
  API_ID,
  RecommendedGroupPositionsClient,
  buildPositionsPath,
  isUsableGroupId,
)

AUTOMATION_DIR = Path(__file__).resolve().parents[2]
API_CONFTEST = AUTOMATION_DIR / "tests" / "api" / "conftest.py"
TEST_BASE_URL = "https://api.invalid"
GROUP_PATH = "/api/chaos/recruit/v1/positions/recommended-group"
GROUP_ID = "synthetic-group-01"
POSITIONS_PATH = f"{GROUP_PATH}/{GROUP_ID}/positions"
PAGE_QUERY = "offset=0&limit=100"

# 두 시험 테스트가 같은 API-002 응답을 요청한다.
PROBE = """
import pytest

from support.response_preconditions import requireNormalJson, requirePrerequisiteValue
from support.result_recorder import Cause


def check(positionsResponse, resultRecorder):
  requirePrerequisiteValue(positionsResponse.groupId, resultRecorder)
  requireNormalJson(positionsResponse.result, resultRecorder, "API-002", Cause.UNKNOWN)
  with resultRecorder.expectedResult():
    assert positionsResponse.result.apiId == "API-002"


def test_first(positionsResponse, resultRecorder):
  \"\"\"TC-API-901\"\"\"
  check(positionsResponse, resultRecorder)
  # 받은 복사본을 바꿔도 다음 테스트에 영향을 주지 않는다.
  positionsResponse.result.data["data"].append("changed")


def test_second(positionsResponse, resultRecorder):
  \"\"\"TC-API-902\"\"\"
  check(positionsResponse, resultRecorder)
  assert positionsResponse.result.data == {"data": []}
"""


def makeLimiter() -> CallLimiter:
  # 활성 Client에 필요한 호출 제한의 시험 값(실행값 아님)
  return CallLimiter(100, 0)


def encode(value) -> bytes:
  return json.dumps(value).encode("utf-8")


def replyJson(transport, value, status: int = 200, contentType: str = "application/json"):
  body = value if isinstance(value, bytes) else encode(value)
  transport.reply(status, body, {"Content-Type": contentType})


def replyGroup(transport, groupId=GROUP_ID, **kwargs):
  replyJson(transport, {"data": {"id": groupId}}, **kwargs)


@pytest.fixture
def runProbe(nestedProject, runApiTests):
  """실제 tests/api/conftest.py를 쓰는 임시 프로젝트에서 시험 테스트를 가짜 전송으로 실행한다."""

  def run(**kwargs):
    root = nestedProject.path
    (root / "pytest.ini").write_text(
      (AUTOMATION_DIR / "pytest.ini").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (root / "tests" / "api" / "conftest.py").write_text(
      API_CONFTEST.read_text(encoding="utf-8"), encoding="utf-8"
    )
    (root / "tests" / "api" / "test_probe.py").write_text(PROBE, encoding="utf-8")
    return runApiTests(projectDir=root, **kwargs)

  return run


def judgements(run) -> list[tuple]:
  names = ("judgementStatus", "qaResult", "cause")
  return [
    (outcome, *(properties[name][0] for name in names))
    for outcome, properties, _ in (run.cases[tcId] for tcId in ("TC-API-901", "TC-API-902"))
  ]


def sentPaths(transport) -> list[str]:
  return [sent.path for sent in transport.sent]


# Client


def sendOnce(fakeTransport, groupId=GROUP_ID, **clientOptions):
  fakeTransport.reply()
  with BaseApiClient(TEST_BASE_URL, 3.0, True, callLimiter=makeLimiter()) as baseClient:
    client = RecommendedGroupPositionsClient(baseClient, **clientOptions)
    result = client.getRecommendedGroupPositions(groupId, client.buildQuery())
    defaultHeaders = dict(baseClient.session.headers)
  [sent] = fakeTransport.sent
  return result, sent, defaultHeaders


@pytest.mark.parametrize("headers", [None, {"X-Probe": "probe"}], ids=["default", "injected"])
def test_requestIsComposedAsApproved(fakeTransport, headers):
  result, sent, defaultHeaders = sendOnce(fakeTransport, headers=headers)
  # 숫자 Query Key는 지정하지 않으면 보내지 않는다.
  assert (sent.method, sent.path) == ("GET", f"{POSITIONS_PATH}?{PAGE_QUERY}")
  assert (sent.connectTimeout, sent.readTimeout) == (3.0, 3.0)
  assert sent.headers == {**defaultHeaders, **(headers or {})}
  assert (result.apiId, API_ID) == ("API-002", "API-002")


def test_injectedNumericKeyIsSentWithEmptyValue(fakeTransport):
  _, sent, _ = sendOnce(fakeTransport, numericKeyProvider=lambda: "1234567890123")
  assert sent.path == f"{POSITIONS_PATH}?{PAGE_QUERY}&1234567890123="


@pytest.mark.parametrize("key", ["", "abc", "12a", "-1", "١٢", 1234, None])
def test_nonNumericKeyIsRejectedBeforeSending(fakeTransport, key):
  with BaseApiClient(TEST_BASE_URL, 1.0, True, callLimiter=makeLimiter()) as baseClient:
    client = RecommendedGroupPositionsClient(baseClient, numericKeyProvider=lambda: key)
    with pytest.raises(ValueError):
      client.buildQuery()
  assert fakeTransport.sent == []


@pytest.mark.parametrize(
  "groupId",
  [
    "a/b", "../x", "x/..", "a?offset=9", "a#b", "a b", "a%2Fb", "%2E%2E", "...", "a&b=c",
    "a;b", "a:b@c", "a\\b", "a\r\nb", "합성 그룹", " ", "a+b",
    # 보조 평면 문자(정상적인 surrogate pair로 전달되는 문자)
    "a\U0001F600b",
  ],
)
def test_groupIdIsEncodedAsSinglePathSegment(fakeTransport, groupId):
  _, sent, _ = sendOnce(fakeTransport, groupId)
  assert (sent.scheme, sent.host) == ("https", "api.invalid")
  path, query = sent.path.split("?")
  assert query == PAGE_QUERY
  prefix, suffix = f"{GROUP_PATH}/", "/positions"
  assert path.startswith(prefix) and path.endswith(suffix)
  segment = path[len(prefix) : -len(suffix)]
  assert "/" not in segment
  assert unquote(segment) == groupId


@pytest.mark.parametrize(
  "groupId",
  [
    "", ".", "..", None, 1, True, [], {},
    # UTF-8로 인코딩할 수 없는 짝 없는 surrogate(단독, 문자 사이, 순서가 뒤바뀐 쌍)
    "\ud800", "a\udfffb", "\udc00\ud800",
  ],
  ids=repr,
)
def test_unusableGroupIdIsRejected(groupId):
  assert isUsableGroupId(groupId) is False
  # 값이 담기는 UnicodeEncodeError가 아니라 값 없는 ValueError여야 한다.
  with pytest.raises(ValueError) as error:
    buildPositionsPath(groupId)
  assert type(error.value) is ValueError


# fixture 연결


def test_responseIsFetchedOnceAndShared(runProbe, fakeTransport):
  """숫자 Query Key가 요청마다 달라도 요청 조건에서 제외해 1회만 호출한다."""
  replyGroup(fakeTransport)
  replyJson(fakeTransport, {"data": []})
  run = runProbe()
  assert judgements(run) == [("passed", "판정", "Pass", "")] * 2
  assert sentPaths(fakeTransport) == [
    GROUP_PATH, f"{POSITIONS_PATH}?{PAGE_QUERY}&1000000000001="
  ]


def test_withoutInjectionNumericKeyIsNotSent(runProbe, fakeTransport):
  replyGroup(fakeTransport)
  replyJson(fakeTransport, {"data": []})
  run = runProbe(injectsNumericKey=False)
  run.result.assert_outcomes(passed=2)
  assert sentPaths(fakeTransport) == [GROUP_PATH, f"{POSITIONS_PATH}?{PAGE_QUERY}"]


def test_groupContentTypeViolationDoesNotStop(runProbe, fakeTransport):
  replyGroup(fakeTransport, contentType="text/html")
  replyJson(fakeTransport, {"data": []})
  run = runProbe()
  run.result.assert_outcomes(passed=2)
  assert len(fakeTransport.sent) == 2


PREREQUISITE_BLOCKED = [("skipped", "판정", "Blocked", "선행 API 실패")] * 2


def assertPositionsNotCalled(run, fakeTransport, expectedGroupSends: int = 1):
  assert judgements(run) == PREREQUISITE_BLOCKED
  assert sentPaths(fakeTransport) == [GROUP_PATH] * expectedGroupSends


@pytest.mark.parametrize("status", [201, 400, 401, 403, 404, 500, 503])
def test_groupNonOkStatusBlocks(runProbe, fakeTransport, status):
  replyGroup(fakeTransport, status=status)
  fakeTransport.reply()
  run = runProbe()
  assertPositionsNotCalled(run, fakeTransport)
  assert f"Status Code {status}" in run.cases["TC-API-901"][1]["reason"][0]


@pytest.mark.parametrize("body", [b"", b"<html></html>", b'{"data": '])
def test_groupUnparsableBodyBlocks(runProbe, fakeTransport, body):
  replyJson(fakeTransport, body)
  fakeTransport.reply()
  assertPositionsNotCalled(runProbe(), fakeTransport)


@pytest.mark.parametrize(
  "errorFactory",
  [
    pytest.param(lambda pool, conn, url: ReadTimeoutError(pool, url, "timed out"), id="timeout"),
    pytest.param(lambda pool, conn, url: NewConnectionError(conn, "refused"), id="refused"),
  ],
)
def test_groupNoResponseBlocks(runProbe, fakeTransport, errorFactory):
  fakeTransport.fail(errorFactory)
  fakeTransport.reply()
  assertPositionsNotCalled(runProbe(), fakeTransport)


def test_groupRedirectLimitBlocks(runProbe, fakeTransport):
  """8.5절 표 밖의 선행 API 요청 실패도 후속 TC는 Blocked다(8.6절)."""
  for _ in range(31):
    fakeTransport.redirect(GROUP_PATH)
  run = runProbe()
  assertPositionsNotCalled(run, fakeTransport, 31)
  assert "tooManyRedirects" in run.cases["TC-API-902"][1]["reason"][0]


def test_groupOtherRequestErrorBlocks(runProbe, fakeTransport):
  fakeTransport.reply(200, b"not gzip", {"Content-Encoding": "gzip"})
  run = runProbe()
  assertPositionsNotCalled(run, fakeTransport)
  assert "requestError" in run.cases["TC-API-901"][1]["reason"][0]


@pytest.mark.parametrize(
  "body",
  [
    [], "text", None, {}, {"data": None}, {"data": []}, {"data": "synthetic"}, {"data": {}},
    {"data": {"id": None}}, {"data": {"id": 98765431}}, {"data": {"id": True}},
    {"data": {"id": []}}, {"data": {"id": {}}}, {"data": {"id": ""}}, {"data": {"id": "."}},
    {"data": {"id": ".."}}, {"data": {"id": "\ud800"}}, {"data": {"id": "98765431\udfff"}},
  ],
  ids=repr,
)
def test_unusableGroupIdBlocks(runProbe, fakeTransport, body):
  replyJson(fakeTransport, body)
  fakeTransport.reply()
  run = runProbe()
  assertPositionsNotCalled(run, fakeTransport)
  reason = run.cases["TC-API-901"][1]["reason"][0]
  assert "data" in reason and "98765431" not in reason


@pytest.mark.parametrize("failsAt", [0, 1], ids=["group", "positions"])
def test_blockedRequestIsNotJudged(runProbe, fakeTransport, failsAt):
  """전송 전 차단은 선행 API든 대상 API든 미판정이며 다시 전송하지 않는다."""
  if failsAt == 1:
    replyGroup(fakeTransport)
  fakeTransport.redirect("https://other.invalid/")
  fakeTransport.reply()
  run = runProbe()
  assert judgements(run) == [("error", "미판정", "", "미확인")] * 2
  assert len(fakeTransport.sent) == failsAt + 1


@pytest.mark.parametrize(
  "status, body, expected",
  [
    (500, {}, ("skipped", "판정", "Blocked", "미확인")),
    (200, b"not json", ("skipped", "판정", "Blocked", "미확인")),
  ],
  ids=["status", "unparsable"],
)
def test_ownResponseFailureIsSharedAndBlocksWithUnknownCause(
  runProbe, fakeTransport, status, body, expected
):
  replyGroup(fakeTransport)
  replyJson(fakeTransport, body, status)
  fakeTransport.reply()
  run = runProbe()
  assert judgements(run) == [expected] * 2
  assert len(fakeTransport.sent) == 2


def test_ownRedirectLimitIsNotJudged(runProbe, fakeTransport):
  replyGroup(fakeTransport)
  for _ in range(31):
    fakeTransport.redirect(POSITIONS_PATH)
  run = runProbe()
  assert judgements(run) == [("failure", "미판정", "", "미확인")] * 2
  assert len(fakeTransport.sent) == 32
