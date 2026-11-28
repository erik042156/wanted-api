"""API 연계 TC(TC-API-030).

기대결과는 docs/tc/api-tc.md, 응답 확보 상황별 판정은 AUTOMATION_GUIDE 8.5, 8.6, 8.8절을 따른다.
API-002 응답은 다른 TC와 공유한다. 서버가 반환한 데이터의 그룹 귀속은 검증하지 않는다(응답에 그룹 ID가
없음).
"""

from typing import Any

from clients.recommended_group_positions_client import API_ID, readGroupId
from support.response_preconditions import (
  describeNoResponse,
  requireNormalJson,
  requirePrerequisiteValue,
)
from support.result_recorder import Cause, ResultRecorder
from validators.type_validator import JsonType, Violation, findFieldViolations


def findLinkedBodyViolations(body: Any) -> list[Violation]:
  """TC-API-030의 본문 항목. 최상위가 Object가 아니면 그 위반만 남긴다(8.8절)."""
  violations = list(findFieldViolations(body, "", JsonType.OBJECT).violations)
  if violations:
    return violations
  return [
    *findFieldViolations(body, "error_code", JsonType.NULL).violations,
    *findFieldViolations(body, "data", JsonType.ARRAY).violations,
  ]


def test_recommendedGroupIdLinkage(positionsResponse, resultRecorder: ResultRecorder):
  """TC-API-030 추천 그룹 ID 연계 조회 유스케이스 검증"""
  groupId = requirePrerequisiteValue(positionsResponse.groupId, resultRecorder)
  result = positionsResponse.result
  if not result.hasResponse:
    # Status Code를 기대결과로 갖는 TC이므로 응답이 없고 원인을 확인하지 못하면 판정하지 않는다(8.5절).
    resultRecorder.declareNotJudged(describeNoResponse(API_ID, result), Cause.UNKNOWN)
  violations = []
  if readGroupId(result.requestPath) != groupId:
    violations.append(Violation("요청 경로의 group_id", "API-001 data.id와 일치", "불일치"))
  if result.statusCode != 200:
    violations.append(Violation("statusCode", "200", str(result.statusCode)))
    # Status Code만으로 인증 만료나 서비스 결함을 단정하지 않는다.
    resultRecorder.setFailureCause(Cause.UNKNOWN)
  else:
    # JSON을 해석할 수 없으면 본문 항목을 판정할 수 없어 Blocked다(8.8절).
    requireNormalJson(result, resultRecorder, API_ID, Cause.UNKNOWN)
    violations.extend(findLinkedBodyViolations(result.data))
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-030 기대결과 위반: {violations}"
