"""API-003 fixture와 공통 선행 판정의 Mock 검증(AUTOMATION_GUIDE 8.5, 8.7, 9, 11.2절).

실제 tests/api/conftest.py를 쓰는 임시 프로젝트에서 시험 테스트를 가짜 전송으로 실행한다. 합성
데이터와 합성 ID만 사용하며, TC-API-9xx는 시험용 ID이고 승인된 TC가 아니다. 시험 테스트의 판정은
코드의 처리 경로 확인용이다.
"""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from urllib3.exceptions import NewConnectionError, ReadTimeoutError

from config import settings

AUTOMATION_DIR = Path(__file__).resolve().parents[2]
API_CONFTEST = AUTOMATION_DIR / "tests" / "api" / "conftest.py"
GROUP_PATH = "/api/chaos/recruit/v1/positions/recommended-group"
GROUP_ID = "synthetic-group-01"
POSITIONS_PATH = f"{GROUP_PATH}/{GROUP_ID}/positions"
IDS = (987650001, 987650002, 987650003, 987650004, 987650005)
JUDGEMENT_NAMES = ("judgementStatus", "qaResult", "cause")

PASS = ("passed", "판정", "Pass", "")
BLOCKED = ("skipped", "판정", "Blocked", "미확인")
PREREQUISITE = ("skipped", "판정", "Blocked", "선행 API 실패")
NOT_APPLICABLE = ("skipped", "판정", "N/A", "")
DECLARED = ("failure", "미판정", "", "미확인")
SETUP_ERROR = ("error", "미판정", "", "미확인")

HEADER = """
from support.response_preconditions import (
  findResponseObject,
  requireDetailBody,
  requireDetailJob,
  requireDetailResult,
  requirePrerequisiteValue,
  requireResponseObject,
)
from support.result_recorder import Cause
from support.target_selection import CandidateStatus
"""

# 첫 대상 상세: 결과만 필요한 TC(901), 본문이 필요한 TC(902), data.job이 필요한 TC(903)
FIRST_PROBE = HEADER + """

def test_result(firstTargetDetail, resultRecorder):
  \"\"\"TC-API-901\"\"\"
  result = requireDetailResult(firstTargetDetail, resultRecorder)
  with resultRecorder.expectedResult():
    assert result.apiId == "API-003"


def test_body(firstTargetDetail, resultRecorder):
  \"\"\"TC-API-902\"\"\"
  body = requireDetailBody(firstTargetDetail, resultRecorder)
  with resultRecorder.expectedResult():
    assert body is firstTargetDetail.result.data


def test_job(firstTargetDetail, resultRecorder):
  \"\"\"TC-API-903\"\"\"
  job = requireDetailJob(firstTargetDetail, resultRecorder)
  with resultRecorder.expectedResult():
    assert job == {"synthetic": 1}
  # 받은 복사본을 바꿔도 다른 테스트에 영향을 주지 않는다.
  job["changed"] = True
"""

# 비교 대상: 선정 결과와 대상별 도달 상태를 속성으로 남긴다.
COMPARE_PROBE = HEADER + """

def test_compare(compareDetails, resultRecorder, request):
  \"\"\"TC-API-904\"\"\"
  items = requirePrerequisiteValue(compareDetails.positions, resultRecorder)
  selection = compareDetails.selection
  states = []
  for detail in compareDetails.details:
    target = findResponseObject("API-003", detail.result, "data.job")
    state = "reached" if target.isReached else "unlisted" if target.isUnlistedFailure else "blocked"
    states.append(f"{detail.order}:{state}")
  request.node.user_properties.extend([
    ("states", " ".join(states)),
    ("selection", f"{len(selection.targets)}/{selection.checkedCount}/{len(items)}"),
    ("excluded", selection.describeExclusions()),
  ])
  assert [detail.order for detail in compareDetails.details] == [
    target.order for target in selection.targets
  ]
  with resultRecorder.expectedResult():
    assert len(compareDetails.details) <= selection.requestedCount
"""

CANDIDATE_PROBE = HEADER + """

def test_candidate(candidateDetail, resultRecorder):
  \"\"\"TC-API-905\"\"\"
  requirePrerequisiteValue(candidateDetail.positions, resultRecorder)
  selection = candidateDetail.selection
  if selection.status is CandidateStatus.NOT_APPLICABLE:
    assert candidateDetail.result is None
    resultRecorder.notApplicable(selection.reason)
  if selection.status is CandidateStatus.BLOCKED:
    assert candidateDetail.result is None
    resultRecorder.blocked(selection.reason, Cause.PREREQUISITE)
  job = requireResponseObject(
    candidateDetail.result, resultRecorder, "API-003", "data.job", Cause.UNKNOWN
  )
  with resultRecorder.expectedResult():
    assert job == {"synthetic": 1}
"""

FIRST_TCS = ("TC-API-901", "TC-API-902", "TC-API-903")


def detailPath(positionId) -> str:
  return f"/api/chaos/jobs/v5/{positionId}/details"


def replyJson(transport, value, status: int = 200):
  body = value if isinstance(value, bytes) else json.dumps(value).encode("utf-8")
  transport.reply(status, body, {"Content-Type": "application/json"})


def replyList(transport, data):
  replyJson(transport, {"data": {"id": GROUP_ID}})
  replyJson(transport, {"data": data})


def replyDetail(transport, count: int = 1):
  for _ in range(count):
    replyJson(transport, {"data": {"job": {"synthetic": 1}}})


def items(*ids, **fields) -> list:
  return [{"id": positionId, **fields} for positionId in ids]


def timeout(pool, conn, url):
  return ReadTimeoutError(pool, url, "timed out")


def refused(pool, conn, url):
  return NewConnectionError(conn, "refused")


@pytest.fixture
def runProbe(nestedProject, runApiTests):
  def run(*probes, targets: tuple = (), **kwargs):
    root = nestedProject.path
    (root / "pytest.ini").write_text(
      (AUTOMATION_DIR / "pytest.ini").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (root / "tests" / "api" / "conftest.py").write_text(
      API_CONFTEST.read_text(encoding="utf-8"), encoding="utf-8"
    )
    for number, probe in enumerate(probes):
      (root / "tests" / "api" / f"test_probe{number}.py").write_text(probe, encoding="utf-8")
    if targets:
      kwargs["targets"] = targets
    return runApiTests(projectDir=root, **kwargs)

  return run


def judgement(run, tcId) -> tuple:
  outcome, properties, _ = run.cases[tcId]
  return (outcome, *(properties[name][0] for name in JUDGEMENT_NAMES))


def judgements(run, tcIds=FIRST_TCS) -> list[tuple]:
  return [judgement(run, tcId) for tcId in tcIds]


def record(run, name) -> str:
  return run.cases["TC-API-904"][1][name][0]


def sentPaths(transport) -> list[str]:
  """Query를 제외한 전송 경로."""
  return [sent.path.split("?")[0] for sent in transport.sent]


def paths(*positionIds) -> list[str]:
  return [GROUP_PATH, POSITIONS_PATH, *(detailPath(positionId) for positionId in positionIds)]


# 첫 유효 대상


def test_firstTargetIsFetchedOnceAndShared(runProbe, fakeTransport):
  replyList(fakeTransport, [{"id": None}, *items(IDS[0], IDS[1])])
  replyDetail(fakeTransport)
  run = runProbe(FIRST_PROBE, compareTargetCount=None)
  assert judgements(run) == [PASS] * 3
  # 비교 대상 수 없이도 첫 대상 1건만 요청한다. 숫자 Key는 달라도 요청 조건에서 제외한다.
  assert sentPaths(fakeTransport) == paths(IDS[0])
  assert fakeTransport.sent[2].path == f"{detailPath(IDS[0])}?1000000000002="


def test_withoutInjectionNumericKeyAndRefererAreNotSent(runProbe, fakeTransport):
  replyList(fakeTransport, items(IDS[0]))
  replyDetail(fakeTransport)
  runProbe(FIRST_PROBE, injectsNumericKey=False)
  sent = fakeTransport.sent[2]
  assert sent.path == detailPath(IDS[0])
  assert "referer" not in {name.lower() for name in sent.headers}


@pytest.mark.parametrize(
  "data",
  [[], [{}], items(None, True, "987650001"), ["synthetic"], None, {}, "synthetic"],
  ids=repr,
)
def test_missingPositionIdBlocksWithoutDetailCall(runProbe, fakeTransport, data):
  replyList(fakeTransport, data)
  fakeTransport.reply()
  run = runProbe(FIRST_PROBE)
  assert judgements(run) == [PREREQUISITE] * 3
  assert sentPaths(fakeTransport) == paths()
  reason = run.cases["TC-API-901"][1]["reason"][0]
  assert "API-002" in reason and "987650001" not in reason


@pytest.mark.parametrize("failsAt", ["group", "positionsStatus", "positionsBody", "positionsLimit"])
def test_prerequisiteFailureBlocksAllFixtures(runProbe, fakeTransport, failsAt):
  if failsAt == "group":
    replyJson(fakeTransport, {}, 500)
  else:
    replyJson(fakeTransport, {"data": {"id": GROUP_ID}})
  if failsAt == "positionsStatus":
    replyJson(fakeTransport, {}, 500)
  if failsAt == "positionsBody":
    replyJson(fakeTransport, b"not json")
  if failsAt == "positionsLimit":
    for _ in range(31):
      fakeTransport.redirect(POSITIONS_PATH)
  run = runProbe(FIRST_PROBE, COMPARE_PROBE, CANDIDATE_PROBE)
  tcIds = (*FIRST_TCS, "TC-API-904", "TC-API-905")
  assert judgements(run, tcIds) == [PREREQUISITE] * 5
  assert not any("/details" in path for path in sentPaths(fakeTransport))


@pytest.mark.parametrize(
  "reply, expected",
  [
    ((500, {}), [PASS, BLOCKED, BLOCKED]),
    ((401, {}), [PASS, BLOCKED, BLOCKED]),
    ((200, b"not json"), [PASS, BLOCKED, BLOCKED]),
    ((200, []), [PASS, PASS, BLOCKED]),
    ((200, {}), [PASS, PASS, BLOCKED]),
    ((200, {"data": None}), [PASS, PASS, BLOCKED]),
    ((200, {"data": []}), [PASS, PASS, BLOCKED]),
    ((200, {"data": {}}), [PASS, PASS, BLOCKED]),
    ((200, {"data": {"job": None}}), [PASS, PASS, BLOCKED]),
    ((200, {"data": {"job": []}}), [PASS, PASS, BLOCKED]),
  ],
  ids=repr,
)
def test_firstDetailFailureBlocksWithUnknownCause(runProbe, fakeTransport, reply, expected):
  status, body = reply
  replyList(fakeTransport, items(IDS[0]))
  replyJson(fakeTransport, body, status)
  fakeTransport.reply()
  run = runProbe(FIRST_PROBE)
  assert judgements(run) == expected
  assert sentPaths(fakeTransport) == paths(IDS[0])


@pytest.mark.parametrize("error", [timeout, refused], ids=["timeout", "refused"])
def test_firstDetailNoResponseBlocksDependents(runProbe, fakeTransport, error):
  replyList(fakeTransport, items(IDS[0]))
  fakeTransport.fail(error)
  run = runProbe(FIRST_PROBE)
  assert judgements(run) == [PASS, BLOCKED, BLOCKED]
  assert len(fakeTransport.sent) == 3


def test_firstDetailUnlistedFailureIsNotJudged(runProbe, fakeTransport):
  replyList(fakeTransport, items(IDS[0]))
  for _ in range(31):
    fakeTransport.redirect(detailPath(IDS[0]))
  run = runProbe(FIRST_PROBE)
  assert judgements(run) == [PASS, DECLARED, DECLARED]
  assert len(fakeTransport.sent) == 33


@pytest.mark.parametrize("probe", [FIRST_PROBE, COMPARE_PROBE, CANDIDATE_PROBE],
                         ids=["first", "compare", "candidate"])
def test_blockedDetailRequestRaises(runProbe, fakeTransport, probe):
  """전송 전 차단은 fixture에서 예외로 전달되어 미판정이며 다시 전송하지 않는다."""
  replyList(fakeTransport, items(IDS[0], additional_apply_type=["a"]))
  fakeTransport.redirect("https://other.invalid/")
  fakeTransport.reply()
  run = runProbe(probe)
  assert {judgement(run, tcId) for tcId in run.cases} == {SETUP_ERROR}
  assert len(fakeTransport.sent) == 3


# 비교 대상


@pytest.mark.parametrize("count", [1, 3, 5, 9])
def test_compareFetchesUpToConfiguredCount(runProbe, fakeTransport, count):
  replyList(fakeTransport, items(*IDS))
  expected = IDS[:count]
  replyDetail(fakeTransport, len(expected))
  run = runProbe(COMPARE_PROBE, compareTargetCount=count)
  assert judgement(run, "TC-API-904") == PASS
  assert sentPaths(fakeTransport) == paths(*expected)
  assert record(run, "states") == " ".join(f"{n}:reached" for n in range(1, len(expected) + 1))
  assert record(run, "selection") == f"{len(expected)}/{len(expected)}/5"


def test_compareExclusionsAndDecimalIds(runProbe, fakeTransport):
  replyList(fakeTransport, items(None, 1.0, 1, 2.5, True, 3, 4))
  replyDetail(fakeTransport, 3)
  run = runProbe(COMPARE_PROBE)
  assert sentPaths(fakeTransport) == paths("1", "2.5", "3")
  assert record(run, "selection") == "3/6/7"
  assert record(run, "excluded") == "누락 0, null 1, 타입 위반 1, 중복 1"


def test_compareTargetFailuresArePassedAsResults(runProbe, fakeTransport):
  replyList(fakeTransport, items(*IDS))
  replyJson(fakeTransport, {}, 500)
  fakeTransport.fail(timeout)
  for _ in range(31):
    fakeTransport.redirect(detailPath(IDS[2]))
  replyJson(fakeTransport, {"data": {"job": []}})
  replyDetail(fakeTransport)
  run = runProbe(COMPARE_PROBE, compareTargetCount=5)
  assert judgement(run, "TC-API-904") == PASS
  assert record(run, "states") == "1:blocked 2:blocked 3:unlisted 4:blocked 5:reached"
  assert sentPaths(fakeTransport)[-2:] == [detailPath(IDS[3]), detailPath(IDS[4])]


def test_compareStopsAtBlockedRequest(runProbe, fakeTransport):
  replyList(fakeTransport, items(*IDS[:3]))
  replyDetail(fakeTransport)
  fakeTransport.redirect("https://other.invalid/")
  fakeTransport.reply()
  run = runProbe(COMPARE_PROBE)
  assert judgement(run, "TC-API-904") == SETUP_ERROR
  assert sentPaths(fakeTransport) == paths(IDS[0], IDS[1])


@pytest.mark.parametrize("data", [[], items(None)], ids=["empty", "noValidId"])
def test_compareWithoutTargetsSendsNothing(runProbe, fakeTransport, data):
  replyList(fakeTransport, data)
  fakeTransport.reply()
  run = runProbe(COMPARE_PROBE)
  assert record(run, "selection") == f"0/{len(data)}/{len(data)}"
  assert sentPaths(fakeTransport) == paths()


@pytest.mark.parametrize("count", [None, 0, True, 1.5])
def test_compareWithoutValidCountDoesNotCall(runProbe, fakeTransport, count):
  fakeTransport.reply()
  run = runProbe(COMPARE_PROBE, compareTargetCount=count)
  assert judgement(run, "TC-API-904")[:2] == ("error", "미판정")
  assert "compareTargetCount" in run.cases["TC-API-904"][2]
  assert fakeTransport.sent == []


def loadApiConftest():
  spec = importlib.util.spec_from_file_location("apiConftestForCount", API_CONFTEST)
  module = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(module)
  return module


def test_realRunUsesOnlyConfiguredCount(monkeypatch):
  """가짜 전송 실행기가 없으면 config의 값만 쓰며 코드 기본값이 없다."""
  assert settings.RUN_SETTINGS.compareTargetCount is None
  compareTargetCount = loadApiConftest().compareTargetCount.__wrapped__
  config = SimpleNamespace(pluginmanager=SimpleNamespace(get_plugins=lambda: []))
  with pytest.raises(settings.ConfigurationError):
    compareTargetCount(config)
  # 시험 값(실행값 아님)
  monkeypatch.setattr(settings, "RUN_SETTINGS", settings.RunSettings(compareTargetCount=7))
  assert compareTargetCount(config) == 7


# TC-API-026 후보


def candidateList(candidateIndex: int) -> list:
  data = items(*IDS, additional_apply_type=[])
  data[candidateIndex]["additional_apply_type"] = ["a"]
  return data


@pytest.mark.parametrize(
  "candidateIndex, expectedDetails",
  [(0, IDS[:3]), (2, IDS[:3]), (4, (*IDS[:3], IDS[4]))],
  ids=["firstTarget", "inTargets", "outsideTargets"],
)
@pytest.mark.parametrize("candidateFirst", [False, True], ids=["afterCompare", "beforeCompare"])
def test_allFixturesShareResponses(
  runProbe, fakeTransport, candidateIndex, expectedDetails, candidateFirst
):
  """첫 대상 1, 나머지 비교 대상 N-1, 후보는 비교 대상 밖일 때만 1회를 순서와 관계없이 지킨다."""
  replyList(fakeTransport, candidateList(candidateIndex))
  replyDetail(fakeTransport, len(expectedDetails))
  probes = [FIRST_PROBE, COMPARE_PROBE, CANDIDATE_PROBE]
  if candidateFirst:
    probes.reverse()
  run = runProbe(*probes, compareTargetCount=3)
  tcIds = (*FIRST_TCS, "TC-API-904", "TC-API-905")
  assert judgements(run, tcIds) == [PASS] * 5
  assert sorted(sentPaths(fakeTransport)) == sorted(paths(*expectedDetails))
  assert fakeTransport.outcomes == []


def test_candidateAloneSendsOnlyCandidate(runProbe, fakeTransport):
  replyList(fakeTransport, candidateList(4))
  replyDetail(fakeTransport)
  run = runProbe(CANDIDATE_PROBE, compareTargetCount=None)
  assert judgement(run, "TC-API-905") == PASS
  assert sentPaths(fakeTransport) == paths(IDS[4])


@pytest.mark.parametrize(
  "data, expected",
  [
    ([], NOT_APPLICABLE),
    (items(IDS[0], additional_apply_type=None), NOT_APPLICABLE),
    (items(IDS[0]), PREREQUISITE),
    (items(None, additional_apply_type=["a"]), PREREQUISITE),
  ],
  ids=["empty", "null", "missingField", "invalidId"],
)
def test_candidateAbsentSendsNothing(runProbe, fakeTransport, data, expected):
  replyList(fakeTransport, data)
  fakeTransport.reply()
  run = runProbe(CANDIDATE_PROBE)
  assert judgement(run, "TC-API-905") == expected
  assert sentPaths(fakeTransport) == paths()


@pytest.mark.parametrize(
  "outcome, expected",
  [("status", BLOCKED), ("structure", BLOCKED), ("timeout", BLOCKED), ("limit", DECLARED)],
)
def test_candidateDetailFailure(runProbe, fakeTransport, outcome, expected):
  replyList(fakeTransport, candidateList(0))
  if outcome == "status":
    replyJson(fakeTransport, {}, 500)
  elif outcome == "structure":
    replyJson(fakeTransport, {"data": {}})
  elif outcome == "timeout":
    fakeTransport.fail(timeout)
  else:
    for _ in range(31):
      fakeTransport.redirect(detailPath(IDS[0]))
  run = runProbe(CANDIDATE_PROBE)
  assert judgement(run, "TC-API-905") == expected
