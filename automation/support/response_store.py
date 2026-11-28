"""실행 세션 안에서 확보한 API 응답을 공유하는 저장소(AUTOMATION_GUIDE 7, 9절).

- 같은 요청 조건(API ID, Path, 의미 있는 Parameter, 인증 계정)의 요청은 처음 필요할 때 1회만
  시작한다. 성공 응답, 실패 결과, 전송 전 차단(RequestBlockedError 계열)을 모두 저장한다.
- 응답은 복사본으로 전달하므로 받은 쪽에서 바꿔도 저장한 원본은 바뀌지 않는다.
- 차단은 결과 객체나 네트워크 오류로 바꾸지 않고 같은 종류의 차단 예외를 다시 알린다.
- 판정, Assertion, QA Result 결정, 재시도는 하지 않는다.

단일 프로세스·단일 스레드 실행을 전제로 한다. 요청 Header는 조건에 포함하지 않는다.
"""

import copy
import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from clients.base_client import NO_DATA, ApiResult, RequestBlockedError
from support.masking import maskText

LOGGER = logging.getLogger(__name__)

# 조건 구분에 사용할 수 있는 Parameter 값 타입. 그 외의 타입은 전송 형태를 확정할 수 없다.
_PARAM_VALUE_TYPES = (str, int, float, bool)


class RequestConditionError(ValueError):
  """요청 조건을 만들 수 없다. 자동화 코드의 오류이며 값은 메시지에 넣지 않는다."""


class PreviousFetchError(RuntimeError):
  """같은 조건의 요청이 앞서 차단이 아닌 예외로 끝나 다시 시작하지 않았다.

  자동화 코드 등의 예상하지 못한 오류이며 요청 차단이나 네트워크 오류가 아니다.
  """


@dataclass(frozen=True)
class RequestCondition:
  """응답을 공유할 수 있는 요청 조건. buildRequestCondition으로 만든다.

  Parameter와 계정 구분 값은 repr에 포함하지 않는다.
  """

  apiId: str
  path: str
  params: tuple[tuple[str, str], ...] = field(default=(), repr=False)
  accountLabel: str | None = field(default=None, repr=False)


def buildRequestCondition(
  apiId: str,
  path: str,
  params: Mapping[str, Any] | list | tuple | None = None,
  *,
  accountLabel: str | None,
  excludedKeys: Iterable[str] = (),
) -> RequestCondition:
  """요청 조건을 만든다.

  Parameter는 Requests가 보내는 형태에 맞춰 정리한다(값 None은 제외, 목록 값은 펼침, 문자열로
  변환). 이름이 다른 Parameter의 순서는 구분하지 않고, 같은 이름의 값 순서는 유지한다.

  accountLabel은 인증 계정을 구분하는 비밀이 아닌 이름이다(계정을 지정하지 않으면 None).
  인증 값이나 계정 정보 자체를 넣지 않는다.

  excludedKeys는 요청마다 값이 달라져 조건에서 제외할 숫자 Query Key다. 의미 있는 Parameter를
  실수로 제외하지 않도록 params에 있고, 숫자로만 이루어졌으며, 값이 빈 문자열인 Key만 받는다.
  """
  pairs = _normalizeParams(params)
  if isinstance(excludedKeys, str):
    raise RequestConditionError("excludedKeys는 Key의 목록이어야 합니다.")
  excluded = set()
  for key in excludedKeys:
    if not (isinstance(key, str) and key.isascii() and key.isdigit()):
      raise RequestConditionError("조건에서 제외할 수 있는 것은 숫자 Query Key뿐입니다.")
    values = [value for name, value in pairs if name == key]
    if values != [""]:
      raise RequestConditionError(
        "제외할 숫자 Query Key는 params에 빈 문자열 값으로 한 번 있어야 합니다."
      )
    excluded.add(key)
  meaningful = sorted(
    (pair for pair in pairs if pair[0] not in excluded), key=lambda pair: pair[0]
  )
  return RequestCondition(apiId, path, tuple(meaningful), accountLabel)


def _normalizeParams(params: Any) -> list[tuple[str, str]]:
  if params is None:
    return []
  if isinstance(params, Mapping):
    items = list(params.items())
  elif isinstance(params, (list, tuple)):
    items = list(params)
  else:
    raise RequestConditionError("params는 Mapping 또는 (이름, 값) 목록이어야 합니다.")
  pairs = []
  for item in items:
    if not (isinstance(item, (list, tuple)) and len(item) == 2 and isinstance(item[0], str)):
      raise RequestConditionError("params의 항목은 (문자열 이름, 값) 형식이어야 합니다.")
    key, value = item
    for element in value if isinstance(value, (list, tuple)) else (value,):
      if element is None:
        continue
      if type(element) not in _PARAM_VALUE_TYPES:
        raise RequestConditionError(
          f"지원하지 않는 Parameter 값 타입입니다: {type(element).__name__}"
        )
      pairs.append((key, str(element)))
  return pairs


@dataclass(frozen=True)
class _Entry:
  """한 요청 조건의 저장 상태. result, blocked, errorSummary 중 하나만 채운다."""

  result: ApiResult | None = None
  blocked: RequestBlockedError | None = None
  errorSummary: str | None = None


class ResponseStore:
  """실행 세션 단위 응답 저장소. 인스턴스끼리는 상태를 공유하지 않는다."""

  def __init__(self) -> None:
    self._entries: dict[RequestCondition, _Entry] = {}

  def getOrFetch(
    self, condition: RequestCondition, fetch: Callable[[], ApiResult]
  ) -> ApiResult:
    """저장한 응답의 복사본을 반환한다. 처음인 조건이면 fetch를 1회 호출해 저장한다.

    fetch는 condition과 같은 요청을 보내는 API Client 호출이어야 한다. 저장한 상태가 차단이면
    같은 종류의 차단 예외를, 그 밖의 예외였으면 PreviousFetchError를 발생시킨다.
    """
    entry = self._entries.get(condition)
    if entry is None:
      return _copyResult(self._fetchOnce(condition, fetch))
    path = maskText(condition.path)
    if entry.result is not None:
      LOGGER.info("응답 재사용 %s path=%s", condition.apiId, path)
      return _copyResult(entry.result)
    if entry.blocked is not None:
      LOGGER.error(
        "요청 차단 상태 재사용(전송하지 않음) %s path=%s %s",
        condition.apiId, path, entry.blocked,
      )
      # 복사본은 종류, 사유, 대상, 리다이렉트 여부를 유지하고 이전 traceback은 갖지 않는다.
      raise copy.copy(entry.blocked)
    LOGGER.error(
      "앞선 요청의 예외로 다시 호출하지 않음 %s path=%s %s",
      condition.apiId, path, entry.errorSummary,
    )
    raise PreviousFetchError(
      f"{condition.apiId} 같은 조건의 앞선 요청이 예외로 끝나 다시 호출하지 않았습니다: "
      f"{entry.errorSummary}"
    )

  def _fetchOnce(
    self, condition: RequestCondition, fetch: Callable[[], ApiResult]
  ) -> ApiResult:
    # 호출 전에 상태를 남겨, 어떤 방식으로 끝나도 같은 조건을 다시 호출하지 않는다.
    self._entries[condition] = _Entry(errorSummary="응답을 확보하기 전에 중단됨")
    try:
      result = fetch()
      if not isinstance(result, ApiResult):
        raise TypeError(f"fetch는 ApiResult를 반환해야 합니다: {type(result).__name__}")
      if result.apiId != condition.apiId:
        raise ValueError("요청 조건과 응답의 API ID가 다릅니다.")
    except RequestBlockedError as error:
      self._entries[condition] = _Entry(blocked=copy.copy(error))
      raise
    except BaseException as error:
      # 예외는 바꾸거나 삼키지 않고 그대로 전달하며, 재호출 방지를 위한 요약만 남긴다.
      summary = maskText(f"{type(error).__name__}: {error}")
      self._entries[condition] = _Entry(errorSummary=summary)
      LOGGER.error("응답 확보 중 예외 %s %s", condition.apiId, summary)
      raise
    self._entries[condition] = _Entry(result=result)
    return result


def _copyResult(result: ApiResult) -> ApiResult:
  # NO_DATA는 동일 객체 비교에 사용하므로 복사하지 않는다.
  data = result.data if result.data is NO_DATA else copy.deepcopy(result.data)
  return replace(result, headers=copy.deepcopy(result.headers), data=data)
