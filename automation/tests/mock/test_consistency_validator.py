"""값 일치 검증기의 Mock 검증. 합성 데이터만 사용한다."""

import pytest

from validators.consistency_validator import (
  findListDetailViolations,
  findListViolations,
  findNumberConsistencyViolations,
  isMismatch,
)
from validators.type_validator import JsonType


def check(a, b, c=None):
  data = {"a": a, "nested": {"b": b, "c": a if c is None else c}}
  return findNumberConsistencyViolations(data, "a", ("nested.b", "nested.c"))


def summary(violations) -> list[tuple]:
  return [(item.path, item.expected, item.actual) for item in violations]


@pytest.mark.parametrize("a, b", [(1, 1), (1, 1.0), (2.5, 2.5), (0, 0), (-3, -3.0)])
def test_equalNumbersHaveNoViolation(a, b):
  assert check(a, b) == ()


def test_everyMismatchIsReportedWithoutValues():
  violations = check(987650001, 987650002, 987650003)
  assert summary(violations) == [
    ("nested.b", "a와 일치", "불일치"),
    ("nested.c", "a와 일치", "불일치"),
  ]
  assert "98765000" not in repr(violations)


@pytest.mark.parametrize("value", [True, "1", [], {}], ids=repr)
def test_nonNumberIsTypeViolationNotMatch(value):
  # True == 1이어도 Boolean은 Number가 아니다.
  [violation] = check(1, value)
  assert (violation.path, violation.expected) == ("nested.b", "Number")


def test_nullOnBothSidesIsNotMatch():
  violations = findNumberConsistencyViolations({"a": None, "b": None}, "a", ("b",))
  assert summary(violations) == [("a", "Number", "null"), ("b", "Number", "null")]


def test_typeViolationKeepsOtherPairMismatch():
  assert summary(check(1, "1", 2)) == [
    ("nested.b", "Number", "String"),
    ("nested.c", "a와 일치", "불일치"),
  ]


def test_referenceViolationSkipsComparison():
  assert summary(check(True, 2, 3)) == [("a", "Number", "Boolean")]


def test_sharedParentViolationIsReportedOnce():
  violations = findNumberConsistencyViolations({"a": 1}, "a", ("nested.b", "nested.c"))
  assert summary(violations) == [("nested", "Object", "필드 미존재")]


@pytest.mark.parametrize(
  "reference, compared", [("a", ()), ("a[]", ("b",)), ("a", ("b[].c",))]
)
def test_unusablePathsAreAutomationError(reference, compared):
  with pytest.raises(ValueError):
    findNumberConsistencyViolations({"a": 1, "b": 1}, reference, compared)


# 목록 요소와 상세 응답의 비교

FIELDS = (
  ("a.id", "data.id", JsonType.NUMBER),
  ("a.name", "data.name", JsonType.STRING),
)


def compare(item, detail):
  return findListDetailViolations(item, "data[3]", {"data": detail}, FIELDS)


def test_listDetailEqualValuesHaveNoViolation():
  assert compare({"a": {"id": 1, "name": ""}}, {"id": 1.0, "name": ""}) == ()


def test_listDetailMismatchIsReportedWithoutValues():
  violations = compare({"a": {"id": 987650001, "name": "x"}}, {"id": 987650002, "name": "y"})
  assert summary(violations) == [
    ("data.id", "data[3].a.id와 일치", "불일치"),
    ("data.name", "data[3].a.name와 일치", "불일치"),
  ]
  assert all(map(isMismatch, violations))
  assert "98765000" not in repr(violations)


def test_listDetailNullOnBothSidesIsNotMatch():
  violations = compare({"a": {"id": None, "name": None}}, {"id": None, "name": None})
  assert summary(violations) == [
    ("data[3].a.id", "Number", "null"),
    ("data[3].a.name", "String", "null"),
    ("data.id", "Number", "null"),
    ("data.name", "String", "null"),
  ]
  assert not any(map(isMismatch, violations))


def test_listDetailBooleanIsNotNumber():
  violations = compare({"a": {"id": True, "name": "x"}}, {"id": 1, "name": "x"})
  assert summary(violations) == [("data[3].a.id", "Number", "Boolean")]


def test_listDetailSharedParentViolationIsReportedOnce():
  violations = findListDetailViolations({}, "data[0]", {}, FIELDS)
  assert summary(violations) == [
    ("data[0].a", "Object", "필드 미존재"),
    ("data", "Object", "필드 미존재"),
  ]
  assert summary(findListViolations({}, "data[0]", FIELDS)) == [
    ("data[0].a", "Object", "필드 미존재")
  ]


@pytest.mark.parametrize(
  "fields", [(), (("a[]", "b", JsonType.NUMBER),), (("a", "b[].c", JsonType.NUMBER),)]
)
def test_listDetailUnusableFieldsAreAutomationError(fields):
  with pytest.raises(ValueError):
    findListDetailViolations({}, "data[0]", {}, fields)
