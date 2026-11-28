"""API-001 추천 그룹 조회 요청 구성(AUTOMATION_GUIDE 4, 6절).

Endpoint는 이 파일에만 둔다. 응답의 판정과 Assertion은 하지 않고 요청 결과 객체를 그대로 반환한다.
"""

from collections.abc import Mapping

from clients.base_client import ApiResult, BaseApiClient

API_ID = "API-001"
RECOMMENDED_GROUP_PATH = "/api/chaos/recruit/v1/positions/recommended-group"


class RecommendedGroupClient:
  """API-001 요청을 보낸다. 선행 값과 Query Parameter는 없다."""

  def __init__(
    self, baseClient: BaseApiClient, headers: Mapping[str, str] | None = None
  ) -> None:
    self.baseClient = baseClient
    # [미확정] 요청 Header의 재현 방식. 확정 전에는 임의의 값을 정하지 않고 주입 지점만 둔다.
    self.headers = None if headers is None else dict(headers)

  def getRecommendedGroup(self) -> ApiResult:
    return self.baseClient.get(API_ID, RECOMMENDED_GROUP_PATH, headers=self.headers)
