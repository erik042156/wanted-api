"""TC-API-001~003의 실제 테스트 코드 판정 경로 검증(AUTOMATION_GUIDE 8.3, 8.5, 20.1절).

tests/api의 TC 코드를 가짜 전송으로 실행해 통제한 입력의 의도한 판정과 실제 판정을 대조한다. 여기의
Pass·Fail·Blocked는 코드 검증용이며 실제 서비스의 결과가 아니다. 오류 응답은 처리 경로를 확인하기
위한 것이며 실제 서비스 동작이나 새로운 기대결과가 아니다.

정상 응답은 합성 Fixture(fixtures/api001, API-001 SAMPLE-001~003의 구조 참고)를 읽고 메모리의
복사본을 변형한다. 합성 값은 기대결과로 쓰지 않는다.

미검증: TC-API-001의 '확인된 환경 문제' Blocked 경로. 판별 방법이 [미확정]이라 구현하지 않았다.
"""

import copy
import json
from pathlib import Path

import pytest
from urllib3.exceptions import ConnectTimeoutError, NewConnectionError, ReadTimeoutError

AUTOMATION_DIR = Path(__file__).resolve().parents[2]
SAMPLE_ROOT = AUTOMATION_DIR / "tests" / "mock" / "fixtures" / "api001"
SAMPLE_IDS = ("SAMPLE-001", "SAMPLE-002", "SAMPLE-003")
TC_IDS = ("TC-API-001", "TC-API-002", "TC-API-003")
TARGET_FILE = "tests/api/test_recommended_group.py"
TEST_NAMES = {
  "TC-API-001": "test_recommendedGroupResponse",
  "TC-API-002": "test_recommendedGroupTopLevelStructure",
  "TC-API-003": "test_recommendedGroupFieldStructure",
}
RISK_IDS = {
  "TC-API-001": ["RI-API-001"],
  "TC-API-002": ["RI-API-001"],
  "TC-API-003": ["RI-API-002", "RI-API-004"],
}

# (pytest 결과, 판정 상태, QA Result, 원인)
PASS = ("passed", "판정", "Pass", "")
FAIL = ("failure", "판정", "Fail", "Assertion 실패")
FAIL_UNKNOWN = ("failure", "판정", "Fail", "미확인")
BLOCKED = ("skipped", "판정", "Blocked", "미확인")
DECLARED = ("failure", "미판정", "", "미확인")
SETUP_ERROR = ("error", "미판정", "", "미확인")

REMOVE = object()


def readSample(sampleId: str, name: str):
  """합성 Fixture 디렉터리 안의 일반 파일만 읽는다. 심볼릭 링크는 허용하지 않는다."""
  path = SAMPLE_ROOT / sampleId / name
  assert path.resolve() == path and path.is_file(), "심볼릭 링크 등 허용하지 않는 경로"
  return json.loads(path.read_text(encoding="utf-8"))


def sampleBody(sampleId: str = "SAMPLE-001") -> dict:
  return readSample(sampleId, "response_body.json")


def changedBody(changes: dict) -> bytes:
  """'data.id' 형식의 경로에 값을 넣거나(REMOVE면 삭제) 바꾼 정상 응답의 복사본."""
  body = copy.deepcopy(sampleBody())
  for path, value in changes.items():
    *parents, name = path.split(".")
    target = body
    for parent in parents:
      target = target[parent]
    if value is REMOVE:
      del target[name]
    else:
      target[name] = value
  return json.dumps(body).encode("utf-8")


def encode(value) -> bytes:
  return json.dumps(value).encode("utf-8")


def replyJson(
  transport, body: bytes, status: int = 200, contentType: str | None = "application/json"
):
  headers = {} if contentType is None else {"Content-Type": contentType}
  transport.reply(status, body, headers)


def judgements(run) -> dict:
  actual = {}
  for tcId, (outcome, properties, _) in run.cases.items():
    values = [properties[name] for name in ("judgementStatus", "qaResult", "cause")]
    assert all(len(value) == 1 for value in values), tcId
    actual[tcId] = (outcome, *(value[0] for value in values))
  return actual


def runAll(runApiTests, *options, **kwargs):
  return runApiTests(*options, targets=(TARGET_FILE,), **kwargs)


def expect(first, second, third) -> dict:
  return dict(zip(TC_IDS, (first, second, third)))


@pytest.mark.parametrize("sampleId", SAMPLE_IDS)
def test_observedResponsePasses(runApiTests, fakeTransport, sampleId):
  sampleType = readSample(sampleId, "response_headers.json")["Content-Type"]
  replyJson(fakeTransport, encode(sampleBody(sampleId)), contentType=sampleType)
  run = runAll(runApiTests)
  assert judgements(run) == expect(PASS, PASS, PASS)
  run.result.assert_outcomes(passed=3)
  # 세 TC가 API-001 호출 1회를 재사용한다.
  assert [(sent.method, sent.path) for sent in fakeTransport.sent] == [
    ("GET", "/api/chaos/recruit/v1/positions/recommended-group")
  ]
  for tcId, (_, properties, _) in run.cases.items():
    assert properties["apiId"] == ["API-001"]
    assert properties["riskId"] == RISK_IDS[tcId]
    assert properties["runMode"] == ["Mock 검증"]


@pytest.mark.parametrize(
  "contentType",
  [None, "text/html", "text/json", "application/problem+json", "text/plain; charset=utf-8", ""],
)
def test_contentTypeViolationFailsOnlyResponseTc(runApiTests, fakeTransport, contentType):
  replyJson(fakeTransport, encode(sampleBody()), contentType=contentType)
  run = runAll(runApiTests)
  assert judgements(run) == expect(FAIL, PASS, PASS)
  assert "headers.Content-Type" in run.cases["TC-API-001"][2]
  assert len(fakeTransport.sent) == 1


@pytest.mark.parametrize(
  "contentType", ["Application/JSON", "application/json; charset=utf-8"]
)
def test_contentTypeParameterAndCaseAreAllowed(runApiTests, fakeTransport, contentType):
  replyJson(fakeTransport, encode(sampleBody()), contentType=contentType)
  assert judgements(runAll(runApiTests)) == expect(PASS, PASS, PASS)


@pytest.mark.parametrize("body", ["sample", "errorObject", "html"])
@pytest.mark.parametrize("status", [201, 204, 302, 400, 401, 403, 404, 429, 500, 502, 503])
def test_nonOkStatusFailsResponseTcAndBlocksOthers(runApiTests, fakeTransport, status, body):
  content, contentType = {
    "sample": (encode(sampleBody()), "application/json"),
    "errorObject": (encode({"error_code": 1, "message": "probe"}), "application/json"),
    "html": (b"<html></html>", "text/html"),
  }[body]
  if status == 204:
    content = b""  # 204 응답은 본문을 가질 수 없다.
  replyJson(fakeTransport, content, status, contentType)
  run = runAll(runApiTests)
  # Status Code만으로 원인을 단정하지 않는다(401·403 포함).
  assert judgements(run) == expect(FAIL_UNKNOWN, BLOCKED, BLOCKED)
  assert "statusCode" in run.cases["TC-API-001"][2]
  for tcId in ("TC-API-002", "TC-API-003"):
    assert f"Status Code {status}" in run.cases[tcId][1]["reason"][0]
  assert len(fakeTransport.sent) == 1


@pytest.mark.parametrize(
  "body", [b"", b"not json", b'{"data": ', b"<html></html>"],
  ids=["empty", "text", "truncated", "html"],
)
@pytest.mark.parametrize(
  "contentType, first", [("application/json", PASS), ("text/html", FAIL)],
  ids=["jsonType", "htmlType"],
)
def test_unparsableBodyIsJudgedByExpectation(
  runApiTests, fakeTransport, body, contentType, first
):
  replyJson(fakeTransport, body, contentType=contentType)
  run = runAll(runApiTests)
  assert judgements(run) == expect(first, BLOCKED, BLOCKED)
  assert "JSON 해석 실패" in run.cases["TC-API-002"][1]["reason"][0]
  assert len(fakeTransport.sent) == 1


@pytest.mark.parametrize(
  "errorFactory",
  [
    pytest.param(lambda pool, conn, url: ReadTimeoutError(pool, url, "timed out"), id="read"),
    pytest.param(lambda pool, conn, url: ConnectTimeoutError(conn, "timed out"), id="connect"),
    pytest.param(lambda pool, conn, url: NewConnectionError(conn, "refused"), id="refused"),
    pytest.param(lambda pool, conn, url: ConnectionResetError("reset"), id="reset"),
  ],
)
def test_noResponseIsNotJudgedAndBlocksOthers(runApiTests, fakeTransport, errorFactory):
  fakeTransport.fail(errorFactory)
  fakeTransport.reply()  # 다시 호출하면 이 응답을 소비한다.
  run = runAll(runApiTests)
  assert judgements(run) == expect(DECLARED, BLOCKED, BLOCKED)
  assert "응답 미확보" in run.cases["TC-API-001"][1]["reason"][0]
  run.result.assert_outcomes(failed=1, skipped=2)
  assert (len(fakeTransport.sent), len(fakeTransport.outcomes)) == (1, 1)


def test_redirectLimitIsNotJudged(runApiTests, fakeTransport):
  """8.5절 표에 없는 요청 실패(리다이렉트 한도 초과)는 세 TC 모두 미판정이다."""
  for _ in range(31):
    fakeTransport.redirect("/api/chaos/recruit/v1/positions/recommended-group")
  run = runAll(runApiTests)
  assert judgements(run) == expect(DECLARED, DECLARED, DECLARED)
  assert "tooManyRedirects" in run.cases["TC-API-003"][1]["reason"][0]
  # 한도까지의 전송 이후 후속 TC가 다시 호출하지 않는다.
  assert (len(fakeTransport.sent), fakeTransport.outcomes) == (31, [])


def test_otherRequestErrorIsNotJudged(runApiTests, fakeTransport):
  """본문 압축 해제 실패 등 그 밖의 요청 실패도 미판정이다."""
  fakeTransport.reply(200, b"not gzip", {"Content-Encoding": "gzip"})
  run = runAll(runApiTests)
  assert judgements(run) == expect(DECLARED, DECLARED, DECLARED)
  assert "requestError" in run.cases["TC-API-001"][1]["reason"][0]
  assert len(fakeTransport.sent) == 1


def test_blockedRequestIsNotJudged(runApiTests, fakeTransport):
  """전송 전 차단(다른 Host 리다이렉트)은 Blocked로 바꾸지 않고 미판정이며 다시 전송하지 않는다."""
  fakeTransport.redirect("https://other.invalid/")
  fakeTransport.reply()
  run = runAll(runApiTests)
  assert judgements(run) == expect(SETUP_ERROR, SETUP_ERROR, SETUP_ERROR)
  for _, properties, _ in run.cases.values():
    assert "TargetBlockedError" in properties["reason"][0]
  assert (len(fakeTransport.sent), len(fakeTransport.outcomes)) == (1, 1)


@pytest.mark.parametrize(
  "body", [[], [{"error_code": None}], "text", 1, True, None],
  ids=["emptyArray", "array", "string", "number", "boolean", "null"],
)
def test_topLevelNotObject(runApiTests, fakeTransport, body):
  replyJson(fakeTransport, encode(body))
  run = runAll(runApiTests)
  assert judgements(run) == expect(PASS, FAIL, BLOCKED)
  assert "(최상위)" in run.cases["TC-API-002"][2]


def test_emptyTopLevelObject(runApiTests, fakeTransport):
  replyJson(fakeTransport, b"{}")
  run = runAll(runApiTests)
  assert judgements(run) == expect(PASS, FAIL, FAIL)


def test_missingData(runApiTests, fakeTransport):
  replyJson(fakeTransport, changedBody({"data": REMOVE}))
  assert judgements(runAll(runApiTests)) == expect(PASS, FAIL, FAIL)


@pytest.mark.parametrize(
  "data", [None, [], [{}], "text", "", 0, False, {}],
  ids=["null", "emptyArray", "array", "string", "emptyString", "number", "boolean", "emptyObject"],
)
def test_presentButInvalidData(runApiTests, fakeTransport, data):
  """data가 있으면 TC-API-002는 통과하고, Object가 아니거나 필드가 없으면 TC-API-003이 Fail이다."""
  body = sampleBody()
  body["data"] = data
  replyJson(fakeTransport, encode(body))
  assert judgements(runAll(runApiTests)) == expect(PASS, PASS, FAIL)


@pytest.mark.parametrize(
  "path, value",
  [
    ("error_code", REMOVE),
    ("error_code", ""),
    ("error_code", 0),
    ("error_code", False),
    ("error_code", {}),
    ("message", REMOVE),
    ("message", None),
    ("message", 1),
    ("message", []),
  ],
  ids=lambda value: "missing" if value is REMOVE else repr(value),
)
def test_topLevelFieldViolationFailsOnlySecondTc(runApiTests, fakeTransport, path, value):
  replyJson(fakeTransport, changedBody({path: value}))
  run = runAll(runApiTests)
  assert judgements(run) == expect(PASS, FAIL, PASS)
  assert f"path='{path}'" in run.cases["TC-API-002"][2]


@pytest.mark.parametrize("field", ["id", "title", "description"])
@pytest.mark.parametrize(
  "value", [REMOVE, None, 1, True, [], {}],
  ids=["missing", "null", "number", "boolean", "array", "object"],
)
def test_dataFieldViolationFailsOnlyThirdTc(runApiTests, fakeTransport, field, value):
  replyJson(fakeTransport, changedBody({f"data.{field}": value}))
  run = runAll(runApiTests)
  assert judgements(run) == expect(PASS, PASS, FAIL)
  assert f"path='data.{field}'" in run.cases["TC-API-003"][2]


def test_noExtraExpectationIsApplied(runApiTests, fakeTransport):
  """기대결과에 없는 조건(빈 문자열, 추가 필드, 빈 message)은 위반이 아니다."""
  changes = {
    "message": "", "data.id": "", "data.title": "", "data.description": "",
    "data.extra": 1, "extra": None,
  }
  replyJson(fakeTransport, changedBody(changes))
  assert judgements(runAll(runApiTests)) == expect(PASS, PASS, PASS)


def test_allViolationsAreReportedWithoutResponseValues(pytester, runApiTests, fakeTransport):
  marker = "probe-response-value-7341"
  replyJson(
    fakeTransport,
    changedBody({
      "error_code": marker, "message": REMOVE, "data.id": REMOVE, "data.title": 98765431,
      "data.description": marker,
    }),
  )
  htmlPath = pytester.path / "report.html"
  run = runAll(runApiTests, f"--html={htmlPath}", "--self-contained-html")
  assert judgements(run) == expect(PASS, FAIL, FAIL)
  second, third = run.cases["TC-API-002"][2], run.cases["TC-API-003"][2]
  assert all(f"path='{path}'" in second for path in ("error_code", "message"))
  assert all(f"path='{path}'" in third for path in ("data.id", "data.title"))
  texts = [second, third, run.result.stdout.str(), run.result.stderr.str()]
  texts.extend(
    path.read_text(encoding="utf-8") for path in (run.reportDir / "junit.xml", htmlPath)
  )
  assert not any(marker in text or "98765431" in text for text in texts)


def test_responseTcCollectsStatusAndContentType(runApiTests, fakeTransport):
  replyJson(fakeTransport, b"<html></html>", 500, "text/html")
  message = runAll(runApiTests).cases["TC-API-001"][2]
  assert "statusCode" in message and "headers.Content-Type" in message


@pytest.mark.parametrize("tcId", TC_IDS)
def test_eachTcRunsAlone(runApiTests, fakeTransport, tcId):
  replyJson(fakeTransport, encode(sampleBody()))
  run = runApiTests(targets=(f"{TARGET_FILE}::{TEST_NAMES[tcId]}",))
  assert judgements(run) == {tcId: PASS}
  assert len(fakeTransport.sent) == 1


@pytest.mark.parametrize(
  "status, expected", [(200, (PASS, PASS, PASS)), (500, (FAIL_UNKNOWN, BLOCKED, BLOCKED))]
)
def test_resultDoesNotDependOnOrder(runApiTests, fakeTransport, status, expected):
  replyJson(fakeTransport, encode(sampleBody()), status)
  targets = tuple(f"{TARGET_FILE}::{TEST_NAMES[tcId]}" for tcId in reversed(TC_IDS))
  run = runApiTests(targets=targets)
  assert list(run.cases) == list(reversed(TC_IDS))
  assert judgements(run) == expect(*expected)
  assert len(fakeTransport.sent) == 1
