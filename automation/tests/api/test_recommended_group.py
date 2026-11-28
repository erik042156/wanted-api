"""API-001 추천 그룹 조회 TC(TC-API-001~003).

기대결과는 docs/tc/api-tc.md, 응답 확보 상황별 판정은 AUTOMATION_GUIDE 8.5절을 따른다. 세 TC는 같은
API-001 응답을 공유하며 판정은 각각 독립적으로 한다.
"""

import logging

from clients.base_client import ApiResult
from clients.recommended_group_client import API_ID
from support.response_preconditions import describeNoResponse, requireNormalJson
from support.result_recorder import Cause, ResultRecorder
from validators.content_type_validator import findContentTypeViolations
from validators.type_validator import JsonType, Violation, findFieldViolations

LOGGER = logging.getLogger(__name__)


def test_recommendedGroupResponse(
  recommendedGroupResult: ApiResult, resultRecorder: ResultRecorder
):
  """TC-API-001 추천 그룹 조회 정상 응답 검증"""
  result = recommendedGroupResult
  if not result.hasResponse:
    # 응답이 없고 원인을 확인하지 못하면 기대결과를 판정하지 않는다(8.3, 8.5절).
    resultRecorder.declareNotJudged(describeNoResponse(API_ID, result), Cause.UNKNOWN)
  violations = []
  if result.statusCode != 200:
    violations.append(Violation("statusCode", "200", str(result.statusCode)))
    # Status Code만으로 인증 만료나 서비스 결함을 단정하지 않는다.
    resultRecorder.setFailureCause(Cause.UNKNOWN)
  violations.extend(findContentTypeViolations(result.headers, "application/json"))
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-001 기대결과 위반: {violations}"


def test_recommendedGroupTopLevelStructure(
  recommendedGroupResult: ApiResult, resultRecorder: ResultRecorder
):
  """TC-API-002 추천 그룹 응답 최상위 구조·타입 검증"""
  requireNormalJson(recommendedGroupResult, resultRecorder, API_ID, Cause.UNKNOWN)
  body = recommendedGroupResult.data
  violations = list(findFieldViolations(body, "", JsonType.OBJECT).violations)
  if not violations:
    violations = [
      *findFieldViolations(body, "error_code", JsonType.NULL).violations,
      *findFieldViolations(body, "message", JsonType.STRING).violations,
      # data는 존재만 확인한다(타입은 TC-API-003의 기대결과다).
      *findFieldViolations(body, "data").violations,
    ]
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-002 기대결과 위반: {violations}"


def test_recommendedGroupFieldStructure(
  recommendedGroupResult: ApiResult, resultRecorder: ResultRecorder
):
  """TC-API-003 추천 그룹 필드 구조·타입 검증"""
  requireNormalJson(recommendedGroupResult, resultRecorder, API_ID, Cause.UNKNOWN)
  body = recommendedGroupResult.data
  if findFieldViolations(body, "", JsonType.OBJECT).violations:
    # 최상위 구조 위반은 TC-API-002가 판정하며 data 하위에 도달할 수 없다.
    reason = "API-001 응답 최상위가 Object가 아니어서 data를 확인할 수 없음"
    LOGGER.warning("Blocked %s", reason)
    resultRecorder.blocked(reason, Cause.UNKNOWN)
  violations = list(findFieldViolations(body, "data", JsonType.OBJECT).violations)
  if not violations:
    violations = [
      violation
      for fieldPath in ("data.id", "data.title", "data.description")
      for violation in findFieldViolations(body, fieldPath, JsonType.STRING).violations
    ]
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-003 기대결과 위반: {violations}"
