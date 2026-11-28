"""API-002 그룹별 추천 포지션 조회 TC.

기대결과는 docs/tc/api-tc.md, 응답 확보 상황별 판정은 AUTOMATION_GUIDE 8.5, 8.6절을 따른다. 모든 TC는
같은 API-002 응답을 공유하며 판정은 각각 독립적으로 한다.
"""

import logging
import re
from collections.abc import Callable
from typing import Any

import pytest

from clients.base_client import ApiResult
from clients.recommended_group_positions_client import API_ID
from support.response_preconditions import (
  describeNoResponse,
  requireNormalJson,
  requirePrerequisiteValue,
)
from support.result_recorder import Cause, ResultRecorder
from validators.content_type_validator import findContentTypeViolations
from validators.count_validator import findCountMismatch
from validators.type_validator import (
  MISSING,
  DataState,
  JsonType,
  Violation,
  describeValue,
  findFieldViolations,
  getDataState,
  getJsonType,
  readField,
)
from validators.uniqueness_validator import findDuplicateViolations

LOGGER = logging.getLogger(__name__)

# TC-API-009의 기대결과: (필드 경로, 타입). 타입이 None이면 존재만 확인한다.
POSITION_FIELDS = (
  ("data[]", JsonType.OBJECT),
  ("data[].id", JsonType.NUMBER),
  ("data[].category_parent_id", JsonType.NUMBER),
  ("data[].status", JsonType.STRING),
  ("data[].position", JsonType.STRING),
  ("data[].employment_type", JsonType.STRING),
  ("data[].is_bookmark", JsonType.BOOLEAN),
  ("data[].title_img", JsonType.OBJECT),
  ("data[].title_img.origin", JsonType.STRING),
  ("data[].title_img.thumb", JsonType.STRING),
  ("data[].address", JsonType.OBJECT),
  ("data[].address.location", JsonType.STRING),
  ("data[].address.district", JsonType.STRING),
  ("data[].reward", JsonType.OBJECT),
  ("data[].reward.formatted_total", JsonType.STRING),
  ("data[].career", JsonType.OBJECT),
  ("data[].career.annual_from", JsonType.NUMBER),
  ("data[].career.annual_to", JsonType.NUMBER),
  ("data[].company", JsonType.OBJECT),
  ("data[].company.id", JsonType.NUMBER),
  ("data[].company.name", JsonType.STRING),
  ("data[].ai_score_id", None),
)
# TC-API-013의 기대결과: score가 Object인 요소의 하위 필드
SCORE_FIELDS = (
  ("data[].score.apply_score", JsonType.NUMBER),
  ("data[].score.pass_score", JsonType.NUMBER),
  ("data[].score.sorting_score", JsonType.NUMBER),
  ("data[].score.model_version", JsonType.STRING),
)


def requirePositionsResult(positionsResponse, resultRecorder: ResultRecorder) -> ApiResult:
  """선행 조건(group_id 확보)을 확인하고 API-002 요청 결과를 반환한다."""
  __tracebackhide__ = True
  requirePrerequisiteValue(positionsResponse.groupId, resultRecorder)
  return positionsResponse.result


def requirePositionsBody(positionsResponse, resultRecorder: ResultRecorder) -> Any:
  """정상 JSON 응답이 필요한 TC의 선행 조건. API-002 응답 본문을 반환한다."""
  __tracebackhide__ = True
  result = requirePositionsResult(positionsResponse, resultRecorder)
  # API-002는 검증 대상이므로 원인은 확인하지 못한 '미확인'이다.
  requireNormalJson(result, resultRecorder, API_ID, Cause.UNKNOWN)
  return result.data


def blockForStructure(resultRecorder: ResultRecorder, reason: str):
  """다른 TC가 판정하는 구조 위반 때문에 대상에 도달할 수 없으면 Blocked로 끝낸다."""
  __tracebackhide__ = True
  LOGGER.warning("Blocked %s", reason)
  resultRecorder.blocked(reason, Cause.UNKNOWN)


def requireTopLevelObject(body: Any, resultRecorder: ResultRecorder) -> None:
  __tracebackhide__ = True
  if findFieldViolations(body, "", JsonType.OBJECT).violations:
    # 최상위 구조 위반은 TC-API-008이 판정한다.
    blockForStructure(resultRecorder, "API-002 응답 최상위가 Object가 아니어서 확인할 수 없음")


def requireDataType(body: Any, resultRecorder: ResultRecorder) -> None:
  __tracebackhide__ = True
  if findFieldViolations(body, "data", JsonType.ARRAY).violations:
    # data 타입 위반은 TC-API-008이 판정한다.
    blockForStructure(resultRecorder, "API-002 data가 Array가 아니어서 목록을 확인할 수 없음")


def requireDataArray(positionsResponse, resultRecorder: ResultRecorder) -> Any:
  """data Array가 필요한 TC의 선행 조건. API-002 응답 본문을 반환한다."""
  __tracebackhide__ = True
  body = requirePositionsBody(positionsResponse, resultRecorder)
  requireTopLevelObject(body, resultRecorder)
  requireDataType(body, resultRecorder)
  return body


def requireListElements(positionsResponse, resultRecorder: ResultRecorder) -> Any:
  """data 요소가 1건 이상 필요한 TC의 선행 조건. 정상 응답의 data가 빈 Array면 N/A다."""
  __tracebackhide__ = True
  body = requireDataArray(positionsResponse, resultRecorder)
  if not body["data"]:
    resultRecorder.notApplicable("API-002 data가 빈 Array")
  return body


def findPathViolations(body: Any, *fields: tuple) -> list[Violation]:
  """여러 필드 경로의 위반을 모은다. 같은 상위 위치의 위반은 한 번만 남긴다."""
  return list(
    dict.fromkeys(
      violation
      for fieldPath, allowedTypes in fields
      for violation in findFieldViolations(body, fieldPath, allowedTypes).violations
    )
  )


def findLeafViolations(body: Any, *fields: tuple) -> list[Violation]:
  """각 경로의 마지막 위치에서 발생한 위반만 모은다.

  상위 위치(요소, 상위 필드)의 위반은 그 위치를 확인하는 경로나 다른 TC가 담당한다.
  """
  violations = []
  for fieldPath, allowedTypes in fields:
    pattern = re.escape(fieldPath).replace(re.escape("[]"), r"\[[0-9]+\]")
    violations.extend(
      violation
      for violation in findFieldViolations(body, fieldPath, allowedTypes).violations
      if re.fullmatch(pattern, violation.path)
    )
  return violations


def requireConditionalTarget(
  body: Any,
  violations: list[Violation],
  hasTarget: Callable[[dict], bool],
  resultRecorder: ResultRecorder,
  notApplicableReason: str,
) -> None:
  """조건부 TC(8.1, 8.6절)에서 확인 가능한 위반이 없을 때의 Blocked·N/A를 먼저 결정한다.

  위반이 있으면 아무것도 하지 않으며, 호출자의 Assertion이 Fail로 판정한다.
  """
  __tracebackhide__ = True
  if violations:
    return
  if findFieldViolations(body, "data[]", JsonType.OBJECT).violations:
    # 요소 타입 위반은 TC-API-009가 판정한다. Pass나 N/A로 하지 않는다.
    blockForStructure(resultRecorder, "API-002 data에 Object가 아닌 요소가 있어 확인할 수 없음")
  if not any(hasTarget(item) for item in body["data"]):
    resultRecorder.notApplicable(notApplicableReason)


def describePageRecord(body: Any) -> list[tuple[str, int | float | str]]:
  """TC-API-011의 기록 항목(8.6절). 숫자와 타입·상태만 담고 응답의 문자열(URL 포함)은 담지 않는다."""
  if getJsonType(body) is not JsonType.OBJECT:
    state = f"확인 불가(최상위: {describeValue(body)})"
    return [(name, state) for name in ("dataLength", "total", "linksTotal", "linksNextState")]

  def describeNumber(value: Any) -> int | float | str:
    return value if getJsonType(value) is JsonType.NUMBER else describeValue(value)

  data = readField(body, "data")
  dataLength = (
    len(data) if getJsonType(data) is JsonType.ARRAY else f"확인 불가(data: {describeValue(data)})"
  )
  links = readField(body, "links")
  if getJsonType(links) is not JsonType.OBJECT:
    linksTotal = linksNext = f"확인 불가(links: {describeValue(links)})"
  else:
    linksTotal = describeNumber(readField(links, "total"))
    nextValue = readField(links, "next")
    if getDataState(nextValue) in (DataState.MISSING, DataState.NULL):
      linksNext = describeValue(nextValue)
    else:
      kind = describeValue(nextValue)
      linksNext = f"값 있음({kind})"
  return [
    ("dataLength", dataLength),
    ("total", describeNumber(readField(body, "total"))),
    ("linksTotal", linksTotal),
    ("linksNextState", linksNext),
  ]


def test_recommendedGroupPositionsResponse(positionsResponse, resultRecorder: ResultRecorder):
  """TC-API-007 관찰 요청 조건(offset=0, limit=100) 정상 응답 검증"""
  result = requirePositionsResult(positionsResponse, resultRecorder)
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
    assert not violations, f"TC-API-007 기대결과 위반: {violations}"


def test_recommendedGroupPositionsTopLevelStructure(
  positionsResponse, resultRecorder: ResultRecorder
):
  """TC-API-008 추천 포지션 응답 최상위 구조·타입 검증"""
  body = requirePositionsBody(positionsResponse, resultRecorder)
  violations = list(findFieldViolations(body, "", JsonType.OBJECT).violations)
  if not violations:
    violations = [
      *findFieldViolations(body, "error_code", JsonType.NULL).violations,
      *findFieldViolations(body, "message", JsonType.STRING).violations,
      *findFieldViolations(body, "data", JsonType.ARRAY).violations,
      *findFieldViolations(body, "total", JsonType.NUMBER).violations,
    ]
    linksViolations = findFieldViolations(body, "links", JsonType.OBJECT).violations
    violations.extend(linksViolations)
    if not linksViolations:
      # prev와 next는 존재만 확인한다.
      violations.extend(
        violation
        for fieldPath, allowedType in (
          ("links.prev", None), ("links.next", None), ("links.total", JsonType.NUMBER)
        )
        for violation in findFieldViolations(body, fieldPath, allowedType).violations
      )
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-008 기대결과 위반: {violations}"


def test_recommendedGroupPositionsElementStructure(
  positionsResponse, resultRecorder: ResultRecorder
):
  """TC-API-009 추천 포지션 목록 요소 구조·타입 검증"""
  body = requireListElements(positionsResponse, resultRecorder)
  violations = findPathViolations(body, *POSITION_FIELDS)
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-009 기대결과 위반: {violations}"


def test_recommendedGroupPositionsIdUniqueness(
  positionsResponse, resultRecorder: ResultRecorder
):
  """TC-API-010 동일 응답 내 공고 ID 중복 유일성 검증"""
  body = requireListElements(positionsResponse, resultRecorder)
  violations = [
    *findPathViolations(body, ("data[].id", JsonType.NUMBER)),
    *findDuplicateViolations(body["data"], "data", "id"),
  ]
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-010 기대결과 위반: {violations}"


def test_recommendedGroupPositionsSinglePageCount(
  positionsResponse, resultRecorder: ResultRecorder, request: pytest.FixtureRequest
):
  """TC-API-011 단일 페이지 목록 길이와 전체 건수 정합성 검증"""
  body = requirePositionsBody(positionsResponse, resultRecorder)
  # Blocked·N/A·Fail로 끝나도 남도록 판정 전에 기록한다. 리포트에 쓰기 전에 공통 마스킹을 거친다.
  # record_property fixture는 현재 JUnit 형식에서 경고를 내므로 같은 속성 목록에 직접 더한다.
  request.node.user_properties.extend(describePageRecord(body))
  requireTopLevelObject(body, resultRecorder)
  requireDataType(body, resultRecorder)
  # 판정 순서(8.6절): next 필드 존재 → next 값 → total 타입과 길이
  violations = list(findFieldViolations(body, "links.next").violations)
  if not violations and readField(body["links"], "next") not in (None, MISSING):
    resultRecorder.notApplicable("API-002 links.next에 값이 있어 단일 페이지가 아님")
  # next 필드가 없어 이미 Fail이어도 total의 위반을 함께 모은다.
  totalViolations = findFieldViolations(body, "total", JsonType.NUMBER).violations
  if not totalViolations:
    totalViolations = findCountMismatch("total", body["total"], len(body["data"]), "data 길이")
  violations.extend(totalViolations)
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-011 기대결과 위반: {violations}"


def test_recommendedGroupPositionsScoreType(
  positionsResponse, resultRecorder: ResultRecorder
):
  """TC-API-012 score 필드 허용 타입 검증"""
  body = requireListElements(positionsResponse, resultRecorder)
  violations = findPathViolations(body, ("data[].score", (JsonType.OBJECT, JsonType.NULL)))
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-012 기대결과 위반: {violations}"


def test_recommendedGroupPositionsScoreStructure(
  positionsResponse, resultRecorder: ResultRecorder
):
  """TC-API-013 score Object 하위 필드 구조·타입 검증"""
  body = requireListElements(positionsResponse, resultRecorder)
  violations = findLeafViolations(
    body, ("data[].score", (JsonType.OBJECT, JsonType.NULL)), *SCORE_FIELDS
  )
  requireConditionalTarget(
    body,
    violations,
    lambda item: getJsonType(item["score"]) is JsonType.OBJECT,
    resultRecorder,
    "API-002의 모든 data[].score가 null",
  )
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-013 기대결과 위반: {violations}"


def test_recommendedGroupPositionsApplyTypeType(
  positionsResponse, resultRecorder: ResultRecorder
):
  """TC-API-014 additional_apply_type 필드 허용 타입 검증"""
  body = requireListElements(positionsResponse, resultRecorder)
  violations = findPathViolations(
    body, ("data[].additional_apply_type", (JsonType.ARRAY, JsonType.NULL))
  )
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-014 기대결과 위반: {violations}"


def test_recommendedGroupPositionsApplyTypeElements(
  positionsResponse, resultRecorder: ResultRecorder
):
  """TC-API-015 additional_apply_type 배열 요소 타입 검증"""
  body = requireListElements(positionsResponse, resultRecorder)
  violations = findLeafViolations(
    body,
    ("data[].additional_apply_type", (JsonType.ARRAY, JsonType.NULL)),
    ("data[].additional_apply_type[]", JsonType.STRING),
  )
  requireConditionalTarget(
    body,
    violations,
    # 위반과 비Object 요소가 없으면 값은 Array 또는 null이다. 요소가 있는 Array만 대상이다.
    lambda item: bool(item["additional_apply_type"]),
    resultRecorder,
    "API-002의 모든 data[].additional_apply_type이 null 또는 빈 Array",
  )
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-015 기대결과 위반: {violations}"


def test_recommendedGroupPositionsTotalConsistency(
  positionsResponse, resultRecorder: ResultRecorder
):
  """TC-API-034 links.total과 total 정합성 검증"""
  body = requirePositionsBody(positionsResponse, resultRecorder)
  requireTopLevelObject(body, resultRecorder)
  violations = [
    violation
    for fieldPath in ("total", "links.total")
    for violation in findFieldViolations(body, fieldPath, JsonType.NUMBER).violations
  ]
  if not violations:
    violations = list(
      findCountMismatch("links.total", body["links"]["total"], body["total"], "total")
    )
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-034 기대결과 위반: {violations}"
