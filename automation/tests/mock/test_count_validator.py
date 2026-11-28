"""건수 정합성 비교 검증기의 Mock 검증."""

import pytest

from validators.count_validator import findCountMismatch


@pytest.mark.parametrize("value, expected", [(0, 0), (3, 3), (3.0, 3), (-1, -1)])
def test_equalCountsHaveNoViolation(value, expected):
  assert findCountMismatch("total", value, expected, "기준") == ()


@pytest.mark.parametrize("value, expected", [(0, 1), (987654, 3), (2.5, 2)])
def test_mismatchIsReportedWithoutValues(value, expected):
  [violation] = findCountMismatch("total", value, expected, "data 길이")
  assert (violation.path, violation.expected, violation.actual) == (
    "total", "data 길이와 일치", "불일치"
  )


@pytest.mark.parametrize("value", [None, "1", True, [], {}])
def test_nonNumberIsAutomationError(value):
  for arguments in ((value, 1), (1, value)):
    with pytest.raises(ValueError):
      findCountMismatch("total", *arguments, "기준")
