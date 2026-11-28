"""필수 Mock 테스트 목록(reporting/required_tests.py)과 실제 수집의 일치 확인."""

from pathlib import Path

import pytest

from reporting.required_tests import (
  MAX_PROBLEM_COUNT,
  RequiredTestsError,
  compareRequiredTests,
  countFunctions,
  loadRequiredTests,
  summarizeProblems,
  toJunitKey,
)

AUTOMATION_DIR = Path(__file__).resolve().parents[2]


class CollectionRecorder:
  """실행 대상으로 남은 테스트의 nodeid를 기록한다."""

  def __init__(self) -> None:
    self.nodeIds: list[str] = []

  def pytest_collection_finish(self, session: pytest.Session) -> None:
    self.nodeIds = [item.nodeid for item in session.items]


def test_requiredListMatchesCollectedTests(pytester):
  """tests/ 전체를 같은 프로세스에서 수집해 대조한다. 바깥 실행의 선택 옵션은 영향을 주지 않는다.

  실패하면 reporting/required_tests.py의 '목록 갱신 방법'을 따른다.
  """
  recorder = CollectionRecorder()
  result = pytester.runpytest_inprocess(
    "-c", str(AUTOMATION_DIR / "pytest.ini"), "--rootdir", str(AUTOMATION_DIR),
    "-p", "no:cacheprovider", "--collect-only", "-q", str(AUTOMATION_DIR / "tests"),
    plugins=[recorder],
  )
  assert result.ret == 0
  keys = [toJunitKey(nodeId) for nodeId in recorder.nodeIds]
  assert keys and len(keys) == len(set(keys))
  assert compareRequiredTests(keys, loadRequiredTests()) == []


def test_requiredListCoversEveryMockTestFile():
  files = {
    f"tests.mock.{path.stem}" for path in (AUTOMATION_DIR / "tests" / "mock").rglob("test_*.py")
  }
  assert set(loadRequiredTests()) == files


@pytest.mark.parametrize(
  "nodeId, expected",
  [
    ("tests/mock/test_a.py::test_x", ("tests.mock.test_a", "test_x")),
    ("tests/mock/test_a.py::TestY::test_x", ("tests.mock.test_a.TestY", "test_x")),
    ("tests/mock/test_a.py::test_x[a/b::c.py]", ("tests.mock.test_a", "test_x[a/b::c.py]")),
  ],
  ids=["function", "class", "parameter"],
)
def test_junitKeyFollowsPytestNaming(nodeId, expected):
  assert toJunitKey(nodeId) == expected


def test_parameterIdIsNotCompared():
  required = countFunctions([("m", "test_x[0x1]"), ("m", "test_x[/Users/a]")])
  assert required == {"m": {"test_x": 2}}
  assert compareRequiredTests([("m", "test_x[0x2]"), ("m", "test_x[[HOME]]")], required) == []


def test_problemsNameModuleFunctionAndCounts():
  required = {"m": {"test_x": 2}, "n": {"test_y": 1}}
  assert compareRequiredTests([("m", "test_x[a]"), ("m", "test_z")], required) == [
    "m::test_x 필수 2건, 실제 1건",
    "m::test_z 필수 0건, 실제 1건",
    "n::test_y 필수 1건, 실제 0건",
  ]


def test_unprintableNamesAreHidden():
  problems = compareRequiredTests([("/Users/synthetic", "test x")], {})
  assert problems == ["(표시할 수 없는 이름)::(표시할 수 없는 이름) 필수 0건, 실제 1건"]


def test_longProblemListIsShortened():
  problems = [str(number) for number in range(MAX_PROBLEM_COUNT + 3)]
  assert summarizeProblems(problems) == [*problems[:MAX_PROBLEM_COUNT], "외 3건"]


@pytest.mark.parametrize(
  "content",
  [
    "", "{}", "[]", '{"m": {}}', '{"m": []}', '{"m": {"test_x": 0}}', '{"m": {"test_x": true}}',
    '{"m": {"test_x": "1"}}', '{"m": {"test_x": 1, "test_x": 2}}',
    '{"m": {"test_x": 1}, "m": {"test_y": 1}}',
  ],
  ids=[
    "empty", "noModule", "array", "noFunction", "functionArray", "zero", "boolean", "string",
    "duplicateFunction", "duplicateModule",
  ],
)
def test_invalidListIsRejected(tmp_path, content):
  path = tmp_path / "required.json"
  path.write_text(content, encoding="utf-8")
  with pytest.raises(RequiredTestsError) as info:
    loadRequiredTests(path)
  assert str(tmp_path) not in str(info.value)


def test_missingListIsRejected(tmp_path):
  with pytest.raises(RequiredTestsError):
    loadRequiredTests(tmp_path / "required.json")
