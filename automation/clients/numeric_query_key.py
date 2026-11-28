"""API-002·API-003 요청의 숫자 Query Key 구성(AUTOMATION_GUIDE 6, 8.6절).

Key의 생성 방식은 [미확정]이므로 주입 지점만 두며, 지정하지 않으면 보내지 않는다. Mock만 시험 값을
주입한다.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

# 숫자 Query Key를 요청 시점에 만드는 함수
NumericKeyProvider = Callable[[], str]


@dataclass(frozen=True)
class RequestQuery:
  """요청 1건의 Query Parameter. numericKeys는 요청마다 달라지는 숫자 Key다."""

  params: Mapping[str, object] = field(repr=False)
  numericKeys: tuple[str, ...] = field(default=(), repr=False)


def buildNumericKeyQuery(
  baseParams: Mapping[str, object], provider: NumericKeyProvider | None
) -> RequestQuery:
  """기본 Parameter에 주입받은 숫자 Key(값은 빈 문자열)를 더한다."""
  params = dict(baseParams)
  if provider is None:
    return RequestQuery(params)
  key = provider()
  if not (isinstance(key, str) and key.isascii() and key.isdigit()):
    raise ValueError("숫자 Query Key는 숫자로만 이루어진 문자열이어야 합니다.")
  params[key] = ""
  return RequestQuery(params, (key,))
