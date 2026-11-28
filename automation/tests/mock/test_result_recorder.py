"""Result 기록기, TC ID 훅, 리포트 구분의 Mock 검증(AUTOMATION_GUIDE 8.3, 14.2절).

실제 conftest.py를 쓰는 임시 프로젝트에서 시험용 TC를 같은 프로세스로 실행하고 HTML Report,
JUnit XML, 터미널 요약을 읽어 확인한다. TC-API-9xx는 시험용 ID이며 승인된 TC가 아니다.
리포트는 임시 디렉터리에만 만든다.
"""

import html
import json
import re
import xml.etree.ElementTree as ElementTree

import pytest

from config import settings
from support.masking import MASK
from support.result_recorder import (
  BLOCKED_CAUSES,
  Cause,
  JudgementStatus,
  QaResult,
  ResultRecordError,
  ResultRecorder,
  TcRecord,
  extractTcId,
  judged,
  notJudged,
  summarizeResults,
)

SECRET = "FakeSecret0123456789"


# TC ID 추출


@pytest.mark.parametrize(
  "docstring, expected",
  [
    ("TC-API-001", "TC-API-001"),
    ("TC-API-040 설명", "TC-API-040"),
    ("  TC-API-007: 설명\n\n  본문", "TC-API-007"),
    (None, None),
    ("", None),
    ("설명 TC-API-001", None),
    ("\nTC-API-001", None),
    ("설명\nTC-API-001", None),
    ("tc-api-001", None),
    ("TC-API-1", None),
    ("TC-API-0001", None),
    ("TC-API-001A", None),
    ("TC-API-001-2", None),
    ("TC-API-００１", None),
  ],
)
def test_tcIdIsReadFromFirstLine(docstring, expected):
  assert extractTcId(docstring) == expected


# 기록기


def assertRejected(action) -> None:
  """기록 거부를 확인한다. skip이 발생하면 SKIPPED로 숨지 않고 실패한다."""
  try:
    with pytest.raises(ResultRecordError):
      action()
  except pytest.skip.Exception:
    pytest.fail("거부해야 할 기록이 skip으로 처리됨", pytrace=False)


def test_qaResultHasExactlyFourValues():
  assert [result.value for result in QaResult] == ["Pass", "Fail", "Blocked", "N/A"]


@pytest.mark.parametrize(
  "record, qaResult, causeText",
  [
    (lambda r: r.blocked("선행 값 없음", Cause.PREREQUISITE), "Blocked", "선행 API 실패"),
    (lambda r: r.notApplicable("빈 Array"), "N/A", ""),
  ],
)
def test_resultIsRecordedBeforeSkip(record, qaResult, causeText):
  properties = []
  recorder = ResultRecorder(properties)
  with pytest.raises(pytest.skip.Exception) as info:
    record(recorder)
  assert info.value is recorder.skipSignal
  assert dict(properties)["qaResult"] == qaResult
  assert dict(properties)["cause"] == causeText
  assert dict(properties)["reason"]


@pytest.mark.parametrize(
  "action",
  [
    lambda r: r.blocked("사유", Cause.AUTOMATION),
    lambda r: r.blocked("사유", Cause.ASSERTION),
    lambda r: r.blocked("사유", None),
    lambda r: r.blocked("사유", "네트워크 오류"),
    lambda r: r.blocked("  ", Cause.UNKNOWN),
    lambda r: r.notApplicable(""),
    lambda r: r.notApplicable(None),
    lambda r: r.unverified("", "사유"),
    lambda r: r.unverified("항목", ""),
    lambda r: r.setFailureCause(Cause.AUTOMATION),
  ],
)
def test_invalidRecordIsRejectedWithoutRecording(action):
  properties = []
  recorder = ResultRecorder(properties)
  assertRejected(lambda: action(recorder))
  assert properties == [] and recorder.recorded is None


def test_secondResultIsRejected():
  recorder = ResultRecorder([])
  with pytest.raises(pytest.skip.Exception):
    recorder.notApplicable("첫 번째")
  assertRejected(lambda: recorder.blocked("두 번째", Cause.UNKNOWN))
  assert recorder.recorded.qaResult is QaResult.NOT_APPLICABLE


@pytest.mark.parametrize(
  "action",
  [
    lambda r: r.blocked("사유", Cause.UNKNOWN),
    lambda r: r.notApplicable("사유"),
    lambda r: r.unverified("항목", "사유"),
    lambda r: r.setFailureCause(Cause.UNKNOWN),
  ],
)
def test_closedRecorderRejectsRecord(action):
  properties = []
  assertRejected(lambda: action(ResultRecorder(properties, isOpen=False)))
  assert properties == []


@pytest.mark.parametrize("cause", sorted(BLOCKED_CAUSES, key=lambda cause: cause.name))
def test_everyBlockedCauseIsAccepted(cause):
  recorder = ResultRecorder([])
  with pytest.raises(pytest.skip.Exception):
    recorder.blocked("사유", cause)
  assert recorder.recorded.cause is cause


def test_reasonIsMaskedBeforeTruncation():
  properties = []
  recorder = ResultRecorder(properties)
  recorder.unverified("항목", "q" * 480 + f" token={SECRET} " + "w" * 600)
  with pytest.raises(pytest.skip.Exception) as info:
    recorder.blocked("q" * 480 + f" password={SECRET} " + "w" * 600, Cause.UNKNOWN)
  text = repr(properties) + str(info.value) + recorder.recorded.reason
  assert "FakeSecret" not in text
  assert "자 중 일부" in recorder.recorded.reason


# 집계


def test_summaryComparesTargetsAndRecords():
  records = {
    "TC-API-901": TcRecord(judged(QaResult.PASS)),
    "TC-API-902": TcRecord(judged(QaResult.FAIL, Cause.ASSERTION), ("teardown ERROR",)),
    "TC-API-903": TcRecord(judged(QaResult.BLOCKED, Cause.UNKNOWN, "사유")),
    "TC-API-904": TcRecord(judged(QaResult.NOT_APPLICABLE)),
    "TC-API-905": TcRecord(notJudged(Cause.AUTOMATION, "예외")),
  }
  targets = [*records, "TC-API-906", "TC-API-907"]
  summary = summarizeResults(targets, records)
  assert summary.resultCounts == {result: 1 for result in QaResult}
  assert summary.notJudgedTcIds == ("TC-API-905",)
  assert summary.notExecutedTcIds == ("TC-API-906", "TC-API-907")
  assert summary.executionErrorTcIds == ("TC-API-902",)
  assert len(summary.targetTcIds) == 7


def test_notJudgedHasNoQaResult():
  judgement = notJudged(Cause.UNKNOWN, "사유")
  assert judgement.judgementStatus is JudgementStatus.NOT_JUDGED
  assert judgement.qaResult is None


# 실제 실행 결과의 판정

SCENARIOS = """
from unittest import mock

import pytest

from clients.base_client import BaseApiClient
from support.result_recorder import Cause


def test_pass(resultRecorder):
  \"\"\"TC-API-901\"\"\"
  with resultRecorder.expectedResult():
    assert 1 == 1


def test_assertionFailure(resultRecorder):
  \"\"\"TC-API-902\"\"\"
  with resultRecorder.expectedResult():
    assert 1 == 2, "TC-API-902 기대: 1, 실제: 2"


def test_blocked(resultRecorder):
  \"\"\"TC-API-903\"\"\"
  resultRecorder.blocked("선행 값 <미확보>", Cause.PREREQUISITE)


def test_notApplicable(resultRecorder):
  \"\"\"TC-API-904\"\"\"
  resultRecorder.notApplicable("data가 빈 Array")


def test_skipWithoutRecord():
  \"\"\"TC-API-905\"\"\"
  pytest.skip("기록 없는 중단")


def test_codeError():
  \"\"\"TC-API-906\"\"\"
  {}["missing"]


@pytest.fixture
def brokenSetup():
  raise RuntimeError("준비 실패")


def test_setupError(brokenSetup):
  \"\"\"TC-API-907\"\"\"


@pytest.fixture
def brokenTeardown():
  yield
  raise RuntimeError("정리 실패")


def test_passWithTeardownError(brokenTeardown, resultRecorder):
  \"\"\"TC-API-908\"\"\"
  with resultRecorder.expectedResult():
    assert 1 == 1


def test_failWithTeardownError(brokenTeardown, resultRecorder):
  \"\"\"TC-API-909\"\"\"
  with resultRecorder.expectedResult():
    assert False


def test_blockedWithTeardownError(brokenTeardown, resultRecorder):
  \"\"\"TC-API-910\"\"\"
  resultRecorder.blocked("환경 확인", Cause.NETWORK)


def test_assertionOutsideTestFile():
  \"\"\"TC-API-911\"\"\"
  mock.Mock().assert_called_once()


@pytest.fixture
def assertingFixture():
  assert False, "fixture의 단언"


def test_assertionInSetup(assertingFixture):
  \"\"\"TC-API-912\"\"\"


@pytest.fixture
def judgingFixture(resultRecorder):
  resultRecorder.blocked("fixture에서 판정", Cause.UNKNOWN)


def test_judgementInFixture(judgingFixture):
  \"\"\"TC-API-913\"\"\"


def test_swallowedRecord(resultRecorder):
  \"\"\"TC-API-914\"\"\"
  try:
    resultRecorder.notApplicable("삼켜진 중단")
  except BaseException:
    pass


@pytest.mark.xfail
def test_expectedFailure():
  \"\"\"TC-API-915\"\"\"
  assert False


@pytest.mark.xfail(strict=True)
def test_unexpectedPass():
  \"\"\"TC-API-916\"\"\"


def test_passWithUnverified(resultRecorder):
  \"\"\"TC-API-917\"\"\"
  resultRecorder.unverified("preferred_languages", "null만 존재")
  with resultRecorder.expectedResult():
    assert 1 == 1


def test_failWithUnknownCause(resultRecorder):
  \"\"\"TC-API-918\"\"\"
  resultRecorder.setFailureCause(Cause.UNKNOWN)
  with resultRecorder.expectedResult():
    assert 401 == 200


def test_requestBlocked():
  \"\"\"TC-API-919\"\"\"
  with BaseApiClient("https://api.invalid", 1.0) as client:
    client.get("API-000", "/items")


def test_reservedPropertyIsNotTrusted(record_property):
  \"\"\"TC-API-920\"\"\"
  record_property("qaResult", "Pass")
  record_property("judgementStatus", "판정")
  record_property("extra", "유지")
  raise ValueError("자동화 코드 오류")


def test_deselected():
  \"\"\"TC-API-921\"\"\"


@pytest.mark.skip(reason="표시로 중단")
def test_skipMark():
  \"\"\"TC-API-922\"\"\"


def test_disallowedBlockedCause(resultRecorder):
  \"\"\"TC-API-923\"\"\"
  resultRecorder.blocked("코드 오류를 숨기려는 기록", Cause.AUTOMATION)


def test_pytestFailCall():
  \"\"\"TC-API-924\"\"\"
  pytest.fail("단언이 아닌 실패")


@pytest.mark.xfail
def test_nonStrictUnexpectedPass():
  \"\"\"TC-API-925\"\"\"
"""

NOT = ("미판정", "")
# TC 번호: (pytest 단계 결과, 판정 상태, QA Result, 원인)
EXPECTED = {
  901: ("passed", "판정", "Pass", ""),
  902: ("failure", "판정", "Fail", "Assertion 실패"),
  903: ("skipped", "판정", "Blocked", "선행 API 실패"),
  904: ("skipped", "판정", "N/A", ""),
  905: ("skipped", *NOT, "미확인"),
  906: ("failure", *NOT, "자동화 코드"),
  907: ("error", *NOT, "미확인"),
  908: ("error", "판정", "Pass", ""),
  909: ("error", "판정", "Fail", "Assertion 실패"),
  910: ("error", "판정", "Blocked", "네트워크 오류"),
  911: ("failure", *NOT, "자동화 코드"),
  912: ("error", *NOT, "미확인"),
  913: ("error", *NOT, "미확인"),
  914: ("passed", *NOT, "자동화 코드"),
  915: ("skipped", *NOT, "미확인"),
  916: ("failure", *NOT, "미확인"),
  917: ("passed", "판정", "Pass", ""),
  918: ("failure", "판정", "Fail", "미확인"),
  919: ("failure", *NOT, "미확인"),
  920: ("failure", *NOT, "자동화 코드"),
  922: ("skipped", *NOT, "미확인"),
  923: ("failure", *NOT, "자동화 코드"),
  924: ("failure", *NOT, "자동화 코드"),
  925: ("passed", *NOT, "미확인"),
}
SUMMARY_LINE = (
  "대상 TC 25 | Pass 3 | Fail 3 | Blocked 2 | N/A 1 | 미판정 15 | 미실행 1 | 실행 오류 3"
)


def tcId(number: int) -> str:
  return f"TC-API-{number}"


def writeProbe(project: pytest.Pytester, source: str, relativePath="tests/api/test_probe.py"):
  (project.path / relativePath).write_text(source, encoding="utf-8")


def readJunit(path) -> tuple[dict, dict]:
  """TC ID별 testcase 목록과 testsuite 전역 속성을 반환한다."""
  suite = ElementTree.parse(path).getroot().find("testsuite")
  suiteProperties = {
    item.get("name"): item.get("value") for item in suite.findall("properties/property")
  }
  cases: dict = {}
  for case in suite.findall("testcase"):
    properties: dict = {}
    for item in case.findall("properties/property"):
      properties.setdefault(item.get("name"), []).append(item.get("value"))
    # 한 testcase에 skipped와 teardown error가 함께 있을 수 있어 error를 우선한다.
    tags = {child.tag for child in case}
    outcome = next((tag for tag in ("error", "failure", "skipped") if tag in tags), "passed")
    key = properties.get("tcId", [case.get("name")])[0]
    cases.setdefault(key, []).append((outcome, properties))
  return cases, suiteProperties


def readHtml(path) -> tuple[str, list[str], dict]:
  """원문, 표 머리글, TC ID별 행(열 이름→글자) 목록을 반환한다."""
  text = path.read_text(encoding="utf-8")
  data = json.loads(html.unescape(re.search(r'data-jsonblob="([^"]*)"', text).group(1)))
  rows: dict = {}
  for entries in data["tests"].values():
    for entry in entries:
      cells = {
        name: html.unescape(value)
        for cell in entry["resultsTableRow"]
        for name, value in re.findall(r'<td class="col-(\w+)">(.*?)</td>', cell, re.DOTALL)
      }
      rows.setdefault(cells["tcId"], []).append(cells)
  header = re.findall(r"<th\b[^>]*>([^<]*)</th>", text)
  return text, header, rows


@pytest.fixture
def scenarioRun(nestedProject):
  nestedProject.makeini(
    "[pytest]\naddopts = --import-mode=importlib -p network_guard --strict-markers\n"
    "verbosity_assertions = 2\n"
    "enable_assertion_pass_hook = true\n"
  )
  writeProbe(nestedProject, SCENARIOS)
  result = nestedProject.runpytest_inprocess(
    "-p", "no:cacheprovider", "-rs", "--deselect", "tests/api/test_probe.py::test_deselected",
    "--html=out/report.html", "--self-contained-html", "--junitxml=out/junit.xml",
  )
  return result, nestedProject.path / "out"


def test_junitSeparatesEveryState(scenarioRun):
  result, out = scenarioRun
  cases, _ = readJunit(out / "junit.xml")
  assert set(cases) == {tcId(number) for number in EXPECTED}
  for number, (outcome, status, qaResult, cause) in EXPECTED.items():
    # teardown 오류가 있으면 testcase가 둘일 수 있으며 마지막이 최종 상태다.
    finalOutcome, properties = cases[tcId(number)][-1]
    actual = (
      finalOutcome, properties["judgementStatus"], properties["qaResult"], properties["cause"]
    )
    assert actual == (outcome, [status], [qaResult], [cause]), tcId(number)
    assert properties["executionStatus"] == ["실행"]
    assert properties["runMode"] == ["Mock 검증"]


def test_junitDistinguishesBlockedFromNotApplicable(scenarioRun):
  cases, _ = readJunit(scenarioRun[1] / "junit.xml")
  [(blockedOutcome, blocked)] = cases["TC-API-903"]
  [(naOutcome, notApplicable)] = cases["TC-API-904"]
  assert blockedOutcome == naOutcome == "skipped"
  assert (blocked["qaResult"], notApplicable["qaResult"]) == (["Blocked"], ["N/A"])
  assert blocked["reason"] == ["선행 값 <미확보>"]
  assert notApplicable["reason"] == ["data가 빈 Array"]


def test_teardownErrorKeepsRecordedResult(scenarioRun):
  cases, _ = readJunit(scenarioRun[1] / "junit.xml")
  # 통과·Blocked 뒤의 teardown 오류는 testcase 하나, 실패 뒤의 오류는 pytest가 둘로 만든다.
  assert [outcome for outcome, _ in cases["TC-API-908"]] == ["error"]
  assert [outcome for outcome, _ in cases["TC-API-909"]] == ["failure", "error"]
  for number, qaResult in ((908, "Pass"), (909, "Fail"), (910, "Blocked")):
    entries = cases[tcId(number)]
    assert {properties["qaResult"][0] for _, properties in entries} == {qaResult}
    assert entries[-1][1]["executionError"] == ["teardown ERROR: RuntimeError"]
  assert "executionError" not in cases["TC-API-909"][0][1]


def test_junitKeepsExtraAndUnverifiedProperties(scenarioRun):
  cases, _ = readJunit(scenarioRun[1] / "junit.xml")
  [(_, unverified)] = cases["TC-API-917"]
  assert unverified["unverified"] == ["preferred_languages: null만 존재"]
  [(_, spoofed)] = cases["TC-API-920"]
  assert spoofed["extra"] == ["유지"]
  assert (spoofed["qaResult"], spoofed["judgementStatus"]) == ([""], ["미판정"])


def test_junitListsNotExecutedTests(scenarioRun):
  cases, suiteProperties = readJunit(scenarioRun[1] / "junit.xml")
  assert "TC-API-921" not in cases
  assert suiteProperties["notExecutedTcIds"] == "TC-API-921"
  assert suiteProperties["targetTcIds"].split(",") == [tcId(n) for n in range(901, 926)]
  assert suiteProperties["runMode"] == "Mock 검증"


def test_htmlShowsColumnsAndDistinguishesResults(scenarioRun):
  text, header, rows = readHtml(scenarioRun[1] / "report.html")
  assert header[:6] == ["Result", "Test", "TC ID", "QA Result", "판정 상태", "원인 / 사유"]
  assert set(rows) == {tcId(number) for number in EXPECTED}
  for number, (_, status, qaResult, cause) in EXPECTED.items():
    for row in rows[tcId(number)]:
      if status == "판정" and row["judgementStatus"] != "판정":
        continue
      assert (row["judgementStatus"], row["qaResult"]) == (status, qaResult or "-"), number
      assert row["reason"].startswith(cause)
  [blocked] = rows["TC-API-903"]
  [notApplicable] = rows["TC-API-904"]
  assert (blocked["qaResult"], notApplicable["qaResult"]) == ("Blocked", "N/A")
  assert "선행 값 <미확보>" in blocked["reason"]
  assert "data가 빈 Array" in notApplicable["reason"]
  assert any("실행 오류 teardown ERROR" in row["reason"] for row in rows["TC-API-909"])
  assert "미검증 preferred_languages" in rows["TC-API-917"][0]["reason"]
  summary = html.escape(SUMMARY_LINE)
  assert summary in text and "QA Result 집계에 포함하지 않음" in text


def test_terminalSummaryCountsStatesSeparately(scenarioRun):
  result, _ = scenarioRun
  result.stdout.fnmatch_lines([
    "*TC 결과 요약 - Mock 검증 (코드 검증용이며 QA Result 집계에 포함하지 않음)*",
    SUMMARY_LINE,
    "미판정: TC-API-905, TC-API-906, TC-API-907, TC-API-911, *",
    "미실행: TC-API-921",
    "실행 오류: TC-API-908, TC-API-909, TC-API-910",
  ])
  # Blocked·N/A는 SKIPPED이며 pytest 결과만으로는 구분되지 않는다.
  result.assert_outcomes(
    passed=4, failed=10, skipped=5, errors=6, xfailed=1, xpassed=1, deselected=1
  )


def test_stoppedRunLeavesRemainingAsNotExecuted(nestedProject):
  writeProbe(
    nestedProject,
    'def test_a(resultRecorder):\n  """TC-API-901"""\n'
    '  with resultRecorder.expectedResult():\n    assert False\n\n'
    'def test_b():\n  """TC-API-902"""\n',
  )
  result = nestedProject.runpytest_inprocess("-p", "no:cacheprovider", "-x")
  result.stdout.fnmatch_lines(["*Fail 1*미실행 1*", "미실행: TC-API-902"])


def test_keywordFilterLeavesOthersAsNotExecuted(nestedProject):
  writeProbe(
    nestedProject,
    'def test_a(resultRecorder):\n  """TC-API-901"""\n'
    '  with resultRecorder.expectedResult():\n    assert True\n\n'
    'def test_b():\n  """TC-API-902"""\n',
  )
  result = nestedProject.runpytest_inprocess("-p", "no:cacheprovider", "-k", "test_a")
  result.assert_outcomes(passed=1, deselected=1)
  result.stdout.fnmatch_lines(["*Pass 1*Blocked 0*N/A 0*미판정 0*미실행 1*"])


def test_testsOutsideApiAreNotJudged(nestedProject):
  writeProbe(nestedProject, "def test_plain():\n  pass\n", "tests/mock/test_plain.py")
  result = nestedProject.runpytest_inprocess(
    "-p", "no:cacheprovider", "--html=out/report.html", "--junitxml=out/junit.xml"
  )
  result.assert_outcomes(passed=1)
  assert "TC 결과 요약" not in result.stdout.str()
  cases, suiteProperties = readJunit(nestedProject.path / "out" / "junit.xml")
  assert list(cases.values()) == [[("passed", {})]]
  assert "targetTcIds" not in suiteProperties
  _, _, rows = readHtml(nestedProject.path / "out" / "report.html")
  [[row]] = rows.values()
  assert [row[name] for name in ("tcId", "qaResult", "judgementStatus", "reason")] == ["-"] * 4


# TC ID 누락·중복

NO_RUN = "  raise SystemExit('실행되면 안 됨')\n"


@pytest.mark.parametrize(
  "files, expected",
  [
    ({"test_a.py": f"def test_a():\n{NO_RUN}"}, "TC ID 누락"),
    ({"test_a.py": f'def test_a():\n  """설명 TC-API-901"""\n{NO_RUN}'}, "TC ID 누락"),
    ({"test_a.py": f'def test_a():\n  """\n  TC-API-901\n  """\n{NO_RUN}'}, "TC ID 누락"),
    (
      {
        "test_a.py": f'def test_a():\n  """TC-API-901"""\n{NO_RUN}',
        "test_b.py": f'def test_b():\n  """TC-API-901"""\n{NO_RUN}',
      },
      "TC ID 중복: TC-API-901",
    ),
    (
      {
        "test_a.py": "import pytest\n@pytest.mark.parametrize('n', [1, 2])\n"
        f'def test_a(n):\n  """TC-API-901"""\n{NO_RUN}'
      },
      "TC ID 중복: TC-API-901",
    ),
  ],
  ids=["none", "notLeading", "secondLine", "twoFunctions", "parametrized"],
)
def test_missingOrDuplicateTcIdFailsRun(nestedProject, files, expected):
  for name, source in files.items():
    writeProbe(nestedProject, source, f"tests/api/{name}")
  result = nestedProject.runpytest_inprocess("-p", "no:cacheprovider")
  assert result.ret == pytest.ExitCode.USAGE_ERROR
  assert expected in result.stderr.str()
  assert "passed" not in result.stdout.str()


def test_deselectionDoesNotHideMissingTcId(nestedProject):
  writeProbe(
    nestedProject,
    'def test_a():\n  """TC-API-901"""\n\ndef test_b():\n  pass\n',
  )
  result = nestedProject.runpytest_inprocess("-p", "no:cacheprovider", "-k", "test_a")
  assert result.ret == pytest.ExitCode.USAGE_ERROR


def test_classMethodTcIdIsRead(nestedProject):
  writeProbe(
    nestedProject,
    'class TestGroup:\n  def test_a(self, resultRecorder):\n    """TC-API-901"""\n'
    '    with resultRecorder.expectedResult():\n      assert self\n',
  )
  result = nestedProject.runpytest_inprocess("-p", "no:cacheprovider")
  result.assert_outcomes(passed=1)
  result.stdout.fnmatch_lines(["*대상 TC 1 | Pass 1*"])


# JUnit 전역 속성


def test_junitKeepsSummaryWhenNothingRuns(nestedProject):
  """실행한 테스트가 없어도 대상·미실행 TC가 남고, 테스트가 남긴 전역 속성은 유지한다."""
  writeProbe(
    nestedProject,
    'def test_a(record_testsuite_property):\n  """TC-API-901"""\n'
    "  record_testsuite_property('build', '시험 <1>')\n",
  )
  options = ["-p", "no:cacheprovider", "--junitxml=out/junit.xml"]
  nestedProject.runpytest_inprocess(*options)
  _, suiteProperties = readJunit(nestedProject.path / "out" / "junit.xml")
  assert suiteProperties["build"] == "시험 <1>"
  assert (suiteProperties["targetTcIds"], suiteProperties["notExecutedTcIds"]) == ("TC-API-901", "")
  nestedProject.runpytest_inprocess(*options, "-k", "nothing")
  cases, suiteProperties = readJunit(nestedProject.path / "out" / "junit.xml")
  assert cases == {}
  assert suiteProperties == {
    "runMode": "Mock 검증", "targetTcIds": "TC-API-901", "notExecutedTcIds": "TC-API-901",
  }


# 리포트 파일 분리

ONE_TEST = 'def test_a():\n  """TC-API-901"""\n'


@pytest.fixture
def testRunSettings(monkeypatch):
  monkeypatch.setattr(
    settings, "RUN_SETTINGS",
    settings.RunSettings(
      timeoutSeconds=1, compareTargetCount=1, maxCallCount=3, maxRetryCount=0,
      callIntervalSeconds=0, allowsExtraCandidateCall=False,
    ),
  )


def test_mockAndLiveReportsAreSeparated(nestedProject, testRunSettings):
  writeProbe(nestedProject, ONE_TEST)
  reports = nestedProject.path / "reports"
  nestedProject.runpytest_inprocess("-p", "no:cacheprovider", "--report").assert_outcomes(passed=1)
  mockFiles = {path: path.read_bytes() for path in reports.rglob("*") if path.is_file()}
  assert {path.relative_to(reports).as_posix() for path in mockFiles} == {
    "mock/report.html", "mock/junit.xml"
  }
  result = nestedProject.runpytest_inprocess("-p", "no:cacheprovider", "--report", "--live")
  result.assert_outcomes(passed=1)
  assert {path: path.read_bytes() for path in mockFiles} == mockFiles
  for mode, label in (("mock", "Mock 검증"), ("live", "실제 API(--live)")):
    cases, suiteProperties = readJunit(reports / mode / "junit.xml")
    assert suiteProperties["runMode"] == label
    assert cases["TC-API-901"][0][1]["runMode"] == [label]
    assert f"실행 모드: {label}" in result.stdout.str() or label in (
      reports / mode / "report.html"
    ).read_text(encoding="utf-8")
  liveHtml = (reports / "live" / "report.html").read_text(encoding="utf-8")
  assert "TC 결과 요약 - 실제 API(--live)" in liveHtml and "Mock 검증" not in liveHtml


@pytest.mark.parametrize(
  "options",
  [
    ["--report", "--html=out/report.html"],
    ["--report", "--junitxml=out/junit.xml"],
    ["--junitxml=reports/live/junit.xml"],
    ["--html=reports/live/report.html"],
    ["--junitxml=reports/junit.xml"],
    ["--junitxml=reports/mock/../live/junit.xml"],
  ],
)
def test_reportPathCannotCrossModes(nestedProject, options):
  writeProbe(nestedProject, ONE_TEST)
  result = nestedProject.runpytest_inprocess("-p", "no:cacheprovider", *options)
  assert result.ret == pytest.ExitCode.USAGE_ERROR
  assert not (nestedProject.path / "reports").exists()


def test_liveRunCannotWriteMockReport(nestedProject, testRunSettings):
  writeProbe(nestedProject, ONE_TEST)
  result = nestedProject.runpytest_inprocess(
    "-p", "no:cacheprovider", "--live", "--junitxml=reports/mock/junit.xml"
  )
  assert result.ret == pytest.ExitCode.USAGE_ERROR
  assert not (nestedProject.path / "reports").exists()


def test_reportPathOfSameModeIsAllowed(nestedProject):
  writeProbe(nestedProject, ONE_TEST)
  nestedProject.runpytest_inprocess(
    "-p", "no:cacheprovider", "--junitxml=reports/mock/other.xml"
  ).assert_outcomes(passed=1)
  assert (nestedProject.path / "reports" / "mock" / "other.xml").is_file()


def test_noReportFileWithoutOption(nestedProject):
  writeProbe(nestedProject, ONE_TEST)
  nestedProject.runpytest_inprocess("-p", "no:cacheprovider").assert_outcomes(passed=1)
  assert not (nestedProject.path / "reports").exists()


def test_maskedReasonInReports(nestedProject):
  writeProbe(
    nestedProject,
    "from support.result_recorder import Cause\n\n"
    'def test_a(resultRecorder):\n  """TC-API-901"""\n'
    "  resultRecorder.blocked('token=' + 'FakeSecret' + '0123456789', Cause.UNKNOWN)\n",
  )
  result = nestedProject.runpytest_inprocess(
    "-p", "no:cacheprovider", "-rs", "--report"
  )
  result.assert_outcomes(skipped=1)
  reports = nestedProject.path / "reports" / "mock"
  for text in (
    result.stdout.str(),
    (reports / "junit.xml").read_text(encoding="utf-8"),
    (reports / "report.html").read_text(encoding="utf-8"),
  ):
    assert SECRET not in text and MASK in text
