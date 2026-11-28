"""API-002 그룹별 추천 포지션 조회 요청 구성(AUTOMATION_GUIDE 4, 6, 8.6절).

Endpoint는 API-001 Client의 Path를 기준으로 한 곳에서만 만든다. 응답의 판정과 Assertion은 하지 않고
요청 결과 객체를 그대로 반환한다.
"""

from collections.abc import Mapping
from urllib.parse import quote, unquote

from clients.base_client import ApiResult, BaseApiClient
from clients.numeric_query_key import NumericKeyProvider, RequestQuery, buildNumericKeyQuery
from clients.recommended_group_client import RECOMMENDED_GROUP_PATH
from support.masking import registerIdentifierPath

API_ID = "API-002"
# 승인된 TC의 요청 조건. 관찰된 값이며 상한 정책이 아니다.
PAGE_PARAMS = (("offset", 0), ("limit", 100))
# 경로 구간으로 쓰면 다른 경로를 가리키게 되는 값
_UNUSABLE_SEGMENTS = ("", ".", "..")
# 요청 경로의 group_id는 로그와 리포트에 남기지 않는다(AUTOMATION_GUIDE 0.6절 19번).
registerIdentifierPath(f"{RECOMMENDED_GROUP_PATH}/{{}}/")


def isUsableGroupId(value: object) -> bool:
  """group_id로 쓸 수 있는 값인지 확인한다.

  비어 있지 않은 String이며 '.', '..'이 아니고 UTF-8로 인코딩할 수 있어야 한다.
  """
  if not isinstance(value, str) or value in _UNUSABLE_SEGMENTS:
    return False
  try:
    value.encode("utf-8")
  except UnicodeEncodeError:
    # 짝 없는 surrogate는 경로로 인코딩할 수 없다. 값이 담긴 예외는 전달하지 않는다.
    return False
  return True


def buildPositionsPath(groupId: str) -> str:
  """group_id를 경로 한 구간으로 인코딩한 요청 Path를 만든다."""
  if not isUsableGroupId(groupId):
    # 값은 메시지에 넣지 않는다.
    raise ValueError("group_id로 사용할 수 없는 값입니다.")
  return f"{RECOMMENDED_GROUP_PATH}/{quote(groupId, safe='')}/positions"


def readGroupId(requestPath: str) -> str | None:
  """API-002 요청 Path의 group_id 구간을 디코딩해 반환한다. API-002 Path 형식이 아니면 None이다."""
  prefix, suffix = f"{RECOMMENDED_GROUP_PATH}/", "/positions"
  if not (requestPath.startswith(prefix) and requestPath.endswith(suffix)):
    return None
  segment = requestPath[len(prefix):-len(suffix)]
  return None if "/" in segment else unquote(segment)


class RecommendedGroupPositionsClient:
  """API-002 요청을 보낸다. group_id는 실행 시점에 확보한 값을 호출자가 전달한다."""

  def __init__(
    self,
    baseClient: BaseApiClient,
    headers: Mapping[str, str] | None = None,
    numericKeyProvider: NumericKeyProvider | None = None,
  ) -> None:
    self.baseClient = baseClient
    # [미확정] 요청 Header의 재현 방식. 확정 전에는 임의의 값을 정하지 않고 주입 지점만 둔다.
    self.headers = None if headers is None else dict(headers)
    # [미확정] 숫자 Query Key의 생성 방식(밀리초 타임스탬프라는 것은 추정). 지정하지 않으면 보내지 않는다.
    self.numericKeyProvider = numericKeyProvider

  def buildQuery(self) -> RequestQuery:
    return buildNumericKeyQuery(dict(PAGE_PARAMS), self.numericKeyProvider)

  def getRecommendedGroupPositions(self, groupId: str, query: RequestQuery) -> ApiResult:
    return self.baseClient.get(
      API_ID, buildPositionsPath(groupId), params=dict(query.params), headers=self.headers
    )
