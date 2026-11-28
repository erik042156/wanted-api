"""목록 요소의 식별자 중복 검증(AUTOMATION_GUIDE 4절).

위반 내역만 반환하고 판정하지 않는다. 위반 내역에는 값을 담지 않고 위치만 담는다.
"""

from collections.abc import Sequence

from validators.type_validator import MISSING, JsonType, Violation, getJsonType, readField


def findDuplicateViolations(
  items: Sequence, listPath: str, fieldName: str
) -> tuple[Violation, ...]:
  """Object 요소의 Number 필드 값이 앞선 요소와 같으면 뒤 요소마다 위반 1건을 반환한다.

  Object가 아닌 요소와 필드 미존재·Number 아닌 값은 비교하지 않는다. 존재와 타입은 타입 검증으로
  확인한다.
  """
  if getJsonType(items) is not JsonType.ARRAY:
    raise ValueError("items는 Array여야 합니다.")
  firstPaths: dict = {}
  violations = []
  for index, item in enumerate(items):
    if getJsonType(item) is not JsonType.OBJECT:
      continue
    value = readField(item, fieldName)
    if value is MISSING or getJsonType(value) is not JsonType.NUMBER:
      continue
    path = f"{listPath}[{index}].{fieldName}"
    if value in firstPaths:
      violations.append(Violation(path, "중복 없음", f"{firstPaths[value]}와 중복"))
    else:
      firstPaths[value] = path
  return tuple(violations)
