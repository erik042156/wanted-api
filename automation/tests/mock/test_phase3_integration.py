"""API-001~003 TC 29건의 통합 Mock 검증(AUTOMATION_GUIDE 8.5, 8.7, 9, 10, 11.2, 20.3절).

tests/api의 TC 코드를 같은 실행에서 가짜 전송으로 돌려 API별 호출 횟수, TC 단독 실행, 선행 실패 판정(선정
문서 4절 적용 예 중 구현한 TC), 실행 순서 독립성, 리포트의 Blocked·N/A·미판정 구분, 사유·속성의 값
미포함을 확인한다. 모든 입력은 합성 데이터와 합성 ID이며 여기의 판정은 코드 검증용이다.

요청 경로를 남기는 로그의 group_id·position_id 가림(실행 전 확정 사항 19)은 test_identifier_path_exposure가
확인한다.
"""

import html
import importlib.util
import json
import re
from collections import Counter
from pathlib import Path

import pytest

from config.tc_catalog import TC_CATALOG

MOCK_DIR = Path(__file__).parent
AUTOMATION_DIR = MOCK_DIR.parents[1]


def loadMockModule(name: str):
  """다른 Mock 검증의 합성 응답 생성 함수를 다시 쓰기 위해 파일에서 읽는다."""
  spec = importlib.util.spec_from_file_location(f"phase3_{name}", MOCK_DIR / f"{name}.py")
  module = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(module)
  return module


PHASE2 = loadMockModule("test_phase2_integration")
STRUCTURE = loadMockModule("test_api003_structure_judgement")

# 이 통합 검증의 대상 파일. 이후 Phase의 TC 파일은 포함하지 않는다.
TARGET_FILES = (
  *PHASE2.TARGET_FILES,
  "tests/api/test_job_detail_structure.py",
  "tests/api/test_job_detail_fields.py",
  "tests/api/test_job_detail_targets.py",
)
GROUP_PATH = PHASE2.GROUP_PATH
GROUP_ID = PHASE2.GROUP_ID
POSITIONS_PATH = PHASE2.POSITIONS_PATH
IDS = (987650001, 987650002, 987650003, 987650004, 987650005)
COMPANY_ID = 976540001
MARKER = "probe-response-value-8341"


def numbers(*ranges) -> tuple[str, ...]:
  return tuple(f"{number:03d}" for start, end in ranges for number in range(start, end + 1))


API001_TCS = numbers((1, 3))
API002_TCS = numbers((7, 15), (34, 34))
FIRST_DETAIL_TCS = numbers((16, 25), (27, 27), (35, 37))
DETAIL_TCS = (*FIRST_DETAIL_TCS, "026", "028")
ALL_TCS = (*API001_TCS, *API002_TCS, *DETAIL_TCS)


def findTests() -> dict:
  """TC 번호별 '파일::함수'. 대상 파일의 선언 순서를 유지한다."""
  found = {}
  for targetFile in TARGET_FILES:
    source = (AUTOMATION_DIR / targetFile).read_text(encoding="utf-8")
    pattern = r'^def (test_\w+)\([^"]*?:\n\s*"""TC-API-(\d{3})'
    for name, number in re.findall(pattern, source, re.MULTILINE):
      assert number not in found
      found[number] = f"{targetFile}::{name}"
  return found


TESTS = findTests()


def detailPath(positionId) -> str:
  return f"/api/chaos/jobs/v5/{positionId}/details"


def listBody(candidateIndex: int | None = 0, value=None) -> dict:
  """합성 API-002 응답. candidateIndex의 공고만 additional_apply_type에 요소가 있다."""
  template = PHASE2.positionsBody()["data"][0]
  data = [
    {
      **template,
      "id": positionId,
      "additional_apply_type": [value or "synthetic"] if index == candidateIndex else [],
    }
    for index, positionId in enumerate(IDS)
  ]
  return PHASE2.positionsBody(data)


def detailBody(positionId, value: str = "synthetic", **jobChanges) -> dict:
  """TC-API-016~028, 035~037의 기대결과를 모두 충족하는 합성 상세 응답."""
  body = STRUCTURE.makeBody()
  job = body["data"]["job"]
  job["id"] = job["reward"]["wd_id"] = positionId
  company = job["company"]
  company["id"] = job["address"]["company_id"] = COMPANY_ID
  company["application_response_stats"]["company_id"] = COMPANY_ID
  company["name"] = value
  job.update(
    additional_apply_type=[value],
    preferred_languages=[value],
    category_tag={
      "parent_tag": {"id": 1, "text": value},
      "child_tags": [{"id": 2, "text": value}],
    },
    attraction_tags=[
      {"tag_type_id": 3, "tag_category_id": 4, "title": value, "kind_title": value}
    ],
    title_images=[value],
  )
  job.update(jobChanges)
  return body


def jsonReply(body, status: int = 200, contentType: str = "application/json"):
  def reply(transport):
    PHASE2.reply(transport, body, status, contentType)

  return reply


def redirectReply(location: str):
  def reply(transport):
    transport.redirect(location)

  return reply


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
  group = PHASE2.groupBody()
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


def sentCounts(transport) -> Counter:
  return Counter(sent.path.split("?")[0] for sent in transport.sent)


def expectedCounts(*indexes: int, positions: bool = True) -> dict:
  """API-001·002 각 1회(positions가 거짓이면 API-001만)와 지정한 상세 각 1회."""
  paths = [GROUP_PATH, *([POSITIONS_PATH] if positions else []),
           *(detailPath(IDS[index]) for index in indexes)]
  return dict.fromkeys(paths, 1)


def judgements(run) -> dict:
  return PHASE2.judgements(run)


def expected(default: str = "P", **groups) -> dict:
  """TC 29건의 기대 판정 코드. groups는 코드=TC 번호 목록이며 나머지는 default다."""
  result = dict.fromkeys(ALL_TCS, default)
  for code, tcNumbers in groups.items():
    for number in tcNumbers:
      assert number in result
      result[number] = code
  return result


def reversedTargets() -> tuple[str, ...]:
  return tuple(TESTS[number] for number in reversed(list(TESTS)))


def runAll(runApiTests, *options, reverses: bool = False, **kwargs):
  targets = reversedTargets() if reverses else TARGET_FILES
  run = runApiTests(*options, targets=targets, **kwargs)
  assert set(judgements(run)) == set(ALL_TCS)
  if reverses:
    assert next(iter(run.cases)) == f"TC-API-{list(TESTS)[-1]}"
  return run


def properties(run, number: str) -> dict:
  return run.cases[f"TC-API-{number}"][1]


def test_catalogHasExactlyTheIntegratedTcs():
  assert len(ALL_TCS) == 29 and len(DETAIL_TCS) == 16
  assert set(TESTS) == set(ALL_TCS)
  detailInCatalog = [tcId for tcId, entry in TC_CATALOG.items() if "API-003" in entry.apiIds]
  # 이후 Phase의 TC가 카탈로그에 더해져도 이 Phase의 TC는 모두 있어야 한다.
  assert {f"TC-API-{number}" for number in DETAIL_TCS} <= set(detailInCatalog)
  assert {f"TC-API-{number}" for number in ALL_TCS} <= set(TC_CATALOG)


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
  assert len(extra) <= 1
  assert {sent.method for sent in fakeTransport.sent} == {"GET"}
  assert properties(run, "028")["targetCount"] == [str(len(targets))]


@pytest.mark.parametrize("number", ALL_TCS)
def test_eachTcRunsAlone(runApiTests, fakeTransport, routes, number):
  # 후보를 비교 대상(3건) 밖에 두어 026 단독 실행이 후보 1건만 요청하는지 확인한다.
  prepareRoutes(routes, candidateIndex=4)
  run = runApiTests(targets=(TESTS[number],))
  assert judgements(run) == {number: "P"}
  if number in API001_TCS:
    assert sentCounts(fakeTransport) == {GROUP_PATH: 1}
    return
  details = {"026": (4,), "028": (0, 1, 2)}.get(number, (0,))
  assert sentCounts(fakeTransport) == expectedCounts(
    *(details if number in DETAIL_TCS else ())
  )


# 선행 실패(선정 문서 4절 적용 예, 구현한 TC 범위)


@pytest.mark.parametrize("reverses", [False, True], ids=["declared", "reversed"])
def test_groupStatus500(runApiTests, fakeTransport, routes, reverses):
  prepareRoutes(routes, group=jsonReply({}, 500))
  run = runAll(runApiTests, reverses=reverses)
  assert judgements(run) == expected("R", F=("001",), B=("002", "003"))
  assert sentCounts(fakeTransport) == {GROUP_PATH: 1}


@pytest.mark.parametrize("reverses", [False, True], ids=["declared", "reversed"])
def test_positionsStatus500(runApiTests, fakeTransport, routes, reverses):
  prepareRoutes(routes, positions=jsonReply({}, 500))
  run = runAll(runApiTests, reverses=reverses)
  assert judgements(run) == expected(
    P=API001_TCS, F=("007",), B=(*numbers((8, 15)), "034"), R=DETAIL_TCS
  )
  assert sentCounts(fakeTransport) == expectedCounts()


@pytest.mark.parametrize("reverses", [False, True], ids=["declared", "reversed"])
@pytest.mark.parametrize(
  "candidateIndex, code026",
  [(0, "B"), (2, "P"), (4, "P"), (None, "A")],
  ids=["usesFirst", "inTargets", "outsideTargets", "noCandidate"],
)
def test_firstDetailStatus500(
  runApiTests, fakeTransport, routes, candidateIndex, code026, reverses
):
  """016 Fail, 첫 대상에 의존하는 TC는 Blocked, 028은 대상별 집계, 026은 후보 사용 여부에 따른다."""
  prepareRoutes(routes, candidateIndex, details={0: jsonReply({}, 500)})
  run = runAll(runApiTests, reverses=reverses)
  dependents = tuple(number for number in FIRST_DETAIL_TCS if number != "016")
  assert len(dependents) == 13
  codes = {number: "B" for number in (*dependents, "028")}
  codes.update({"016": "F", "026": code026})
  if candidateIndex is None:
    codes["015"] = "A"
  assert judgements(run) == {**expected(), **codes}
  extra = {candidateIndex} - {None, 0, 1, 2}
  assert sentCounts(fakeTransport) == expectedCounts(0, 1, 2, *extra)
  assert properties(run, "028")["targetResultCounts"] == [
    "Fail 0, 미판정 0, Blocked 1, Pass 2, N/A 0"
  ]
  assert properties(run, "016")["cause"] == ["미확인"]


@pytest.mark.parametrize(
  "count, otherFails, code028, counts",
  [
    (1, False, "B", "Fail 0, 미판정 0, Blocked 1, Pass 0, N/A 0"),
    (3, True, "F", "Fail 1, 미판정 0, Blocked 1, Pass 1, N/A 0"),
  ],
  ids=["onlyTarget", "otherTargetFails"],
)
def test_firstDetailStatus500Aggregation(
  runApiTests, routes, count, otherFails, code028, counts
):
  details = {0: jsonReply({}, 500)}
  if otherFails:
    details[1] = jsonReply(detailBody(IDS[1], preferred_languages=[1]))
  prepareRoutes(routes, details=details)
  run = runAll(runApiTests, compareTargetCount=count)
  assert judgements(run)["028"] == code028
  assert properties(run, "028")["targetResultCounts"] == [counts]


# 리포트 구분과 값 미노출


def readHtmlRows(path: Path) -> dict:
  """HTML Report의 TC ID별 행(열 이름→글자)."""
  text = path.read_text(encoding="utf-8")
  data = json.loads(html.unescape(re.search(r'data-jsonblob="([^"]*)"', text).group(1)))
  rows = {}
  for entries in data["tests"].values():
    for entry in entries:
      cells = {
        name: html.unescape(value)
        for cell in entry["resultsTableRow"]
        for name, value in re.findall(r'<td class="col-(\w+)">(.*?)</td>', cell, re.DOTALL)
      }
      rows[cells["tcId"].removeprefix("TC-API-")] = cells
  return rows


def prepareMixedRoutes(routes, value: str = "synthetic"):
  """Pass, Fail, Blocked, N/A, 미판정이 함께 나오는 응답."""
  first = detailBody(IDS[0], value, attraction_tags=[])
  prepareRoutes(
    routes,
    candidateIndex=4,
    value=value,
    details={
      0: jsonReply(first, contentType="text/html"),
      1: redirectReply(detailPath(IDS[1])),
      4: jsonReply({"data": value}, 500),
    },
  )


def test_reportsSeparateBlockedNotApplicableAndNotJudged(pytester, runApiTests, routes):
  prepareMixedRoutes(routes)
  htmlPath = pytester.path / "report.html"
  run = runAll(runApiTests, f"--html={htmlPath}", "--self-contained-html")
  codes = expected(F=("016",), A=("036",), U=("028",), B=("026",))
  assert judgements(run) == codes
  # (JUnit의 pytest 결과, 판정 상태, QA Result)
  states = {
    "P": ("passed", "판정", "Pass"),
    "F": ("failure", "판정", "Fail"),
    "B": ("skipped", "판정", "Blocked"),
    "A": ("skipped", "판정", "N/A"),
    "U": ("failure", "미판정", ""),
  }
  rows = readHtmlRows(htmlPath)
  assert set(rows) == set(ALL_TCS)
  for number, code in codes.items():
    outcome, recorded, _ = run.cases[f"TC-API-{number}"]
    _, status, qaResult = states[code]
    assert (outcome, recorded["judgementStatus"], recorded["qaResult"]) == (
      states[code][0], [status], [qaResult]
    ), number
    assert rows[number]["judgementStatus"] == status, number
    assert rows[number]["qaResult"] == (qaResult or "-"), number
  assert properties(run, "028")["targetResultCounts"] == [
    "Fail 0, 미판정 1, Blocked 0, Pass 2, N/A 0"
  ]
  output = run.result.stdout.str()
  assert "Mock 검증" in output and "QA Result 집계에 포함하지 않음" in output


@pytest.mark.parametrize(
  "scenario", ["pass", "mixed", "fail", "group500", "positions500", "detail500"]
)
def test_reasonsAndPropertiesHaveNoIdsOrResponseValues(runApiTests, routes, scenario):
  """판정 사유, 속성, 실패 메시지에는 ID와 응답 값이 없다."""
  if scenario == "mixed":
    prepareMixedRoutes(routes, MARKER)
  elif scenario == "fail":
    broken = detailBody(IDS[0], MARKER)
    broken["data"]["job"].update(
      id=IDS[3], preferred_languages=MARKER, additional_apply_type=[IDS[4]], title_images=MARKER
    )
    broken["data"]["job"]["company"]["id"] = IDS[2]
    prepareRoutes(routes, value=MARKER, details={0: jsonReply(broken)})
  else:
    failure = jsonReply({"data": MARKER, "message": MARKER}, 500)
    replaced = {
      "pass": {},
      "group500": {"group": failure},
      "positions500": {"positions": failure},
      "detail500": {"details": {0: failure}},
    }[scenario]
    prepareRoutes(routes, value=MARKER, **replaced)
  run = runAll(runApiTests)
  secrets = (MARKER, GROUP_ID, str(COMPANY_ID), *map(str, IDS))
  for tcId, (_, recorded, message) in run.cases.items():
    text = message + json.dumps(recorded, ensure_ascii=False)
    assert [value for value in secrets if value in text] == [], tcId
