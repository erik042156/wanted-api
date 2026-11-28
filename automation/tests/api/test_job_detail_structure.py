"""API-003 공고 상세 조회의 응답·구조 TC.

기대결과는 docs/tc/api-tc.md, 응답 확보 상황별 판정은 AUTOMATION_GUIDE 8.5, 8.7절을 따른다. 모든 TC는
첫 유효 공고의 같은 API-003 응답을 공유하며 판정은 각각 독립적으로 한다. data.job 아래 객체의 누락·타입
오류는 그 객체를 기대결과로 갖는 TC의 Fail이다.
"""

from typing import Any

from clients.job_detail_client import API_ID
from support.response_preconditions import (
  DetailResponse,
  describeNoResponse,
  requireDetailBody,
  requireDetailJob,
  requireDetailResult,
)
from support.result_recorder import Cause, ResultRecorder
from validators.content_type_validator import findContentTypeViolations
from validators.type_validator import JsonType, Violation, findFieldViolations


def fieldsOf(parent: str, jsonType: JsonType | None, *names: str) -> tuple:
  """같은 위치의 같은 타입 필드를 (필드 경로, 타입) 목록으로 만든다. 타입이 None이면 존재만 확인한다."""
  return tuple((f"{parent}.{name}", jsonType) for name in names)


# TC-API-018의 기대결과
JOB_FIELDS = (
  *fieldsOf("data.job", JsonType.NUMBER, "id", "annual_from", "annual_to", "apply_count"),
  *fieldsOf("data.job", JsonType.STRING, "status", "employment_type"),
  *fieldsOf(
    "data.job", JsonType.BOOLEAN,
    "is_bookmark", "is_company_follow", "hidden", "is_private", "is_newbie",
    "is_extension_enabled",
  ),
  *fieldsOf(
    "data.job", JsonType.OBJECT,
    "detail", "company", "address", "reward", "wpoint_reward", "category_tag",
  ),
  *fieldsOf("data.job", JsonType.ARRAY, "attraction_tags", "skill_tags", "title_images"),
  *fieldsOf(
    "data.job", None,
    "due_time", "name", "wanted_pick", "out_link", "employment_note", "visa_information",
  ),
)
# TC-API-019의 기대결과
DETAIL_FIELDS = (
  ("data.job.detail.id", JsonType.NUMBER),
  *fieldsOf(
    "data.job.detail", JsonType.STRING,
    "position", "intro", "main_tasks", "requirements", "preferred_points", "benefits",
    "hire_rounds",
  ),
)
# TC-API-020의 기대결과
STATS_PATH = "data.job.company.application_response_stats"
COMPANY_FIELDS = (
  *fieldsOf("data.job.company", JsonType.NUMBER, "id", "position_count"),
  *fieldsOf("data.job.company", JsonType.STRING, "name", "country_code"),
  *fieldsOf(
    "data.job.company", JsonType.BOOLEAN, "is_managed_company", "has_transfer_consent"
  ),
  *fieldsOf("data.job.company", JsonType.ARRAY, "company_tags", "highlight_tags"),
  ("data.job.company.logo_img", JsonType.OBJECT),
  *fieldsOf("data.job.company.logo_img", JsonType.STRING, "origin", "thumb"),
  (STATS_PATH, JsonType.OBJECT),
  *fieldsOf(
    STATS_PATH, JsonType.NUMBER,
    "id", "avg_rate", "target_count", "remain_count_to_next", "company_id",
  ),
  *fieldsOf(STATS_PATH, JsonType.STRING, "level", "reply_type"),
  ("data.job.company.industry_name", None),
  (f"{STATS_PATH}.avg_day", None),
)
# TC-API-021의 기대결과
GEO_PATH = "data.job.address.geo_location"
ADDRESS_FIELDS = (
  *fieldsOf("data.job.address", JsonType.NUMBER, "id", "company_id"),
  *fieldsOf(
    "data.job.address", JsonType.STRING,
    "country", "country_code", "location", "district", "i18n_country", "i18n_location",
    "i18n_district", "full_location",
  ),
  (GEO_PATH, JsonType.OBJECT),
  (f"{GEO_PATH}.bounds", None),
  *fieldsOf(GEO_PATH, JsonType.OBJECT, "location", "viewport", "n_location"),
  *fieldsOf(f"{GEO_PATH}.location", JsonType.NUMBER, "lat", "lng"),
  *fieldsOf(f"{GEO_PATH}.n_location", JsonType.NUMBER, "lat", "lng"),
  (f"{GEO_PATH}.location_type", JsonType.STRING),
  (f"{GEO_PATH}.n_location.road_address", JsonType.STRING),
  *fieldsOf(f"{GEO_PATH}.viewport", JsonType.OBJECT, "northeast", "southwest"),
  *fieldsOf(f"{GEO_PATH}.viewport.northeast", JsonType.NUMBER, "lat", "lng"),
  *fieldsOf(f"{GEO_PATH}.viewport.southwest", JsonType.NUMBER, "lat", "lng"),
)
# TC-API-022의 기대결과
REWARD_FIELDS = (
  *fieldsOf(
    "data.job.reward", JsonType.NUMBER,
    "id", "wd_id", "reward_recommender", "reward_recommendee",
  ),
  *fieldsOf(
    "data.job.reward", JsonType.STRING,
    "country", "user_country", "reward_recommender_unit", "reward_recommendee_unit",
    "formatted_total", "formatted_recommender", "formatted_recommendee",
  ),
  *fieldsOf(
    "data.job.wpoint_reward", JsonType.NUMBER,
    "wpoint_reward_recommender", "wpoint_reward_recommendee",
  ),
)


def findPathViolations(body: Any, fields: tuple) -> list[Violation]:
  """여러 필드 경로의 위반을 모은다. 같은 상위 위치의 위반은 한 번만 남긴다."""
  return list(
    dict.fromkeys(
      violation
      for fieldPath, jsonType in fields
      for violation in findFieldViolations(body, fieldPath, jsonType).violations
    )
  )


def findJobViolations(
  detail: DetailResponse, resultRecorder: ResultRecorder, fields: tuple
) -> list[Violation]:
  """data.job에 도달할 수 있으면 필드 위반을 모으고, 도달할 수 없으면 Blocked로 끝낸다."""
  __tracebackhide__ = True
  requireDetailJob(detail, resultRecorder)
  return findPathViolations(detail.result.data, fields)


def test_jobDetailResponse(firstTargetDetail, resultRecorder: ResultRecorder):
  """TC-API-016 공고 상세 조회 정상 응답 검증"""
  result = requireDetailResult(firstTargetDetail, resultRecorder)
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
    assert not violations, f"TC-API-016 기대결과 위반: {violations}"


def test_jobDetailTopLevelStructure(firstTargetDetail, resultRecorder: ResultRecorder):
  """TC-API-017 공고 상세 응답 최상위 구조·타입 검증"""
  body = requireDetailBody(firstTargetDetail, resultRecorder)
  violations = list(findFieldViolations(body, "", JsonType.OBJECT).violations)
  if not violations:
    violations = [
      *findFieldViolations(body, "error_code", JsonType.NULL).violations,
      *findFieldViolations(body, "message", JsonType.STRING).violations,
    ]
    dataViolations = findFieldViolations(body, "data", JsonType.OBJECT).violations
    violations.extend(dataViolations)
    if not dataViolations:
      violations.extend(
        findPathViolations(
          body, (("data.application", None), ("data.job", JsonType.OBJECT))
        )
      )
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-017 기대결과 위반: {violations}"


def test_jobDetailJobFields(firstTargetDetail, resultRecorder: ResultRecorder):
  """TC-API-018 data.job 직속 필드 구조·타입 검증"""
  violations = findJobViolations(firstTargetDetail, resultRecorder, JOB_FIELDS)
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-018 기대결과 위반: {violations}"


def test_jobDetailDetailStructure(firstTargetDetail, resultRecorder: ResultRecorder):
  """TC-API-019 data.job.detail 구조·타입 검증"""
  violations = findJobViolations(firstTargetDetail, resultRecorder, DETAIL_FIELDS)
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-019 기대결과 위반: {violations}"


def test_jobDetailCompanyStructure(firstTargetDetail, resultRecorder: ResultRecorder):
  """TC-API-020 data.job.company 구조·타입 검증"""
  violations = findJobViolations(firstTargetDetail, resultRecorder, COMPANY_FIELDS)
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-020 기대결과 위반: {violations}"


def test_jobDetailAddressStructure(firstTargetDetail, resultRecorder: ResultRecorder):
  """TC-API-021 data.job.address 구조·타입 검증"""
  violations = findJobViolations(firstTargetDetail, resultRecorder, ADDRESS_FIELDS)
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-021 기대결과 위반: {violations}"


def test_jobDetailRewardStructure(firstTargetDetail, resultRecorder: ResultRecorder):
  """TC-API-022 data.job 보상 구조·타입 검증"""
  violations = findJobViolations(firstTargetDetail, resultRecorder, REWARD_FIELDS)
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-022 기대결과 위반: {violations}"
