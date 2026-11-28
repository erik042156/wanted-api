"""TC-API-026·028의 실제 테스트 코드 판정 경로 검증(AUTOMATION_GUIDE 8.3, 8.5, 8.7, 20.1절).

tests/api의 TC 코드를 가짜 전송으로 실행해 통제한 입력의 의도한 판정과 실제 판정을 대조한다. 여기의
Pass·Fail·Blocked·N/A는 코드 검증용이며 실제 서비스의 결과가 아니다. 모든 입력은 합성 데이터와 합성
ID이며, 오류 응답은 처리 경로를 확인하기 위한 것이고 실제 서비스 동작이나 새로운 기대결과가 아니다.

미검증: '확인된 환경 문제' Blocked 경로. 판별 방법이 [미확정]이라 구현하지 않았다.
"""

import json

import pytest
from urllib3.exceptions import NewConnectionError, ReadTimeoutError

TARGET_FILE = "tests/api/test_job_detail_targets.py"
GROUP_PATH = "/api/chaos/recruit/v1/positions/recommended-group"
GROUP_ID = "synthetic-group-01"
POSITIONS_PATH = f"{GROUP_PATH}/{GROUP_ID}/positions"
IDS = (987650001, 987650002, 987650003, 987650004, 987650005)
CANDIDATE = "026"
COMPARE = "028"
TESTS = {
  CANDIDATE: "test_jobDetailAdditionalApplyTypeElements",
  COMPARE: "test_jobDetailPreferredLanguagesElements",
}
MARKER = "probe-response-value-5207"

# (pytest 결과, 판정 상태, QA Result, 원인)
PASS = ("passed", "판정", "Pass", "")
FAIL = ("failure", "판정", "Fail", "Assertion 실패")
BLOCKED = ("skipped", "판정", "Blocked", "미확인")
PREREQUISITE = ("skipped", "판정", "Blocked", "선행 API 실패")
NOT_APPLICABLE = ("skipped", "판정", "N/A", "")
DECLARED = ("failure", "미판정", "", "미확인")
SETUP_ERROR = ("error", "미판정", "", "미확인")

REMOVE = object()


def detailPath(positionId) -> str:
  return f"/api/chaos/jobs/v5/{positionId}/details"


def replyJson(transport, value, status: int = 200, contentType: str = "application/json"):
  body = value if isinstance(value, bytes) else json.dumps(value).encode("utf-8")
  transport.reply(status, body, {"Content-Type": contentType})


def replyList(transport, data):
  replyJson(transport, {"data": {"id": GROUP_ID}})
  replyJson(transport, {"data": data})


def items(*ids, **fields) -> list:
  return [{"id": positionId, **fields} for positionId in ids]


def detailBody(value, fieldName: str = "preferred_languages") -> dict:
  job = {} if value is REMOVE else {fieldName: value}
  return {"data": {"job": job}}


# 대상 1건의 응답을 준비하는 함수. 이름은 그 대상의 의도한 결과다.
def passing(transport, positionId):
  replyJson(transport, detailBody(["synthetic"]))


def failing(transport, positionId):
  replyJson(transport, detailBody([1]))


def notApplicable(transport, positionId):
  replyJson(transport, detailBody(None))


def blocked(transport, positionId):
  replyJson(transport, {}, 500)


def unlisted(transport, positionId):
  # 리다이렉트 한도 초과(8.5절 표 밖 실패)
  for _ in range(31):
    transport.redirect(detailPath(positionId))


def replyTargets(transport, *replies):
  replyList(transport, items(*IDS[: len(replies)]))
  for positionId, reply in zip(IDS, replies):
    reply(transport, positionId)


def runTc(runApiTests, number: str, **kwargs):
  return runApiTests(targets=(f"{TARGET_FILE}::{TESTS[number]}",), **kwargs)


def judgement(run, number: str) -> tuple:
  outcome, properties, _ = run.cases[f"TC-API-{number}"]
  values = [properties[name] for name in ("judgementStatus", "qaResult", "cause")]
  assert all(len(value) == 1 for value in values)
  return (outcome, *(value[0] for value in values))


def properties(run, number: str = COMPARE) -> dict:
  return run.cases[f"TC-API-{number}"][1]


def reasonOf(run, number: str) -> str:
  return properties(run, number)["reason"][0]


def sentPaths(transport) -> list[str]:
  return [sent.path.split("?")[0] for sent in transport.sent]


def paths(*positionIds) -> list[str]:
  return [GROUP_PATH, POSITIONS_PATH, *(detailPath(positionId) for positionId in positionIds)]


def assertNoIdentifiers(run):
  for _, recorded, message in run.cases.values():
    text = message + repr({
      name: values for name, values in recorded.items() if name not in ("tcId",)
    })
    assert not any(str(positionId) in text for positionId in IDS)
    assert GROUP_ID not in text and MARKER not in text


# TC-API-028 대상별 판정


@pytest.mark.parametrize(
  "value, expected",
  [
    (["synthetic"], PASS),
    (["a", ""], PASS),
    (None, NOT_APPLICABLE),
    ([], NOT_APPLICABLE),
    (REMOVE, FAIL),
    (MARKER, FAIL),
    ({}, FAIL),
    (0, FAIL),
    (False, FAIL),
    ([None], FAIL),
    ([1], FAIL),
    ([True], FAIL),
    (["a", {}], FAIL),
    ([[]], FAIL),
  ],
  ids=repr,
)
def test_languagesValue(runApiTests, fakeTransport, value, expected):
  replyList(fakeTransport, items(IDS[0]))
  replyJson(fakeTransport, detailBody(value))
  run = runTc(runApiTests, COMPARE)
  assert judgement(run, COMPARE) == expected
  assert sentPaths(fakeTransport) == paths(IDS[0])
  assert properties(run)["targetCount"] == ["1"]
  assertNoIdentifiers(run)


def test_failReportsEveryViolationWithOrder(runApiTests, fakeTransport):
  replyList(fakeTransport, items(*IDS[:3]))
  for value in ([MARKER, 1], MARKER, REMOVE):
    replyJson(fakeTransport, detailBody(value))
  run = runTc(runApiTests, COMPARE)
  assert judgement(run, COMPARE) == FAIL
  message = run.cases["TC-API-028"][2]
  for path in (
    "대상 1 data.job.preferred_languages[1]",
    "대상 2 data.job.preferred_languages",
    "대상 3 data.job.preferred_languages",
  ):
    assert path in message
  assert properties(run)["targetResultCounts"] == [
    "Fail 3, 미판정 0, Blocked 0, Pass 0, N/A 0"
  ]
  assertNoIdentifiers(run)


@pytest.mark.parametrize(
  "reply",
  [
    (500, {}), (401, {}), (204, b""), (200, b"not json"), (200, []), (200, {}),
    (200, {"data": None}), (200, {"data": []}), (200, {"data": {}}),
    (200, {"data": {"job": None}}), (200, {"data": {"job": []}}), "timeout", "refused",
  ],
  ids=repr,
)
@pytest.mark.parametrize("position", [0, 1], ids=["first", "second"])
def test_unreachableTargetIsBlockedAndOthersContinue(
  runApiTests, fakeTransport, reply, position
):
  replyList(fakeTransport, items(*IDS[:3]))
  for index in range(3):
    if index != position:
      passing(fakeTransport, IDS[index])
    elif reply == "timeout":
      fakeTransport.fail(lambda pool, conn, url: ReadTimeoutError(pool, url, "timed out"))
    elif reply == "refused":
      fakeTransport.fail(lambda pool, conn, url: NewConnectionError(conn, "refused"))
    else:
      replyJson(fakeTransport, reply[1], reply[0])
  run = runTc(runApiTests, COMPARE)
  assert judgement(run, COMPARE) == BLOCKED
  assert sentPaths(fakeTransport) == paths(*IDS[:3])
  assert properties(run)["targetResultCounts"] == [
    "Fail 0, 미판정 0, Blocked 1, Pass 2, N/A 0"
  ]
  assert f"대상 {position + 1}: Blocked" in reasonOf(run, COMPARE)
  assertNoIdentifiers(run)


@pytest.mark.parametrize(
  "replies, expected, counts",
  [
    ((passing, passing), PASS, (0, 0, 0, 2, 0)),
    ((notApplicable, passing), PASS, (0, 0, 0, 1, 1)),
    ((notApplicable, notApplicable), NOT_APPLICABLE, (0, 0, 0, 0, 2)),
    ((blocked, notApplicable), BLOCKED, (0, 0, 1, 0, 1)),
    ((passing, blocked), BLOCKED, (0, 0, 1, 1, 0)),
    ((unlisted, passing), DECLARED, (0, 1, 0, 1, 0)),
    ((blocked, unlisted), DECLARED, (0, 1, 1, 0, 0)),
    ((notApplicable, unlisted), DECLARED, (0, 1, 0, 0, 1)),
    ((unlisted, failing), FAIL, (1, 1, 0, 0, 0)),
    ((blocked, failing), FAIL, (1, 0, 1, 0, 0)),
    ((failing, passing, notApplicable), FAIL, (1, 0, 0, 1, 1)),
    ((passing, notApplicable, blocked, unlisted, failing), FAIL, (1, 1, 1, 1, 1)),
    ((passing, notApplicable, blocked, unlisted), DECLARED, (0, 1, 1, 1, 1)),
  ],
  ids=lambda value: "+".join(item.__name__ for item in value)
  if isinstance(value, tuple) and value and callable(value[0]) else "",
)
def test_aggregationAndRecords(runApiTests, fakeTransport, replies, expected, counts):
  replyTargets(fakeTransport, *replies)
  run = runTc(runApiTests, COMPARE, compareTargetCount=len(replies))
  assert judgement(run, COMPARE) == expected
  assert fakeTransport.outcomes == []
  assert set(sentPaths(fakeTransport)) == set(paths(*IDS[: len(replies)]))
  recorded = properties(run)
  labels = ("Fail", "미판정", "Blocked", "Pass", "N/A")
  assert recorded["targetCount"] == [str(len(replies))]
  assert recorded["targetResultCounts"] == [
    ", ".join(f"{name} {count}" for name, count in zip(labels, counts))
  ]
  assert [text.split(":")[0] for text in recorded["targetResult"]] == [
    f"대상 {order}" for order in range(1, len(replies) + 1)
  ]
  assert recorded["excludedTargets"] == [
    f"0건(누락 0, null 0, 타입 위반 0, 중복 0), 확인 범위 {len(replies)}/{len(replies)}"
  ]
  # N/A 대상은 TC 전체가 N/A가 아닐 때만 미검증 항목으로 남긴다.
  unverifiedCount = 0 if expected == NOT_APPLICABLE else counts[4]
  assert len(recorded.get("unverified", [])) == unverifiedCount
  assertNoIdentifiers(run)


@pytest.mark.parametrize("contentType", ["text/html", ""])
@pytest.mark.parametrize("value, expected", [(["a"], PASS), ([1], FAIL), (None, NOT_APPLICABLE)])
def test_contentTypeViolationDoesNotStopBodyJudgement(
  runApiTests, fakeTransport, contentType, value, expected
):
  replyList(fakeTransport, items(IDS[0]))
  replyJson(fakeTransport, detailBody(value), contentType=contentType)
  assert judgement(runTc(runApiTests, COMPARE), COMPARE) == expected


@pytest.mark.parametrize("count", [1, 3, 5, 9])
def test_compareCallsUpToConfiguredCount(runApiTests, fakeTransport, count):
  expected = IDS[:count]
  replyList(fakeTransport, items(*IDS))
  for positionId in expected:
    passing(fakeTransport, positionId)
  fakeTransport.reply()
  run = runTc(runApiTests, COMPARE, compareTargetCount=count)
  assert judgement(run, COMPARE) == PASS
  assert sentPaths(fakeTransport) == paths(*expected)
  assert properties(run)["targetCount"] == [str(len(expected))]


def test_exclusionsAreRecorded(runApiTests, fakeTransport):
  data = [{}, *items(None, MARKER, IDS[0], IDS[0], IDS[1], IDS[2], IDS[3])]
  replyList(fakeTransport, data)
  for positionId in IDS[:3]:
    passing(fakeTransport, positionId)
  run = runTc(runApiTests, COMPARE)
  assert judgement(run, COMPARE) == PASS
  assert properties(run)["excludedTargets"] == [
    "4건(누락 1, null 1, 타입 위반 1, 중복 1), 확인 범위 7/8"
  ]
  assertNoIdentifiers(run)


def test_emptyListIsNotApplicable(runApiTests, fakeTransport):
  replyList(fakeTransport, [])
  fakeTransport.reply()
  run = runTc(runApiTests, COMPARE)
  assert judgement(run, COMPARE) == NOT_APPLICABLE
  assert sentPaths(fakeTransport) == paths()
  assert properties(run)["targetCount"] == ["0"]
  assert properties(run)["targetResultCounts"] == [
    "Fail 0, 미판정 0, Blocked 0, Pass 0, N/A 0"
  ]


@pytest.mark.parametrize(
  "data", [[{}], items(None, True, MARKER), [MARKER]], ids=["missing", "invalid", "nonObject"]
)
def test_noValidTargetIsBlockedByPrerequisite(runApiTests, fakeTransport, data):
  replyList(fakeTransport, data)
  fakeTransport.reply()
  run = runTc(runApiTests, COMPARE)
  assert judgement(run, COMPARE) == PREREQUISITE
  assert sentPaths(fakeTransport) == paths()
  assert properties(run)["targetCount"] == ["0"]
  assert properties(run)["excludedTargets"][0].startswith(f"{len(data)}건(")
  assertNoIdentifiers(run)


@pytest.mark.parametrize("number", TESTS)
@pytest.mark.parametrize("failsAt", ["group", "positions", "dataType"])
def test_prerequisiteFailureBlocks(runApiTests, fakeTransport, number, failsAt):
  if failsAt == "group":
    replyJson(fakeTransport, {}, 500)
  elif failsAt == "positions":
    replyJson(fakeTransport, {"data": {"id": GROUP_ID}})
    replyJson(fakeTransport, {}, 500)
  else:
    replyList(fakeTransport, None)
  fakeTransport.reply()
  run = runTc(runApiTests, number)
  assert judgement(run, number) == PREREQUISITE
  assert not any("/details" in path for path in sentPaths(fakeTransport))


@pytest.mark.parametrize("blockedAt", [0, 1])
def test_blockedTargetRequestLeavesTcNotJudged(runApiTests, fakeTransport, blockedAt):
  """전송 전 차단은 앞 대상이 Fail이어도 집계 없이 TC 전체가 미판정이다."""
  replyList(fakeTransport, items(*IDS[:3]))
  for index in range(blockedAt):
    failing(fakeTransport, IDS[index])
  fakeTransport.redirect("https://other.invalid/")
  fakeTransport.reply()
  run = runTc(runApiTests, COMPARE)
  assert judgement(run, COMPARE) == SETUP_ERROR
  assert "targetResultCounts" not in properties(run)
  assert sentPaths(fakeTransport) == paths(*IDS[: blockedAt + 1])


# TC-API-026


def candidateList(candidateIndex: int = 0) -> list:
  data = items(*IDS, additional_apply_type=[])
  data[candidateIndex]["additional_apply_type"] = ["synthetic"]
  return data


@pytest.mark.parametrize(
  "value, expected",
  [
    (["synthetic"], PASS),
    (None, NOT_APPLICABLE),
    ([], NOT_APPLICABLE),
    (REMOVE, FAIL),
    (MARKER, FAIL),
    ({}, FAIL),
    (0, FAIL),
    (False, FAIL),
    ([None], FAIL),
    ([MARKER, 1], FAIL),
    ([{}], FAIL),
  ],
  ids=repr,
)
def test_applyTypeValue(runApiTests, fakeTransport, value, expected):
  replyList(fakeTransport, candidateList())
  replyJson(fakeTransport, detailBody(value, "additional_apply_type"))
  run = runTc(runApiTests, CANDIDATE)
  assert judgement(run, CANDIDATE) == expected
  assert sentPaths(fakeTransport) == paths(IDS[0])
  assertNoIdentifiers(run)


@pytest.mark.parametrize(
  "data, expected",
  [
    ([], NOT_APPLICABLE),
    (items(IDS[0], additional_apply_type=None), NOT_APPLICABLE),
    (items(IDS[0], additional_apply_type=[]), NOT_APPLICABLE),
    (items(IDS[0]), PREREQUISITE),
    (items(IDS[0], additional_apply_type=MARKER), PREREQUISITE),
    ([MARKER], PREREQUISITE),
    (items(None, additional_apply_type=["a"]), PREREQUISITE),
  ],
  ids=["empty", "null", "emptyArray", "missing", "type", "nonObject", "invalidId"],
)
def test_candidateAbsent(runApiTests, fakeTransport, data, expected):
  replyList(fakeTransport, data)
  fakeTransport.reply()
  run = runTc(runApiTests, CANDIDATE)
  assert judgement(run, CANDIDATE) == expected
  assert sentPaths(fakeTransport) == paths()
  assertNoIdentifiers(run)


@pytest.mark.parametrize(
  "status, body",
  [
    (500, {}), (401, {}), (200, b"not json"), (200, []), (200, {"data": None}),
    (200, {"data": {}}), (200, {"data": {"job": []}}),
  ],
  ids=repr,
)
def test_candidateDetailUnreachableIsBlocked(runApiTests, fakeTransport, status, body):
  replyList(fakeTransport, candidateList())
  replyJson(fakeTransport, body, status)
  run = runTc(runApiTests, CANDIDATE)
  assert judgement(run, CANDIDATE) == BLOCKED


def test_candidateDetailTimeoutAndUnlisted(runApiTests, fakeTransport):
  replyList(fakeTransport, candidateList())
  fakeTransport.fail(lambda pool, conn, url: ReadTimeoutError(pool, url, "timed out"))
  assert judgement(runTc(runApiTests, CANDIDATE), CANDIDATE) == BLOCKED
  replyList(fakeTransport, candidateList())
  unlisted(fakeTransport, IDS[0])
  assert judgement(runTc(runApiTests, CANDIDATE), CANDIDATE) == DECLARED


def test_candidateBlockedRequestIsNotJudged(runApiTests, fakeTransport):
  replyList(fakeTransport, candidateList())
  fakeTransport.redirect("https://other.invalid/")
  fakeTransport.reply()
  assert judgement(runTc(runApiTests, CANDIDATE), CANDIDATE) == SETUP_ERROR
  assert sentPaths(fakeTransport) == paths(IDS[0])


# 두 TC의 호출 공유


@pytest.mark.parametrize(
  "candidateIndex", [0, 2, 4], ids=["firstTarget", "inTargets", "outsideTargets"]
)
@pytest.mark.parametrize("reverses", [False, True], ids=["026first", "028first"])
def test_candidateAddsAtMostOneCall(runApiTests, fakeTransport, candidateIndex, reverses):
  """후보가 비교 대상이면 저장한 응답을 재사용하고, 아니면 후보 1건만 더 요청한다."""
  order = [CANDIDATE, COMPARE]
  if reverses:
    order.reverse()
  candidate, targetIds = IDS[candidateIndex], IDS[:3]
  groups = [targetIds, (candidate,)] if reverses else [(candidate,), targetIds]
  requested = list(dict.fromkeys(positionId for group in groups for positionId in group))
  assert len(requested) == len(targetIds) + (candidateIndex == 4)
  replyList(fakeTransport, candidateList(candidateIndex))
  both = {"preferred_languages": ["a"], "additional_apply_type": ["b"]}
  for _ in requested:
    replyJson(fakeTransport, {"data": {"job": both}})
  fakeTransport.reply()
  targets = tuple(f"{TARGET_FILE}::{TESTS[number]}" for number in order)
  run = runApiTests(targets=targets)
  assert [judgement(run, number) for number in order] == [PASS, PASS]
  assert sentPaths(fakeTransport) == paths(*requested)


@pytest.mark.parametrize("scenario", ["pass", "fail", "blocked"])
def test_reportsHaveNoResponseValues(pytester, runApiTests, fakeTransport, scenario):
  value = {"pass": [MARKER], "fail": MARKER, "blocked": MARKER}[scenario]
  replyList(fakeTransport, candidateList())
  for _ in IDS[:3]:
    job = {"preferred_languages": value, "additional_apply_type": value}
    body = {"data": MARKER} if scenario == "blocked" else {"data": {"job": job}}
    replyJson(fakeTransport, body)
  htmlPath = pytester.path / "report.html"
  run = runApiTests(f"--html={htmlPath}", "--self-contained-html", targets=(TARGET_FILE,))
  expected = {"pass": PASS, "fail": FAIL, "blocked": BLOCKED}[scenario]
  assert [judgement(run, number) for number in TESTS] == [expected] * 2
  texts = [run.result.stdout.str(), run.result.stderr.str()]
  texts.extend(
    path.read_text(encoding="utf-8") for path in (run.reportDir / "junit.xml", htmlPath)
  )
  assert "targetResultCounts" in texts[-2]
  assert not any(MARKER in text or GROUP_ID in text for text in texts)
  assert not any(str(positionId) in text for text in texts for positionId in IDS)
