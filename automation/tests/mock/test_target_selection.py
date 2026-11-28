"""비교 대상과 TC-API-026 후보 선정의 Mock 검증(AUTOMATION_GUIDE 8.7, 11.2절). 합성 데이터만 쓴다."""

import math

import pytest

from support.target_selection import (
  CandidateStatus,
  ExclusionReason,
  selectArrayCandidate,
  selectCompareTargets,
)

FIELD = "additional_apply_type"


def items(*ids) -> list:
  return [{"id": value} for value in ids]


def excluded(selection) -> tuple[int, ...]:
  """누락, null, 타입 위반, 중복 순서의 제외 개수."""
  return tuple(selection.excludedCounts[reason] for reason in ExclusionReason)


def targets(selection) -> list[tuple]:
  return [(target.order, target.index, target.positionId) for target in selection.targets]


def test_targetsFollowListOrderUpToCount():
  selection = selectCompareTargets(items(900003, 900001, 900002, 900004), 3)
  assert targets(selection) == [(1, 0, 900003), (2, 1, 900001), (3, 2, 900002)]
  assert (selection.checkedCount, selection.listLength, selection.requestedCount) == (3, 4, 3)
  assert (selection.excludedCount, excluded(selection)) == (0, (0, 0, 0, 0))


def test_exclusionsAreCountedByReason():
  data = [
    {}, {"id": None}, {"id": True}, {"id": "900001"}, {"id": []}, {"id": {}},
    {"id": math.nan}, {"id": math.inf}, {"id": -math.inf}, "synthetic", None,
    {"id": 1}, {"id": 1.0}, {"id": 1}, {"id": 1.5}, {"id": 1.5},
  ]
  selection = selectCompareTargets(data, 5)
  assert targets(selection) == [(1, 11, 1), (2, 14, 1.5)]
  assert excluded(selection) == (1, 1, 9, 3)
  assert selection.excludedCount == 14
  assert selection.describeExclusions() == "누락 1, null 1, 타입 위반 9, 중복 3"
  assert selection.checkedCount == len(data)


def test_exclusionsOutsideCheckedRangeAreNotCounted():
  selection = selectCompareTargets([{"id": None}, {"id": 1}, {}, {"id": 2}, {"id": 1}, {}], 2)
  assert targets(selection) == [(1, 1, 1), (2, 3, 2)]
  assert excluded(selection) == (1, 1, 0, 0)
  assert (selection.checkedCount, selection.listLength) == (4, 6)


@pytest.mark.parametrize("data", [[], [{}, {"id": None}]], ids=["empty", "noValidId"])
def test_noTarget(data):
  selection = selectCompareTargets(data, 3)
  assert selection.targets == ()
  assert (selection.checkedCount, selection.listLength) == (len(data), len(data))


@pytest.mark.parametrize("count", [0, -1, 1.0, True, None, "1"])
def test_invalidTargetCountIsRejected(count):
  with pytest.raises(ValueError):
    selectCompareTargets(items(1), count)


@pytest.mark.parametrize("data", [None, {}, "synthetic"], ids=repr)
def test_nonArrayIsRejected(data):
  with pytest.raises(ValueError):
    selectCompareTargets(data, 1)
  with pytest.raises(ValueError):
    selectArrayCandidate(data, FIELD)


def test_reprDoesNotContainIds():
  selection = selectCompareTargets(items(987654321), 1)
  candidate = selectArrayCandidate([{"id": 987654321, FIELD: ["a"]}], FIELD)
  assert "987654321" not in repr(selection) + repr(candidate)


def element(positionId, value) -> dict:
  return {"id": positionId, FIELD: value}


def test_firstCandidateWithValidIdIsFound():
  data = [
    element(1, None), element(2, []), "synthetic", {"id": 3}, element(4, "a"),
    element(None, ["a"]), element(True, ["a"]), element(5.5, ["a"]), element(6, ["a"]),
  ]
  selection = selectArrayCandidate(data, FIELD)
  assert (selection.status, selection.index, selection.positionId) == (
    CandidateStatus.FOUND, 7, 5.5
  )


def test_candidateElementTypeIsNotChecked():
  """요소 타입은 상세 응답에서 TC가 판정하므로 후보 선정에서는 확인하지 않는다."""
  selection = selectArrayCandidate([element(1, [1, None])], FIELD)
  assert selection.status is CandidateStatus.FOUND


@pytest.mark.parametrize(
  "data",
  [[], [element(1, None)], [element(1, [])], [element(None, None), element("x", []), element(2, [])]],
  ids=["emptyData", "null", "emptyArray", "invalidIdWithoutValue"],
)
def test_candidateNotApplicable(data):
  selection = selectArrayCandidate(data, FIELD)
  assert selection.status is CandidateStatus.NOT_APPLICABLE
  assert selection.reason and (selection.index, selection.positionId) == (None, None)


@pytest.mark.parametrize(
  "bad",
  [
    {"id": 2}, element(2, "a"), element(2, {}), element(2, 1), element(2, False),
    element(None, ["a"]), element("2", ["a"]), {FIELD: ["a"]}, element(math.nan, ["a"]),
    "synthetic", None, [],
  ],
  ids=repr,
)
def test_candidateBlocked(bad):
  selection = selectArrayCandidate([element(1, None), bad, element(3, [])], FIELD)
  assert selection.status is CandidateStatus.BLOCKED
  assert "목록 3건" in selection.reason
  assert (selection.index, selection.positionId) == (None, None)
