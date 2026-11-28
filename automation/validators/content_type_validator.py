"""응답 Header의 Content-Type 미디어 타입 검증(AUTOMATION_GUIDE 4, 8.5절).

미디어 타입의 일치만 본다. 대소문자를 구분하지 않고 charset 등 부가 값은 허용한다. 위반 내역만
반환하고 판정하지 않는다.
"""

from collections.abc import Mapping

from validators.type_validator import DataState, Violation

HEADER_PATH = "headers.Content-Type"
# 위반 내역에 남기는 실제 미디어 타입의 최대 길이
_MAX_ACTUAL_LENGTH = 100


def findContentTypeViolations(
  headers: Mapping[str, str] | None, expectedMediaType: str
) -> tuple[Violation, ...]:
  """Content-Type이 없거나 미디어 타입이 다르면 위반 1건을 반환한다."""
  values = [
    value for name, value in (headers or {}).items() if name.lower() == "content-type"
  ]
  if not values:
    return (Violation(HEADER_PATH, expectedMediaType, DataState.MISSING.value),)
  mediaTypes = [value.split(";", 1)[0].strip().lower() for value in values]
  if mediaTypes == [expectedMediaType.lower()]:
    return ()
  actual = ", ".join(mediaTypes)[:_MAX_ACTUAL_LENGTH] or "빈 값"
  return (Violation(HEADER_PATH, expectedMediaType, actual),)
