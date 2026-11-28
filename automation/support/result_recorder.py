"""QA Result 기록과 집계(AUTOMATION_GUIDE 8.1~8.3, 14.2절).

pytest 결과, 실행 상태, 판정 상태, QA Result, 발생 원인을 각각 관리한다. QA Result는 Pass, Fail,
Blocked, N/A 4개뿐이며 '미판정'은 판정 상태, '미실행'은 실행 상태다.

- Blocked와 N/A는 Test Layer가 ResultRecorder로 기록한다. 기록기는 테스트를 중단(skip)하기 전에
  user_properties에 남긴다.
- Pass는 테스트 단계가 통과하고 expectedResult() 블록의 기대결과 assert가 실제로 실행되어 통과한 경우다.
  블록 누락 또는 기대결과 검증 미수행은 Pass가 아니라 미판정이다. Fail은 Test Layer가 승인된 TC
  기대결과의 불충족으로 선언한 실패이며, 발생한 파일 위치로 정하지 않는다. 그 밖의 실패(자동화 코드
  오류)와 xfail·xpass는 미판정이다.

    with resultRecorder.expectedResult():
      assert not violations, "TC-API-000 기대: ..., 실제: ..."

  작성 규칙: 기대결과의 assert는 with 블록 안에 직접 적는다. 블록 안에서 호출한 함수(헬퍼) 내부의
  assert와 AssertionError가 아닌 예외는 Fail이 아니다. 블록 밖의 assert 실패는 미판정이다. 블록에는
  기대결과의 assert만 두고, 블록의 실패를 잡아서 삼키지 않는다. 이 수단은 블록의 assert가 승인된
  기대결과와 대응하는지는 확인하지 못하며, 코드 리뷰로 확인한다.

  검증 수행의 확인: pytest의 pytest_assertion_pass hook(pytest.ini의 enable_assertion_pass_hook)이
  알린 통과 assert 중 with 블록이 있는 함수에서 실행된 것만 센다. 다음은 미판정이다.
  - 블록이 없다.
  - 통과한 assert가 하나도 없는 블록이 있다(빈 블록, 반복 대상 없음, assert가 아닌 코드, 헬퍼 내부의
    assert). 검증할 대상이 없으면 블록에 들어가지 말고 unverified() 또는 notApplicable()로 기록한다.
  - 블록이 예외로 끝났는데 테스트가 통과했거나, 블록이 끝나지 않았다.
  - assert 재작성이나 통과 감지가 꺼졌다(--assert=plain, 설정 해제, 설정 전에 만든 pyc 캐시,
    재작성 대상이 아닌 모듈에 둔 블록).
  확인하지 못하는 것: 블록의 일부 assert만 실행됨, 항상 참인 assert, 실행되지 않아 들어가지 않은 블록
  (다른 블록이 검증을 수행한 경우), 블록 안에서 잡아서 삼킨 실패(작성 규칙 위반).
- 미판정은 QA Result가 아니라 판정 상태다. Test Layer는 응답이 없고 원인을 확인할 수 없는 경우처럼
  판정할 수 없는 상황을 declareNotJudged()로 원인, 사유와 함께 선언한다. 선언한 테스트는 pytest에서
  FAILED가 되며(통과나 기록 없는 SKIPPED로 남지 않는다) QA Result는 비어 있다. 선언 후 테스트가 그
  중단으로 끝나지 않으면 선언한 원인 대신 자동화 코드 오류의 미판정이 된다.
- 요청 차단 예외가 처리되지 않으면 미판정(원인 미확인)이다. Blocked는 Test Layer가 확인된 환경 문제
  또는 선행 조건 불충족으로 판단해 원인과 함께 기록한 경우만 해당한다.
- 판정 기준(조건부 검증, 선행 조건 등)은 적용하지 않는다. 무엇이 Blocked·N/A인지는 Test Layer가
  승인된 TC에 따라 정한다.
"""

import inspect
import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum
from types import FrameType, TracebackType
from typing import Literal, NoReturn

import pytest

from clients.base_client import RequestBlockedError
from support.masking import maskText


class QaResult(Enum):
  PASS = "Pass"
  FAIL = "Fail"
  BLOCKED = "Blocked"
  NOT_APPLICABLE = "N/A"


class ExecutionStatus(Enum):
  EXECUTED = "실행"
  NOT_EXECUTED = "미실행"


class JudgementStatus(Enum):
  JUDGED = "판정"
  NOT_JUDGED = "미판정"


class Cause(Enum):
  """발생 원인. AUTOMATION은 미판정에 기록기가 붙이며 QA Result의 원인으로는 지정할 수 없다."""

  ASSERTION = "Assertion 실패"
  AUTHENTICATION = "인증 실패"
  NETWORK = "네트워크 오류"
  PREREQUISITE = "선행 API 실패"
  UNKNOWN = "미확인"
  AUTOMATION = "자동화 코드"


# Blocked에 지정할 수 있는 원인. 자동화 코드 오류를 Blocked로 바꾸지 않는다(15절).
BLOCKED_CAUSES = frozenset(
  {Cause.AUTHENTICATION, Cause.NETWORK, Cause.PREREQUISITE, Cause.UNKNOWN}
)
FAILURE_CAUSES = BLOCKED_CAUSES | {Cause.ASSERTION}

# user_properties(JUnit XML properties)의 이름
TC_ID = "tcId"
API_ID = "apiId"
RISK_ID = "riskId"
RUN_MODE = "runMode"
EXECUTION_STATUS = "executionStatus"
JUDGEMENT_STATUS = "judgementStatus"
QA_RESULT = "qaResult"
CAUSE = "cause"
REASON = "reason"
UNVERIFIED = "unverified"
EXECUTION_ERROR = "executionError"
RESERVED_PROPERTY_NAMES = frozenset(
  {
    TC_ID, API_ID, RISK_ID, RUN_MODE, EXECUTION_STATUS, JUDGEMENT_STATUS, QA_RESULT, CAUSE,
    REASON, UNVERIFIED, EXECUTION_ERROR,
  }
)

# docstring 첫 줄 맨 앞의 TC ID
_TC_ID = re.compile(r"(TC-API-[0-9]{3})(?![\w-])")


def extractTcId(docstring: str | None) -> str | None:
  """docstring 첫 줄이 TC-API-<3자리>로 시작하면 그 ID를, 아니면 None을 반환한다."""
  if not docstring:
    return None
  match = _TC_ID.match(docstring.split("\n", 1)[0].strip())
  return match.group(1) if match else None


class ResultRecordError(RuntimeError):
  """기록기를 잘못 사용했다. 자동화 코드의 오류다."""


@dataclass(frozen=True)
class Judgement:
  """한 테스트의 판정 상태. qaResult는 판정 상태가 '판정'일 때만 있다."""

  judgementStatus: JudgementStatus
  qaResult: QaResult | None
  cause: Cause | None
  reason: str = ""


def judged(qaResult: QaResult, cause: Cause | None = None, reason: str = "") -> Judgement:
  return Judgement(JudgementStatus.JUDGED, qaResult, cause, reason)


def notJudged(cause: Cause, reason: str) -> Judgement:
  return Judgement(JudgementStatus.NOT_JUDGED, None, cause, maskText(reason))


@dataclass
class ExpectationCheck:
  """expectedResult() 블록에 한 번 들어간 기록. ownerFrame은 블록 실행 중에만 있다."""

  ownerFrame: FrameType | None
  passedAssertionCount: int = 0
  isCompleted: bool = False


class ExpectedResultBlock:
  """with 블록에 직접 적은 assert의 통과를 세고, 실패를 기대결과 불충족으로 선언한다."""

  def __init__(self, recorder: "ResultRecorder") -> None:
    self.recorder = recorder
    self.openChecks: list[ExpectationCheck] = []

  def __enter__(self) -> None:
    # 호출자의 frame이 with 블록이 있는 함수다.
    check = ExpectationCheck(inspect.currentframe().f_back)
    self.openChecks.append(check)
    self.recorder.expectationChecks.append(check)

  def __exit__(
    self,
    errorType: type[BaseException] | None,
    error: BaseException | None,
    traceback: TracebackType | None,
  ) -> Literal[False]:
    if self.openChecks:
      check = self.openChecks.pop()
      # frame 참조를 남기지 않는다.
      check.ownerFrame = None
      check.isCompleted = error is None
    # tb_next가 없으면 with 블록이 있는 함수에서 바로 발생한 예외다(호출한 함수 내부가 아님).
    if isinstance(error, AssertionError) and traceback is not None and traceback.tb_next is None:
      self.recorder.unmetExpectation = error
    # 예외는 삼키지 않는다.
    return False


class ResultRecorder:
  """한 테스트의 기대결과 불충족, Blocked, N/A, 미판정 선언, 미검증 항목을 기록한다.

  테스트 단계(call)에서만 사용한다.
  """

  def __init__(self, userProperties: list, isOpen: bool = True) -> None:
    self.userProperties = userProperties
    self.isOpen = isOpen
    self.recorded: Judgement | None = None
    self.unverifiedItems: list[str] = []
    self.failureCause: Cause | None = None
    # 기록 후 발생시킨 skip 예외. 다른 skip과 구분하는 데 사용한다.
    self.skipSignal: BaseException | None = None
    # 미판정 선언 후 발생시킨 실패 예외. 다른 실패와 구분하는 데 사용한다.
    self.declaredSignal: BaseException | None = None
    # Test Layer가 기대결과 불충족으로 선언한 예외
    self.unmetExpectation: BaseException | None = None
    # expectedResult() 블록의 실행 기록
    self.expectationChecks: list[ExpectationCheck] = []

  @property
  def hasOpenExpectation(self) -> bool:
    return any(check.ownerFrame is not None for check in self.expectationChecks)

  def noteAssertionPass(self, frame: FrameType | None) -> None:
    """통과한 assert를 실행한 frame이 with 블록이 있는 함수이면 그 블록의 검증으로 센다."""
    for check in self.expectationChecks:
      if check.ownerFrame is not None and check.ownerFrame is frame:
        check.passedAssertionCount += 1

  def findUnperformedVerification(self) -> str | None:
    """기대결과 검증이 수행되지 않은 사유를 반환한다. 모두 수행됐으면 None이다."""
    checks = self.expectationChecks
    if not checks:
      return "expectedResult() 블록이 없음"
    if not all(check.isCompleted for check in checks):
      return "expectedResult() 블록이 정상적으로 끝나지 않음"
    emptyCount = sum(check.passedAssertionCount == 0 for check in checks)
    if emptyCount:
      return (
        f"통과한 assert가 확인되지 않은 expectedResult() 블록 {emptyCount}/{len(checks)}개"
        "(블록에 직접 적은 assert가 실행되지 않았거나 assert 통과 감지가 꺼짐)"
      )
    return None

  def expectedResult(self) -> ExpectedResultBlock:
    """승인된 TC 기대결과를 확인하는 assert를 감싸는 블록을 만든다."""
    self._requireOpen()
    return ExpectedResultBlock(self)

  def blocked(self, reason: str, cause: Cause) -> NoReturn:
    """QA Result Blocked와 원인, 사유를 기록한 뒤 테스트를 중단한다."""
    __tracebackhide__ = True
    self._requireCause(cause, BLOCKED_CAUSES)
    self._recordAndSkip(QaResult.BLOCKED, cause, reason)

  def notApplicable(self, reason: str) -> NoReturn:
    """QA Result N/A와 승인된 미적용 사유를 기록한 뒤 테스트를 중단한다."""
    __tracebackhide__ = True
    self._recordAndSkip(QaResult.NOT_APPLICABLE, None, reason)

  def declareNotJudged(self, reason: str, cause: Cause) -> NoReturn:
    """판정 상태 '미판정'과 원인, 사유를 기록한 뒤 테스트를 실패로 중단한다. QA Result는 없다.

    원인은 Blocked에 지정할 수 있는 원인만 받는다(Assertion 실패와 자동화 코드는 지정하지 않는다).
    """
    __tracebackhide__ = True
    self._requireCause(cause, BLOCKED_CAUSES)
    self._requireUnrecorded()
    declared = notJudged(cause, self._requireText(reason))
    self._remember(declared)
    try:
      pytest.fail(f"미판정(원인: {cause.value}): {declared.reason}", pytrace=False)
    except pytest.fail.Exception as signal:
      self.declaredSignal = signal
      raise

  def unverified(self, item: str, reason: str) -> None:
    """데이터 상태가 없어 검증하지 못한 일부 항목(항목 단위 N/A)을 남긴다."""
    self._requireOpen()
    text = f"{self._requireText(item)}: {self._requireText(reason)}"
    self.unverifiedItems.append(maskText(text))
    self.userProperties.append((UNVERIFIED, self.unverifiedItems[-1]))

  def setFailureCause(self, cause: Cause) -> None:
    """이후 Assertion이 실패할 때 기록할 원인을 지정한다(예: 인증 여부를 확인할 수 없는 응답)."""
    self._requireOpen()
    self._requireCause(cause, FAILURE_CAUSES)
    self.failureCause = cause

  def _recordAndSkip(self, qaResult: QaResult, cause: Cause | None, reason: str) -> NoReturn:
    __tracebackhide__ = True
    self._requireUnrecorded()
    maskedReason = maskText(self._requireText(reason))
    self._remember(judged(qaResult, cause, maskedReason))
    try:
      pytest.skip(f"{qaResult.value}: {maskedReason}")
    except pytest.skip.Exception as signal:
      self.skipSignal = signal
      raise

  def _requireUnrecorded(self) -> None:
    self._requireOpen()
    if self.recorded is not None:
      raise ResultRecordError("QA Result 또는 미판정 선언은 테스트당 한 번만 기록합니다.")

  def _remember(self, judgement: Judgement) -> None:
    """테스트가 중단되기 전에 판정 기록을 남긴다."""
    self.recorded = judgement
    qaResult, cause = judgement.qaResult, judgement.cause
    self.userProperties.extend(
      [
        (QA_RESULT, "" if qaResult is None else qaResult.value),
        (CAUSE, "" if cause is None else cause.value),
        (REASON, judgement.reason),
      ]
    )

  def _requireOpen(self) -> None:
    if not self.isOpen:
      raise ResultRecordError(
        "결과는 테스트 함수 실행 중에만 기록합니다(fixture의 준비·정리 단계에서 판정하지 않음)."
      )

  @staticmethod
  def _requireText(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
      raise ResultRecordError("항목과 사유는 비어 있지 않은 문자열이어야 합니다.")
    return value

  @staticmethod
  def _requireCause(cause: object, allowed: frozenset) -> None:
    if cause not in allowed:
      names = ", ".join(sorted(item.value for item in allowed))
      raise ResultRecordError(f"지정할 수 있는 원인이 아닙니다. 사용할 수 있는 원인: {names}")


def judgeCall(
  recorder: ResultRecorder,
  outcome: str,
  error: BaseException | None,
  isExpectedFailure: bool = False,
) -> Judgement:
  """테스트 단계의 pytest 결과와 기록으로 판정 상태를 정한다(8.3절).

  outcome은 passed, failed, skipped 중 하나다. 선언하지 않은 실패, 기록 없는 SKIPPED, 기록과 맞지
  않는 결과는 Fail·Blocked로 바꾸지 않고 미판정으로 둔다.
  """
  errorName = type(error).__name__ if error is not None else ""
  if isExpectedFailure:
    return notJudged(Cause.UNKNOWN, "xfail 표시가 있는 테스트는 판정하지 않음")
  unmet = recorder.unmetExpectation
  if unmet is not None and error is not unmet:
    return notJudged(
      Cause.AUTOMATION, f"기대결과 불충족 후 테스트가 그 실패로 끝나지 않음 {errorName}"
    )
  recorded = recorder.recorded
  if recorded is not None:
    # QA Result 기록은 skip, 미판정 선언은 실패로 끝나야 하며 그 중단 예외여야 한다.
    isDeclared = recorded.qaResult is None
    expectedOutcome, signal = (
      ("failed", recorder.declaredSignal) if isDeclared else ("skipped", recorder.skipSignal)
    )
    if outcome == expectedOutcome and error is signal:
      return recorded
    label = "미판정 선언" if isDeclared else recorded.qaResult.value
    return notJudged(
      Cause.AUTOMATION, f"{label} 기록 후 테스트가 그 중단으로 끝나지 않음 {errorName}"
    )
  if outcome == "passed":
    unperformed = recorder.findUnperformedVerification()
    if unperformed is not None:
      return notJudged(Cause.AUTOMATION, f"기대결과 검증 미수행: {unperformed}")
    return judged(QaResult.PASS)
  if outcome == "skipped":
    return notJudged(Cause.UNKNOWN, "Result 기록이 없는 SKIPPED")
  if unmet is not None:
    return judged(QaResult.FAIL, recorder.failureCause or Cause.ASSERTION)
  # 차단 예외는 Client(RequestBlockedError)와 외부 전송 차단 장치(isRequestBlock)가 발생시킨다.
  if isinstance(error, RequestBlockedError) or getattr(error, "isRequestBlock", False):
    return notJudged(Cause.UNKNOWN, f"처리되지 않은 요청 차단: {errorName}")
  return notJudged(
    Cause.AUTOMATION, f"기대결과 불충족으로 선언되지 않은 실패: {errorName or outcome}"
  )


@dataclass(frozen=True)
class TcRecord:
  """실행한 TC의 판정과 실행 오류."""

  judgement: Judgement
  executionErrors: tuple[str, ...] = ()


@dataclass(frozen=True)
class ResultSummary:
  targetTcIds: tuple[str, ...]
  resultCounts: dict[QaResult, int]
  notJudgedTcIds: tuple[str, ...]
  notExecutedTcIds: tuple[str, ...]
  executionErrorTcIds: tuple[str, ...]


def summarizeResults(targetTcIds: Iterable[str], records: dict[str, TcRecord]) -> ResultSummary:
  """대상 TC 목록과 실행 기록을 비교해 집계한다. 기록이 없는 대상은 미실행이다."""
  targets = tuple(sorted(set(targetTcIds) | set(records)))
  resultCounts = {qaResult: 0 for qaResult in QaResult}
  notJudgedIds, notExecutedIds, errorIds = [], [], []
  for tcId in targets:
    record = records.get(tcId)
    if record is None:
      notExecutedIds.append(tcId)
      continue
    if record.judgement.judgementStatus is JudgementStatus.JUDGED:
      resultCounts[record.judgement.qaResult] += 1
    else:
      notJudgedIds.append(tcId)
    if record.executionErrors:
      errorIds.append(tcId)
  return ResultSummary(
    targets, resultCounts, tuple(notJudgedIds), tuple(notExecutedIds), tuple(errorIds)
  )


def formatSummary(summary: ResultSummary) -> list[str]:
  """터미널과 HTML 요약에 쓰는 문장 목록."""
  counts = " | ".join(f"{result.value} {count}" for result, count in summary.resultCounts.items())
  lines = [
    f"대상 TC {len(summary.targetTcIds)} | {counts} | "
    f"미판정 {len(summary.notJudgedTcIds)} | 미실행 {len(summary.notExecutedTcIds)} | "
    f"실행 오류 {len(summary.executionErrorTcIds)}"
  ]
  for label, tcIds in (
    ("미판정", summary.notJudgedTcIds),
    ("미실행", summary.notExecutedTcIds),
    ("실행 오류", summary.executionErrorTcIds),
  ):
    if tcIds:
      lines.append(f"{label}: {', '.join(tcIds)}")
  return lines
