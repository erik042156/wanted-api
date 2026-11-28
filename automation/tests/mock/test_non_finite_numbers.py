"""NaN·Infinity·-Infinity를 타입 위반으로 처리하는지의 Mock 검증(AUTOMATION_GUIDE 20.5절).

Number를 기대하는 TC는 Fail이고, 존재만 요구하는 필드의 판정은 바뀌지 않는다. tests/api의 TC 코드를 합성
응답으로 실행하며 판정은 코드 검증용이다.
"""

import importlib.util
import math
from pathlib import Path

import pytest

from validators.consistency_validator import findNumberConsistencyViolations
from validators.count_validator import findCountMismatch
from validators.type_validator import (
  NON_FINITE,
  DataState,
  JsonType,
  describeValue,
  findFieldViolations,
  getDataState,
  getJsonType,
)
from validators.uniqueness_validator import findDuplicateViolations

NON_FINITE_VALUES = (math.nan, math.inf, -math.inf)
IDS_OF_VALUES = ("nan", "inf", "negativeInf")


def loadMockModule(name: str):
  spec = importlib.util.spec_from_file_location(
    f"nonFinite_{name}", Path(__file__).parent / f"{name}.py"
  )
  module = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(module)
  return module


PHASE4 = loadMockModule("test_phase4_integration")


@pytest.fixture
def routes(fakeTransport, monkeypatch):
  """요청 경로로 응답을 정한다."""
  table = {}
  send = fakeTransport.makeRequest

  def makeRequest(pool, conn, method, url, **kwargs):
    prepare = table.get(url.split("?")[0])
    if prepare is not None:
      prepare(fakeTransport)
    return send(pool, conn, method, url, **kwargs)

  monkeypatch.setattr(fakeTransport, "makeRequest", makeRequest)
  return table


@pytest.mark.parametrize("value", NON_FINITE_VALUES, ids=IDS_OF_VALUES)
def test_validatorsTreatNonFiniteAsTypeViolation(value):
  assert getJsonType(value) is None
  assert getDataState(value) is DataState.VALUE
  assert describeValue(value) == NON_FINITE
  [violation] = findFieldViolations({"a": value}, "a", JsonType.NUMBER).violations
  assert (violation.expected, violation.actual) == ("Number", NON_FINITE)
  assert findFieldViolations({"a": value}, "a", (JsonType.NUMBER, JsonType.NULL)).violations
  # 존재만 확인하는 경로는 값과 관계없이 존재다.
  assert findFieldViolations({"a": value}, "a").violations == ()
  # 유일성: 같은 값이 반복돼도 중복이 아니라 타입 위반의 대상이다.
  assert findDuplicateViolations([{"id": value}, {"id": value}], "data", "id") == ()
  # 값 일치: 양쪽이 같은 값이어도 일치로 보지 않는다.
  violations = findNumberConsistencyViolations({"a": value, "b": value}, "a", ("b",))
  assert [item.path for item in violations] == ["a", "b"]
  # 건수: 타입 확인을 거치지 않은 비교는 자동화 코드 오류다.
  with pytest.raises(ValueError):
    findCountMismatch("total", value, 1, "data 길이")


@pytest.mark.parametrize("value", [0.0, -1.5, 1e308, 10**400])
def test_finiteNumbersStayNumbers(value):
  assert getJsonType(value) is JsonType.NUMBER


def runAll(runApiTests, fakeTransport, routes, list_=None, details=None):
  """모든 API의 정상 응답에서 목록과 첫 상세만 바꿔 36건을 실행한다."""
  replaced = {}
  if list_ is not None:
    replaced["positions"] = PHASE4.jsonReply(list_)
  if details is not None:
    replaced["details"] = {0: PHASE4.jsonReply(details)}
  PHASE4.prepareRoutes(routes, **replaced)
  return PHASE4.runAll(runApiTests)


@pytest.mark.parametrize("value", NON_FINITE_VALUES, ids=IDS_OF_VALUES)
def test_listNumbersFailAndAreRecorded(runApiTests, fakeTransport, routes, value):
  body = PHASE4.listBody()
  body["total"] = value
  body["links"]["total"] = value
  # 비교 대상이 아닌 마지막 요소: 같은 값 두 개로 유일성을 함께 확인한다.
  body["data"][3]["id"] = body["data"][4]["id"] = value
  body["data"][1]["career"]["annual_from"] = value
  body["data"][2]["score"]["apply_score"] = value
  body["data"][0]["company"]["id"] = value
  run = runAll(runApiTests, fakeTransport, routes, list_=body)
  codes = PHASE4.judgements(run)
  failed = {number for number, code in codes.items() if code == "F"}
  assert failed == {"008", "009", "010", "011", "013", "032", "034", "039"}
  assert PHASE4.properties(run, "011")["total"] == [NON_FINITE]
  assert PHASE4.properties(run, "011")["linksTotal"] == [NON_FINITE]
  # 유한하지 않은 ID가 반복돼도 중복 위반이 아니라 타입 위반이다.
  assert "expected='중복 없음'" not in run.cases["TC-API-010"][2]
  assert NON_FINITE in run.cases["TC-API-010"][2]


def test_existenceOnlyFieldsAreUnchanged(runApiTests, fakeTransport, routes):
  body = PHASE4.listBody()
  for item in body["data"]:
    item["ai_score_id"] = math.nan
  body["links"]["prev"] = math.inf
  run = runAll(runApiTests, fakeTransport, routes, list_=body)
  assert set(PHASE4.judgements(run).values()) == {"P"}


def test_nextWithNonFiniteValueIsStillNotApplicable(runApiTests, fakeTransport, routes):
  body = PHASE4.listBody()
  body["links"]["next"] = math.nan
  run = runAll(runApiTests, fakeTransport, routes, list_=body)
  codes = PHASE4.judgements(run)
  assert codes["011"] == "A"
  assert PHASE4.properties(run, "011")["linksNextState"] == [f"값 있음({NON_FINITE})"]


@pytest.mark.parametrize("value", NON_FINITE_VALUES, ids=IDS_OF_VALUES)
def test_detailNumbersFail(runApiTests, fakeTransport, routes, value):
  """첫 대상의 상세에서 ID와 경력에 유한하지 않은 값이 오면 해당 TC가 Fail이다."""
  body = PHASE4.detailBody(PHASE4.IDS[0])
  job = body["data"]["job"]
  job["id"] = job["reward"]["wd_id"] = value
  job["company"]["id"] = job["address"]["company_id"] = value
  job["company"]["application_response_stats"]["company_id"] = value
  job["annual_from"] = value
  job["category_tag"]["parent_tag"]["id"] = value
  job["attraction_tags"][0]["tag_type_id"] = value
  run = runAll(runApiTests, fakeTransport, routes, details=body)
  codes = PHASE4.judgements(run)
  assert {
    number: codes[number] for number in ("023", "024", "031", "032", "035", "036", "039")
  } == dict.fromkeys(("023", "024", "031", "032", "035", "036", "039"), "F")
