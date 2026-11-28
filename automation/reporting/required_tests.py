"""필수 Mock 테스트 목록과 JUnit XML의 testcase를 대조한다(16.4절의 누락·부분 실행 확인).

목록(required_mock_tests.json)은 모듈(JUnit classname)별 테스트 함수의 수집 건수다. 함수별 건수가
정확히 같아야 하므로 파일 삭제·추가, 선택 실행(-k, -m, --deselect, 경로 지정), 중단, 테스트 감소·추가,
같은 건수의 다른 함수로 바꿔치기를 찾는다.

parametrize ID(대괄호 안)는 대조하지 않는다. 객체의 메모리 주소, 로컬 경로가 들어간 ID가 있고, 리포트의
계정 정보 치환이 실행 환경에 따라 ID를 바꾸기 때문이다. 따라서 같은 함수 안에서 건수를 유지한 채
parametrize 값만 바꾸거나, 함수의 본문을 바꾼 것은 찾지 못한다(코드 리뷰에서 확인).

목록 갱신 방법: tests/mock의 테스트를 의도적으로 추가·삭제·변경한 경우에만 갱신한다.
1. automation/에서 ../.venv/bin/python -m pytest tests/mock/test_required_tests.py 를 실행한다.
2. 실패 메시지의 모듈, 함수, 필요한 건수가 의도한 변경과 같은지 확인한다.
3. required_mock_tests.json을 직접 편집하고 변경 diff를 코드 리뷰 대상에 포함한다.
목록을 자동으로 쓰거나 갱신하는 코드와 옵션은 두지 않는다. 대조를 통과시키려고 목록을 줄이지 않는다.
"""

import json
import re
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

REQUIRED_TESTS_PATH = Path(__file__).parent / "required_mock_tests.json"
MAX_PROBLEM_COUNT = 20

# 결과에서 온 이름은 식별자 형식인 경우만 출력한다(경로 등의 노출 방지).
_PRINTABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")

RequiredTests = dict[str, dict[str, int]]


class RequiredTestsError(ValueError):
  """필수 목록을 읽을 수 없거나 형식이 틀렸다."""


def toJunitKey(nodeId: str) -> tuple[str, str]:
  """pytest nodeid를 JUnit XML의 (classname, name)으로 바꾼다(pytest의 표기 방식)."""
  path, bracket, params = nodeId.partition("[")
  names = path.split("::")
  names[0] = re.sub(r"\.py$", "", names[0].replace("/", "."))
  names[-1] += bracket + params
  return ".".join(names[:-1]), names[-1]


def countFunctions(testKeys: Iterable[tuple[str, str]]) -> RequiredTests:
  counts = Counter((classname, name.split("[", 1)[0]) for classname, name in testKeys)
  grouped: RequiredTests = {}
  for (classname, function), count in sorted(counts.items()):
    grouped.setdefault(classname, {})[function] = count
  return grouped


def _rejectDuplicateKeys(pairs: list[tuple[str, object]]) -> dict:
  keys = [key for key, _ in pairs]
  if len(keys) != len(set(keys)):
    raise RequiredTestsError("필수 목록에 중복된 항목이 있음")
  return dict(pairs)


def loadRequiredTests(path: Path = REQUIRED_TESTS_PATH) -> RequiredTests:
  try:
    data = json.loads(
      Path(path).read_text(encoding="utf-8"), object_pairs_hook=_rejectDuplicateKeys
    )
  except RequiredTestsError:
    raise
  except (OSError, ValueError) as error:
    raise RequiredTestsError(f"필수 목록을 읽을 수 없음({type(error).__name__})") from None
  isValid = isinstance(data, dict) and bool(data) and all(
    isinstance(functions, dict)
    and bool(functions)
    and all(type(count) is int and count > 0 for count in functions.values())
    for functions in data.values()
  )
  if not isValid:
    raise RequiredTestsError("필수 목록은 모듈별 {함수명: 1 이상의 건수}여야 함")
  return data


def _printable(name: str) -> str:
  return name if _PRINTABLE.fullmatch(name) else "(표시할 수 없는 이름)"


def compareRequiredTests(
  testKeys: Iterable[tuple[str, str]], required: RequiredTests
) -> list[str]:
  """필수 목록과 다른 점을 반환한다. 비어 있으면 정확히 일치한다."""
  actual = countFunctions(testKeys)
  problems = []
  for module in sorted(required.keys() | actual.keys()):
    expected, found = required.get(module, {}), actual.get(module, {})
    for function in sorted(expected.keys() | found.keys()):
      want, have = expected.get(function, 0), found.get(function, 0)
      if want != have:
        problems.append(
          f"{_printable(module)}::{_printable(function)} 필수 {want}건, 실제 {have}건"
        )
  return problems


def summarizeProblems(problems: list[str]) -> list[str]:
  """긴 차이 목록은 앞부분과 남은 건수만 보여 준다."""
  if len(problems) <= MAX_PROBLEM_COUNT:
    return problems
  rest = len(problems) - MAX_PROBLEM_COUNT
  return [*problems[:MAX_PROBLEM_COUNT], f"외 {rest}건"]
