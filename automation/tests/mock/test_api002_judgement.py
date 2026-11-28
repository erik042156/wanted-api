"""API-002 TC의 실제 테스트 코드 판정 경로 검증(AUTOMATION_GUIDE 8.3, 8.5, 8.6, 20.1절).

tests/api의 TC 코드를 가짜 전송으로 실행해 통제한 입력의 의도한 판정과 실제 판정을 대조한다. 여기의
Pass·Fail·Blocked·N/A는 코드 검증용이며 실제 서비스의 결과가 아니다. 모든 입력은 합성 데이터와 합성
group_id이며, 오류 응답은 처리 경로를 확인하기 위한 것이고 실제 서비스 동작이나 새로운 기대결과가
아니다.

미검증: '확인된 환경 문제' Blocked 경로. 판별 방법이 [미확정]이라 구현하지 않았다.
"""

import copy
import json

import pytest

from support.secret_registry import SECRETS
from urllib3.exceptions import ConnectTimeoutError, NewConnectionError, ReadTimeoutError

TARGET_FILE = "tests/api/test_recommended_group_positions.py"
GROUP_PATH = "/api/chaos/recruit/v1/positions/recommended-group"
GROUP_ID = "synthetic-group-01"
POSITIONS_PATH = f"{GROUP_PATH}/{GROUP_ID}/positions"

# TC ID 끝 3자리별 (테스트 함수 이름, Risk ID)
TCS = {
  "007": ("test_recommendedGroupPositionsResponse", ["RI-API-005", "RI-API-010"]),
  "008": ("test_recommendedGroupPositionsTopLevelStructure", ["RI-API-005"]),
  "009": ("test_recommendedGroupPositionsElementStructure", ["RI-API-005"]),
  "010": ("test_recommendedGroupPositionsIdUniqueness", ["RI-API-006"]),
  "011": ("test_recommendedGroupPositionsSinglePageCount", ["RI-API-007"]),
  "012": ("test_recommendedGroupPositionsScoreType", ["RI-API-008"]),
  "013": ("test_recommendedGroupPositionsScoreStructure", ["RI-API-008"]),
  "014": ("test_recommendedGroupPositionsApplyTypeType", ["RI-API-008"]),
  "015": ("test_recommendedGroupPositionsApplyTypeElements", ["RI-API-008"]),
  "034": ("test_recommendedGroupPositionsTotalConsistency", ["RI-API-007"]),
}
# data 요소가 필요한 TC(조건부 제외)
ELEMENT_TCS = ("009", "010", "012", "014")
CONDITIONAL_TCS = ("013", "015")
RECORD_NAMES = ("dataLength", "total", "linksTotal", "linksNextState")

# (pytest 결과, 판정 상태, QA Result, 원인)
PASS = ("passed", "판정", "Pass", "")
FAIL = ("failure", "판정", "Fail", "Assertion 실패")
FAIL_UNKNOWN = ("failure", "판정", "Fail", "미확인")
BLOCKED = ("skipped", "판정", "Blocked", "미확인")
NOT_APPLICABLE = ("skipped", "판정", "N/A", "")
PREREQUISITE = ("skipped", "판정", "Blocked", "선행 API 실패")
DECLARED = ("failure", "미판정", "", "미확인")
SETUP_ERROR = ("error", "미판정", "", "미확인")

REMOVE = object()


def makePosition(index: int) -> dict:
  """모든 TC의 기대결과를 충족하는 합성 목록 요소."""
  return {
    "id": 900000 + index,
    "category_parent_id": 1,
    "status": "synthetic-status",
    "position": "synthetic-position",
    "employment_type": "synthetic-type",
    "is_bookmark": False,
    "title_img": {"origin": "synthetic-origin", "thumb": "synthetic-thumb"},
    "address": {"location": "synthetic-location", "district": "synthetic-district"},
    "reward": {"formatted_total": "synthetic-reward"},
    "career": {"annual_from": 0, "annual_to": 1},
    "company": {"id": 800000 + index, "name": "synthetic-company"},
    "ai_score_id": None,
    "score": {
      "apply_score": 0.1,
      "pass_score": 0.2,
      "sorting_score": 3,
      "model_version": "synthetic-model",
    },
    "additional_apply_type": ["synthetic-apply"],
  }


def makeBody(count: int = 2) -> dict:
  return {
    "error_code": None,
    "message": "synthetic-message",
    "data": [makePosition(index) for index in range(count)],
    "links": {"prev": None, "next": None, "total": count},
    "total": count,
  }


def changed(changes: dict, body: dict | None = None) -> dict:
  """'links.next', 'data.0.id' 형식의 경로에 값을 넣거나(REMOVE면 삭제) 바꾼 복사본."""
  body = copy.deepcopy(makeBody() if body is None else body)
  for path, value in changes.items():
    *parents, name = path.split(".")
    target = body
    for parent in parents:
      target = target[int(parent)] if isinstance(target, list) else target[parent]
    if isinstance(target, list):
      name = int(name)
    if value is REMOVE:
      del target[name]
    else:
      target[name] = value
  return body


def replyJson(transport, value, status: int = 200, contentType: str | None = "application/json"):
  body = value if isinstance(value, bytes) else json.dumps(value).encode("utf-8")
  headers = {} if contentType is None else {"Content-Type": contentType}
  transport.reply(status, body, headers)


def replyGroup(transport, groupId=GROUP_ID, **kwargs):
  body = {
    "error_code": None,
    "message": "synthetic-message",
    "data": {"id": groupId, "title": "synthetic-title", "description": "synthetic-description"},
  }
  replyJson(transport, body, **kwargs)


def replyBoth(transport, body=None, **kwargs):
  replyGroup(transport)
  replyJson(transport, makeBody() if body is None else body, **kwargs)


def judgements(run) -> dict:
  actual = {}
  for tcId, (outcome, properties, _) in run.cases.items():
    values = [properties[name] for name in ("judgementStatus", "qaResult", "cause")]
    assert all(len(value) == 1 for value in values), tcId
    actual[tcId.removeprefix("TC-API-")] = (outcome, *(value[0] for value in values))
  return actual


def expectAll(default, **overrides) -> dict:
  """모든 TC의 기대 판정. overrides는 tc007=FAIL 형식이다."""
  expected = dict.fromkeys(TCS, default)
  for name, value in overrides.items():
    number = name.removeprefix("tc")
    assert number in expected
    expected[number] = value
  return expected


def runAll(runApiTests, *options, **kwargs):
  return runApiTests(*options, targets=(TARGET_FILE,), **kwargs)


def judge(runApiTests, fakeTransport, body, *numbers) -> tuple:
  """합성 본문 1건을 판정해 지정한 TC의 판정을 순서대로 반환한다."""
  replyBoth(fakeTransport, body)
  actual = judgements(runAll(runApiTests))
  assert len(fakeTransport.sent) == 2
  return tuple(actual[number] for number in numbers)


def caseText(run, number: str) -> str:
  return run.cases[f"TC-API-{number}"][2]


def reasonOf(run, number: str) -> str:
  return run.cases[f"TC-API-{number}"][1]["reason"][0]


def sentPaths(transport) -> list[str]:
  return [sent.path.split("?")[0] for sent in transport.sent]


# 정상 응답과 호출


@pytest.mark.parametrize("injectsNumericKey", [True, False], ids=["key", "noKey"])
def test_validResponsePassesWithOneCallPerApi(runApiTests, fakeTransport, injectsNumericKey):
  replyBoth(fakeTransport)
  run = runAll(runApiTests, injectsNumericKey=injectsNumericKey)
  assert judgements(run) == expectAll(PASS)
  assert sentPaths(fakeTransport) == [GROUP_PATH, POSITIONS_PATH]
  query = fakeTransport.sent[1].path.split("?")[1]
  expected = "offset=0&limit=100"
  assert query == (f"{expected}&1000000000001=" if injectsNumericKey else expected)
  for number, (_, riskIds) in TCS.items():
    properties = run.cases[f"TC-API-{number}"][1]
    assert properties["apiId"] == ["API-001", "API-002"]
    assert properties["riskId"] == riskIds
    assert properties["runMode"] == ["Mock 검증"]


@pytest.mark.parametrize("number", TCS)
def test_eachTcRunsAlone(runApiTests, fakeTransport, number):
  replyBoth(fakeTransport)
  run = runApiTests(targets=(f"{TARGET_FILE}::{TCS[number][0]}",))
  assert judgements(run) == {number: PASS}
  assert sentPaths(fakeTransport) == [GROUP_PATH, POSITIONS_PATH]


@pytest.mark.parametrize("status", [200, 500])
def test_resultDoesNotDependOnOrder(runApiTests, fakeTransport, status):
  replyBoth(fakeTransport, status=status)
  targets = tuple(f"{TARGET_FILE}::{name}" for name, _ in reversed(TCS.values()))
  run = runApiTests(targets=targets)
  assert list(judgements(run)) == list(reversed(TCS))
  expected = expectAll(PASS) if status == 200 else expectAll(BLOCKED, tc007=FAIL_UNKNOWN)
  assert judgements(run) == expected
  assert len(fakeTransport.sent) == 2


# 선행 API(API-001)


def assertPrerequisiteBlocked(run, fakeTransport, groupSends: int = 1):
  assert judgements(run) == expectAll(PREREQUISITE)
  assert sentPaths(fakeTransport) == [GROUP_PATH] * groupSends


@pytest.mark.parametrize("status", [204, 400, 401, 403, 404, 500, 503])
def test_groupNonOkStatusBlocksAll(runApiTests, fakeTransport, status):
  replyJson(fakeTransport, b"", status)
  fakeTransport.reply()
  assertPrerequisiteBlocked(runAll(runApiTests), fakeTransport)


def test_groupUnparsableBodyBlocksAll(runApiTests, fakeTransport):
  replyJson(fakeTransport, b"<html></html>")
  fakeTransport.reply()
  assertPrerequisiteBlocked(runAll(runApiTests), fakeTransport)


@pytest.mark.parametrize(
  "errorFactory",
  [
    pytest.param(lambda pool, conn, url: ReadTimeoutError(pool, url, "timed out"), id="read"),
    pytest.param(lambda pool, conn, url: NewConnectionError(conn, "refused"), id="refused"),
  ],
)
def test_groupNoResponseBlocksAll(runApiTests, fakeTransport, errorFactory):
  fakeTransport.fail(errorFactory)
  fakeTransport.reply()
  assertPrerequisiteBlocked(runAll(runApiTests), fakeTransport)


def test_groupRedirectLimitBlocksAll(runApiTests, fakeTransport):
  for _ in range(31):
    fakeTransport.redirect(GROUP_PATH)
  assertPrerequisiteBlocked(runAll(runApiTests), fakeTransport, 31)


def test_groupOtherRequestErrorBlocksAll(runApiTests, fakeTransport):
  fakeTransport.reply(200, b"not gzip", {"Content-Encoding": "gzip"})
  assertPrerequisiteBlocked(runAll(runApiTests), fakeTransport)


@pytest.mark.parametrize(
  "groupId", [None, 1, True, [], {}, "", ".", ".."], ids=repr
)
def test_unusableGroupIdBlocksAll(runApiTests, fakeTransport, groupId):
  replyGroup(fakeTransport, groupId)
  fakeTransport.reply()
  assertPrerequisiteBlocked(runAll(runApiTests), fakeTransport)


@pytest.mark.parametrize(
  "groupId",
  ["\ud800", "probe-response-value-7341\udfff", "\udc00\ud800probe-response-value-7341"],
  ids=["alone", "trailing", "reversedPair"],
)
def test_unencodableGroupIdBlocksDependentsAndKeepsGroupTcs(
  pytester, runApiTests, fakeTransport, groupId
):
  """인코딩할 수 없는 data.id는 의존 TC만 Blocked이며 TC-API-001~003의 판정은 그대로다."""
  replyGroup(fakeTransport, groupId)
  fakeTransport.reply()
  htmlPath = pytester.path / "report.html"
  run = runApiTests(
    f"--html={htmlPath}", "--self-contained-html",
    targets=("tests/api/test_recommended_group.py", TARGET_FILE),
  )
  expected = {**dict.fromkeys(("001", "002", "003"), PASS), **expectAll(PREREQUISITE)}
  assert judgements(run) == expected
  assert sentPaths(fakeTransport) == [GROUP_PATH]
  run.result.assert_outcomes(passed=3, skipped=len(TCS))
  texts = [run.result.stdout.str(), run.result.stderr.str()]
  texts.extend(
    path.read_text(encoding="utf-8") for path in (run.reportDir / "junit.xml", htmlPath)
  )
  # 사유, 로그, 리포트에 값이 남지 않는다.
  for value in ("probe-response-value-7341", "ud800", "udfff", "udc00"):
    assert not any(value in text for text in texts), value


@pytest.mark.parametrize(
  "body", [[], "synthetic", {}, {"data": None}, {"data": []}, {"data": {}}], ids=repr
)
def test_missingGroupIdBlocksAll(runApiTests, fakeTransport, body):
  replyJson(fakeTransport, body)
  fakeTransport.reply()
  assertPrerequisiteBlocked(runAll(runApiTests), fakeTransport)


def test_groupContentTypeViolationContinues(runApiTests, fakeTransport):
  replyGroup(fakeTransport, contentType="text/html")
  replyJson(fakeTransport, makeBody())
  assert judgements(runAll(runApiTests)) == expectAll(PASS)
  assert len(fakeTransport.sent) == 2


def test_blockedGroupRequestIsNotJudged(runApiTests, fakeTransport):
  fakeTransport.redirect("https://other.invalid/")
  fakeTransport.reply()
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(SETUP_ERROR)
  assert len(fakeTransport.sent) == 1


# API-002 응답 확보 상황


@pytest.mark.parametrize("body", ["valid", "errorObject", "html"])
@pytest.mark.parametrize("status", [201, 204, 302, 400, 401, 403, 404, 429, 500, 502, 503])
def test_nonOkStatusFailsResponseTcAndBlocksOthers(runApiTests, fakeTransport, status, body):
  content, contentType = {
    "valid": (makeBody(), "application/json"),
    "errorObject": ({"error_code": 1, "message": "synthetic"}, "application/json"),
    "html": (b"<html></html>", "text/html"),
  }[body]
  if status == 204:
    content = b""
  replyBoth(fakeTransport)
  fakeTransport.outcomes.pop()
  replyJson(fakeTransport, content, status, contentType)
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(BLOCKED, tc007=FAIL_UNKNOWN)
  assert "statusCode" in caseText(run, "007")
  assert f"Status Code {status}" in reasonOf(run, "008")
  assert len(fakeTransport.sent) == 2


@pytest.mark.parametrize(
  "body", [b"", b"not json", b'{"data": ', b"<html></html>"],
  ids=["empty", "text", "truncated", "html"],
)
@pytest.mark.parametrize(
  "contentType, first", [("application/json", PASS), ("text/html", FAIL)],
  ids=["jsonType", "htmlType"],
)
def test_unparsableBodyBlocksStructureTcs(
  runApiTests, fakeTransport, body, contentType, first
):
  replyBoth(fakeTransport, body, contentType=contentType)
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(BLOCKED, tc007=first)
  assert "JSON 해석 실패" in reasonOf(run, "008")
  assert len(fakeTransport.sent) == 2


@pytest.mark.parametrize(
  "errorFactory",
  [
    pytest.param(lambda pool, conn, url: ReadTimeoutError(pool, url, "timed out"), id="read"),
    pytest.param(lambda pool, conn, url: ConnectTimeoutError(conn, "timed out"), id="connect"),
    pytest.param(lambda pool, conn, url: NewConnectionError(conn, "refused"), id="refused"),
    pytest.param(lambda pool, conn, url: ConnectionResetError("reset"), id="reset"),
  ],
)
def test_noResponseIsNotJudgedOnlyForResponseTc(runApiTests, fakeTransport, errorFactory):
  replyGroup(fakeTransport)
  fakeTransport.fail(errorFactory)
  fakeTransport.reply()
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(BLOCKED, tc007=DECLARED)
  assert (len(fakeTransport.sent), len(fakeTransport.outcomes)) == (2, 1)


def test_redirectLimitIsNotJudged(runApiTests, fakeTransport):
  replyGroup(fakeTransport)
  for _ in range(31):
    fakeTransport.redirect(POSITIONS_PATH)
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(DECLARED)
  assert "tooManyRedirects" in reasonOf(run, "034")
  assert (len(fakeTransport.sent), fakeTransport.outcomes) == (32, [])


def test_otherRequestErrorIsNotJudged(runApiTests, fakeTransport):
  replyGroup(fakeTransport)
  fakeTransport.reply(200, b"not gzip", {"Content-Encoding": "gzip"})
  assert judgements(runAll(runApiTests)) == expectAll(DECLARED)
  assert len(fakeTransport.sent) == 2


def test_blockedRequestIsNotJudged(runApiTests, fakeTransport):
  replyGroup(fakeTransport)
  fakeTransport.redirect("https://other.invalid/")
  fakeTransport.reply()
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(SETUP_ERROR)
  assert (len(fakeTransport.sent), len(fakeTransport.outcomes)) == (2, 1)


@pytest.mark.parametrize(
  "contentType", [None, "text/html", "text/json", "application/problem+json", ""]
)
def test_contentTypeViolationFailsOnlyResponseTc(runApiTests, fakeTransport, contentType):
  replyBoth(fakeTransport, contentType=contentType)
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(PASS, tc007=FAIL)
  assert "headers.Content-Type" in caseText(run, "007")


def test_contentTypeParameterAndCaseAreAllowed(runApiTests, fakeTransport):
  replyBoth(fakeTransport, contentType="Application/JSON; charset=utf-8")
  assert judgements(runAll(runApiTests)) == expectAll(PASS)


# 구조 위반


@pytest.mark.parametrize(
  "body", [[], [{"total": 1}], "synthetic", 1, True, None],
  ids=["emptyArray", "array", "string", "number", "boolean", "null"],
)
def test_topLevelNotObject(runApiTests, fakeTransport, body):
  replyGroup(fakeTransport)
  replyJson(fakeTransport, body)
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(BLOCKED, tc007=PASS, tc008=FAIL)
  assert "(최상위)" in caseText(run, "008")
  # 목록 TC와 034의 Blocked 사유는 data가 아니라 최상위 구조를 가리킨다.
  for number in (*ELEMENT_TCS, "034"):
    assert "최상위" in reasonOf(run, number), number


@pytest.mark.parametrize(
  "data", [REMOVE, None, {}, "synthetic", 0, False],
  ids=["missing", "null", "object", "string", "number", "boolean"],
)
def test_dataNotArray(runApiTests, fakeTransport, data):
  """data가 Array가 아니면 008 Fail이고 007·034는 독립 판정한다."""
  replyBoth(fakeTransport, changed({"data": data}))
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(BLOCKED, tc007=PASS, tc008=FAIL, tc034=PASS)
  assert "path='data'" in caseText(run, "008")


def test_emptyTopLevelObject(runApiTests, fakeTransport):
  assert judge(runApiTests, fakeTransport, {}, "007", "008", "034") == (PASS, FAIL, FAIL)


@pytest.mark.parametrize(
  "path, value",
  [
    ("error_code", REMOVE), ("error_code", ""), ("error_code", 0), ("error_code", False),
    ("error_code", {}),
    ("message", REMOVE), ("message", None), ("message", 1), ("message", []),
    ("links.prev", REMOVE), ("links.next", REMOVE),
  ],
  ids=lambda value: "missing" if value is REMOVE else repr(value),
)
def test_fieldViolationFailsOnlyStructureTc(runApiTests, fakeTransport, path, value):
  replyBoth(fakeTransport, changed({path: value}))
  run = runAll(runApiTests)
  actual = judgements(run)
  assert (actual["007"], actual["008"], actual["034"]) == (PASS, FAIL, PASS)
  assert f"path='{path}'" in caseText(run, "008")


@pytest.mark.parametrize("path", ["total", "links.total"])
@pytest.mark.parametrize(
  "value", [REMOVE, None, "2", True, [], {}],
  ids=["missing", "null", "string", "boolean", "array", "object"],
)
def test_totalTypeViolationFailsStructureAndConsistency(
  runApiTests, fakeTransport, path, value
):
  replyBoth(fakeTransport, changed({path: value}))
  run = runAll(runApiTests)
  actual = judgements(run)
  assert (actual["007"], actual["008"], actual["034"]) == (PASS, FAIL, FAIL)
  for number in ("008", "034"):
    assert f"path='{path}'" in caseText(run, number)


@pytest.mark.parametrize(
  "links", [REMOVE, None, [], "synthetic", 2], ids=["missing", "null", "array", "string", "number"]
)
def test_invalidLinksFailsStructureAndConsistency(runApiTests, fakeTransport, links):
  body = changed({"links": links})
  assert judge(runApiTests, fakeTransport, body, "007", "008", "034") == (PASS, FAIL, FAIL)


def test_emptyLinksObject(runApiTests, fakeTransport):
  body = changed({"links": {}})
  assert judge(runApiTests, fakeTransport, body, "008", "034") == (FAIL, FAIL)


def test_noExtraExpectationIsApplied(runApiTests, fakeTransport):
  """기대결과에 없는 조건(prev·next의 타입, 빈 message, 추가 필드)은 위반이 아니다."""
  body = changed({
    "message": "", "links.prev": 1, "links.extra": None, "extra": 1,
  })
  assert judge(runApiTests, fakeTransport, body, "008", "034") == (PASS, PASS)


# TC-API-034


@pytest.mark.parametrize(
  "total, linksTotal, expected",
  [
    (2, 2, PASS), (2, 2.0, PASS), (0, 0, PASS), (99, 99, PASS),
    (2, 3, FAIL), (3, 2, FAIL), (0, 1, FAIL), (None, None, FAIL), ("2", "2", FAIL),
  ],
)
def test_totalConsistency(runApiTests, fakeTransport, total, linksTotal, expected):
  """data 길이와 관계없이 total과 links.total만 비교한다."""
  body = changed({"total": total, "links.total": linksTotal})
  assert judge(runApiTests, fakeTransport, body, "034") == (expected,)


def test_totalConsistencyWithEmptyList(runApiTests, fakeTransport):
  assert judge(runApiTests, fakeTransport, makeBody(0), "007", "008", "034") == (
    PASS, PASS, PASS
  )


def test_violationsAreReportedWithoutResponseValues(pytester, runApiTests, fakeTransport):
  marker = "probe-response-value-7341"
  body = changed({
    "error_code": marker, "message": 98765431, "links.total": 76543219, "total": 65432198,
    "data": marker,
  })
  replyBoth(fakeTransport, body)
  htmlPath = pytester.path / "report.html"
  # TC-API-011은 total 숫자를 승인된 기록 항목으로 남기므로 대상에서 제외하고 두 TC만 실행한다.
  targets = tuple(f"{TARGET_FILE}::{TCS[number][0]}" for number in ("008", "034"))
  run = runApiTests(f"--html={htmlPath}", "--self-contained-html", targets=targets)
  actual = judgements(run)
  assert (actual["008"], actual["034"]) == (FAIL, FAIL)
  assert all(f"path='{path}'" in caseText(run, "008") for path in ("error_code", "message", "data"))
  texts = [caseText(run, "008"), caseText(run, "034"), run.result.stdout.str()]
  texts.extend(
    path.read_text(encoding="utf-8") for path in (run.reportDir / "junit.xml", htmlPath)
  )
  for value in (marker, "98765431", "76543219", "65432198"):
    assert not any(value in text for text in texts), value


# data 요소 TC(009, 010, 012, 014)


def judgeElements(runApiTests, fakeTransport, body) -> tuple:
  return judge(runApiTests, fakeTransport, body, *ELEMENT_TCS)


def test_emptyDataIsNotApplicable(runApiTests, fakeTransport):
  replyBoth(fakeTransport, makeBody(0))
  run = runAll(runApiTests)
  actual = judgements(run)
  assert [actual[number] for number in ELEMENT_TCS] == [NOT_APPLICABLE] * 4
  assert (actual["007"], actual["008"], actual["034"]) == (PASS, PASS, PASS)
  for number in ELEMENT_TCS:
    assert "빈 Array" in reasonOf(run, number)


def test_emptyDataWithTotalMismatchIsStillNotApplicable(runApiTests, fakeTransport):
  body = changed({"total": 5}, makeBody(0))
  assert judgeElements(runApiTests, fakeTransport, body) == (NOT_APPLICABLE,) * 4


@pytest.mark.parametrize(
  "element", [None, 1, True, "synthetic", []],
  ids=["null", "number", "boolean", "string", "array"],
)
@pytest.mark.parametrize("position", ["only", "mixed"])
def test_nonObjectElementFailsElementTcs(runApiTests, fakeTransport, element, position):
  data = [element] if position == "only" else [makePosition(0), element, makePosition(1)]
  replyBoth(fakeTransport, changed({"data": data}))
  run = runAll(runApiTests)
  actual = judgements(run)
  assert [actual[number] for number in ELEMENT_TCS] == [FAIL] * 4
  assert (actual["007"], actual["008"]) == (PASS, PASS)
  index = 0 if position == "only" else 1
  for number in ELEMENT_TCS:
    assert f"path='data[{index}]'" in caseText(run, number)


# TC-API-009 기대결과의 필드와 허용하지 않는 값
NOT_NUMBER = [REMOVE, None, "1", True, [], {}]
NOT_STRING = [REMOVE, None, 1, True, [], {}]
NOT_BOOLEAN = [REMOVE, None, 0, 1, "false", [], {}]
NOT_OBJECT = [REMOVE, None, 1, True, "synthetic", []]
ELEMENT_FIELD_CASES = [
  (path, value)
  for paths, values in (
    (("category_parent_id", "career.annual_from", "career.annual_to", "company.id"), NOT_NUMBER),
    (
      (
        "status", "position", "employment_type", "title_img.origin", "title_img.thumb",
        "address.location", "address.district", "reward.formatted_total", "company.name",
      ),
      NOT_STRING,
    ),
    (("is_bookmark",), NOT_BOOLEAN),
    (("title_img", "address", "reward", "career", "company"), NOT_OBJECT),
    (("ai_score_id",), [REMOVE]),
  )
  for path in paths
  for value in values
]


def valueId(value) -> str:
  return "missing" if value is REMOVE else repr(value)


@pytest.mark.parametrize(
  "path, value", ELEMENT_FIELD_CASES,
  ids=[f"{path}-{valueId(value)}" for path, value in ELEMENT_FIELD_CASES],
)
def test_elementFieldViolationFailsStructureTc(runApiTests, fakeTransport, path, value):
  """마지막 요소만 위반해도 TC-API-009가 Fail이며 다른 요소 TC에는 영향이 없다."""
  replyBoth(fakeTransport, changed({f"data.1.{path}": value}))
  run = runAll(runApiTests)
  actual = judgements(run)
  assert [actual[number] for number in ELEMENT_TCS] == [FAIL, PASS, PASS, PASS]
  assert f"path='data[1].{path}'" in caseText(run, "009")


def test_emptyObjectElementFailsFieldTcs(runApiTests, fakeTransport):
  body = changed({"data": [{}]})
  assert judgeElements(runApiTests, fakeTransport, body) == (FAIL,) * 4


@pytest.mark.parametrize("value", [None, 0, "synthetic", [], {}, True])
def test_aiScoreIdRequiresOnlyPresence(runApiTests, fakeTransport, value):
  body = changed({"data.0.ai_score_id": value})
  assert judgeElements(runApiTests, fakeTransport, body) == (PASS,) * 4


def test_elementViolationsAreAllReported(runApiTests, fakeTransport):
  body = changed({"data.0.status": 1, "data.1.company": None, "data.1.is_bookmark": REMOVE})
  replyBoth(fakeTransport, body)
  text = caseText(runAll(runApiTests), "009")
  for path in ("data[0].status", "data[1].company", "data[1].is_bookmark"):
    assert f"path='{path}'" in text
  # 상위 필드 위반은 하위 필드 확인에서 중복해 남기지 않는다.
  assert text.split("\n")[0].count("path='data[1].company'") == 1
  assert "data[1].company.id" not in text


@pytest.mark.parametrize("value", [REMOVE, None, "900000", True, [], {}], ids=valueId)
def test_invalidIdFailsStructureAndUniqueness(runApiTests, fakeTransport, value):
  replyBoth(fakeTransport, changed({"data.1.id": value}))
  run = runAll(runApiTests)
  actual = judgements(run)
  assert [actual[number] for number in ELEMENT_TCS] == [FAIL, FAIL, PASS, PASS]
  assert "path='data[1].id'" in caseText(run, "010")


@pytest.mark.parametrize(
  "ids, expected",
  [
    ([1], PASS), ([1, 2, 3], PASS), ([-1, 0, 1.5], PASS),
    ([1, 1], FAIL), ([1, 2, 1], FAIL), ([5, 5.0], FAIL), ([None, None], FAIL),
    (["1", "1"], FAIL), ([True, 1], FAIL),
  ],
  ids=repr,
)
def test_idUniqueness(runApiTests, fakeTransport, ids, expected):
  data = [changed({"id": value}, makePosition(index)) for index, value in enumerate(ids)]
  body = changed({"data": data, "total": len(data), "links.total": len(data)})
  assert judge(runApiTests, fakeTransport, body, "010") == (expected,)


def test_duplicateIdAndTypeViolationAreReportedTogether(runApiTests, fakeTransport):
  data = [makePosition(0), makePosition(0), changed({"id": None}, makePosition(2))]
  replyBoth(fakeTransport, changed({"data": data}))
  run = runAll(runApiTests)
  actual = judgements(run)
  assert (actual["009"], actual["010"]) == (FAIL, FAIL)
  text = caseText(run, "010")
  assert "path='data[1].id'" in text and "path='data[2].id'" in text


def test_duplicateCompanyIdIsNotViolation(runApiTests, fakeTransport):
  body = changed({"data.1.company.id": 800000})
  assert judgeElements(runApiTests, fakeTransport, body) == (PASS,) * 4


@pytest.mark.parametrize("value", [None, {}, {"extra": 1}], ids=repr)
def test_allowedScoreTypes(runApiTests, fakeTransport, value):
  body = changed({"data.0.score": value})
  assert judge(runApiTests, fakeTransport, body, "009", "012", "014") == (PASS,) * 3


@pytest.mark.parametrize("value", [REMOVE, [], [{}], "", "synthetic", 0, 1.5, False], ids=valueId)
def test_scoreViolationFailsOnlyScoreTc(runApiTests, fakeTransport, value):
  replyBoth(fakeTransport, changed({"data.1.score": value}))
  run = runAll(runApiTests)
  actual = judgements(run)
  assert [actual[number] for number in ELEMENT_TCS] == [PASS, PASS, FAIL, PASS]
  assert "path='data[1].score'" in caseText(run, "012")


@pytest.mark.parametrize("value", [None, [], [1], [None, {}]], ids=repr)
def test_allowedApplyTypeValues(runApiTests, fakeTransport, value):
  """TC-API-014는 필드의 타입만 확인한다(요소 타입은 TC-API-015)."""
  body = changed({"data.0.additional_apply_type": value})
  assert judge(runApiTests, fakeTransport, body, "009", "012", "014") == (PASS,) * 3


@pytest.mark.parametrize("value", [REMOVE, {}, "", "synthetic", 0, 1.5, False], ids=valueId)
def test_applyTypeViolationFailsOnlyApplyTypeTc(runApiTests, fakeTransport, value):
  replyBoth(fakeTransport, changed({"data.1.additional_apply_type": value}))
  run = runAll(runApiTests)
  actual = judgements(run)
  assert [actual[number] for number in ELEMENT_TCS] == [PASS, PASS, PASS, FAIL]
  assert "path='data[1].additional_apply_type'" in caseText(run, "014")


def test_elementTcsIgnoreTotalAndLinks(runApiTests, fakeTransport):
  body = changed({"total": REMOVE, "links": None, "error_code": 1, "message": REMOVE})
  assert judgeElements(runApiTests, fakeTransport, body) == (PASS,) * 4


def test_elementViolationsDoNotContainResponseValues(pytester, runApiTests, fakeTransport):
  marker = "probe-response-value-7341"
  body = changed({
    "data.0.id": 98765431, "data.1.id": 98765431, "data.0.is_bookmark": marker,
    "data.0.score": marker, "data.1.additional_apply_type": 76543219,
  })
  replyBoth(fakeTransport, body)
  htmlPath = pytester.path / "report.html"
  run = runAll(runApiTests, f"--html={htmlPath}", "--self-contained-html")
  actual = judgements(run)
  assert [actual[number] for number in ELEMENT_TCS] == [FAIL] * 4
  texts = [*(caseText(run, number) for number in ELEMENT_TCS), run.result.stdout.str()]
  texts.extend(
    path.read_text(encoding="utf-8") for path in (run.reportDir / "junit.xml", htmlPath)
  )
  for value in (marker, "98765431", "76543219"):
    assert not any(value in text for text in texts), value


# TC-API-011


def pageRecord(run) -> dict:
  properties = run.cases["TC-API-011"][1]
  assert all(len(properties.get(name, [])) <= 1 for name in RECORD_NAMES)
  return {name: properties[name][0] for name in RECORD_NAMES if name in properties}


def judgePage(runApiTests, fakeTransport, body) -> tuple:
  """TC-API-011의 (판정, 기록 항목)."""
  replyBoth(fakeTransport, body)
  run = runAll(runApiTests)
  return judgements(run)["011"], pageRecord(run)


def record(dataLength, total, linksTotal, linksNextState) -> dict:
  values = (dataLength, total, linksTotal, linksNextState)
  return {name: str(value) for name, value in zip(RECORD_NAMES, values)}


@pytest.mark.parametrize("count", [0, 1, 3])
def test_matchingSinglePagePasses(runApiTests, fakeTransport, count):
  actual, recorded = judgePage(runApiTests, fakeTransport, makeBody(count))
  assert actual == PASS
  assert recorded == record(count, count, count, "null")


def test_integralFloatTotalMatches(runApiTests, fakeTransport):
  actual, _ = judgePage(runApiTests, fakeTransport, changed({"total": 2.0}))
  assert actual == PASS


def test_linksTotalIsOnlyRecorded(runApiTests, fakeTransport):
  """links.total은 기록만 하고 TC-API-011의 판정에 쓰지 않는다."""
  actual, recorded = judgePage(runApiTests, fakeTransport, changed({"links.total": 99}))
  assert actual == PASS
  assert recorded == record(2, 2, 99, "null")


@pytest.mark.parametrize("count, total", [(2, 3), (2, 1), (0, 1), (2, 0), (2, 2.5)])
def test_countMismatchFails(runApiTests, fakeTransport, count, total):
  body = changed({"total": total}, makeBody(count))
  actual, recorded = judgePage(runApiTests, fakeTransport, body)
  assert actual == FAIL
  assert recorded == record(count, total, count, "null")


@pytest.mark.parametrize(
  "total, state",
  [
    (REMOVE, "필드 미존재"), (None, "null"), ("2", "String"), (True, "Boolean"),
    ([], "빈 Array"), ({}, "빈 Object"),
  ],
  ids=valueId,
)
def test_totalTypeViolationFails(runApiTests, fakeTransport, total, state):
  actual, recorded = judgePage(runApiTests, fakeTransport, changed({"total": total}))
  assert actual == FAIL
  assert recorded == record(2, state, 2, "null")


@pytest.mark.parametrize("total", [2, 99, None], ids=["match", "mismatch", "null"])
@pytest.mark.parametrize(
  "changes, linksTotal, nextState",
  [
    ({"links.next": REMOVE}, "2", "필드 미존재"),
    ({"links": {}}, "필드 미존재", "필드 미존재"),
    ({"links": REMOVE}, None, "필드 미존재"),
    ({"links": None}, None, "null"),
    ({"links": []}, None, "빈 Array"),
    ({"links": "synthetic"}, None, "String"),
    ({"links": 1}, None, "Number"),
  ],
  ids=["nextMissing", "emptyLinks", "noLinks", "nullLinks", "arrayLinks", "stringLinks", "number"],
)
def test_missingNextFieldFails(
  runApiTests, fakeTransport, total, changes, linksTotal, nextState
):
  """순서 3: next 필드가 없으면 total과 관계없이 Fail이다."""
  body = changed({"total": total, **changes})
  replyBoth(fakeTransport, body)
  run = runAll(runApiTests)
  assert judgements(run)["011"] == FAIL
  assert "path='links" in caseText(run, "011")
  recorded = pageRecord(run)
  if linksTotal is None:
    state = f"확인 불가(links: {nextState})"
    linksTotal, nextState = state, state
  assert (recorded["linksTotal"], recorded["linksNextState"]) == (linksTotal, nextState)


@pytest.mark.parametrize(
  "changes", [{"links.next": REMOVE}, {"links": REMOVE}], ids=["nextMissing", "noLinks"]
)
@pytest.mark.parametrize(
  "total, expected, actualState",
  [
    (REMOVE, "Number", "필드 미존재"), (None, "Number", "null"), ("2", "Number", "String"),
    (99, "data 길이와 일치", "불일치"), (2, None, None),
  ],
  ids=["missing", "null", "string", "mismatch", "match"],
)
def test_missingNextAlsoCollectsTotalViolation(
  runApiTests, fakeTransport, changes, total, expected, actualState
):
  """next 필드가 없어 Fail이어도 total의 타입·길이 위반을 함께 보고한다. 판정은 같다."""
  replyBoth(fakeTransport, changed({"total": total, **changes}))
  run = runAll(runApiTests)
  assert judgements(run)["011"] == FAIL
  message = caseText(run, "011")
  assert "path='links" in message
  totalViolation = f"Violation(path='total', expected='{expected}', actual='{actualState}')"
  assert (totalViolation in message) is (expected is not None)
  assert ("path='total'" in message) is (expected is not None)


@pytest.mark.parametrize("total", [2, 99, None, REMOVE], ids=valueId)
@pytest.mark.parametrize(
  "value, kind",
  [
    ("https://synthetic.invalid/next?offset=100", "String"), ("", "String"), (0, "Number"),
    (False, "Boolean"), ({}, "빈 Object"), ([], "빈 Array"), ({"offset": 1}, "Object"),
  ],
  ids=["url", "emptyString", "zero", "false", "emptyObject", "emptyArray", "object"],
)
def test_nextWithValueIsNotApplicable(runApiTests, fakeTransport, total, value, kind):
  """순서 4: next에 값이 있으면 total과 관계없이 N/A이며 항목을 기록한다."""
  body = changed({"links.next": value, "total": total})
  actual, recorded = judgePage(runApiTests, fakeTransport, body)
  assert actual == NOT_APPLICABLE
  assert recorded["linksNextState"] == f"값 있음({kind})"
  assert (recorded["dataLength"], recorded["linksTotal"]) == ("2", "2")
  assert set(recorded) == set(RECORD_NAMES)


def test_emptyListWithNextValueIsNotApplicable(runApiTests, fakeTransport):
  body = changed({"links.next": "synthetic"}, makeBody(0))
  actual, recorded = judgePage(runApiTests, fakeTransport, body)
  assert actual == NOT_APPLICABLE
  assert recorded == record(0, 0, 0, "값 있음(String)")


@pytest.mark.parametrize("links", ["valid", "missingNext", "nextValue"])
@pytest.mark.parametrize(
  "data, state",
  [
    (REMOVE, "필드 미존재"), (None, "null"), ({}, "빈 Object"), ("synthetic", "String"),
    (2, "Number"),
  ],
  ids=valueId,
)
def test_dataNotArrayBlocksBeforeNext(runApiTests, fakeTransport, links, data, state):
  """순서 2가 3·4보다 먼저다."""
  changes = {
    "valid": {}, "missingNext": {"links.next": REMOVE}, "nextValue": {"links.next": "x"},
  }[links]
  actual, recorded = judgePage(runApiTests, fakeTransport, changed({"data": data, **changes}))
  assert actual == BLOCKED
  assert recorded["dataLength"] == f"확인 불가(data: {state})"
  assert recorded["total"] == "2"


@pytest.mark.parametrize("body", [[], "synthetic", None], ids=repr)
def test_topLevelNotObjectIsRecordedAsUnavailable(runApiTests, fakeTransport, body):
  replyGroup(fakeTransport)
  replyJson(fakeTransport, body)
  run = runAll(runApiTests)
  assert judgements(run)["011"] == BLOCKED
  recorded = pageRecord(run)
  assert set(recorded) == set(RECORD_NAMES)
  assert all(value.startswith("확인 불가(최상위") for value in recorded.values())


def test_nonObjectElementsCountTowardsLength(runApiTests, fakeTransport):
  body = changed({"data": [None, 1, "synthetic"], "total": 3})
  assert judge(runApiTests, fakeTransport, body, "011") == (PASS,)


def test_noRecordWithoutNormalResponse(runApiTests, fakeTransport):
  replyBoth(fakeTransport, status=500)
  run = runAll(runApiTests)
  assert judgements(run)["011"] == BLOCKED
  assert pageRecord(run) == {}


@pytest.mark.parametrize("scenario", ["pass", "fail", "notApplicable", "blocked"])
def test_pageRecordHasNoResponseStrings(pytester, runApiTests, fakeTransport, scenario):
  marker = "probe-response-value-7341"
  url = f"https://synthetic.invalid/{marker}?token={marker}"
  changes = {
    "pass": {"links.prev": url, "links.total": url},
    "fail": {"total": url, "links.prev": url},
    "notApplicable": {"links.next": url, "total": url, "links.total": {"url": url}},
    "blocked": {"data": url, "links.next": url},
  }[scenario]
  replyBoth(fakeTransport, changed(changes))
  htmlPath = pytester.path / "report.html"
  run = runAll(runApiTests, f"--html={htmlPath}", "--self-contained-html")
  expected = {
    "pass": PASS, "fail": FAIL, "notApplicable": NOT_APPLICABLE, "blocked": BLOCKED,
  }[scenario]
  assert judgements(run)["011"] == expected
  assert set(pageRecord(run)) == set(RECORD_NAMES)
  texts = [run.result.stdout.str(), run.result.stderr.str()]
  texts.extend(
    path.read_text(encoding="utf-8") for path in (run.reportDir / "junit.xml", htmlPath)
  )
  assert "dataLength" in texts[-2]
  assert not any(marker in text or "synthetic.invalid" in text for text in texts)


@pytest.mark.parametrize("scenario", ["pass", "fail", "notApplicable"])
def test_pageRecordIsMasked(pytester, runApiTests, fakeTransport, scenario):
  """기록 항목에도 공통 마스킹이 적용된다. 숫자와 같은 합성 비밀값을 등록해 확인한다."""
  secret = 918273645546
  changes = {
    "pass": {"links.total": secret},
    "fail": {"total": secret},
    "notApplicable": {"links.next": "synthetic", "total": secret},
  }[scenario]
  snapshot = SECRETS.snapshot()
  SECRETS.register(str(secret))
  try:
    replyBoth(fakeTransport, changed(changes))
    htmlPath = pytester.path / "report.html"
    run = runAll(runApiTests, f"--html={htmlPath}", "--self-contained-html")
  finally:
    SECRETS.restore(snapshot)
  name = "linksTotal" if scenario == "pass" else "total"
  assert pageRecord(run)[name] == "[MASKED]"
  texts = [run.result.stdout.str()]
  texts.extend(
    path.read_text(encoding="utf-8") for path in (run.reportDir / "junit.xml", htmlPath)
  )
  assert not any(str(secret) in text for text in texts)


# TC-API-013, 015(조건부)

SCORE_NAMES = ("apply_score", "pass_score", "sorting_score", "model_version")
NON_OBJECT_ELEMENTS = [None, 1, True, "synthetic", []]


def judgeOne(runApiTests, fakeTransport, number, elements: list) -> tuple:
  """합성 요소 목록의 (판정, 실패 내용)."""
  body = changed({"data": elements, "total": len(elements), "links.total": len(elements)})
  replyBoth(fakeTransport, body)
  run = runAll(runApiTests)
  return judgements(run)[number], caseText(run, number)


def elementsWith(field: str, *values) -> list:
  return [changed({field: value}, makePosition(index)) for index, value in enumerate(values)]


@pytest.mark.parametrize("number", CONDITIONAL_TCS)
def test_conditionalEmptyDataIsNotApplicable(runApiTests, fakeTransport, number):
  actual, _ = judgeOne(runApiTests, fakeTransport, number, [])
  assert actual == NOT_APPLICABLE


def test_scoreAllNullIsNotApplicable(runApiTests, fakeTransport):
  replyBoth(fakeTransport, changed({"data.0.score": None, "data.1.score": None}))
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(PASS, tc013=NOT_APPLICABLE)
  assert "null" in reasonOf(run, "013")


@pytest.mark.parametrize(
  "values", [(None, None), (None, []), ([], [])], ids=["allNull", "mixed", "allEmpty"]
)
def test_applyTypeWithoutElementsIsNotApplicable(runApiTests, fakeTransport, values):
  body = changed({
    f"data.{index}.additional_apply_type": value for index, value in enumerate(values)
  })
  replyBoth(fakeTransport, body)
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(PASS, tc015=NOT_APPLICABLE)


def test_scorePassesWithSomeNull(runApiTests, fakeTransport):
  body = changed({"data.0.score": None})
  assert judge(runApiTests, fakeTransport, body, "013") == (PASS,)


@pytest.mark.parametrize("value", [None, []], ids=["null", "empty"])
def test_applyTypePassesWithSomeWithoutElements(runApiTests, fakeTransport, value):
  body = changed({"data.0.additional_apply_type": value})
  assert judge(runApiTests, fakeTransport, body, "015") == (PASS,)


@pytest.mark.parametrize("value", [REMOVE, [], [{}], "", "synthetic", 0, 1.5, False], ids=valueId)
@pytest.mark.parametrize("others", ["object", "null"])
def test_scoreFieldViolationFails(runApiTests, fakeTransport, value, others):
  """필드의 존재·타입 위반은 대상 Object가 없어도 N/A가 아니라 Fail이다."""
  changes = {"data.1.score": value}
  if others == "null":
    changes["data.0.score"] = None
  replyBoth(fakeTransport, changed(changes))
  run = runAll(runApiTests)
  assert judgements(run)["013"] == FAIL
  assert "path='data[1].score'" in caseText(run, "013")


SCORE_FIELD_CASES = [
  (name, value)
  for name in SCORE_NAMES
  for value in (NOT_STRING if name == "model_version" else NOT_NUMBER)
]


@pytest.mark.parametrize(
  "name, value", SCORE_FIELD_CASES,
  ids=[f"{name}-{valueId(value)}" for name, value in SCORE_FIELD_CASES],
)
def test_scoreSubFieldViolationFailsOnlyScoreStructureTc(
  runApiTests, fakeTransport, name, value
):
  replyBoth(fakeTransport, changed({f"data.1.score.{name}": value, "data.0.score": None}))
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(PASS, tc013=FAIL)
  assert f"path='data[1].score.{name}'" in caseText(run, "013")


def test_emptyScoreObjectReportsAllSubFields(runApiTests, fakeTransport):
  actual, text = judgeOne(runApiTests, fakeTransport, "013", elementsWith("score", {}))
  assert actual == FAIL
  for name in SCORE_NAMES:
    assert f"path='data[0].score.{name}'" in text


@pytest.mark.parametrize("value", [REMOVE, {}, "", "synthetic", 0, 1.5, False], ids=valueId)
@pytest.mark.parametrize("others", [["synthetic"], None], ids=["elements", "null"])
def test_applyTypeFieldViolationFails(runApiTests, fakeTransport, value, others):
  elements = elementsWith("additional_apply_type", others, value)
  actual, text = judgeOne(runApiTests, fakeTransport, "015", elements)
  assert actual == FAIL
  assert "path='data[1].additional_apply_type'" in text


@pytest.mark.parametrize("item", [None, 1, True, [], {}], ids=repr)
def test_applyTypeElementViolationFailsOnlyElementTc(runApiTests, fakeTransport, item):
  body = changed({"data.1.additional_apply_type": ["synthetic", item]})
  replyBoth(fakeTransport, body)
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(PASS, tc015=FAIL)
  assert "path='data[1].additional_apply_type[1]'" in caseText(run, "015")


def test_applyTypeEmptyStringElementIsAllowed(runApiTests, fakeTransport):
  body = changed({"data.0.additional_apply_type": [""]})
  assert judge(runApiTests, fakeTransport, body, "015") == (PASS,)


@pytest.mark.parametrize("number", CONDITIONAL_TCS)
@pytest.mark.parametrize("element", NON_OBJECT_ELEMENTS, ids=repr)
@pytest.mark.parametrize("others", ["none", "valid", "noTarget"])
def test_nonObjectElementWithoutViolationBlocks(
  runApiTests, fakeTransport, number, element, others
):
  """위반 없이 비Object 요소가 있으면 대상 유무와 관계없이 Blocked다(Pass·N/A 아님)."""
  elements = [element]
  if others == "valid":
    elements = [makePosition(0), element]
  elif others == "noTarget":
    field = {"013": "score", "015": "additional_apply_type"}[number]
    elements = [element, *elementsWith(field, None)]
  actual, _ = judgeOne(runApiTests, fakeTransport, number, elements)
  assert actual == BLOCKED


@pytest.mark.parametrize(
  "number, changes, path",
  [
    ("013", {"score": REMOVE}, "data[1].score"),
    ("013", {"score": "synthetic"}, "data[1].score"),
    ("013", {"score.pass_score": None}, "data[1].score.pass_score"),
    ("015", {"additional_apply_type": REMOVE}, "data[1].additional_apply_type"),
    ("015", {"additional_apply_type": {}}, "data[1].additional_apply_type"),
    ("015", {"additional_apply_type": [1]}, "data[1].additional_apply_type[0]"),
  ],
)
def test_violationTakesPrecedenceOverNonObjectElement(
  runApiTests, fakeTransport, number, changes, path
):
  elements = [None, changed(changes, makePosition(1)), "synthetic"]
  actual, text = judgeOne(runApiTests, fakeTransport, number, elements)
  assert actual == FAIL
  assert f"path='{path}'" in text
  # 비Object 요소 자체는 TC-API-013, 015의 위반으로 남기지 않는다.
  assert "path='data[0]'" not in text and "path='data[2]'" not in text


def test_conditionalTcsReportAllViolations(runApiTests, fakeTransport):
  body = changed({
    "data.0.score.apply_score": "x", "data.1.score": 1,
    "data.0.additional_apply_type": [1, "x", None], "data.1.additional_apply_type": "x",
  })
  replyBoth(fakeTransport, body)
  run = runAll(runApiTests)
  for path in ("data[0].score.apply_score", "data[1].score"):
    assert f"path='{path}'" in caseText(run, "013")
  for path in (
    "data[0].additional_apply_type[0]", "data[0].additional_apply_type[2]",
    "data[1].additional_apply_type",
  ):
    assert f"path='{path}'" in caseText(run, "015")


def test_newTcViolationsDoNotContainResponseValues(pytester, runApiTests, fakeTransport):
  marker = "probe-response-value-7341"
  body = changed({
    "data.0.score.apply_score": marker, "data.1.score": marker,
    "data.0.additional_apply_type": [76543219], "total": 65432198,
  })
  replyBoth(fakeTransport, body)
  htmlPath = pytester.path / "report.html"
  run = runAll(runApiTests, f"--html={htmlPath}", "--self-contained-html")
  actual = judgements(run)
  assert (actual["011"], actual["013"], actual["015"]) == (FAIL, FAIL, FAIL)
  texts = [*(caseText(run, number) for number in ("011", "013", "015")), run.result.stdout.str()]
  assert not any(
    value in text for text in texts for value in (marker, "76543219", "65432198")
  )
