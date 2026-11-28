"""공통 구조·타입 검증의 Mock 검증. 입력은 통제된 시험 데이터다."""

import ast
import copy
import json
from pathlib import Path
from types import MappingProxyType

import pytest

from validators.type_validator import (
  MISSING,
  ROOT_PATH,
  DataState,
  JsonType,
  Violation,
  describeValue,
  findFieldViolations,
  getDataState,
  getJsonType,
  readField,
)

VALIDATOR_DIR = Path(__file__).resolve().parents[2] / "validators"

# JSON 타입별 대표 값
SAMPLES = {
  JsonType.OBJECT: [{}, {"a": 1}],
  JsonType.ARRAY: [[], [1]],
  JsonType.STRING: ["", "0", "null", "true"],
  JsonType.NUMBER: [0, 1, -1, 1.5, 10**30],
  JsonType.BOOLEAN: [True, False],
  JsonType.NULL: [None],
}


@pytest.mark.parametrize(
  ("value", "expected"),
  [(value, jsonType) for jsonType, values in SAMPLES.items() for value in values],
)
def test_jsonTypeIsIdentified(value, expected):
  assert getJsonType(value) is expected


@pytest.mark.parametrize("allowed", list(JsonType))
def test_onlyAllowedTypePasses(allowed):
  for jsonType, values in SAMPLES.items():
    for value in values:
      check = findFieldViolations({"field": value}, "field", allowed)
      assert (check.violations == ()) is (jsonType is allowed), (allowed, value)
      assert check.checkedCount == 1


@pytest.mark.parametrize("value", [True, False])
def test_booleanIsNotNumber(value):
  check = findFieldViolations({"id": value}, "id", JsonType.NUMBER)
  assert check.violations == (Violation("id", "Number", "Boolean"),)


@pytest.mark.parametrize("value", [0, 1])
def test_numberIsNotBoolean(value):
  check = findFieldViolations({"flag": value}, "flag", JsonType.BOOLEAN)
  assert check.violations == (Violation("flag", "Boolean", "Number"),)


@pytest.mark.parametrize("text", ["1", "1.5", "-2e3", "0"])
def test_integerRestrictionIsNotAdded(text):
  data = json.loads(f'{{"id": {text}}}')
  assert findFieldViolations(data, "id", JsonType.NUMBER).violations == ()


STATE_CASES = [
  ({}, DataState.MISSING, "필드 미존재"),
  ({"field": None}, DataState.NULL, "null"),
  ({"field": []}, DataState.EMPTY_ARRAY, "빈 Array"),
  ({"field": {}}, DataState.EMPTY_OBJECT, "빈 Object"),
]


@pytest.mark.parametrize(("data", "state", "label"), STATE_CASES)
def test_dataStatesAreDistinguished(data, state, label):
  value = readField(data, "field")
  assert getDataState(value) is state
  assert describeValue(value) == label
  [violation] = findFieldViolations(data, "field", JsonType.STRING).violations
  assert violation == Violation("field", "String", label)


@pytest.mark.parametrize(
  ("allowed", "passingStates"),
  [
    (None, {DataState.NULL, DataState.EMPTY_ARRAY, DataState.EMPTY_OBJECT}),
    (JsonType.NULL, {DataState.NULL}),
    (JsonType.ARRAY, {DataState.EMPTY_ARRAY}),
    (JsonType.OBJECT, {DataState.EMPTY_OBJECT}),
    ((JsonType.OBJECT, JsonType.NULL), {DataState.NULL, DataState.EMPTY_OBJECT}),
    ((JsonType.ARRAY, JsonType.NULL), {DataState.NULL, DataState.EMPTY_ARRAY}),
  ],
)
def test_statesPassOnlyWhenAllowed(allowed, passingStates):
  passed = {
    state for data, state, _ in STATE_CASES
    if not findFieldViolations(data, "field", allowed).violations
  }
  assert passed == passingStates


@pytest.mark.parametrize("value", [0, False, "", "text", [None], {"a": None}])
def test_falsyAndFilledValuesAreValueState(value):
  assert getDataState(value) is DataState.VALUE


def test_missingIsNotNullOrFalse():
  assert readField({"a": None}, "a") is None
  assert readField({}, "a") is MISSING
  with pytest.raises(TypeError):
    bool(MISSING)


def test_existenceViolationNamesExpectation():
  check = findFieldViolations({"data": {}}, "data.id")
  assert check.violations == (Violation("data.id", "필드 존재", "필드 미존재"),)
  assert check.checkedCount == 1


@pytest.mark.parametrize("container", [None, [], "text", 1])
def test_readFieldRequiresObject(container):
  with pytest.raises(TypeError):
    readField(container, "a")


def test_allElementViolationsAreCollected():
  data = {"data": [{"id": 1}, {"id": "2"}, {}, {"id": None}, {"id": True}, 7]}
  check = findFieldViolations(data, "data[].id", JsonType.NUMBER)
  assert check.violations == (
    Violation("data[1].id", "Number", "String"),
    Violation("data[2].id", "Number", "필드 미존재"),
    Violation("data[3].id", "Number", "null"),
    Violation("data[4].id", "Number", "Boolean"),
    Violation("data[5]", "Object", "Number"),
  )
  assert check.checkedCount == 5
  assert check.emptyArrayPaths == ()


@pytest.mark.parametrize(
  ("data", "path", "actual"),
  [
    ({}, "data", "필드 미존재"),
    ({"data": None}, "data", "null"),
    ({"data": []}, "data", "빈 Array"),
    ({"data": "text"}, "data", "String"),
    (None, ROOT_PATH, "null"),
    ([], ROOT_PATH, "빈 Array"),
  ],
)
def test_unreachableParentIsReportedNotChecked(data, path, actual):
  check = findFieldViolations(data, "data.id", JsonType.STRING)
  assert check.violations == (Violation(path, "Object", actual),)
  assert check.checkedCount == 0


@pytest.mark.parametrize(
  ("value", "actual"),
  [({}, "빈 Object"), (None, "null"), ("text", "String"), (MISSING, "필드 미존재")],
)
def test_elementPathRequiresArray(value, actual):
  data = {} if value is MISSING else {"data": value}
  check = findFieldViolations(data, "data[]", JsonType.OBJECT)
  assert check.violations == (Violation("data", "Array", actual),)
  assert check.checkedCount == 0


def test_emptyArrayIsReportedAsUnchecked():
  check = findFieldViolations({"data": []}, "data[].id", JsonType.NUMBER)
  assert check.violations == ()
  assert check.checkedCount == 0
  assert check.emptyArrayPaths == ("data",)


def test_nestedArraysAndRootArray():
  data = [{"tags": ["a", 1]}, {"tags": []}]
  check = findFieldViolations(data, "[].tags[]", JsonType.STRING)
  assert check.violations == (Violation("[0].tags[1]", "String", "Number"),)
  assert check.checkedCount == 2
  assert check.emptyArrayPaths == ("[1].tags",)
  nested = findFieldViolations({"m": [[1], ["x"]]}, "m[][]", JsonType.NUMBER)
  assert nested.violations == (Violation("m[1][0]", "Number", "String"),)


def test_emptyPathChecksValueItself():
  assert findFieldViolations({}, "", JsonType.OBJECT).violations == ()
  check = findFieldViolations([], "", JsonType.OBJECT)
  assert check.violations == (Violation(ROOT_PATH, "Object", "빈 Array"),)


def test_numericKeyNameIsOrdinaryField():
  assert findFieldViolations({"100": ""}, "100", JsonType.STRING).violations == ()


@pytest.mark.parametrize(
  "allowed", [[JsonType.NULL, JsonType.OBJECT], {JsonType.NULL, JsonType.OBJECT}]
)
def test_expectedLabelIsStable(allowed):
  [violation] = findFieldViolations({"a": 1}, "a", allowed).violations
  assert violation.expected == "Object 또는 null"


def test_violationDoesNotContainActualValue():
  secret = "FakeSecret0123456789"
  check = findFieldViolations({"data": [{"id": secret}]}, "data[].id", JsonType.NUMBER)
  assert secret not in repr(check)


def test_inputIsNotChangedAndReadOnlyInputWorks():
  data = {"data": [{"id": 1}, {}]}
  original = copy.deepcopy(data)
  findFieldViolations(data, "data[].id", JsonType.NUMBER)
  assert data == original
  readOnly = MappingProxyType({"data": (MappingProxyType({"id": 1}),)})
  assert findFieldViolations(readOnly, "data[].id", JsonType.NUMBER).violations == ()
  assert getDataState(MappingProxyType({})) is DataState.EMPTY_OBJECT
  assert getDataState(()) is DataState.EMPTY_ARRAY


@pytest.mark.parametrize("value", [b"x", {1}, object()])
def test_nonJsonValueDoesNotPass(value):
  assert getJsonType(value) is None
  [violation] = findFieldViolations({"a": value}, "a", list(JsonType)).violations
  assert violation.actual.startswith("JSON 타입 아님")


@pytest.mark.parametrize(
  "path",
  [".", "a.", ".a", "a..b", "a[0]", "a[", "a]", "a.[]", "[]a", "a[]b", None, 1],
)
def test_invalidPathIsCodeError(path):
  with pytest.raises(ValueError):
    findFieldViolations({}, path)


@pytest.mark.parametrize("allowed", [[], "Number", int, [int], [JsonType.NUMBER, None]])
def test_invalidAllowedTypesIsCodeError(allowed):
  with pytest.raises(ValueError):
    findFieldViolations({"a": 1}, "a", allowed)


def test_validatorsHaveNoJudgementOrApiDependency():
  """validators/에 Assertion, skip, API 호출 의존성, 서비스 전용 값이 없다."""
  sources = {path.name: path.read_text(encoding="utf-8") for path in VALIDATOR_DIR.glob("*.py")}
  assert "type_validator.py" in sources
  for source in sources.values():
    nodes = list(ast.walk(ast.parse(source)))
    assert not [node for node in nodes if isinstance(node, ast.Assert)]
    modules = {
      alias.name.split(".")[0]
      for node in nodes if isinstance(node, ast.Import) for alias in node.names
    }
    modules |= {
      (node.module or "").split(".")[0] for node in nodes if isinstance(node, ast.ImportFrom)
    }
    assert not modules & {"pytest", "requests", "urllib", "urllib3", "clients", "socket"}
    names = {node.attr for node in nodes if isinstance(node, ast.Attribute)}
    assert not names & {"skip", "fail", "xfail", "raise_for_status"}
    assert "wanted" not in source.lower()
