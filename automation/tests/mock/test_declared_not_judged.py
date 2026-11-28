"""Test Layer의 미판정 선언과 리포트의 API ID·Risk ID 기록 검증(AUTOMATION_GUIDE 5.4, 8.3, 8.5절).

실제 conftest.py를 쓰는 임시 프로젝트에서 확인한다. TC-API-9xx는 시험용 ID이며 승인된 TC가 아니다.
리포트의 API ID·Risk ID는 카탈로그에 있는 ID(TC-API-001, 003)를 시험 함수에 붙여 확인한다.
"""

import html
import json
import re
import xml.etree.ElementTree as ElementTree

import pytest

from support.result_recorder import Cause, ResultRecordError, ResultRecorder

PROBE_HEADER = """
import pytest

from support.result_recorder import Cause
"""

AUTOMATION = ("미판정", "", "자동화 코드")
UNKNOWN = ("미판정", "", "미확인")
DECLARE = "resultRecorder.declareNotJudged('응답 없음', Cause.UNKNOWN)"
SWALLOW = f"try:\n  {DECLARE}\nexcept BaseException:\n  pass"
BLOCK = "with resultRecorder.expectedResult():\n  "

# 이름: (본문, (pytest 결과, 판정 상태, QA Result, 원인))
SCENARIOS = {
  "declaredUnknown": (DECLARE, ("failure", *UNKNOWN)),
  "declaredNetwork": (
    "resultRecorder.declareNotJudged('사유', Cause.NETWORK)",
    ("failure", "미판정", "", "네트워크 오류"),
  ),
  "declaredInBlock": (BLOCK + DECLARE, ("failure", *UNKNOWN)),
  "declaredAfterPassedBlock": (BLOCK + "assert True\n" + DECLARE, ("failure", *UNKNOWN)),
  "swallowedThenPassed": (SWALLOW, ("passed", *AUTOMATION)),
  "swallowedThenVerified": (SWALLOW + "\n" + BLOCK + "assert True", ("passed", *AUTOMATION)),
  "swallowedThenUnmet": (SWALLOW + "\n" + BLOCK + "assert False", ("failure", *AUTOMATION)),
  "swallowedThenSkipped": (SWALLOW + "\npytest.skip('다른 중단')", ("skipped", *AUTOMATION)),
  "swallowedThenOtherFail": (SWALLOW + "\npytest.fail('다른 실패')", ("failure", *AUTOMATION)),
  "swallowedThenBlocked": (
    SWALLOW + "\nresultRecorder.blocked('사유', Cause.UNKNOWN)", ("failure", *AUTOMATION),
  ),
  "blockedThenDeclared": (
    "try:\n  resultRecorder.blocked('사유', Cause.UNKNOWN)\nexcept BaseException:\n  pass\n"
    + DECLARE,
    ("failure", *AUTOMATION),
  ),
  "unmetThenDeclared": (
    "try:\n  " + BLOCK + "  assert False\nexcept AssertionError:\n  pass\n" + DECLARE,
    ("failure", *AUTOMATION),
  ),
  "assertionCauseRejected": (
    "resultRecorder.declareNotJudged('사유', Cause.ASSERTION)", ("failure", *AUTOMATION),
  ),
  "automationCauseRejected": (
    "resultRecorder.declareNotJudged('사유', Cause.AUTOMATION)", ("failure", *AUTOMATION),
  ),
  "emptyReasonRejected": (
    "resultRecorder.declareNotJudged(' ', Cause.UNKNOWN)", ("failure", *AUTOMATION),
  ),
}


def buildProbe() -> tuple[str, dict]:
  parts = [PROBE_HEADER]
  expected = {}
  for number, (name, (body, result)) in enumerate(SCENARIOS.items(), 901):
    lines = "".join(f"  {line}\n" for line in body.split("\n"))
    parts.append(f'\n\ndef test_{name}(resultRecorder):\n  """TC-API-{number}"""\n{lines}')
    expected[name] = (f"TC-API-{number}", result)
  return "".join(parts), expected


def readCases(path) -> dict:
  """TC ID별 (pytest 결과, 속성 이름별 값 목록)을 반환한다."""
  cases = {}
  for case in ElementTree.parse(path).getroot().iter("testcase"):
    properties: dict = {}
    for item in case.iter("property"):
      properties.setdefault(item.get("name"), []).append(item.get("value"))
    tags = {child.tag for child in case}
    outcome = next((tag for tag in ("error", "failure", "skipped") if tag in tags), "passed")
    cases[properties["tcId"][0]] = (outcome, properties)
  return cases


def readHtmlRows(path) -> dict:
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
      rows[cells["tcId"]] = cells
  return rows


def runProbe(project: pytest.Pytester, source: str):
  (project.path / "tests" / "api" / "test_probe.py").write_text(source, encoding="utf-8")
  return project.runpytest_inprocess(
    "-p", "no:cacheprovider", "--junitxml=out/junit.xml",
    "--html=out/report.html", "--self-contained-html",
  )


def test_declaredNotJudgedIsNeverTurnedIntoResult(nestedProject):
  source, expected = buildProbe()
  runProbe(nestedProject, source)
  cases = readCases(nestedProject.path / "out" / "junit.xml")
  actual = {}
  for name, (tcId, _) in expected.items():
    outcome, properties = cases[tcId]
    values = [properties[key] for key in ("judgementStatus", "qaResult", "cause")]
    assert all(len(value) == 1 for value in values), name
    actual[name] = (outcome, *(value[0] for value in values))
  assert actual == {name: result for name, (_, result) in expected.items()}


def test_declaredNotJudgedIsReportedEverywhere(nestedProject):
  source = (
    PROBE_HEADER
    + '\ndef test_declared(resultRecorder):\n  """TC-API-901"""\n'
    "  resultRecorder.declareNotJudged('응답이 없고 원인을 확인하지 못함', Cause.UNKNOWN)\n"
  )
  result = runProbe(nestedProject, source)
  result.assert_outcomes(failed=1)
  result.stdout.fnmatch_lines(["*미판정(원인: 미확인): 응답이 없고 원인을 확인하지 못함*"])
  result.stdout.fnmatch_lines([
    "대상 TC 1 | Pass 0 | Fail 0 | Blocked 0 | N/A 0 | 미판정 1 | 미실행 0 | 실행 오류 0",
    "미판정: TC-API-901",
  ])
  outcome, properties = readCases(nestedProject.path / "out" / "junit.xml")["TC-API-901"]
  assert outcome == "failure"
  assert properties["reason"] == ["응답이 없고 원인을 확인하지 못함"]
  row = readHtmlRows(nestedProject.path / "out" / "report.html")["TC-API-901"]
  assert (row["judgementStatus"], row["qaResult"]) == ("미판정", "-")
  assert row["reason"] == "미확인 / 응답이 없고 원인을 확인하지 못함"
  # 카탈로그에 없는 TC에는 추적 ID를 만들지 않는다.
  assert "apiId" not in properties and "riskId" not in properties
  assert (row["apiId"], row["riskId"]) == ("-", "-")


def test_catalogIdsAreReportedAndCannotBeOverridden(nestedProject):
  source = (
    "def test_first(record_property, resultRecorder):\n"
    '  """TC-API-001"""\n'
    "  record_property('apiId', 'API-999')\n"
    "  record_property('riskId', 'RI-API-999')\n"
    "  with resultRecorder.expectedResult():\n    assert True\n\n"
    "def test_third(resultRecorder):\n"
    '  """TC-API-003"""\n'
    "  with resultRecorder.expectedResult():\n    assert True\n"
  )
  runProbe(nestedProject, source).assert_outcomes(passed=2)
  cases = readCases(nestedProject.path / "out" / "junit.xml")
  assert cases["TC-API-001"][1]["apiId"] == ["API-001"]
  assert cases["TC-API-001"][1]["riskId"] == ["RI-API-001"]
  assert cases["TC-API-003"][1]["riskId"] == ["RI-API-002", "RI-API-004"]
  rows = readHtmlRows(nestedProject.path / "out" / "report.html")
  assert (rows["TC-API-001"]["apiId"], rows["TC-API-001"]["riskId"]) == ("API-001", "RI-API-001")
  assert rows["TC-API-003"]["riskId"] == "RI-API-002 RI-API-004"


def test_declarationOutsideTestCallIsRejected():
  with pytest.raises(ResultRecordError):
    ResultRecorder([], isOpen=False).declareNotJudged("사유", Cause.UNKNOWN)


def test_secondDeclarationIsRejected():
  recorder = ResultRecorder([])
  with pytest.raises(pytest.fail.Exception) as info:
    recorder.declareNotJudged("사유", Cause.UNKNOWN)
  assert recorder.declaredSignal is info.value
  assert recorder.recorded.qaResult is None
  with pytest.raises(ResultRecordError):
    recorder.declareNotJudged("사유", Cause.UNKNOWN)
  with pytest.raises(ResultRecordError):
    recorder.notApplicable("사유")


def test_declaredReasonIsMasked():
  recorder = ResultRecorder([])
  with pytest.raises(pytest.fail.Exception) as info:
    recorder.declareNotJudged("token=abcdef0123456789abcdef", Cause.UNKNOWN)
  assert "abcdef0123456789" not in str(info.value)
  assert "abcdef0123456789" not in repr(recorder.userProperties)
