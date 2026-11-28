"""TC-API-031~033, 038~040의 실제 테스트 코드 판정 경로 검증(AUTOMATION_GUIDE 8.5, 8.7, 8.8, 20.1절).

tests/api의 TC 코드를 가짜 전송으로 실행해 통제한 입력의 의도한 판정과 실제 판정을 대조한다. 여기의
Pass·Fail·Blocked·N/A는 코드 검증용이며 실제 서비스의 결과가 아니다. 모든 입력은 합성 데이터와 합성
ID이며, 오류 응답은 처리 경로를 확인하기 위한 것이고 실제 서비스 동작이나 새로운 기대결과가 아니다.

목록 요소의 위반과 상세 미확보가 겹치는 대상은 Fail이다(8.8절).
미검증: '확인된 환경 문제' Blocked 경로. 판별 방법이 [미확정]이라 구현하지 않았다.
"""

import copy
import json

import pytest
from urllib3.exceptions import NewConnectionError, ReadTimeoutError

TARGET_FILE = "tests/api/test_list_detail_consistency.py"
GROUP_PATH = "/api/chaos/recruit/v1/positions/recommended-group"
GROUP_ID = "synthetic-group-01"
POSITIONS_PATH = f"{GROUP_PATH}/{GROUP_ID}/positions"
IDS = (987650001, 987650002, 987650003, 987650004, 987650005)
COMPANY_ID = 976540001
MARKER = "probe-response-value-7753"
OTHER = "probe-response-value-2298"

TESTS = {
  "031": "test_listDetailJobId",
  "032": "test_listDetailCompany",
  "033": "test_listDetailAddress",
  "038": "test_listDetailPositionName",
  "039": "test_listDetailCareer",
  "040": "test_listDetailEmploymentType",
}
FIELD_TCS = ("032", "033", "038", "039", "040")
# (TC, 목록 요소의 필드, data.job 아래 상세 필드, 타입)
PAIRS = (
  ("032", "company.id", "company.id", "number"),
  ("032", "company.name", "company.name", "string"),
  ("033", "address.location", "address.location", "string"),
  ("033", "address.district", "address.district", "string"),
  ("038", "position", "detail.position", "string"),
  ("039", "career.annual_from", "annual_from", "number"),
  ("039", "career.annual_to", "annual_to", "number"),
  ("040", "employment_type", "employment_type", "string"),
)
PAIR_IDS = [f"{pair[0]}-{pair[1]}" for pair in PAIRS]
INVALID_VALUES = {
  "number": [None, True, False, "1", {}, []],
  "string": [None, True, 0, 1.5, {}, []],
}

# (pytest 결과, 판정 상태, QA Result, 원인)
PASS = ("passed", "판정", "Pass", "")
FAIL = ("failure", "판정", "Fail", "Assertion 실패")
STATUS_FAIL = ("failure", "판정", "Fail", "미확인")
BLOCKED = ("skipped", "판정", "Blocked", "미확인")
PREREQUISITE = ("skipped", "판정", "Blocked", "선행 API 실패")
NOT_APPLICABLE = ("skipped", "판정", "N/A", "")
DECLARED = ("failure", "미판정", "", "미확인")
SETUP_ERROR = ("error", "미판정", "", "미확인")

REMOVE = object()


def listItem(positionId, value: str = MARKER) -> dict:
  return {
    "id": positionId,
    "position": value,
    "company": {"id": COMPANY_ID, "name": value},
    "address": {"location": value, "district": value},
    "career": {"annual_from": 0, "annual_to": 7},
    "employment_type": value,
  }


def detailBody(positionId, value: str = MARKER) -> dict:
  return {
    "data": {
      "job": {
        "id": positionId,
        "detail": {"position": value},
        "company": {"id": COMPANY_ID, "name": value},
        "address": {"location": value, "district": value},
        "annual_from": 0,
        "annual_to": 7,
        "employment_type": value,
      }
    }
  }


def change(target: dict, path: str, value) -> dict:
  """'.'로 이은 경로의 값을 바꾼 복사본을 만든다. REMOVE면 필드를 없앤다."""
  result = copy.deepcopy(target)
  container = result
  *parents, name = path.split(".")
  for parent in parents:
    container = container[parent]
  if value is REMOVE:
    del container[name]
  else:
    container[name] = value
  return result


def detailPath(positionId) -> str:
  return f"/api/chaos/jobs/v5/{positionId}/details"


def replyJson(transport, value, status: int = 200, contentType: str = "application/json"):
  body = value if isinstance(value, bytes) else json.dumps(value).encode("utf-8")
  transport.reply(status, body, {"Content-Type": contentType})


def replyList(transport, data):
  replyJson(transport, {"data": {"id": GROUP_ID}})
  replyJson(transport, {"data": data})


# 대상 1건의 상세 응답을 준비하는 함수
def normal(transport, positionId):
  replyJson(transport, detailBody(positionId))


def different(transport, positionId):
  """모든 비교 항목이 목록과 다른 상세 응답."""
  body = detailBody(positionId, OTHER)
  job = body["data"]["job"]
  job.update(id=IDS[4] + 1, annual_from=1, annual_to=8)
  job["company"]["id"] = COMPANY_ID + 1
  replyJson(transport, body)


def serverError(transport, positionId):
  replyJson(transport, {"message": MARKER}, 500)


def unparsable(transport, positionId):
  replyJson(transport, MARKER.encode())


def noJob(transport, positionId):
  replyJson(transport, {"data": {"job": None}})


def timeout(transport, positionId):
  transport.fail(lambda pool, conn, url: ReadTimeoutError(pool, url, "timed out"))


def refused(transport, positionId):
  transport.fail(lambda pool, conn, url: NewConnectionError(conn, "refused"))


def unlisted(transport, positionId):
  # 리다이렉트 한도 초과(8.5절 표 밖 실패)
  for _ in range(31):
    transport.redirect(detailPath(positionId))


def prepare(transport, *replies, items=None):
  ids = IDS[: len(replies)]
  replyList(transport, [listItem(positionId) for positionId in ids] if items is None else items)
  for positionId, reply in zip(ids, replies):
    reply(transport, positionId)


def runTcs(runApiTests, *numbers, **kwargs):
  targets = tuple(f"{TARGET_FILE}::{TESTS[number]}" for number in numbers or TESTS)
  return runApiTests(targets=targets, **kwargs)


def judgement(run, number: str) -> tuple:
  outcome, recorded, _ = run.cases[f"TC-API-{number}"]
  values = [recorded[name] for name in ("judgementStatus", "qaResult", "cause")]
  assert all(len(value) == 1 for value in values)
  return (outcome, *(value[0] for value in values))


def judgements(run) -> dict:
  return {number: judgement(run, number) for number in TESTS}


def each(default, **others) -> dict:
  result = dict.fromkeys(TESTS, default)
  result.update({name.removeprefix("tc"): value for name, value in others.items()})
  return result


def properties(run, number: str) -> dict:
  return run.cases[f"TC-API-{number}"][1]


def reported(run, number: str, path: str) -> bool:
  return f"Violation(path='{path}'" in run.cases[f"TC-API-{number}"][2]


def sentPaths(transport) -> list[str]:
  return [sent.path.split("?")[0] for sent in transport.sent]


def paths(*positionIds) -> list[str]:
  return [GROUP_PATH, POSITIONS_PATH, *(detailPath(positionId) for positionId in positionIds)]


def assertNoValues(run):
  secrets = (MARKER, OTHER, GROUP_ID, str(COMPANY_ID), str(COMPANY_ID + 1), *map(str, IDS))
  for tcId, (_, recorded, message) in run.cases.items():
    text = message + json.dumps(recorded, ensure_ascii=False)
    assert [value for value in secrets if value in text] == [], tcId


def counts(fail=0, notJudged=0, blocked=0, passed=0) -> list[str]:
  return [f"Fail {fail}, 미판정 {notJudged}, Blocked {blocked}, Pass {passed}, N/A 0"]


# 정상과 호출 공유


@pytest.mark.parametrize("count", [1, 3, 5, 9])
def test_allPassWithOneCallPerTarget(runApiTests, fakeTransport, count):
  prepare(fakeTransport, *[normal] * min(count, 5), items=[listItem(i) for i in IDS])
  fakeTransport.reply()
  run = runTcs(runApiTests, compareTargetCount=count)
  assert judgements(run) == each(PASS)
  assert sentPaths(fakeTransport) == paths(*IDS[:count])
  for number in TESTS:
    assert properties(run, number)["targetCount"] == [str(min(count, 5))]
    assert properties(run, number)["targetResultCounts"] == counts(passed=min(count, 5))
    assert "defectStatus" not in properties(run, number)
  assertNoValues(run)


@pytest.mark.parametrize("contentType", ["text/html", ""])
def test_contentTypeIsNotJudged(runApiTests, fakeTransport, contentType):
  replyList(fakeTransport, [listItem(IDS[0])])
  replyJson(fakeTransport, detailBody(IDS[0]), contentType=contentType)
  assert judgements(runTcs(runApiTests)) == each(PASS)


# 비교 항목


@pytest.mark.parametrize("pair", PAIRS, ids=PAIR_IDS)
@pytest.mark.parametrize("side", ["list", "detail"])
def test_mismatchFailsOnlyOwningTcAndRecordsDefectStatus(
  runApiTests, fakeTransport, pair, side
):
  number, listField, detailField, kind = pair
  value = 123456 if kind == "number" else OTHER
  item, body = listItem(IDS[0]), detailBody(IDS[0])
  if side == "list":
    item = change(item, listField, value)
  else:
    body = change(body, f"data.job.{detailField}", value)
  replyList(fakeTransport, [item])
  replyJson(fakeTransport, body)
  run = runTcs(runApiTests)
  assert judgements(run) == each(PASS, **{f"tc{number}": FAIL})
  assert reported(run, number, f"대상 1 data.job.{detailField}")
  assert f"data[0].{listField}와 일치" in run.cases[f"TC-API-{number}"][2]
  assert properties(run, number)["defectStatus"][0].startswith("미확정")
  assert "123456" not in run.cases[f"TC-API-{number}"][2]
  # 값이 달라도 다시 조회하지 않는다.
  assert sentPaths(fakeTransport) == paths(IDS[0])
  assertNoValues(run)


@pytest.mark.parametrize("pair", PAIRS, ids=PAIR_IDS)
@pytest.mark.parametrize("side", ["list", "detail", "both"])
@pytest.mark.parametrize("index", range(7))
def test_missingNullOrWrongTypeFails(runApiTests, fakeTransport, pair, side, index):
  number, listField, detailField, kind = pair
  value = [REMOVE, *INVALID_VALUES[kind]][index]
  item, body = listItem(IDS[0]), detailBody(IDS[0])
  if side in ("list", "both"):
    item = change(item, listField, value)
  if side in ("detail", "both"):
    body = change(body, f"data.job.{detailField}", value)
  replyList(fakeTransport, [item])
  replyJson(fakeTransport, body)
  run = runTcs(runApiTests, number)
  assert judgement(run, number) == FAIL
  assert reported(run, number, f"대상 1 data[0].{listField}") is (side != "detail")
  assert reported(run, number, f"대상 1 data.job.{detailField}") is (side != "list")
  assert "defectStatus" not in properties(run, number)
  assertNoValues(run)


@pytest.mark.parametrize(
  "number, parent", [("032", "company"), ("033", "address"), ("038", "detail")]
)
@pytest.mark.parametrize("value", [REMOVE, None, [], MARKER], ids=["missing", "null", "array", "s"])
def test_brokenObjectUnderJobFailsOwningTc(runApiTests, fakeTransport, number, parent, value):
  replyList(fakeTransport, [listItem(IDS[0])])
  replyJson(fakeTransport, change(detailBody(IDS[0]), f"data.job.{parent}", value))
  run = runTcs(runApiTests)
  assert judgements(run) == each(PASS, **{f"tc{number}": FAIL})
  assert reported(run, number, f"대상 1 data.job.{parent}")
  assert run.cases[f"TC-API-{number}"][2].count("대상 1 data.job") >= 1


@pytest.mark.parametrize("number, parent", [("032", "company"), ("033", "address"),
                                            ("039", "career")])
@pytest.mark.parametrize("value", [REMOVE, None, [], MARKER], ids=["missing", "null", "array", "s"])
def test_brokenObjectInListFailsOwningTc(runApiTests, fakeTransport, number, parent, value):
  replyList(fakeTransport, [change(listItem(IDS[0]), parent, value)])
  replyJson(fakeTransport, detailBody(IDS[0]))
  run = runTcs(runApiTests)
  assert judgements(run) == each(PASS, **{f"tc{number}": FAIL})
  assert reported(run, number, f"대상 1 data[0].{parent}")


def test_everyViolationOfEveryTargetIsReported(runApiTests, fakeTransport):
  prepare(fakeTransport, different, different)
  run = runTcs(runApiTests)
  assert judgements(run) == each(FAIL)
  for number, _, detailField, _ in PAIRS:
    for order in (1, 2):
      assert reported(run, number, f"대상 {order} data.job.{detailField}")
  for order in (1, 2):
    assert reported(run, "031", f"대상 {order} data.job.id")
  for number in TESTS:
    assert properties(run, number)["targetResultCounts"] == counts(fail=2)
    assert len(properties(run, number)["defectStatus"]) == 1
  assertNoValues(run)


@pytest.mark.parametrize(
  "listValue, detailValue, expected",
  [
    (3, 3.0, PASS),
    (0, -0.0, PASS),
    (2.5, 2.5, PASS),
    (3, 3.5, FAIL),
  ],
)
def test_numberComparison(runApiTests, fakeTransport, listValue, detailValue, expected):
  replyList(fakeTransport, [change(listItem(IDS[0]), "career.annual_to", listValue)])
  replyJson(fakeTransport, change(detailBody(IDS[0]), "data.job.annual_to", detailValue))
  assert judgement(runTcs(runApiTests, "039"), "039") == expected


@pytest.mark.parametrize(
  "listValue, detailValue, expected",
  [("", "", PASS), ("a", "A", FAIL), ("a", "a ", FAIL), ("", "a", FAIL)],
)
def test_stringComparisonIsExact(runApiTests, fakeTransport, listValue, detailValue, expected):
  replyList(fakeTransport, [change(listItem(IDS[0]), "employment_type", listValue)])
  replyJson(fakeTransport, change(detailBody(IDS[0]), "data.job.employment_type", detailValue))
  assert judgement(runTcs(runApiTests, "040"), "040") == expected


# TC-API-031


@pytest.mark.parametrize(
  "value", [REMOVE, None, True, MARKER, {}, [], IDS[1], str(IDS[0]), IDS[0] + 0.5],
  ids=["missing", "null", "bool", "string", "object", "array", "otherId", "stringId", "fraction"],
)
def test_jobIdViolationFails(runApiTests, fakeTransport, value):
  replyList(fakeTransport, [listItem(IDS[0])])
  replyJson(fakeTransport, change(detailBody(IDS[0]), "data.job.id", value))
  run = runTcs(runApiTests)
  assert judgements(run) == each(PASS, tc031=FAIL)
  assert reported(run, "031", "대상 1 data.job.id")
  assert ("defectStatus" in properties(run, "031")) is (
    value == IDS[1] or value == IDS[0] + 0.5
  )
  assertNoValues(run)


@pytest.mark.parametrize(
  "listId, jobId", [(IDS[0], float(IDS[0])), (float(IDS[0]), IDS[0]), (1.5, 1.5)]
)
def test_jobIdNumberFormsMatch(runApiTests, fakeTransport, listId, jobId):
  replyList(fakeTransport, [listItem(listId)])
  replyJson(fakeTransport, detailBody(jobId))
  fakeTransport.reply()
  assert judgement(runTcs(runApiTests, "031"), "031") == PASS


# 상세 응답의 확보 상황


@pytest.mark.parametrize(
  "body",
  [
    [], [MARKER], MARKER, None, {}, {"data": None}, {"data": []}, {"data": MARKER},
    {"data": {}}, {"data": {"job": None}}, {"data": {"job": []}}, {"data": {"job": MARKER}},
  ],
  ids=repr,
)
def test_unreachableStructure(runApiTests, fakeTransport, body):
  """상위 구조가 Object가 아니면 031은 Fail, 나머지는 Blocked다(8.8절)."""
  replyList(fakeTransport, [listItem(IDS[0])])
  replyJson(fakeTransport, body)
  run = runTcs(runApiTests)
  assert judgements(run) == each(BLOCKED, tc031=FAIL)
  assertNoValues(run)


@pytest.mark.parametrize("status", [201, 400, 401, 403, 404, 500, 503])
@pytest.mark.parametrize("body", [{"message": MARKER}, b"not json"], ids=["json", "text"])
def test_statusFailure(runApiTests, fakeTransport, status, body):
  replyList(fakeTransport, [listItem(IDS[0])])
  replyJson(fakeTransport, body, status)
  run = runTcs(runApiTests)
  assert judgements(run) == each(BLOCKED, tc031=STATUS_FAIL)
  assert reported(run, "031", "대상 1 statusCode")
  assert not reported(run, "031", "대상 1 data.job.id")
  assert "defectStatus" not in properties(run, "031")
  assertNoValues(run)


@pytest.mark.parametrize(
  "reply, expected",
  [
    (unparsable, each(BLOCKED)),
    (timeout, each(BLOCKED, tc031=DECLARED)),
    (refused, each(BLOCKED, tc031=DECLARED)),
    (unlisted, each(DECLARED)),
  ],
  ids=["unparsable", "timeout", "refused", "unlisted"],
)
def test_detailNotObtained(runApiTests, fakeTransport, reply, expected):
  prepare(fakeTransport, reply)
  run = runTcs(runApiTests)
  assert judgements(run) == expected
  assert fakeTransport.outcomes == []
  assertNoValues(run)


@pytest.mark.parametrize("number", TESTS)
@pytest.mark.parametrize("blockedAt", [0, 1])
def test_blockedTargetRequestLeavesTcNotJudged(
  runApiTests, fakeTransport, number, blockedAt
):
  """전송 전 차단은 앞 대상이 Fail이어도 집계 없이 TC 전체가 미판정이다."""
  replyList(fakeTransport, [listItem(positionId) for positionId in IDS[:3]])
  for index in range(blockedAt):
    different(fakeTransport, IDS[index])
  fakeTransport.redirect("https://other.invalid/")
  fakeTransport.reply()
  run = runTcs(runApiTests, number)
  assert judgement(run, number) == SETUP_ERROR
  assert "targetResultCounts" not in properties(run, number)
  assert sentPaths(fakeTransport) == paths(*IDS[: blockedAt + 1])


# 대상별 결과의 집계


@pytest.mark.parametrize(
  "replies, expected031, expectedField, counts031, countsField",
  [
    ((normal, normal), PASS, PASS, counts(passed=2), counts(passed=2)),
    ((normal, unparsable), BLOCKED, BLOCKED, counts(blocked=1, passed=1),
     counts(blocked=1, passed=1)),
    ((normal, serverError), STATUS_FAIL, BLOCKED, counts(fail=1, passed=1),
     counts(blocked=1, passed=1)),
    ((normal, noJob), FAIL, BLOCKED, counts(fail=1, passed=1), counts(blocked=1, passed=1)),
    ((unparsable, timeout, normal), DECLARED, BLOCKED,
     counts(notJudged=1, blocked=1, passed=1), counts(blocked=2, passed=1)),
    ((unparsable, unlisted, normal), DECLARED, DECLARED,
     counts(notJudged=1, blocked=1, passed=1), counts(notJudged=1, blocked=1, passed=1)),
    ((unlisted, different, unparsable, normal), FAIL, FAIL,
     counts(fail=1, notJudged=1, blocked=1, passed=1),
     counts(fail=1, notJudged=1, blocked=1, passed=1)),
    ((serverError, different), STATUS_FAIL, FAIL, counts(fail=2), counts(fail=1, blocked=1)),
    ((different, serverError, timeout), STATUS_FAIL, FAIL, counts(fail=2, notJudged=1),
     counts(fail=1, blocked=2)),
    ((noJob, different), FAIL, FAIL, counts(fail=2), counts(fail=1, blocked=1)),
  ],
  ids=lambda value: "+".join(item.__name__ for item in value)
  if isinstance(value, tuple) and value and callable(value[0]) else "",
)
def test_aggregationAndRecords(
  runApiTests, fakeTransport, replies, expected031, expectedField, counts031, countsField
):
  prepare(fakeTransport, *replies)
  run = runTcs(runApiTests, compareTargetCount=len(replies))
  assert judgements(run) == each(expectedField, tc031=expected031)
  assert fakeTransport.outcomes == []
  assert set(sentPaths(fakeTransport)) == set(paths(*IDS[: len(replies)]))
  for number in TESTS:
    recorded = properties(run, number)
    assert recorded["targetCount"] == [str(len(replies))]
    assert recorded["targetResultCounts"] == (counts031 if number == "031" else countsField)
    assert [text.split(":")[0] for text in recorded["targetResult"]] == [
      f"대상 {order}" for order in range(1, len(replies) + 1)
    ]
    assert "unverified" not in recorded
  assertNoValues(run)


# 목록 위반과 상세 미확보가 겹치는 대상


@pytest.mark.parametrize(
  "reply", [serverError, unparsable, noJob, timeout, refused, unlisted],
  ids=lambda item: item.__name__,
)
@pytest.mark.parametrize(
  "value", [REMOVE, None, True], ids=["missing", "null", "wrongType"]
)
@pytest.mark.parametrize("pair", PAIRS, ids=PAIR_IDS)
def test_listViolationWithoutDetailFails(runApiTests, fakeTransport, pair, value, reply):
  number, listField, _, _ = pair
  prepare(
    fakeTransport, reply, normal,
    items=[change(listItem(IDS[0]), listField, value), listItem(IDS[1])],
  )
  run = runTcs(runApiTests, number)
  assert judgement(run, number) == FAIL
  assert properties(run, number)["targetResultCounts"] == counts(fail=1, passed=1)
  assert reported(run, number, f"대상 1 data[0].{listField}")
  assert not reported(run, number, "대상 1 statusCode")
  assert "대상 1 data.job" not in run.cases[f"TC-API-{number}"][2]
  assert "defectStatus" not in properties(run, number)
  assert fakeTransport.outcomes == []
  assertNoValues(run)


def test_blockedRequestStaysNotJudgedWithListViolation(runApiTests, fakeTransport):
  """목록 위반이 있어도 전송 전 차단은 TC 전체가 미판정이다."""
  replyList(fakeTransport, [change(listItem(IDS[0]), "employment_type", None)])
  fakeTransport.redirect("https://other.invalid/")
  fakeTransport.reply()
  run = runTcs(runApiTests, "040")
  assert judgement(run, "040") == SETUP_ERROR
  assert "targetResultCounts" not in properties(run, "040")


def test_listViolationOfOtherTcDoesNotFailTarget(runApiTests, fakeTransport):
  prepare(fakeTransport, serverError, items=[change(listItem(IDS[0]), "employment_type", None)])
  run = runTcs(runApiTests)
  assert judgements(run) == each(BLOCKED, tc031=STATUS_FAIL, tc040=FAIL)


# 대상 선정과 선행 조건


def test_emptyListIsNotApplicable(runApiTests, fakeTransport):
  replyList(fakeTransport, [])
  fakeTransport.reply()
  run = runTcs(runApiTests)
  assert judgements(run) == each(NOT_APPLICABLE)
  assert sentPaths(fakeTransport) == paths()
  for number in TESTS:
    assert properties(run, number)["targetCount"] == ["0"]
    assert properties(run, number)["targetResultCounts"] == counts()


@pytest.mark.parametrize(
  "data",
  [[{}], [{"id": None}, {"id": True}, {"id": MARKER}], [MARKER]],
  ids=["missing", "invalid", "nonObject"],
)
def test_noValidTargetIsBlockedByPrerequisite(runApiTests, fakeTransport, data):
  replyList(fakeTransport, data)
  fakeTransport.reply()
  run = runTcs(runApiTests)
  assert judgements(run) == each(PREREQUISITE)
  assert sentPaths(fakeTransport) == paths()
  for number in TESTS:
    assert properties(run, number)["excludedTargets"][0].startswith(f"{len(data)}건(")
  assertNoValues(run)


def test_excludedElementsAreSkippedAndListPositionIsKept(runApiTests, fakeTransport):
  """제외한 요소 뒤의 대상도 자기 목록 요소와 비교한다."""
  data = [
    {}, {"id": None}, MARKER, listItem(IDS[0]), listItem(IDS[0], OTHER),
    listItem(IDS[1], OTHER),
  ]
  replyList(fakeTransport, data)
  replyJson(fakeTransport, detailBody(IDS[0]))
  replyJson(fakeTransport, detailBody(IDS[1], OTHER))
  run = runTcs(runApiTests)
  assert judgements(run) == each(PASS)
  assert sentPaths(fakeTransport) == paths(IDS[0], IDS[1])
  for number in TESTS:
    assert properties(run, number)["excludedTargets"] == [
      "4건(누락 1, null 1, 타입 위반 1, 중복 1), 확인 범위 6/6"
    ]


@pytest.mark.parametrize(
  "prepareFailure",
  [
    lambda transport: replyJson(transport, {}, 500),
    lambda transport: replyList(transport, None),
    lambda transport: replyList(transport, {}),
    lambda transport: (
      replyJson(transport, {"data": {"id": GROUP_ID}}), replyJson(transport, {}, 500)
    ),
    lambda transport: (
      replyJson(transport, {"data": {"id": GROUP_ID}}), replyJson(transport, [])
    ),
    lambda transport: (
      replyJson(transport, {"data": {"id": GROUP_ID}}), timeout(transport, None)
    ),
  ],
  ids=["group500", "dataNull", "dataObject", "positions500", "topLevel", "positionsTimeout"],
)
def test_prerequisiteFailureBlocks(runApiTests, fakeTransport, prepareFailure):
  prepareFailure(fakeTransport)
  fakeTransport.reply()
  run = runTcs(runApiTests)
  assert judgements(run) == each(PREREQUISITE)
  assert not any("/details" in path for path in sentPaths(fakeTransport))


def test_positionsContentTypeViolationDoesNotBlock(runApiTests, fakeTransport):
  replyJson(fakeTransport, {"data": {"id": GROUP_ID}})
  replyJson(fakeTransport, {"data": [listItem(IDS[0])]}, contentType="text/html")
  normal(fakeTransport, IDS[0])
  assert judgements(runTcs(runApiTests)) == each(PASS)


@pytest.mark.parametrize(
  "replies, expected",
  [
    ((normal, normal), PASS),
    ((different, normal), FAIL),
    ((serverError, normal), None),
    ((unlisted, normal), DECLARED),
  ],
  ids=["pass", "fail", "status", "notJudged"],
)
def test_reportsHaveNoIdsOrResponseValues(
  pytester, runApiTests, fakeTransport, replies, expected
):
  prepare(fakeTransport, *replies)
  htmlPath = pytester.path / "report.html"
  targets = (TARGET_FILE,)
  run = runApiTests(f"--html={htmlPath}", "--self-contained-html", targets=targets)
  if expected is None:
    assert judgements(run) == each(BLOCKED, tc031=STATUS_FAIL)
  else:
    assert judgements(run) == each(expected)
  texts = [run.result.stdout.str(), run.result.stderr.str()]
  texts.extend(
    path.read_text(encoding="utf-8") for path in (run.reportDir / "junit.xml", htmlPath)
  )
  assert "targetResultCounts" in texts[-2]
  secrets = (MARKER, OTHER, GROUP_ID, str(COMPANY_ID), *map(str, IDS))
  for text in texts:
    assert [value for value in secrets if value in text] == []
