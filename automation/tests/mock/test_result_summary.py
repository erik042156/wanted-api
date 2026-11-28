"""JUnit 결과 집계(reporting/result_summary.py)의 Mock 검증."""

import re

import pytest

from config.tc_catalog import TC_CATALOG
from reporting.report_gate import evaluateReports
from reporting.run_marker import prepareRun
from reporting.result_summary import (
  RUN_MODE_BY_LABEL,
  ResultSummaryError,
  RunMode,
  formatRunSummary,
  loadRunSummary,
  parseRunSummary,
)
from support.result_recorder import QaResult

ALL_TARGETS = tuple(sorted(TC_CATALOG))
MOCK_LABEL = "Mock 검증"
LIVE_LABEL = "실제 API(--live)"
MODULE = "tests.mock.test_sample"
PASSING = (MODULE, "test_ok")


def tcCase(
  number: int,
  judgement: str = "판정",
  qaResult: str = "Pass",
  outcomes: tuple[str, ...] = (),
  cause: str = "",
  runMode: str = LIVE_LABEL,
  extra: tuple = (),
  name: str | None = None,
):
  properties = (
    ("tcId", f"TC-API-{number:03d}"),
    ("runMode", runMode),
    ("executionStatus", "실행"),
    ("judgementStatus", judgement),
    ("qaResult", qaResult),
    ("cause", cause),
    ("reason", "합성 사유 원문"),
    *extra,
  )
  return ("tests.api.test_sample", name or f"test_{number}", outcomes, properties)


def judgedCases(runMode: str) -> list:
  return [
    tcCase(1, runMode=runMode),
    tcCase(2, qaResult="Fail", outcomes=("failure",), cause="Assertion 실패", runMode=runMode),
    tcCase(3, qaResult="Blocked", outcomes=("skipped",), cause="선행 API 실패", runMode=runMode),
    tcCase(7, qaResult="N/A", outcomes=("skipped",), runMode=runMode),
    tcCase(
      8, judgement="미판정", qaResult="", outcomes=("failure",), cause="미확인", runMode=runMode
    ),
    tcCase(9, outcomes=("error",), extra=(("executionError", "합성 오류"),), runMode=runMode),
  ]


def test_mockRunSeparatesCodeVerificationFromActualQa(buildJunit):
  content = buildJunit([PASSING, (MODULE, "test_skip", ("skipped",))], targets=ALL_TARGETS)
  summary = parseRunSummary(content)
  counts = summary.pytestCounts
  assert (counts.total, counts.passed, counts.failed, counts.errors, counts.skipped) == (
    2, 1, 0, 0, 1,
  )
  actual = summary.actualQaSummary
  assert len(actual.targetTcIds) == 36
  assert actual.notExecutedTcIds == ALL_TARGETS
  assert sum(actual.resultCounts.values()) == 0
  lines = formatRunSummary(summary)
  assert lines == [
    "실행 종류: Mock 검증",
    "[Mock 테스트(코드 검증) 결과] 전체 2 | 통과 1 | 실패 0 | 오류 0 | skip 1",
    "  QA Result가 아니며 QA Result 집계에 포함하지 않음",
    "[실제 QA TC 상태] 대상 36 | 미실행 36 | QA Result 없음(실제 API 미실행)",
  ]


def test_mockTcRecordsAreNotAggregatedAsQaResults(buildJunit):
  content = buildJunit(judgedCases(MOCK_LABEL), targets=ALL_TARGETS)
  summary = parseRunSummary(content)
  assert summary.codeOnlyTcRecordCount == 6
  actual = summary.actualQaSummary
  assert sum(actual.resultCounts.values()) == 0
  assert actual.notJudgedTcIds == ()
  assert actual.notExecutedTcIds == ALL_TARGETS
  text = "\n".join(formatRunSummary(summary))
  assert "코드 검증용 TC 판정 기록 6건은 집계에서 제외" in text
  assert "미실행 36" in text
  assert "Pass" not in text and "Blocked" not in text


def test_liveRunCountsEachState(buildJunit):
  content = buildJunit(judgedCases(LIVE_LABEL), targets=ALL_TARGETS, runMode=LIVE_LABEL)
  summary = parseRunSummary(content)
  assert summary.runMode is RunMode.LIVE
  assert summary.codeOnlyTcRecordCount == 0
  actual = summary.actualQaSummary
  assert actual.resultCounts == {
    QaResult.PASS: 2, QaResult.FAIL: 1, QaResult.BLOCKED: 1, QaResult.NOT_APPLICABLE: 1,
  }
  assert actual.notJudgedTcIds == ("TC-API-008",)
  assert actual.executionErrorTcIds == ("TC-API-009",)
  assert len(actual.notExecutedTcIds) == 30
  text = "\n".join(formatRunSummary(summary))
  assert "Pass 2 | Fail 1 | Blocked 1 | N/A 1 | 미판정 1 | 미실행 30 | 실행 오류 1" in text
  assert "합성" not in text


def test_callFailureAndTeardownErrorAreOneTest(buildJunit):
  first = tcCase(2, qaResult="Fail", outcomes=("failure",))
  second = tcCase(2, qaResult="Fail", outcomes=("error",), extra=(("executionError", "x"),))
  content = buildJunit([first, second], targets=ALL_TARGETS, runMode=LIVE_LABEL)
  summary = parseRunSummary(content)
  assert summary.pytestCounts.total == 2
  assert len(summary.testKeys) == 1
  assert summary.actualQaSummary.resultCounts[QaResult.FAIL] == 1
  assert summary.actualQaSummary.executionErrorTcIds == ("TC-API-002",)


def test_runWithoutTcTargetsIsUnknownNotZero(buildJunit):
  summary = parseRunSummary(buildJunit([PASSING]))
  assert summary.targetTcIds is None
  assert summary.actualQaSummary is None
  assert "대상 TC 정보 없음(확인 불가)" in "\n".join(formatRunSummary(summary))


DAMAGED = {
  "empty": b"",
  "truncated": b'<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite tests="1"',
  "notUtf8": b"\xff\xfe<\x00",
  "otherRoot": b"<testsuite/>",
  "noSuite": b"<testsuites/>",
  "unknownSuiteChild": b"<testsuites><testsuite><other/></testsuite></testsuites>",
}


@pytest.mark.parametrize("content", DAMAGED.values(), ids=DAMAGED.keys())
def test_damagedXmlIsRejected(content):
  with pytest.raises(ResultSummaryError):
    parseRunSummary(content)


def withProperty(name: str, value: str):
  """TC testcase의 속성 하나를 바꾼다."""
  case = tcCase(1)
  return (*case[:3], tuple((key, value if key == name else old) for key, old in case[3]))


def contradiction(name: str, build) -> bytes:
  twice = [PASSING, PASSING]
  failThenError = [(MODULE, "test_x", ("error",)), (MODULE, "test_x", ("failure",))]
  withoutCause = tcCase(1)
  withoutCause = (*withoutCause[:3], tuple(p for p in withoutCause[3] if p[0] != "cause"))
  live = {"targets": ALL_TARGETS, "runMode": LIVE_LABEL}
  scenarios = {
    "testsCount": lambda: build([PASSING], suiteAttributes={"tests": 2}),
    "failureCount": lambda: build([PASSING], suiteAttributes={"failures": 1}),
    "errorCount": lambda: build([(MODULE, "test_x", ("error",))], suiteAttributes={"errors": 0}),
    "skipCount": lambda: build([PASSING], suiteAttributes={"skipped": 1}),
    "missingCount": lambda: build([PASSING], suiteAttributes={"errors": None}),
    "textCount": lambda: build([PASSING], suiteAttributes={"tests": "many"}),
    "noRunMode": lambda: build([PASSING], runMode=None),
    "unknownRunMode": lambda: build([PASSING], runMode="synthetic"),
    "targetsWithoutNotExecuted": lambda: build([PASSING], targets=ALL_TARGETS).replace(
      b'name="notExecutedTcIds"', b'name="other"'
    ),
    "notExecutedWithoutTargets": lambda: build([PASSING], targets=ALL_TARGETS).replace(
      b'name="targetTcIds"', b'name="other"'
    ),
    "duplicateRunMode": lambda: build([PASSING], targets=ALL_TARGETS).replace(
      b'name="targetTcIds"', b'name="runMode"'
    ),
    "emptyTargets": lambda: build([PASSING], targets=()),
    "duplicateTarget": lambda: build([PASSING], targets=(*ALL_TARGETS, ALL_TARGETS[0])),
    "malformedTarget": lambda: build([PASSING], targets=(*ALL_TARGETS, "TC-1")),
    "notExecutedTooFew": lambda: build(
      [PASSING], targets=ALL_TARGETS, notExecuted=ALL_TARGETS[1:]
    ),
    "notExecutedUnknown": lambda: build(
      [PASSING], targets=ALL_TARGETS[:2], notExecuted=ALL_TARGETS[:3]
    ),
    "executedAndNotExecuted": lambda: build(
      [tcCase(1)], notExecuted=ALL_TARGETS, **live
    ),
    "executedOutsideTargets": lambda: build([tcCase(999)], **live),
    "resultWithoutTargets": lambda: build([tcCase(1)], runMode=LIVE_LABEL),
    "namelessCase": lambda: build([(MODULE, "")]),
    "unknownCaseChild": lambda: build([(MODULE, "test_x", ("other",))]),
    "repeatedOutcome": lambda: build([(MODULE, "test_x", ("failure", "failure"))]),
    "duplicateCase": lambda: build(twice),
    "reversedPair": lambda: build(failThenError),
    "tripleCase": lambda: build([*failThenError[::-1], failThenError[0]]),
    "duplicateTc": lambda: build([tcCase(1), tcCase(1, name="test_other")], **live),
    "pairWithDifferentJudgement": lambda: build(
      [tcCase(2, qaResult="Fail", outcomes=("failure",)), tcCase(2, outcomes=("error",))], **live
    ),
    "judgedWithoutResult": lambda: build([tcCase(1, qaResult="")], **live),
    "notJudgedWithResult": lambda: build([tcCase(1, judgement="미판정")], **live),
    "passWithFailure": lambda: build([tcCase(1, outcomes=("failure",))], **live),
    "passWithSkip": lambda: build([tcCase(1, outcomes=("skipped",))], **live),
    "failWithoutFailure": lambda: build([tcCase(1, qaResult="Fail")], **live),
    "blockedWithoutSkip": lambda: build([tcCase(1, qaResult="Blocked")], **live),
    "notApplicableWithoutSkip": lambda: build([tcCase(1, qaResult="N/A")], **live),
    "undefinedResult": lambda: build([tcCase(1, qaResult="OK")], **live),
    "undefinedCause": lambda: build([tcCase(1, cause="synthetic")], **live),
    "caseRunModeDiffers": lambda: build([tcCase(1, runMode=MOCK_LABEL)], **live),
    "missingTcProperty": lambda: build([withoutCause], **live),
    "repeatedTcProperty": lambda: build([tcCase(1, extra=(("qaResult", "Fail"),))], **live),
    "judgementWithoutTcId": lambda: build([(MODULE, "test_x", (), (("qaResult", "Pass"),))]),
    "doctype": lambda: build([PASSING]).replace(
      b"<testsuites", b'<!DOCTYPE testsuites [<!ENTITY a "b">]><testsuites'
    ),
    "wrongExecutionStatus": lambda: build([withProperty("executionStatus", "미실행")], **live),
    "malformedTcId": lambda: build([withProperty("tcId", "합성")], **live),
    "twoValidSuites": lambda: re.sub(
      rb"(<testsuite .*</testsuite>)", rb"\1\1", build([PASSING]), flags=re.DOTALL
    ),
  }
  return scenarios[name]()


@pytest.mark.parametrize(
  "name",
  """testsCount failureCount errorCount skipCount missingCount textCount noRunMode unknownRunMode
  targetsWithoutNotExecuted notExecutedWithoutTargets duplicateRunMode emptyTargets duplicateTarget
  malformedTarget notExecutedTooFew notExecutedUnknown executedAndNotExecuted
  executedOutsideTargets resultWithoutTargets namelessCase unknownCaseChild repeatedOutcome
  duplicateCase reversedPair tripleCase duplicateTc pairWithDifferentJudgement judgedWithoutResult
  notJudgedWithResult passWithFailure passWithSkip failWithoutFailure blockedWithoutSkip
  notApplicableWithoutSkip undefinedResult undefinedCause caseRunModeDiffers missingTcProperty
  repeatedTcProperty judgementWithoutTcId doctype wrongExecutionStatus malformedTcId
  twoValidSuites""".split(),
)
def test_contradictionIsRejected(buildJunit, name):
  with pytest.raises(ResultSummaryError) as info:
    parseRunSummary(contradiction(name, buildJunit))
  assert "합성" not in str(info.value)


def test_missingFileIsRejectedWithoutPath(tmp_path):
  with pytest.raises(ResultSummaryError) as info:
    loadRunSummary(tmp_path / "junit.xml")
  assert str(tmp_path) not in str(info.value)


def test_runModeLabelsMatchPytestSettings(request):
  labels = next(
    plugin.RUN_MODE_LABELS
    for plugin in request.config.pluginmanager.get_plugins()
    if hasattr(plugin, "RUN_MODE_LABELS")
  )
  assert {label: mode.value for label, mode in RUN_MODE_BY_LABEL.items()} == {
    label: mode for mode, label in labels.items()
  }


REAL_TESTS = '''
import pytest

from support.result_recorder import Cause


@pytest.fixture
def brokenTeardown():
  yield
  raise RuntimeError("synthetic teardown")


def test_pass(resultRecorder):
  """TC-API-001"""
  with resultRecorder.expectedResult():
    assert resultRecorder is not None


def test_fail(resultRecorder):
  """TC-API-002"""
  with resultRecorder.expectedResult():
    assert resultRecorder is None


def test_blocked(resultRecorder):
  """TC-API-003"""
  resultRecorder.blocked("synthetic", Cause.PREREQUISITE)


def test_notApplicable(resultRecorder):
  """TC-API-007"""
  resultRecorder.notApplicable("synthetic")


def test_notJudged(resultRecorder):
  """TC-API-008"""
  resultRecorder.declareNotJudged("synthetic", Cause.UNKNOWN)


def test_passThenError(resultRecorder, brokenTeardown):
  """TC-API-009"""
  with resultRecorder.expectedResult():
    assert resultRecorder is not None


def test_failThenError(resultRecorder, brokenTeardown):
  """TC-API-010"""
  with resultRecorder.expectedResult():
    assert resultRecorder is None


def test_blockedThenError(resultRecorder, brokenTeardown):
  """TC-API-011"""
  resultRecorder.blocked("synthetic", Cause.PREREQUISITE)


def test_notRun(resultRecorder):
  """TC-API-012"""
'''


def test_reportsMadeByPytestAreReadAndGated(nestedProject):
  (nestedProject.path / "tests" / "api" / "test_sample.py").write_text(
    REAL_TESTS, encoding="utf-8"
  )
  reportDir = nestedProject.path / "reports" / "mock"
  runId = prepareRun(reportDir)
  result = nestedProject.runpytest_inprocess(
    "-p", "no:cacheprovider", "--report", "--deselect=tests/api/test_sample.py::test_notRun"
  )
  assert result.ret == 1
  summary = loadRunSummary(reportDir / "junit.xml")
  assert summary.runMode is RunMode.MOCK
  counts = summary.pytestCounts
  assert (counts.total, counts.passed, counts.failed, counts.errors, counts.skipped) == (
    9, 1, 3, 3, 3,
  )
  assert len(summary.testKeys) == 8
  assert ("tests.api.test_sample", "test_pass") in summary.testKeys
  results = {
    tcId: record.judgement.qaResult and record.judgement.qaResult.value
    for tcId, record in summary.tcRecords.items()
  }
  assert results == {
    "TC-API-001": "Pass", "TC-API-002": "Fail", "TC-API-003": "Blocked", "TC-API-007": "N/A",
    "TC-API-008": None, "TC-API-009": "Pass", "TC-API-010": "Fail", "TC-API-011": "Blocked",
  }
  assert len(summary.actualQaSummary.notExecutedTcIds) == 9
  assert sum(summary.actualQaSummary.resultCounts.values()) == 0
  gate = evaluateReports(int(result.ret), reportDir, runId=runId)
  assert gate.uploadRefusals == ()
  assert not gate.isSuccess
