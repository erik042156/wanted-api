"""TC-API-030의 실제 테스트 코드 판정 경로 검증(AUTOMATION_GUIDE 8.3, 8.5, 8.6, 8.8, 20.1절).

tests/api의 TC 코드를 가짜 전송으로 실행해 통제한 입력의 의도한 판정과 실제 판정을 대조한다. 여기의
Pass·Fail·Blocked·N/A는 코드 검증용이며 실제 서비스의 결과가 아니다. 모든 입력은 합성 데이터와 합성
ID이며, 오류 응답은 처리 경로를 확인하기 위한 것이고 실제 서비스 동작이나 새로운 기대결과가 아니다.

미검증: '확인된 환경 문제' Blocked 경로. 판별 방법이 [미확정]이라 구현하지 않았다.
"""

import json

import pytest
from urllib3.exceptions import NewConnectionError, ReadTimeoutError

from clients import recommended_group_positions_client as positionsClient
from clients.base_client import BaseApiClient, CallLimiter

TARGET_FILE = "tests/api/test_api_linkage.py"
TARGET = f"{TARGET_FILE}::test_recommendedGroupIdLinkage"
TC_ID = "TC-API-030"
GROUP_PATH = "/api/chaos/recruit/v1/positions/recommended-group"
GROUP_ID = "synthetic-group-01"
POSITIONS_PATH = f"{GROUP_PATH}/{GROUP_ID}/positions"
MARKER = "probe-response-value-6190"

# (pytest 결과, 판정 상태, QA Result, 원인)
PASS = ("passed", "판정", "Pass", "")
FAIL = ("failure", "판정", "Fail", "Assertion 실패")
STATUS_FAIL = ("failure", "판정", "Fail", "미확인")
BLOCKED = ("skipped", "판정", "Blocked", "미확인")
PREREQUISITE = ("skipped", "판정", "Blocked", "선행 API 실패")
DECLARED = ("failure", "미판정", "", "미확인")
SETUP_ERROR = ("error", "미판정", "", "미확인")

REMOVE = object()


def positionsBody(**changes) -> dict:
  body = {"error_code": None, "message": "synthetic", "data": [{"id": 987650001}], **changes}
  return {name: value for name, value in body.items() if value is not REMOVE}


def replyJson(transport, value, status: int = 200, contentType: str = "application/json"):
  body = value if isinstance(value, bytes) else json.dumps(value).encode("utf-8")
  transport.reply(status, body, {"Content-Type": contentType})


def replyGroup(transport, groupId=GROUP_ID):
  replyJson(transport, {"data": {"id": groupId}})


def runTc(runApiTests, *options):
  return runApiTests(*options, targets=(TARGET,))


def judgement(run, tcId: str = TC_ID) -> tuple:
  outcome, properties, _ = run.cases[tcId]
  values = [properties[name] for name in ("judgementStatus", "qaResult", "cause")]
  assert all(len(value) == 1 for value in values)
  return (outcome, *(value[0] for value in values))


def messageOf(run) -> str:
  return run.cases[TC_ID][2]


def reported(run, path: str) -> bool:
  """실패 메시지에 해당 위치의 위반이 있는지 확인한다(메시지의 소스 표시와 구분한다)."""
  return f"Violation(path='{path}'" in messageOf(run)


def sentPaths(transport) -> list[str]:
  return [sent.path.split("?")[0] for sent in transport.sent]


def assertNoValues(run):
  for _, recorded, message in run.cases.values():
    text = message + repr(recorded)
    assert GROUP_ID not in text and MARKER not in text


def test_passWithOneCallPerApi(runApiTests, fakeTransport):
  replyGroup(fakeTransport)
  replyJson(fakeTransport, positionsBody())
  run = runTc(runApiTests)
  assert judgement(run) == PASS
  assert sentPaths(fakeTransport) == [GROUP_PATH, POSITIONS_PATH]
  assert fakeTransport.sent[1].path.startswith(f"{POSITIONS_PATH}?offset=0&limit=100")
  assertNoValues(run)


@pytest.mark.parametrize(
  "groupId",
  ["a/b", "a b+c", "a%2Fb", "a?b#c&d", "한글-id", "~_-.x", "...", "a;b=c:@!$'()*,"],
)
def test_specialGroupIdIsSentWithoutChange(runApiTests, fakeTransport, groupId):
  replyGroup(fakeTransport, groupId)
  replyJson(fakeTransport, positionsBody())
  assert judgement(runTc(runApiTests)) == PASS
  assert len(fakeTransport.sent) == 2


@pytest.mark.parametrize(
  "path",
  [
    f"{GROUP_PATH}/synthetic-group-02/positions",
    f"{GROUP_PATH}/{GROUP_ID.upper()}/positions",
    f"{GROUP_PATH}/{GROUP_ID}%20/positions",
    f"{GROUP_PATH}/{GROUP_ID}",
    f"{GROUP_PATH}/positions",
    f"{GROUP_PATH}/{GROUP_ID}/extra/positions",
    f"/other/{GROUP_ID}/positions",
  ],
)
@pytest.mark.parametrize("status", [200, 500])
def test_changedRequestPathFails(runApiTests, fakeTransport, monkeypatch, path, status):
  """요청 Path를 바꾸는 오류를 통제 입력으로 만들어 첫 번째 기대결과의 판정을 확인한다."""
  monkeypatch.setattr(positionsClient, "buildPositionsPath", lambda groupId: path)
  replyGroup(fakeTransport)
  replyJson(fakeTransport, positionsBody(), status)
  run = runTc(runApiTests)
  assert judgement(run) == (FAIL if status == 200 else STATUS_FAIL)
  assert reported(run, "요청 경로의 group_id")
  assert reported(run, "statusCode") is (status != 200)
  assertNoValues(run)


@pytest.mark.parametrize("status", [201, 400, 401, 403, 404, 500, 503])
@pytest.mark.parametrize("body", [positionsBody(error_code=MARKER, data=MARKER), b"not json"])
def test_statusViolationFailsWithoutJudgingBody(runApiTests, fakeTransport, status, body):
  replyGroup(fakeTransport)
  replyJson(fakeTransport, body, status)
  run = runTc(runApiTests)
  assert judgement(run) == STATUS_FAIL
  assert reported(run, "statusCode") and not reported(run, "error_code")
  assertNoValues(run)


def test_emptyNoContentStatusFails(runApiTests, fakeTransport):
  replyGroup(fakeTransport)
  replyJson(fakeTransport, b"", 204)
  assert judgement(runTc(runApiTests)) == STATUS_FAIL


@pytest.mark.parametrize("body", [b"not json", b"", b"<html></html>"])
def test_unparsableBodyIsBlocked(runApiTests, fakeTransport, body):
  replyGroup(fakeTransport)
  replyJson(fakeTransport, body)
  assert judgement(runTc(runApiTests)) == BLOCKED


@pytest.mark.parametrize("body", [[], [MARKER], MARKER, 0, False, None])
def test_topLevelNotObjectFails(runApiTests, fakeTransport, body):
  replyGroup(fakeTransport)
  replyJson(fakeTransport, body)
  run = runTc(runApiTests)
  assert judgement(run) == FAIL
  assert reported(run, "(최상위)")
  assertNoValues(run)


@pytest.mark.parametrize("value", [REMOVE, 0, False, "", MARKER, {}, []])
def test_errorCodeViolationFails(runApiTests, fakeTransport, value):
  replyGroup(fakeTransport)
  replyJson(fakeTransport, positionsBody(error_code=value))
  run = runTc(runApiTests)
  assert judgement(run) == FAIL
  assert reported(run, "error_code")
  assertNoValues(run)


@pytest.mark.parametrize("value", [REMOVE, None, {}, MARKER, 0, False])
def test_dataViolationFails(runApiTests, fakeTransport, value):
  replyGroup(fakeTransport)
  replyJson(fakeTransport, positionsBody(data=value))
  run = runTc(runApiTests)
  assert judgement(run) == FAIL
  assert reported(run, "data")
  assertNoValues(run)


def test_everyViolationIsReportedTogether(runApiTests, fakeTransport, monkeypatch):
  monkeypatch.setattr(
    positionsClient, "buildPositionsPath", lambda groupId: f"{GROUP_PATH}/other/positions"
  )
  replyGroup(fakeTransport)
  replyJson(fakeTransport, {"error_code": MARKER, "data": {}})
  run = runTc(runApiTests)
  assert judgement(run) == FAIL
  for name in ("요청 경로의 group_id", "error_code", "data"):
    assert reported(run, name)
  assertNoValues(run)


@pytest.mark.parametrize(
  "body, contentType",
  [
    (positionsBody(data=[]), "application/json"),
    (positionsBody(data=[1, MARKER]), "application/json"),
    (positionsBody(message=REMOVE), "application/json"),
    (positionsBody(), "text/html"),
    (positionsBody(), ""),
  ],
)
def test_itemsOutsideExpectedResultDoNotFail(runApiTests, fakeTransport, body, contentType):
  replyGroup(fakeTransport)
  replyJson(fakeTransport, body, contentType=contentType)
  assert judgement(runTc(runApiTests)) == PASS


@pytest.mark.parametrize("failure", ["timeout", "refused", "redirectLimit"])
def test_noResponseIsNotJudged(runApiTests, fakeTransport, failure):
  replyGroup(fakeTransport)
  if failure == "timeout":
    fakeTransport.fail(lambda pool, conn, url: ReadTimeoutError(pool, url, "timed out"))
  elif failure == "refused":
    fakeTransport.fail(lambda pool, conn, url: NewConnectionError(conn, "refused"))
  else:
    for _ in range(31):
      fakeTransport.redirect(POSITIONS_PATH)
  assert judgement(runTc(runApiTests)) == DECLARED


def test_blockedRequestIsNotJudged(runApiTests, fakeTransport):
  replyGroup(fakeTransport)
  fakeTransport.redirect("https://other.invalid/")
  fakeTransport.reply()
  assert judgement(runTc(runApiTests)) == SETUP_ERROR
  assert len(fakeTransport.sent) == 2


def test_sameTargetRedirectKeepsFirstRequestPath(runApiTests, fakeTransport):
  replyGroup(fakeTransport)
  fakeTransport.redirect(f"{GROUP_PATH}/moved")
  replyJson(fakeTransport, positionsBody())
  assert judgement(runTc(runApiTests)) == PASS


@pytest.mark.parametrize(
  "prepare",
  [
    lambda transport: replyJson(transport, {}, 500),
    lambda transport: replyJson(transport, b"not json"),
    lambda transport: replyJson(transport, {"data": {}}),
    lambda transport: replyGroup(transport, None),
    lambda transport: replyGroup(transport, 1),
    lambda transport: replyGroup(transport, ""),
    lambda transport: replyGroup(transport, ".."),
    lambda transport: transport.fail(
      lambda pool, conn, url: ReadTimeoutError(pool, url, "timed out")
    ),
  ],
  ids=["500", "unparsable", "missing", "null", "number", "empty", "dots", "timeout"],
)
def test_prerequisiteFailureBlocksWithoutPositionsCall(runApiTests, fakeTransport, prepare):
  prepare(fakeTransport)
  fakeTransport.reply()
  assert judgement(runTc(runApiTests)) == PREREQUISITE
  assert sentPaths(fakeTransport) == [GROUP_PATH]


def test_sharesResponseWithPositionTcs(runApiTests, fakeTransport):
  replyGroup(fakeTransport)
  replyJson(fakeTransport, positionsBody())
  fakeTransport.reply()
  run = runApiTests(targets=("tests/api/test_recommended_group_positions.py", TARGET))
  assert judgement(run) == PASS
  assert len(run.cases) == 11
  assert sentPaths(fakeTransport) == [GROUP_PATH, POSITIONS_PATH]


@pytest.mark.parametrize("scenario", ["pass", "fail", "status", "blocked"])
def test_reportsHaveNoGroupIdOrResponseValues(pytester, runApiTests, fakeTransport, scenario):
  body, status, expected = {
    "pass": (positionsBody(data=[MARKER]), 200, PASS),
    "fail": (positionsBody(error_code=MARKER, data=MARKER), 200, FAIL),
    "status": ({"message": MARKER}, 500, STATUS_FAIL),
    "blocked": (MARKER.encode(), 200, BLOCKED),
  }[scenario]
  replyGroup(fakeTransport)
  replyJson(fakeTransport, body, status)
  htmlPath = pytester.path / "report.html"
  run = runTc(runApiTests, f"--html={htmlPath}", "--self-contained-html")
  assert judgement(run) == expected
  texts = [run.result.stdout.str(), run.result.stderr.str()]
  texts.extend(
    path.read_text(encoding="utf-8") for path in (run.reportDir / "junit.xml", htmlPath)
  )
  assert not any(GROUP_ID in text or MARKER in text for text in texts)


# 요청 결과 객체의 요청 Path


def test_requestPathIsFirstSentPathAndHiddenFromRepr(fakeTransport):
  fakeTransport.redirect("/second")
  fakeTransport.reply()
  # 활성 Client에 필요한 호출 제한의 시험 값(실행값 아님)
  with BaseApiClient(
    "https://example.invalid", 1.0, True, callLimiter=CallLimiter(100, 0)
  ) as client:
    result = client.get("API-000", "/first/a%2Fb", params={"q": "1"})
  assert result.requestPath == "/first/a%2Fb"
  assert "/first" not in repr(result)


def test_requestPathIsAbsentWithoutResponse(fakeTransport):
  fakeTransport.fail(lambda pool, conn, url: ReadTimeoutError(pool, url, "timed out"))
  # 활성 Client에 필요한 호출 제한의 시험 값(실행값 아님)
  with BaseApiClient(
    "https://example.invalid", 1.0, True, callLimiter=CallLimiter(100, 0)
  ) as client:
    assert client.get("API-000", "/first").requestPath is None


@pytest.mark.parametrize(
  "path, expected",
  [
    (f"{GROUP_PATH}/a%2Fb/positions", "a/b"),
    (f"{GROUP_PATH}/a/b/positions", None),
    (f"{GROUP_PATH}/a", None),
    ("/a/positions", None),
  ],
)
def test_readGroupId(path, expected):
  assert positionsClient.readGroupId(path) == expected
