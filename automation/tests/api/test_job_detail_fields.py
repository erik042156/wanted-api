"""API-003 공고 상세 조회의 ID 정합성·허용 타입·태그·이미지 TC.

기대결과는 docs/tc/api-tc.md, 응답 확보 상황과 구조 오류의 판정은 AUTOMATION_GUIDE 8.1, 8.5, 8.7절을
따른다. 모든 TC는 첫 유효 공고의 같은 API-003 응답을 공유하며 판정은 각각 독립적으로 한다. data.job에
도달할 수 없으면 Blocked이고, data.job 아래의 누락·타입 오류는 그 TC의 Fail이다.
"""

from typing import Any

from support.response_preconditions import DetailResponse, requireDetailJob
from support.result_recorder import ResultRecorder
from validators.consistency_validator import findNumberConsistencyViolations
from validators.type_validator import JsonType, Violation, findFieldViolations

CATEGORY_TAG_PATH = "data.job.category_tag"
CHILD_TAGS_PATH = f"{CATEGORY_TAG_PATH}.child_tags"
# TC-API-035의 기대결과: (필드 경로, 타입)
CATEGORY_TAG_FIELDS = (
  (f"{CATEGORY_TAG_PATH}.parent_tag", JsonType.OBJECT),
  (f"{CATEGORY_TAG_PATH}.parent_tag.id", JsonType.NUMBER),
  (f"{CATEGORY_TAG_PATH}.parent_tag.text", JsonType.STRING),
  (CHILD_TAGS_PATH, JsonType.ARRAY),
  (f"{CHILD_TAGS_PATH}[].id", JsonType.NUMBER),
  (f"{CHILD_TAGS_PATH}[].text", JsonType.STRING),
)
# TC-API-036의 기대결과
ATTRACTION_TAG_FIELDS = (
  ("data.job.attraction_tags", JsonType.ARRAY),
  ("data.job.attraction_tags[].tag_type_id", JsonType.NUMBER),
  ("data.job.attraction_tags[].tag_category_id", JsonType.NUMBER),
  ("data.job.attraction_tags[].title", JsonType.STRING),
  ("data.job.attraction_tags[].kind_title", JsonType.STRING),
)
# TC-API-037의 기대결과
TITLE_IMAGE_FIELDS = (
  ("data.job.title_images", JsonType.ARRAY),
  ("data.job.title_images[]", JsonType.STRING),
)


def requireJobBody(detail: DetailResponse, resultRecorder: ResultRecorder) -> Any:
  """data.job 도달을 확인하고 응답 본문을 반환한다. 위반 위치를 전체 경로로 남기기 위한 것이다."""
  __tracebackhide__ = True
  requireDetailJob(detail, resultRecorder)
  return detail.result.data


def findPathViolations(body: Any, *fields: tuple) -> list[Violation]:
  """여러 필드 경로의 위반을 모은다. 같은 상위 위치의 위반은 한 번만 남긴다."""
  return list(
    dict.fromkeys(
      violation
      for fieldPath, allowedTypes in fields
      for violation in findFieldViolations(body, fieldPath, allowedTypes).violations
    )
  )


def test_jobDetailIdConsistency(firstTargetDetail, resultRecorder: ResultRecorder):
  """TC-API-023 응답 내부 공고 ID 정합성 검증"""
  body = requireJobBody(firstTargetDetail, resultRecorder)
  violations = findNumberConsistencyViolations(body, "data.job.id", ("data.job.reward.wd_id",))
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-023 기대결과 위반: {violations}"


def test_jobDetailCompanyIdConsistency(firstTargetDetail, resultRecorder: ResultRecorder):
  """TC-API-024 응답 내부 회사 ID 정합성 검증"""
  body = requireJobBody(firstTargetDetail, resultRecorder)
  violations = findNumberConsistencyViolations(
    body,
    "data.job.company.id",
    (
      "data.job.address.company_id",
      "data.job.company.application_response_stats.company_id",
    ),
  )
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-024 기대결과 위반: {violations}"


def test_jobDetailApplyTypeType(firstTargetDetail, resultRecorder: ResultRecorder):
  """TC-API-025 additional_apply_type 필드 허용 타입 검증"""
  body = requireJobBody(firstTargetDetail, resultRecorder)
  violations = findPathViolations(
    body, ("data.job.additional_apply_type", (JsonType.ARRAY, JsonType.NULL))
  )
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-025 기대결과 위반: {violations}"


def test_jobDetailPreferredLanguagesType(firstTargetDetail, resultRecorder: ResultRecorder):
  """TC-API-027 preferred_languages 필드 허용 타입 검증"""
  body = requireJobBody(firstTargetDetail, resultRecorder)
  violations = findPathViolations(
    body, ("data.job.preferred_languages", (JsonType.ARRAY, JsonType.NULL))
  )
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-027 기대결과 위반: {violations}"


def test_jobDetailCategoryTagStructure(firstTargetDetail, resultRecorder: ResultRecorder):
  """TC-API-035 data.job 직군 태그 구조·타입 검증"""
  body = requireJobBody(firstTargetDetail, resultRecorder)
  violations = findPathViolations(body, *CATEGORY_TAG_FIELDS)
  if findFieldViolations(body, f"{CHILD_TAGS_PATH}[]").emptyArrayPaths:
    # 빈 Array면 요소 항목만 N/A로 기록한다. 나머지 항목은 계속 판정한다.
    resultRecorder.unverified(f"{CHILD_TAGS_PATH}[]의 id, text", "N/A(child_tags가 빈 Array)")
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-035 기대결과 위반: {violations}"


def test_jobDetailAttractionTagElements(firstTargetDetail, resultRecorder: ResultRecorder):
  """TC-API-036 data.job 매력 태그 요소 타입 검증"""
  body = requireJobBody(firstTargetDetail, resultRecorder)
  violations = findPathViolations(body, *ATTRACTION_TAG_FIELDS)
  # 조건부(8.1절): 존재·타입 위반이 없고 요소가 없을 때만 N/A다.
  if not violations and not body["data"]["job"]["attraction_tags"]:
    resultRecorder.notApplicable("API-003 data.job.attraction_tags가 빈 Array")
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-036 기대결과 위반: {violations}"


def test_jobDetailTitleImageElements(firstTargetDetail, resultRecorder: ResultRecorder):
  """TC-API-037 data.job 대표 이미지 요소 타입 검증"""
  body = requireJobBody(firstTargetDetail, resultRecorder)
  violations = findPathViolations(body, *TITLE_IMAGE_FIELDS)
  # 조건부(8.1절): 존재·타입 위반이 없고 요소가 없을 때만 N/A다.
  if not violations and not body["data"]["job"]["title_images"]:
    resultRecorder.notApplicable("API-003 data.job.title_images가 빈 Array")
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-037 기대결과 위반: {violations}"
