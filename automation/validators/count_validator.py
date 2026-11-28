"""건수 정합성 비교(AUTOMATION_GUIDE 4절).

타입 확인을 마친 Number의 일치를 비교한다. 위반 내역만 반환하고 판정하지 않으며 값은 담지 않는다.
"""

from validators.type_validator import JsonType, Violation, getJsonType


def findCountMismatch(
  path: str, value: object, expectedCount: object, expectedLabel: str
) -> tuple[Violation, ...]:
  """value가 비교 기준 건수와 다르면 위반 1건을 반환한다.

  Number가 아닌 값을 전달하면 비교할 수 없으므로 ValueError(자동화 코드 오류)를 발생시킨다.
  """
  if any(getJsonType(item) is not JsonType.NUMBER for item in (value, expectedCount)):
    raise ValueError("건수 비교는 타입 확인을 마친 Number에만 사용합니다.")
  if value == expectedCount:
    return ()
  return (Violation(path, f"{expectedLabel}와 일치", "불일치"),)
