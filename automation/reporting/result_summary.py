"""JUnit XML을 해석해 pytest 코드 검증 결과와 QA TC 상태를 구분해 집계한다(8.3, 16.3, 16.4절).

- pytest 건수(통과, 실패, 오류, skip)는 testcase에서 세고 testsuite의 건수 속성과 대조한다.
- QA Result는 실제 API 실행(runMode)의 TC 판정만 집계한다. Mock 실행의 TC 판정 기록은 코드 검증용이며,
  Mock 실행에서 실제 QA TC는 모두 미실행이다.
- 손상, 누락, 중복, 모순이 있는 XML은 요약을 만들지 않고 ResultSummaryError를 발생시킨다. 오류 메시지와
  요약 문장에는 TC ID와 고정 문구만 넣으며 경로, 실패 메시지, 사유 원문을 넣지 않는다.
- 같은 테스트의 testcase가 둘인 경우는 pytest가 쓰는 '테스트 단계 실패 + teardown 오류'의 형태만 허용한다.

한계: XML 내용이 서로 일관되면 실제 실행과 같은지는 확인하지 못한다. 대상 TC 속성이 없는 XML(TC를
수집하지 않은 실행)은 손상으로 보지 않으며 대상 TC를 '확인 불가'로 둔다.
"""

import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from xml.etree import ElementTree

from reporting.run_marker import RUN_ID_PROPERTY
from support import result_recorder as recording


class RunMode(Enum):
  MOCK = "mock"
  LIVE = "live"


# conftest.py의 RUN_MODE_LABELS와 같은 값이며 일치 여부는 Mock 검증으로 확인한다.
RUN_MODE_BY_LABEL = {"Mock 검증": RunMode.MOCK, "실제 API(--live)": RunMode.LIVE}
LABEL_BY_RUN_MODE = {mode: label for label, mode in RUN_MODE_BY_LABEL.items()}

TARGET_PROPERTY = "targetTcIds"
NOT_EXECUTED_PROPERTY = "notExecutedTcIds"
OUTCOME_TAGS = ("failure", "error", "skipped")
CASE_CHILD_TAGS = frozenset({*OUTCOME_TAGS, "properties", "system-out", "system-err"})
SUITE_CHILD_TAGS = frozenset({"properties", "testcase", "system-out", "system-err"})
# testcase마다 정확히 한 번 있어야 하는 TC 판정 속성
SINGLE_TC_PROPERTIES = (
  recording.TC_ID, recording.RUN_MODE, recording.EXECUTION_STATUS, recording.JUDGEMENT_STATUS,
  recording.QA_RESULT, recording.CAUSE, recording.REASON,
)
# TC가 아닌 testcase에 있으면 안 되는 판정 속성
JUDGEMENT_PROPERTIES = frozenset(
  {recording.EXECUTION_STATUS, recording.JUDGEMENT_STATUS, recording.QA_RESULT}
)
# 판정과 함께 성립해야 하는 pytest 결과(8.3절). Pass는 실패와 skip이 없어야 한다.
REQUIRED_OUTCOME = {
  recording.QaResult.FAIL: "failure",
  recording.QaResult.BLOCKED: "skipped",
  recording.QaResult.NOT_APPLICABLE: "skipped",
}

_TC_ID = re.compile(r"TC-API-[0-9]{3}")
_COUNT = re.compile(r"[0-9]{1,9}")


class ResultSummaryError(ValueError):
  """JUnit XML을 신뢰할 수 있는 결과로 해석할 수 없다."""


@dataclass(frozen=True)
class PytestCounts:
  """pytest의 실행 결과 건수. QA Result가 아니다."""

  total: int
  passed: int
  failed: int
  errors: int
  skipped: int


@dataclass(frozen=True)
class RunSummary:
  runMode: RunMode
  pytestCounts: PytestCounts
  # (classname, name). teardown 오류로 둘로 나뉜 테스트는 하나다.
  testKeys: tuple[tuple[str, str], ...]
  # 대상 TC 속성이 없으면 None이다.
  targetTcIds: tuple[str, ...] | None
  # 이 실행의 testcase에 있는 TC 판정. 사유 원문은 담지 않는다.
  tcRecords: dict[str, recording.TcRecord]
  # testsuite의 실행 식별값 속성. 확인은 게이트가 한다.
  runIds: tuple[str, ...] = ()

  @property
  def actualQaSummary(self) -> recording.ResultSummary | None:
    """실제 QA TC의 상태. Mock 실행의 판정 기록은 넣지 않아 모두 미실행이다."""
    if self.targetTcIds is None:
      return None
    records = self.tcRecords if self.runMode is RunMode.LIVE else {}
    return recording.summarizeResults(self.targetTcIds, records)

  @property
  def codeOnlyTcRecordCount(self) -> int:
    """QA Result 집계에서 제외하는 Mock 실행의 TC 판정 기록 수."""
    return len(self.tcRecords) if self.runMode is RunMode.MOCK else 0


def loadRunSummary(path: Path) -> RunSummary:
  try:
    content = Path(path).read_bytes()
  except OSError as error:
    raise ResultSummaryError(f"JUnit XML을 읽을 수 없음({type(error).__name__})") from None
  return parseRunSummary(content)


def parseRunSummary(content: bytes) -> RunSummary:
  suite = _parseSuite(content)
  globalProperties = _readProperties(suite)
  runMode = RUN_MODE_BY_LABEL.get(_requireSingle(globalProperties, "runMode", "testsuite"))
  if runMode is None:
    raise ResultSummaryError("알 수 없는 실행 종류")

  cases: dict[tuple[str, str], list[ElementTree.Element]] = {}
  elements = suite.findall("testcase")
  for case in elements:
    classname, name = case.get("classname"), case.get("name")
    if not classname or not name:
      raise ResultSummaryError("이름이 없는 testcase가 있음")
    if any(child.tag not in CASE_CHILD_TAGS for child in case):
      raise ResultSummaryError("알 수 없는 요소가 있는 testcase가 있음")
    outcomeTags = [child.tag for child in case if child.tag in OUTCOME_TAGS]
    if len(outcomeTags) != len(set(outcomeTags)):
      raise ResultSummaryError("같은 결과 요소가 반복된 testcase가 있음")
    cases.setdefault((classname, name), []).append(case)

  counts = _countOutcomes(elements)
  _requireMatchingCounts(suite, counts)

  tcRecords: dict[str, recording.TcRecord] = {}
  for sameCases in cases.values():
    _requireAllowedDuplicate(sameCases)
    found = _readTcRecord(sameCases, LABEL_BY_RUN_MODE[runMode])
    if found is None:
      continue
    tcId, record = found
    if tcId in tcRecords:
      raise ResultSummaryError(f"TC 결과가 둘 이상: {tcId}")
    tcRecords[tcId] = record

  targets = _readTargets(globalProperties, tcRecords)
  runIds = tuple(globalProperties.get(RUN_ID_PROPERTY, ()))
  return RunSummary(runMode, counts, tuple(cases), targets, tcRecords, runIds)


def _parseSuite(content: bytes) -> ElementTree.Element:
  try:
    text = content.decode("utf-8")
    # 외부·내부 entity 선언이 있는 문서는 pytest가 만든 결과가 아니다.
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
      raise ResultSummaryError("DTD 선언이 있는 XML은 해석하지 않음")
    root = ElementTree.fromstring(content)
  except (UnicodeDecodeError, ElementTree.ParseError, LookupError) as error:
    raise ResultSummaryError(f"XML 해석 실패({type(error).__name__})") from None
  suites = list(root)
  if root.tag != "testsuites" or len(suites) != 1 or suites[0].tag != "testsuite":
    raise ResultSummaryError("testsuites 아래에 testsuite가 정확히 하나여야 함")
  if any(child.tag not in SUITE_CHILD_TAGS for child in suites[0]):
    raise ResultSummaryError("알 수 없는 요소가 있는 testsuite")
  return suites[0]


def _readProperties(element: ElementTree.Element) -> dict[str, list[str]]:
  values: dict[str, list[str]] = {}
  for item in element.findall("properties/property"):
    name, value = item.get("name"), item.get("value")
    if name is None or value is None:
      raise ResultSummaryError("이름이나 값이 없는 property가 있음")
    values.setdefault(name, []).append(value)
  return values


def _requireSingle(properties: dict[str, list[str]], name: str, owner: str) -> str:
  values = properties.get(name, [])
  if len(values) != 1:
    raise ResultSummaryError(f"{owner}의 {name} 속성은 정확히 하나여야 함(실제 {len(values)}개)")
  return values[0]


def _countOutcomes(elements: list[ElementTree.Element]) -> PytestCounts:
  def count(tag: str) -> int:
    return sum(case.find(tag) is not None for case in elements)

  passed = sum(all(case.find(tag) is None for tag in OUTCOME_TAGS) for case in elements)
  return PytestCounts(len(elements), passed, count("failure"), count("error"), count("skipped"))


def _requireMatchingCounts(suite: ElementTree.Element, counts: PytestCounts) -> None:
  expected = {
    "tests": counts.total, "failures": counts.failed, "errors": counts.errors,
    "skipped": counts.skipped,
  }
  for name, actual in expected.items():
    value = suite.get(name, "")
    if not _COUNT.fullmatch(value):
      raise ResultSummaryError(f"testsuite의 {name} 건수가 없거나 숫자가 아님")
    if int(value) != actual:
      raise ResultSummaryError(
        f"testsuite의 {name} 건수({int(value)})와 testcase 결과({actual})가 다름"
      )


def _requireAllowedDuplicate(sameCases: list[ElementTree.Element]) -> None:
  if len(sameCases) == 1:
    return
  if len(sameCases) == 2:
    first, second = (
      {child.tag for child in case if child.tag in OUTCOME_TAGS} for case in sameCases
    )
    if "failure" in first and "error" not in first and second == {"error"}:
      return
  raise ResultSummaryError("중복된 testcase가 있음")


def _readTcRecord(
  sameCases: list[ElementTree.Element], runModeLabel: str
) -> tuple[str, recording.TcRecord] | None:
  """한 테스트의 TC 판정을 읽는다. TC 테스트가 아니면 None이다."""
  allProperties = [_readProperties(case) for case in sameCases]
  if not any(recording.TC_ID in properties for properties in allProperties):
    if any(JUDGEMENT_PROPERTIES.intersection(properties) for properties in allProperties):
      raise ResultSummaryError("TC ID 없이 판정 속성이 있는 testcase가 있음")
    return None
  readings = [
    tuple(_requireSingle(properties, name, "testcase") for name in SINGLE_TC_PROPERTIES)
    for properties in allProperties
  ]
  if len(set(readings)) != 1:
    raise ResultSummaryError("같은 테스트의 판정 속성이 서로 다름")
  tcId, runMode, executionStatus, judgementStatus, qaResult, cause, _ = readings[0]
  if not _TC_ID.fullmatch(tcId):
    raise ResultSummaryError("TC ID 형식이 아닌 tcId 속성이 있음")
  if runMode != runModeLabel:
    raise ResultSummaryError(f"{tcId}: 실행 종류가 testsuite와 다름")
  if executionStatus != recording.ExecutionStatus.EXECUTED.value:
    raise ResultSummaryError(f"{tcId}: 실행 상태가 올바르지 않음")
  try:
    status = recording.JudgementStatus(judgementStatus)
    result = recording.QaResult(qaResult) if qaResult else None
    parsedCause = recording.Cause(cause) if cause else None
  except ValueError:
    raise ResultSummaryError(f"{tcId}: 정의되지 않은 판정 값") from None
  if (status is recording.JudgementStatus.JUDGED) != (result is not None):
    raise ResultSummaryError(f"{tcId}: 판정 상태와 QA Result가 모순됨")
  tags = {child.tag for case in sameCases for child in case if child.tag in OUTCOME_TAGS}
  isPassMismatch = result is recording.QaResult.PASS and bool({"failure", "skipped"} & tags)
  requiredTag = REQUIRED_OUTCOME.get(result)
  if isPassMismatch or (requiredTag is not None and requiredTag not in tags):
    raise ResultSummaryError(f"{tcId}: QA Result와 pytest 결과가 모순됨")
  hasExecutionError = any(recording.EXECUTION_ERROR in item for item in allProperties)
  executionErrors = (recording.EXECUTION_ERROR,) if hasExecutionError else ()
  judgement = recording.Judgement(status, result, parsedCause)
  return tcId, recording.TcRecord(judgement, executionErrors)


def _readTargets(
  properties: dict[str, list[str]], tcRecords: dict[str, recording.TcRecord]
) -> tuple[str, ...] | None:
  """대상 TC와 미실행 TC 속성을 testcase의 TC 판정과 대조한다."""
  if TARGET_PROPERTY not in properties and NOT_EXECUTED_PROPERTY not in properties:
    if tcRecords:
      raise ResultSummaryError("TC 결과가 있는데 대상 TC 속성이 없음")
    return None

  def readIds(name: str) -> list[str]:
    value = _requireSingle(properties, name, "testsuite")
    tcIds = value.split(",") if value else []
    if not all(_TC_ID.fullmatch(tcId) for tcId in tcIds) or len(tcIds) != len(set(tcIds)):
      raise ResultSummaryError(f"{name}에 형식이 틀리거나 중복된 TC ID가 있음")
    return tcIds

  targets = readIds(TARGET_PROPERTY)
  notExecuted = set(readIds(NOT_EXECUTED_PROPERTY))
  executed = set(tcRecords)
  if not targets:
    raise ResultSummaryError("대상 TC 속성이 비어 있음")
  if notExecuted & executed or notExecuted | executed != set(targets):
    raise ResultSummaryError(
      f"대상 TC {len(targets)}건이 실행 {len(executed)}건, 미실행 {len(notExecuted)}건과 맞지 않음"
    )
  return tuple(targets)


def formatRunSummary(summary: RunSummary) -> list[str]:
  """실행 종류, pytest 코드 검증 결과, 실제 QA TC 상태를 구분한 문장 목록."""
  counts = summary.pytestCounts
  countText = (
    f"전체 {counts.total} | 통과 {counts.passed} | 실패 {counts.failed} | "
    f"오류 {counts.errors} | skip {counts.skipped}"
  )
  lines = [f"실행 종류: {LABEL_BY_RUN_MODE[summary.runMode]}"]
  actual = summary.actualQaSummary
  if summary.runMode is RunMode.MOCK:
    lines.append(f"[Mock 테스트(코드 검증) 결과] {countText}")
    lines.append("  QA Result가 아니며 QA Result 집계에 포함하지 않음")
    if summary.codeOnlyTcRecordCount:
      lines.append(
        f"  코드 검증용 TC 판정 기록 {summary.codeOnlyTcRecordCount}건은 집계에서 제외"
      )
    if actual is None:
      lines.append("[실제 QA TC 상태] 대상 TC 정보 없음(확인 불가). 실제 API 미실행")
    else:
      lines.append(
        f"[실제 QA TC 상태] 대상 {len(actual.targetTcIds)} | "
        f"미실행 {len(actual.notExecutedTcIds)} | QA Result 없음(실제 API 미실행)"
      )
    return lines
  lines.append(f"[pytest 실행 결과] {countText}")
  if actual is None:
    lines.append("[실제 QA TC 결과] 대상 TC 정보 없음(확인 불가)")
  else:
    first, *rest = recording.formatSummary(actual)
    lines.extend([f"[실제 QA TC 결과] {first}", *rest])
  return lines
