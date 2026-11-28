"""TC 36건의 통합 Mock 검증(AUTOMATION_GUIDE 8.5, 8.7, 8.8, 9, 10, 11.2, 20.3절).

tests/api의 TC 코드를 같은 실행에서 가짜 전송으로 돌려 API별 호출 횟수, TC 단독 실행, 선행 실패 판정(선정
문서 4절 적용 예), 실행 순서 독립성, 리포트의 Blocked·N/A·미판정 구분, 사유·속성의 값 미포함을 확인한다.
모든 입력은 합성 데이터와 합성 ID이며 여기의 판정은 코드 검증용이다.

요청 경로를 남기는 로그의 group_id·position_id 가림(실행 전 확정 사항 19)은 DEBUG 로그를 포함한 출력에서
함께 확인한다. 옵션·실패 상황별 확인은 test_identifier_path_exposure가 한다.
"""

import importlib.util
import json
from pathlib import Path

import pytest

from config.tc_catalog import TC_CATALOG

MOCK_DIR = Path(__file__).parent


def loadMockModule(name: str):
  """다른 Mock 검증의 합성 응답 생성 함수를 다시 쓰기 위해 파일에서 읽는다."""
  spec = importlib.util.spec_from_file_location(f"phase4_{name}", MOCK_DIR / f"{name}.py")
  module = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(module)
  return module


PHASE3 = loadMockModule("test_phase3_integration")
numbers = PHASE3.numbers

# 이 통합 검증의 대상 파일(TC 36건)
TARGET_FILES = (
  *PHASE3.TARGET_FILES,
  "tests/api/test_api_linkage.py",
  "tests/api/test_list_detail_consistency.py",
)
GROUP_PATH = PHASE3.GROUP_PATH
GROUP_ID = PHASE3.GROUP_ID
POSITIONS_PATH = PHASE3.POSITIONS_PATH
IDS = PHASE3.IDS
COMPANY_ID = PHASE3.COMPANY_ID
MARKER = "probe-response-value-4416"
OTHER = "probe-response-value-9027"

LINKAGE_TC = "030"
JOB_ID_TC = "031"
FIELD_TCS = ("032", "033", "038", "039", "040")
COMPARISON_TCS = (JOB_ID_TC, *FIELD_TCS)
API001_TCS = PHASE3.API001_TCS
API002_TCS = PHASE3.API002_TCS
FIRST_DETAIL_TCS = PHASE3.FIRST_DETAIL_TCS
DETAIL_TCS = PHASE3.DETAIL_TCS
ALL_TCS = (*PHASE3.ALL_TCS, LINKAGE_TC, *COMPARISON_TCS)


def findTests() -> dict:
  """TC 번호별 '파일::함수'. 대상 파일의 선언 순서를 유지한다."""
  PHASE3.TARGET_FILES = TARGET_FILES
  return PHASE3.findTests()


TESTS = findTests()


def detailBody(positionId, value: str = "synthetic", **jobChanges) -> dict:
  """API-003을 쓰는 TC의 기대결과를 모두 충족하고 listBody와 비교 항목이 같은 합성 상세 응답."""
  body = PHASE3.detailBody(positionId, value)
  job = body["data"]["job"]
  job["detail"]["position"] = job["employment_type"] = value
  job["address"]["location"] = job["address"]["district"] = value
  job.update(annual_from=1, annual_to=5)
  job.update(jobChanges)
  return body


def listBody(candidateIndex: int | None = 0, value: str = "synthetic") -> dict:
  body = PHASE3.listBody(candidateIndex, value)
  for item in body["data"]:
    item.update(
      position=value,
      employment_type=value,
      company={"id": COMPANY_ID, "name": value},
      address={"location": value, "district": value},
      career={"annual_from": 1, "annual_to": 5},
    )
  return body


jsonReply = PHASE3.jsonReply
detailPath = PHASE3.detailPath
expectedCounts = PHASE3.expectedCounts
sentCounts = PHASE3.sentCounts
judgements = PHASE3.judgements


@pytest.fixture
def routes(fakeTransport, monkeypatch):
  """요청 순서가 아니라 경로로 응답을 정한다. 정하지 않은 경로의 전송은 실패한다."""
  table = {}
  send = fakeTransport.makeRequest

  def makeRequest(pool, conn, method, url, **kwargs):
    prepare = table.get(url.split("?")[0])
    if prepare is not None:
      prepare(fakeTransport)
    return send(pool, conn, method, url, **kwargs)

  monkeypatch.setattr(fakeTransport, "makeRequest", makeRequest)
  return table


def prepareRoutes(routes, candidateIndex: int | None = 0, value: str = "synthetic", **replaced):
  """모든 API의 정상 응답. replaced는 group, positions, details(순번별 응답)를 바꾼다."""
  group = PHASE3.PHASE2.groupBody()
  group["data"].update(title=value, description=value)
  routes[GROUP_PATH] = replaced.get("group", jsonReply(group))
  routes[POSITIONS_PATH] = replaced.get(
    "positions", jsonReply(listBody(candidateIndex, value))
  )
  details = replaced.get("details", {})
  for index, positionId in enumerate(IDS):
    routes[detailPath(positionId)] = details.get(
      index, jsonReply(detailBody(positionId, value))
    )


def expected(default: str = "P", **groups) -> dict:
  """TC 36건의 기대 판정 코드. groups는 코드=TC 번호 목록이며 나머지는 default다."""
  result = dict.fromkeys(ALL_TCS, default)
  for code, tcNumbers in groups.items():
    for number in tcNumbers:
      assert number in result
      result[number] = code
  return result


def runAll(runApiTests, *options, reverses: bool = False, **kwargs):
  targets = (
    tuple(TESTS[number] for number in reversed(list(TESTS))) if reverses else TARGET_FILES
  )
  run = runApiTests(*options, targets=targets, **kwargs)
  assert set(judgements(run)) == set(ALL_TCS)
  if reverses:
    assert next(iter(run.cases)) == f"TC-API-{list(TESTS)[-1]}"
  return run


def properties(run, number: str) -> dict:
  return run.cases[f"TC-API-{number}"][1]


def test_catalogHasExactlyThe36Tcs():
  assert len(ALL_TCS) == len(set(ALL_TCS)) == 36
  assert set(TESTS) == set(ALL_TCS)
  assert set(TC_CATALOG) == {f"TC-API-{number}" for number in ALL_TCS}


# 호출 횟수와 순서 독립성


@pytest.mark.parametrize("reverses", [False, True], ids=["declared", "reversed"])
@pytest.mark.parametrize("candidateIndex", [0, 2, 4, None], ids=["first", "third", "fifth", "none"])
@pytest.mark.parametrize("count", [1, 3, 5, 9])
def test_callCountsForAllTcs(
  runApiTests, fakeTransport, routes, count, candidateIndex, reverses
):
  """API-001·002 각 1회, API-003은 비교 대상(최대 N)과 대상 밖의 026 후보(최대 1)만 각 1회다."""
  prepareRoutes(routes, candidateIndex)
  run = runAll(runApiTests, reverses=reverses, compareTargetCount=count)
  notApplicable = () if candidateIndex is not None else ("015", "026")
  assert judgements(run) == expected(A=notApplicable)
  targets = set(range(min(count, len(IDS))))
  extra = set() if candidateIndex is None else {candidateIndex} - targets
  assert sentCounts(fakeTransport) == expectedCounts(*targets, *extra)
  assert {sent.method for sent in fakeTransport.sent} == {"GET"}
  if count == 5:
    # 선정 문서 4절: N=5 기준 최대 8회
    assert len(fakeTransport.sent) <= 8
  for number in ("028", *COMPARISON_TCS):
    assert properties(run, number)["targetCount"] == [str(len(targets))]


@pytest.mark.parametrize("number", ALL_TCS)
def test_eachTcRunsAlone(runApiTests, fakeTransport, routes, number):
  # 후보를 비교 대상(3건) 밖에 두어 026 단독 실행이 후보 1건만 요청하는지 확인한다.
  prepareRoutes(routes, candidateIndex=4)
  run = runApiTests(targets=(TESTS[number],))
  assert judgements(run) == {number: "P"}
  if number in API001_TCS:
    assert sentCounts(fakeTransport) == {GROUP_PATH: 1}
    return
  if number in (*API002_TCS, LINKAGE_TC):
    assert sentCounts(fakeTransport) == expectedCounts()
    return
  details = {"026": (4,), **dict.fromkeys(("028", *COMPARISON_TCS), (0, 1, 2))}
  assert sentCounts(fakeTransport) == expectedCounts(*details.get(number, (0,)))


# 선행 실패와 독립 검증(선정 문서 4절 적용 예)


@pytest.mark.parametrize("reverses", [False, True], ids=["declared", "reversed"])
def test_groupStatus500(runApiTests, fakeTransport, routes, reverses):
  prepareRoutes(routes, group=jsonReply({}, 500))
  run = runAll(runApiTests, reverses=reverses)
  codes = expected("R", F=("001",), B=("002", "003"))
  assert judgements(run) == codes
  assert sum(code in ("B", "R") for code in codes.values()) == 35
  assert sentCounts(fakeTransport) == {GROUP_PATH: 1}


@pytest.mark.parametrize("reverses", [False, True], ids=["declared", "reversed"])
def test_positionsStatus500(runApiTests, fakeTransport, routes, reverses):
  prepareRoutes(routes, positions=jsonReply({}, 500))
  run = runAll(runApiTests, reverses=reverses)
  codes = expected(
    P=API001_TCS,
    F=("007", LINKAGE_TC),
    B=(*numbers((8, 15)), "034"),
    R=(*DETAIL_TCS, *COMPARISON_TCS),
  )
  assert judgements(run) == codes
  assert sum(code in ("B", "R") for code in codes.values()) == 31
  assert sentCounts(fakeTransport) == expectedCounts()
  assert properties(run, LINKAGE_TC)["cause"] == ["미확인"]


@pytest.mark.parametrize("reverses", [False, True], ids=["declared", "reversed"])
@pytest.mark.parametrize(
  "candidateIndex, code026",
  [(0, "B"), (2, "P"), (4, "P"), (None, "A")],
  ids=["usesFirst", "inTargets", "outsideTargets", "noCandidate"],
)
def test_firstDetailStatus500(
  runApiTests, fakeTransport, routes, candidateIndex, code026, reverses
):
  """016·031 Fail, 첫 대상에 의존하는 13건은 Blocked, 028·032·033·038~040은 대상별 집계다."""
  prepareRoutes(routes, candidateIndex, details={0: jsonReply({}, 500)})
  run = runAll(runApiTests, reverses=reverses)
  dependents = tuple(number for number in FIRST_DETAIL_TCS if number != "016")
  assert len(dependents) == 13
  codes = {number: "B" for number in (*dependents, "028", *FIELD_TCS)}
  codes.update({"016": "F", JOB_ID_TC: "F", "026": code026})
  if candidateIndex is None:
    codes["015"] = "A"
  assert judgements(run) == {**expected(), **codes}
  independent = (*API001_TCS, *API002_TCS, LINKAGE_TC)
  # 선정 문서 4절의 독립 검증 14건
  assert len(independent) == 14
  assert all(judgements(run)[number] in ("P", "A") for number in independent)
  extra = {candidateIndex} - {None, 0, 1, 2}
  assert sentCounts(fakeTransport) == expectedCounts(0, 1, 2, *extra)
  for number in ("028", *FIELD_TCS):
    assert properties(run, number)["targetResultCounts"] == [
      "Fail 0, 미판정 0, Blocked 1, Pass 2, N/A 0"
    ]
  assert properties(run, JOB_ID_TC)["targetResultCounts"] == [
    "Fail 1, 미판정 0, Blocked 0, Pass 2, N/A 0"
  ]
  assert properties(run, JOB_ID_TC)["cause"] == ["미확인"]


def test_firstDetailStatus500WithOtherMismatch(runApiTests, routes):
  """첫 대상이 Blocked여도 다른 대상의 불일치는 Fail로 집계한다."""
  differing = detailBody(IDS[1], OTHER, annual_from=2, annual_to=6)
  differing["data"]["job"]["company"]["id"] = COMPANY_ID + 1
  differing["data"]["job"]["address"]["company_id"] = COMPANY_ID + 1
  prepareRoutes(
    routes, details={0: jsonReply({}, 500), 1: jsonReply(differing)}
  )
  run = runAll(runApiTests)
  codes = judgements(run)
  assert [codes[number] for number in (JOB_ID_TC, *FIELD_TCS)] == ["F"] * 6
  for number in FIELD_TCS:
    assert properties(run, number)["targetResultCounts"] == [
      "Fail 1, 미판정 0, Blocked 1, Pass 1, N/A 0"
    ]
    assert properties(run, number)["defectStatus"][0].startswith("미확정")


@pytest.mark.parametrize("reverses", [False, True], ids=["declared", "reversed"])
@pytest.mark.parametrize("data", [{}, None, "synthetic"], ids=["object", "null", "string"])
def test_positionsDataNotArray(runApiTests, fakeTransport, routes, data, reverses):
  """008·030 Fail, 목록이 필요한 TC와 상세·비교 TC는 Blocked, 007·034는 독립 검증이다."""
  body = listBody()
  body["data"] = data
  prepareRoutes(routes, positions=jsonReply(body))
  run = runAll(runApiTests, reverses=reverses)
  assert judgements(run) == expected(
    F=("008", LINKAGE_TC), B=numbers((9, 15)), R=(*DETAIL_TCS, *COMPARISON_TCS)
  )
  assert sentCounts(fakeTransport) == expectedCounts()


def test_contentTypeOnlyViolations(runApiTests, fakeTransport, routes):
  """Content-Type만 위반하면 001·007·016만 Fail이고 본문 검증은 계속한다."""
  group = PHASE3.PHASE2.groupBody()
  prepareRoutes(
    routes,
    group=jsonReply(group, contentType="text/html"),
    positions=jsonReply(listBody(), contentType="text/html"),
    details={
      index: jsonReply(detailBody(positionId), contentType="text/html")
      for index, positionId in enumerate(IDS)
    },
  )
  run = runAll(runApiTests)
  assert judgements(run) == expected(F=("001", "007", "016"))
  assert sentCounts(fakeTransport) == expectedCounts(0, 1, 2)


def test_emptyList(runApiTests, fakeTransport, routes):
  body = listBody()
  body.update(data=[], total=0)
  body["links"]["total"] = 0
  prepareRoutes(routes, positions=jsonReply(body))
  run = runAll(runApiTests)
  codes = judgements(run)
  assert [codes[number] for number in (LINKAGE_TC, *COMPARISON_TCS, "028", "026")] == [
    "P", *["A"] * 8
  ]
  assert sentCounts(fakeTransport) == expectedCounts()


# 리포트 구분과 값 미노출


def prepareMixedRoutes(routes, value: str = "synthetic"):
  """Pass, Fail, Blocked, N/A, 미판정이 함께 나오는 응답."""
  first = detailBody(IDS[0], value, attraction_tags=[])
  prepareRoutes(
    routes,
    candidateIndex=4,
    value=value,
    details={
      0: jsonReply(first, contentType="text/html"),
      1: PHASE3.redirectReply(detailPath(IDS[1])),
      4: jsonReply({"data": value}, 500),
    },
  )


def test_reportsSeparateBlockedNotApplicableAndNotJudged(pytester, runApiTests, routes):
  prepareMixedRoutes(routes)
  htmlPath = pytester.path / "report.html"
  run = runAll(runApiTests, f"--html={htmlPath}", "--self-contained-html")
  codes = expected(F=("016",), A=("036",), U=("028", *COMPARISON_TCS), B=("026",))
  assert judgements(run) == codes
  # (JUnit의 pytest 결과, 판정 상태, QA Result)
  states = {
    "P": ("passed", "판정", "Pass"),
    "F": ("failure", "판정", "Fail"),
    "B": ("skipped", "판정", "Blocked"),
    "A": ("skipped", "판정", "N/A"),
    "U": ("failure", "미판정", ""),
  }
  rows = PHASE3.readHtmlRows(htmlPath)
  assert set(rows) == set(ALL_TCS)
  for number, code in codes.items():
    outcome, recorded, _ = run.cases[f"TC-API-{number}"]
    _, status, qaResult = states[code]
    assert (outcome, recorded["judgementStatus"], recorded["qaResult"]) == (
      states[code][0], [status], [qaResult]
    ), number
    assert rows[number]["judgementStatus"] == status, number
    assert rows[number]["qaResult"] == (qaResult or "-"), number
  output = run.result.stdout.str()
  assert "Mock 검증" in output and "QA Result 집계에 포함하지 않음" in output


def prepareScenario(routes, scenario: str):
  if scenario == "mixed":
    prepareMixedRoutes(routes, MARKER)
    return
  if scenario == "mismatch":
    differing = detailBody(IDS[3], OTHER, annual_from=2, annual_to=6)
    prepareRoutes(routes, value=MARKER, details={0: jsonReply(differing)})
    return
  failure = jsonReply({"data": MARKER, "message": MARKER}, 500)
  replaced = {
    "pass": {},
    "group500": {"group": failure},
    "positions500": {"positions": failure},
    "detail500": {"details": {0: failure}},
  }[scenario]
  prepareRoutes(routes, value=MARKER, **replaced)


SCENARIOS = ("pass", "mixed", "mismatch", "group500", "positions500", "detail500")


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_reasonsAndPropertiesHaveNoIdsOrResponseValues(runApiTests, routes, scenario):
  """판정 사유, 속성, 실패 메시지에는 ID와 응답 값이 없다."""
  prepareScenario(routes, scenario)
  run = runAll(runApiTests)
  secrets = (MARKER, OTHER, GROUP_ID, str(COMPANY_ID), *map(str, IDS))
  for tcId, (_, recorded, message) in run.cases.items():
    text = message + json.dumps(recorded, ensure_ascii=False)
    assert [value for value in secrets if value in text] == [], tcId


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_phase4OutputsHaveNoIdsOrResponseValuesEvenWithDebugLogs(
  pytester, runApiTests, routes, scenario
):
  """Phase 4 TC의 출력(터미널·HTML·JUnit, DEBUG 로그 포함)에 회사명·근무지 등 응답 값과 회사 ID,
  요청 경로의 group_id·position_id가 없다."""
  prepareScenario(routes, scenario)
  htmlPath = pytester.path / "report.html"
  targets = TARGET_FILES[-2:]
  run = runApiTests(
    f"--html={htmlPath}", "--self-contained-html", "--log-level=DEBUG",
    "-o", "junit_logging=all", targets=targets,
  )
  assert len(run.cases) == 7
  texts = [run.result.stdout.str(), run.result.stderr.str()]
  texts.extend(
    path.read_text(encoding="utf-8") for path in (run.reportDir / "junit.xml", htmlPath)
  )
  for text in texts:
    secrets = (MARKER, OTHER, str(COMPANY_ID), GROUP_ID, *map(str, IDS))
    assert [value for value in secrets if value in text] == []
