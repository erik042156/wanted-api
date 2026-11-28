"""API-001·API-002 TC의 통합 Mock 검증(AUTOMATION_GUIDE 8.5, 8.6, 9, 10, 20.3절).

API-001·002의 TC 파일을 같은 실행에서 가짜 전송으로 돌려 응답 재사용(API별 전송 횟수), 선행 실패 판정, 실행
순서 독립성을 확인한다. 모든 입력은 합성 데이터이며 여기의 판정은 코드 검증용이다.
"""

import json
from collections import Counter
from pathlib import Path

import pytest
from urllib3.exceptions import ReadTimeoutError

from config.tc_catalog import TC_CATALOG

API_TEST_DIR = Path(__file__).resolve().parents[1] / "api"
# 이 통합 검증의 대상 파일. 이후 Phase의 TC 파일은 포함하지 않는다.
TARGET_FILES = (
  "tests/api/test_recommended_group.py",
  "tests/api/test_recommended_group_positions.py",
)
GROUP_PATH = "/api/chaos/recruit/v1/positions/recommended-group"
GROUP_ID = "synthetic-group-01"
POSITIONS_PATH = f"{GROUP_PATH}/{GROUP_ID}/positions"

API001_TCS = ("001", "002", "003")
API002_TCS = ("007", "008", "009", "010", "011", "012", "013", "014", "015", "034")
# API-003을 쓰지 않지만 이후 Phase의 통합 검증(test_phase4_integration)이 담당하는 TC
LATER_PHASE_TCS = ("030",)

# 판정 표기: P=Pass, F=Fail, B=Blocked(미확인), R=Blocked(선행 API 실패), A=N/A, U=미판정
CODES = {
  ("passed", "판정", "Pass", ""): "P",
  ("failure", "판정", "Fail", "Assertion 실패"): "F",
  ("failure", "판정", "Fail", "미확인"): "F",
  ("skipped", "판정", "Blocked", "미확인"): "B",
  ("skipped", "판정", "Blocked", "선행 API 실패"): "R",
  ("skipped", "판정", "N/A", ""): "A",
  ("failure", "미판정", "", "미확인"): "U",
}


def positionsBody(data=None) -> dict:
  position = {
    "id": 900001,
    "category_parent_id": 1,
    "status": "synthetic",
    "position": "synthetic",
    "employment_type": "synthetic",
    "is_bookmark": False,
    "title_img": {"origin": "synthetic", "thumb": "synthetic"},
    "address": {"location": "synthetic", "district": "synthetic"},
    "reward": {"formatted_total": "synthetic"},
    "career": {"annual_from": 0, "annual_to": 1},
    "company": {"id": 800001, "name": "synthetic"},
    "ai_score_id": None,
    "score": {
      "apply_score": 1, "pass_score": 1, "sorting_score": 1, "model_version": "synthetic",
    },
    "additional_apply_type": ["synthetic"],
  }
  data = [position] if data is None else data
  length = len(data) if isinstance(data, list) else 0
  return {
    "error_code": None,
    "message": "synthetic",
    "data": data,
    "links": {"prev": None, "next": None, "total": length},
    "total": length,
  }


def groupBody() -> dict:
  return {
    "error_code": None,
    "message": "synthetic",
    "data": {"id": GROUP_ID, "title": "synthetic", "description": "synthetic"},
  }


def reply(transport, body, status: int = 200, contentType: str = "application/json"):
  content = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
  transport.reply(status, content, {"Content-Type": contentType})


def judgements(run) -> dict:
  return {
    tcId.removeprefix("TC-API-"): CODES[(
      outcome,
      *(properties[name][0] for name in ("judgementStatus", "qaResult", "cause")),
    )]
    for tcId, (outcome, properties, _) in run.cases.items()
  }


def expected(first: str, second: str) -> dict:
  """TC 번호 순서의 판정 문자열(API-001 3건, API-002 10건)을 TC별 판정으로 바꾼다."""
  return dict(zip((*API001_TCS, *API002_TCS), (*first, *second), strict=True))


def sentCounts(transport) -> Counter:
  return Counter(sent.path.split("?")[0] for sent in transport.sent)


def runTargets(runApiTests, **kwargs):
  return runApiTests(targets=TARGET_FILES, **kwargs)


def test_catalogCoversIntegrationTargets():
  # API-003을 쓰지 않는 카탈로그의 TC는 모두 이 통합 검증의 대상이거나 이후 Phase 담당으로 명시돼야 한다.
  covered = [tcId for tcId, entry in TC_CATALOG.items() if "API-003" not in entry.apiIds]
  numbers = (*API001_TCS, *API002_TCS, *LATER_PHASE_TCS)
  assert sorted(covered) == sorted(f"TC-API-{number}" for number in numbers)


@pytest.mark.parametrize("injectsNumericKey", [True, False], ids=["key", "noKey"])
def test_allTcsShareOneResponsePerApi(runApiTests, fakeTransport, injectsNumericKey):
  reply(fakeTransport, groupBody())
  reply(fakeTransport, positionsBody())
  run = runTargets(runApiTests, injectsNumericKey=injectsNumericKey)
  assert judgements(run) == expected("PPP", "PPPPPPPPPP")
  assert sentCounts(fakeTransport) == {GROUP_PATH: 1, POSITIONS_PATH: 1}
  assert [sent.method for sent in fakeTransport.sent] == ["GET", "GET"]
  assert {(sent.scheme, sent.host, sent.port) for sent in fakeTransport.sent} == {
    ("https", "www.wanted.co.kr", 443)
  }


# (API-001 응답, API-002 응답, API-001 TC 판정, API-002 TC 판정)
SCENARIOS = {
  "emptyList": (
    {}, {"body": positionsBody([])}, "PPP", "PPAAPAAAAP"
  ),
  "positionsContentTypeOnly": (
    {}, {"contentType": "text/html"}, "PPP", "FPPPPPPPPP"
  ),
  "positionsStatus500": (
    {}, {"status": 500}, "PPP", "FBBBBBBBBB"
  ),
  "positionsUnparsable": (
    {}, {"body": b"not json"}, "PPP", "PBBBBBBBBB"
  ),
  "dataNotArray": (
    {}, {"body": positionsBody({})}, "PPP", "PFBBBBBBBP"
  ),
  "topLevelNotObject": (
    {}, {"body": []}, "PPP", "PFBBBBBBBB"
  ),
  "nonObjectElementOnly": (
    {}, {"body": positionsBody(["synthetic"])}, "PPP", "PPFFPFBFBP"
  ),
  "groupContentTypeOnly": (
    {"contentType": "text/html"}, {}, "FPP", "PPPPPPPPPP"
  ),
}


@pytest.mark.parametrize("name", SCENARIOS)
def test_scenarioAcrossBothApis(runApiTests, fakeTransport, name):
  group, positions, first, second = SCENARIOS[name]
  reply(fakeTransport, **{"body": groupBody(), **group})
  reply(fakeTransport, **{"body": positionsBody(), **positions})
  run = runTargets(runApiTests)
  assert judgements(run) == expected(first, second)
  assert sentCounts(fakeTransport) == {GROUP_PATH: 1, POSITIONS_PATH: 1}


def test_positionsTimeout(runApiTests, fakeTransport):
  reply(fakeTransport, groupBody())
  fakeTransport.fail(lambda pool, conn, url: ReadTimeoutError(pool, url, "timed out"))
  fakeTransport.reply()
  run = runTargets(runApiTests)
  assert judgements(run) == expected("PPP", "UBBBBBBBBB")
  assert (len(fakeTransport.sent), len(fakeTransport.outcomes)) == (2, 1)


@pytest.mark.parametrize("status", [500, 401])
def test_groupStatusFailure(runApiTests, fakeTransport, status):
  """검증 대상 API-001의 TC는 원인 미확인, 후속 API-002의 TC는 선행 API 실패다."""
  reply(fakeTransport, {}, status)
  fakeTransport.reply()
  run = runTargets(runApiTests)
  assert judgements(run) == expected("FBB", "R" * 10)
  assert sentCounts(fakeTransport) == {GROUP_PATH: 1}


def test_groupUnparsable(runApiTests, fakeTransport):
  reply(fakeTransport, b"not json")
  fakeTransport.reply()
  assert judgements(runTargets(runApiTests)) == expected("PBB", "R" * 10)
  assert sentCounts(fakeTransport) == {GROUP_PATH: 1}


def test_groupTimeout(runApiTests, fakeTransport):
  fakeTransport.fail(lambda pool, conn, url: ReadTimeoutError(pool, url, "timed out"))
  fakeTransport.reply()
  assert judgements(runTargets(runApiTests)) == expected("UBB", "R" * 10)
  assert sentCounts(fakeTransport) == {GROUP_PATH: 1}


@pytest.mark.parametrize("positionsStatus", [200, 500])
def test_reversedOrderGivesSameResults(runApiTests, fakeTransport, positionsStatus):
  reply(fakeTransport, groupBody())
  reply(fakeTransport, positionsBody(), positionsStatus)
  targets = tuple(
    f"{targetFile}::{name}"
    for targetFile in sorted(TARGET_FILES, reverse=True)
    for name in reversed([
      line.split("(")[0].removeprefix("def ")
      for line in (API_TEST_DIR.parents[1] / targetFile).read_text(encoding="utf-8").splitlines()
      if line.startswith("def test_")
    ])
  )
  assert len(targets) == 13
  run = runApiTests(targets=targets)
  second = "P" * 10 if positionsStatus == 200 else "F" + "B" * 9
  assert judgements(run) == expected("PPP", second)
  # API-002 TC가 먼저 실행돼도 API별 전송은 1회다.
  assert next(iter(run.cases)) == "TC-API-034"
  assert sentCounts(fakeTransport) == {GROUP_PATH: 1, POSITIONS_PATH: 1}
