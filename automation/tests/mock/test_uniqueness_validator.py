"""목록 식별자 중복 검증기의 Mock 검증. 값은 합성 데이터다."""

import pytest

from validators.uniqueness_validator import findDuplicateViolations


def find(*values) -> list[tuple[str, str]]:
  items = [{"id": value} for value in values]
  return [(item.path, item.actual) for item in findDuplicateViolations(items, "data", "id")]


@pytest.mark.parametrize("values", [(), (1,), (1, 2, 3), (0, -1, 1.5)])
def test_uniqueValuesHaveNoViolation(values):
  assert find(*values) == []


def test_everyLaterDuplicateIsReportedWithoutValues():
  assert find(987654, 2, 987654, 2, 987654) == [
    ("data[2].id", "data[0].id와 중복"),
    ("data[3].id", "data[1].id와 중복"),
    ("data[4].id", "data[0].id와 중복"),
  ]


def test_integerAndFloatOfSameNumberAreDuplicates():
  assert find(7, 7.0) == [("data[1].id", "data[0].id와 중복")]


@pytest.mark.parametrize("value", [None, "1", True, [], {}])
def test_nonNumberValuesAreNotCompared(value):
  assert find(value, value, 1) == []


def test_booleanIsNotEqualToNumber():
  assert find(1, True, 0, False) == []


def test_missingFieldAndNonObjectElementsAreSkipped():
  items = [{}, {}, None, 1, 1, "1", [], {"id": 1}, {"other": 1}, {"id": 1}]
  [violation] = findDuplicateViolations(items, "data", "id")
  assert (violation.path, violation.actual) == ("data[9].id", "data[7].id와 중복")


@pytest.mark.parametrize("items", [None, {}, "ab", 1])
def test_nonArrayIsAutomationError(items):
  with pytest.raises(ValueError):
    findDuplicateViolations(items, "data", "id")
