"""API-003 공고 상세 조회 요청 구성(AUTOMATION_GUIDE 4, 6, 8.7절).

응답의 판정과 Assertion은 하지 않고 요청 결과 객체를 그대로 반환한다.
"""

import math
from collections.abc import Mapping
from decimal import Decimal

from clients.base_client import ApiResult, BaseApiClient
from clients.numeric_query_key import NumericKeyProvider, RequestQuery, buildNumericKeyQuery
from support.masking import registerIdentifierPath

API_ID = "API-003"
_JOB_DETAIL_PATH = "/api/chaos/jobs/v5/{positionId}/details"
# 요청 경로의 position_id는 로그와 리포트에 남기지 않는다(AUTOMATION_GUIDE 0.6절 19번). 뒤의 경로가
# 달라져도 가리도록 식별자 앞부분만으로 등록한다.
registerIdentifierPath(_JOB_DETAIL_PATH.partition("{positionId}")[0] + "{}")


def isUsablePositionId(value: object) -> bool:
  """position_id로 쓸 수 있는 값(유한한 Number)인지 확인한다. Boolean은 Number가 아니다."""
  if isinstance(value, bool):
    return False
  if isinstance(value, int):
    return True
  return isinstance(value, float) and math.isfinite(value)


def formatPositionId(positionId: int | float) -> str:
  """position_id를 경로에 쓰는 문자열로 바꾼다(8.7절).

  값이 정수인 소수(1.0)는 '1'이 되고, 정수가 아닌 소수는 해석한 값을 반올림·절삭 없이 지수 표기가 아닌
  문자열로 바꾼다.
  """
  if not isUsablePositionId(positionId):
    # 값은 메시지에 넣지 않는다.
    raise ValueError("position_id로 사용할 수 없는 값입니다.")
  if isinstance(positionId, int) or positionId.is_integer():
    return str(int(positionId))
  # repr은 같은 float로 되돌아오는 표기이며, Decimal은 그 표기를 반올림 없이 풀어 쓴다.
  return format(Decimal(repr(positionId)), "f")


def buildJobDetailPath(positionId: int | float) -> str:
  # 변환 결과는 숫자, '-', '.'뿐이므로 경로 한 구간이다.
  return _JOB_DETAIL_PATH.format(positionId=formatPositionId(positionId))


class JobDetailClient:
  """API-003 요청을 보낸다. position_id는 실행 시점에 확보한 값을 호출자가 전달한다."""

  def __init__(
    self,
    baseClient: BaseApiClient,
    headers: Mapping[str, str] | None = None,
    numericKeyProvider: NumericKeyProvider | None = None,
  ) -> None:
    self.baseClient = baseClient
    # [미확정] Referer를 포함한 요청 Header의 재현 방식(Referer는 Sample 간 상이). 확정 전에는 임의의
    # 값을 정하지 않고 주입 지점만 둔다.
    self.headers = None if headers is None else dict(headers)
    # [미확정] 숫자 Query Key의 생성 방식. 지정하지 않으면 보내지 않는다.
    self.numericKeyProvider = numericKeyProvider

  def buildQuery(self) -> RequestQuery:
    return buildNumericKeyQuery({}, self.numericKeyProvider)

  def getJobDetail(self, positionId: int | float, query: RequestQuery) -> ApiResult:
    return self.baseClient.get(
      API_ID,
      buildJobDetailPath(positionId),
      params=dict(query.params) or None,
      headers=self.headers,
    )
