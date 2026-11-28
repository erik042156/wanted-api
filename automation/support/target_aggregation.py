"""비교 대상별 판정 결과의 집계(AUTOMATION_GUIDE 8.1, 8.7, 8.8절).

대상별 판정은 Test Layer가 하고, 이 모듈은 그 결과를 TC 결과로 집계해 기록할 문장을 만든다. 순서는
Fail > 미판정 > Blocked > Pass > N/A다. 미판정은 QA Result가 아닌 판정 상태이며 qaResult=None으로
나타낸다. 대상 요청의 전송 전 차단은 대상별 결과가 아니므로 여기에 오지 않는다. 대상은 ID 대신 순번으로
구분하고 사유에는 응답의 값을 넣지 않는다.

이 순서는 비교 TC(TC-API-028, 031~033, 038~040)에 승인된 기준이다(8.7, 8.8절). 대상별로 어느 상황이
미판정·Blocked인지는 각 TC의 Test Layer가 정한다.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from support.result_recorder import JudgementStatus, QaResult
from support.target_selection import CompareSelection
from validators.type_validator import Violation

# None은 미판정이다.
AGGREGATION_ORDER = (
  QaResult.FAIL, None, QaResult.BLOCKED, QaResult.PASS, QaResult.NOT_APPLICABLE
)


def describeTargetResult(qaResult: QaResult | None) -> str:
  return JudgementStatus.NOT_JUDGED.value if qaResult is None else qaResult.value


@dataclass(frozen=True)
class TargetOutcome:
  """비교 대상 1건의 판정. Fail에만 위반 내역이 있고, Blocked·N/A·미판정에는 사유가 있어야 한다."""

  order: int
  qaResult: QaResult | None
  reason: str = ""
  violations: tuple[Violation, ...] = ()

  def __post_init__(self) -> None:
    # 위반 없는 Fail이나 위반 있는 Pass가 집계에서 다른 결과가 되지 않게 한다.
    if (self.qaResult is QaResult.FAIL) != bool(self.violations):
      raise ValueError("위반 내역은 Fail 대상에만, 그리고 반드시 있어야 합니다.")
    if self.qaResult not in (QaResult.PASS, QaResult.FAIL) and not self.reason:
      raise ValueError("Blocked, N/A, 미판정 대상에는 사유가 필요합니다.")

  def describe(self) -> str:
    """'대상 2: Blocked (사유)' 형식."""
    detail = self.reason or ", ".join(
      f"{item.path} 기대 {item.expected}, 실제 {item.actual}" for item in self.violations
    )
    text = f"대상 {self.order}: {describeTargetResult(self.qaResult)}"
    return f"{text} ({detail})" if detail else text


@dataclass(frozen=True)
class TargetSummary:
  """대상별 판정의 집계."""

  outcomes: tuple[TargetOutcome, ...]

  def findOutcomes(self, qaResult: QaResult | None) -> tuple[TargetOutcome, ...]:
    return tuple(outcome for outcome in self.outcomes if outcome.qaResult is qaResult)

  @property
  def aggregatedResult(self) -> QaResult | None:
    """TC의 집계 결과. None이면 미판정이다. 대상이 없으면 집계할 수 없다."""
    if not self.outcomes:
      raise ValueError("대상이 없으면 집계하지 않습니다.")
    present = {outcome.qaResult for outcome in self.outcomes}
    return next(result for result in AGGREGATION_ORDER if result in present)

  def describeCounts(self) -> str:
    """'Fail 0, 미판정 0, Blocked 0, Pass 1, N/A 0' 형식."""
    return ", ".join(
      f"{describeTargetResult(result)} {len(self.findOutcomes(result))}"
      for result in AGGREGATION_ORDER
    )

  def describeResult(self, qaResult: QaResult | None) -> str:
    """해당 결과인 대상의 수와 대상별 사유."""
    found = self.findOutcomes(qaResult)
    header = (
      f"대상 {len(self.outcomes)}건 중 {describeTargetResult(qaResult)} {len(found)}건"
    )
    return f"{header}: {'; '.join(outcome.describe() for outcome in found)}"

  def findViolations(self) -> list[Violation]:
    """모든 Fail 대상의 위반 내역. 위치 앞에 대상 순번을 붙인다."""
    return [
      replace(violation, path=f"대상 {outcome.order} {violation.path}")
      for outcome in self.outcomes
      for violation in outcome.violations
    ]


def summarizeTargets(outcomes: Sequence[TargetOutcome]) -> TargetSummary:
  return TargetSummary(tuple(outcomes))


def describeComparisonRecords(
  selection: CompareSelection, summary: TargetSummary
) -> list[tuple[str, str | int]]:
  """비교 TC의 리포트 속성: 대상 수, 제외한 ID의 개수·사유, 결과별 건수, 대상별 결과(11.2절).

  대상은 순번으로 구분하며 ID와 응답의 값을 담지 않는다.
  """
  return [
    ("targetCount", len(selection.targets)),
    (
      "excludedTargets",
      f"{selection.excludedCount}건({selection.describeExclusions()}), "
      f"확인 범위 {selection.checkedCount}/{selection.listLength}",
    ),
    ("targetResultCounts", summary.describeCounts()),
    *(("targetResult", outcome.describe()) for outcome in summary.outcomes),
  ]
