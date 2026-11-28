"""대상별 판정 집계의 단위 검증(AUTOMATION_GUIDE 8.1, 8.7절)."""

import itertools

import pytest

from support.result_recorder import QaResult
from support.target_aggregation import TargetOutcome, summarizeTargets
from validators.type_validator import Violation

FAIL = QaResult.FAIL
BLOCKED = QaResult.BLOCKED
PASS = QaResult.PASS
NOT_APPLICABLE = QaResult.NOT_APPLICABLE
NOT_JUDGED = None
# 승인된 순서(8.7절). 앞이 우선한다.
PRIORITY = (FAIL, NOT_JUDGED, BLOCKED, PASS, NOT_APPLICABLE)
VIOLATION = Violation("data.job.synthetic", "String", "Number")


def outcome(order: int, qaResult) -> TargetOutcome:
  if qaResult is FAIL:
    return TargetOutcome(order, qaResult, violations=(VIOLATION,))
  return TargetOutcome(order, qaResult, "" if qaResult is PASS else f"synthetic-{order}")


def summarize(*results):
  return summarizeTargets([outcome(order, result) for order, result in enumerate(results, 1)])


def label(result) -> str:
  return "미판정" if result is None else result.name


@pytest.mark.parametrize(
  "results",
  [
    combination
    for size in range(1, len(PRIORITY) + 1)
    for combination in itertools.combinations(PRIORITY, size)
  ],
  ids=lambda results: "+".join(map(label, results)),
)
def test_everyCombinationFollowsPriority(results):
  expected = min(results, key=PRIORITY.index)
  assert summarize(*results).aggregatedResult is expected
  assert summarize(*reversed(results)).aggregatedResult is expected


def test_countsIncludeNotJudgedAndZero():
  summary = summarize(PASS, PASS, NOT_JUDGED, BLOCKED)
  assert summary.describeCounts() == "Fail 0, 미판정 1, Blocked 1, Pass 2, N/A 0"
  assert summarize().describeCounts() == "Fail 0, 미판정 0, Blocked 0, Pass 0, N/A 0"


def test_emptyTargetsAreNotAggregated():
  with pytest.raises(ValueError):
    summarize().aggregatedResult


def test_descriptionsUseTargetOrder():
  summary = summarize(PASS, BLOCKED, FAIL, BLOCKED)
  assert [item.describe() for item in summary.outcomes] == [
    "대상 1: Pass",
    "대상 2: Blocked (synthetic-2)",
    "대상 3: Fail (data.job.synthetic 기대 String, 실제 Number)",
    "대상 4: Blocked (synthetic-4)",
  ]
  assert summary.describeResult(BLOCKED) == (
    "대상 4건 중 Blocked 2건: 대상 2: Blocked (synthetic-2); 대상 4: Blocked (synthetic-4)"
  )
  assert summary.findViolations() == [
    Violation("대상 3 data.job.synthetic", "String", "Number")
  ]


@pytest.mark.parametrize(
  "arguments",
  [
    {"qaResult": FAIL, "reason": "synthetic"},
    {"qaResult": PASS, "violations": (VIOLATION,)},
    {"qaResult": BLOCKED, "reason": "synthetic", "violations": (VIOLATION,)},
    {"qaResult": BLOCKED},
    {"qaResult": NOT_APPLICABLE},
    {"qaResult": NOT_JUDGED},
  ],
  ids=repr,
)
def test_inconsistentOutcomeIsRejected(arguments):
  with pytest.raises(ValueError):
    TargetOutcome(1, **arguments)
