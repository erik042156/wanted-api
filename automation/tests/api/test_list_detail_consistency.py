"""목록·상세 정합성 TC(TC-API-031~033, 038~040).

기대결과는 docs/tc/api-tc.md, 판정은 AUTOMATION_GUIDE 8.1, 8.4, 8.5, 8.7, 8.8, 11.2절을 따른다. 비교
대상의 상세 응답은 다른 TC와 공유하며, 값이 달라도 다시 조회하지 않는다. 대상별 사유와 기록에는 ID와
응답의 값을 넣지 않고 대상은 순번으로 구분한다.
"""

import logging
from collections.abc import Callable
from typing import Any

import pytest

from clients.base_client import JsonParseStatus
from clients.job_detail_client import API_ID
from support.response_preconditions import (
  DETAIL_JOB_PATH,
  describeNoResponse,
  findNormalJsonProblem,
  findResponseObject,
  requirePrerequisiteValue,
)
from support.result_recorder import Cause, QaResult, ResultRecorder
from support.target_aggregation import (
  TargetOutcome,
  describeComparisonRecords,
  summarizeTargets,
)
from support.target_selection import CompareDetails, CompareTarget, TargetDetail
from validators.consistency_validator import (
  findListDetailViolations,
  findListViolations,
  isMismatch,
)
from validators.type_validator import JsonType, Violation, findFieldViolations

LOGGER = logging.getLogger(__name__)

JOB_ID_PATH = f"{DETAIL_JOB_PATH}.id"
# 기대결과의 비교 항목: (목록 요소의 필드 경로, 상세 응답의 필드 경로, 타입)
COMPANY_FIELDS = (
  ("company.id", f"{DETAIL_JOB_PATH}.company.id", JsonType.NUMBER),
  ("company.name", f"{DETAIL_JOB_PATH}.company.name", JsonType.STRING),
)
ADDRESS_FIELDS = (
  ("address.location", f"{DETAIL_JOB_PATH}.address.location", JsonType.STRING),
  ("address.district", f"{DETAIL_JOB_PATH}.address.district", JsonType.STRING),
)
POSITION_NAME_FIELDS = (("position", f"{DETAIL_JOB_PATH}.detail.position", JsonType.STRING),)
CAREER_FIELDS = (
  ("career.annual_from", f"{DETAIL_JOB_PATH}.annual_from", JsonType.NUMBER),
  ("career.annual_to", f"{DETAIL_JOB_PATH}.annual_to", JsonType.NUMBER),
)
EMPLOYMENT_FIELDS = (
  ("employment_type", f"{DETAIL_JOB_PATH}.employment_type", JsonType.STRING),
)
# 값 불일치의 결함 여부 기록(8.4절). 목록과 상세는 서로 다른 시점의 요청이다.
DEFECT_STATUS = "미확정: 목록·상세 값 불일치(호출 시점 차이 가능성), 결함 여부 별도 확인 필요"

TargetJudge = Callable[[CompareTarget, TargetDetail], TargetOutcome]


def judgeJobIdTarget(target: CompareTarget, detail: TargetDetail) -> TargetOutcome:
  """TC-API-031의 대상 1건을 판정한다(8.5, 8.8절). Content-Type은 판정하지 않는다."""
  result = detail.result
  if not result.hasResponse:
    # Status Code를 기대결과로 갖는 TC이므로 응답이 없으면 대상 미판정이다.
    return TargetOutcome(detail.order, None, describeNoResponse(API_ID, result))
  if result.statusCode != 200:
    violation = Violation("statusCode", "200", str(result.statusCode))
    return TargetOutcome(detail.order, QaResult.FAIL, violations=(violation,))
  if result.parseStatus is not JsonParseStatus.PARSED:
    return TargetOutcome(detail.order, QaResult.BLOCKED, findNormalJsonProblem(API_ID, result))
  # 상위 구조(최상위, data, data.job)가 Object가 아닌 것도 이 대상의 위반이다.
  violations = findFieldViolations(result.data, JOB_ID_PATH, JsonType.NUMBER).violations
  if not violations and result.data["data"]["job"]["id"] != target.positionId:
    violations = (Violation(JOB_ID_PATH, "요청 position_id와 일치", "불일치"),)
  if violations:
    return TargetOutcome(detail.order, QaResult.FAIL, violations=violations)
  return TargetOutcome(detail.order, QaResult.PASS)


def judgeFieldsTarget(
  items: list, fields: tuple, target: CompareTarget, detail: TargetDetail
) -> TargetOutcome:
  """목록 요소와 상세 응답을 비교하는 TC의 대상 1건을 판정한다(8.5, 8.8절)."""
  listItem, listPath = items[target.index], f"data[{target.index}]"
  reached = findResponseObject(API_ID, detail.result, DETAIL_JOB_PATH)
  if not reached.isReached:
    # 목록 요소의 비교 필드 위반은 상세 응답을 확보하지 못해도 대상 Fail이다(8.8절).
    violations = findListViolations(listItem, listPath, fields)
    if violations:
      return TargetOutcome(detail.order, QaResult.FAIL, violations=violations)
    # 8.5절 표에 없는 요청 실패는 대상 미판정, 그 밖의 도달 불가는 대상 Blocked다.
    qaResult = None if reached.isUnlistedFailure else QaResult.BLOCKED
    return TargetOutcome(detail.order, qaResult, reached.problem)
  violations = findListDetailViolations(listItem, listPath, detail.result.data, fields)
  if violations:
    return TargetOutcome(detail.order, QaResult.FAIL, violations=violations)
  return TargetOutcome(detail.order, QaResult.PASS)


def requireComparedTargets(
  compareDetails: CompareDetails,
  judgeTarget: TargetJudge,
  resultRecorder: ResultRecorder,
  request: pytest.FixtureRequest,
) -> list[Violation]:
  """대상별 판정을 기록·집계하고, TC가 Pass 또는 Fail로 판정될 때의 위반 내역을 반환한다.

  N/A, Blocked, 미판정이면 여기에서 테스트가 끝난다(8.7, 11.2절).
  """
  __tracebackhide__ = True
  requirePrerequisiteValue(compareDetails.positions, resultRecorder)
  selection = compareDetails.selection
  summary = summarizeTargets(
    [
      judgeTarget(target, detail)
      for target, detail in zip(selection.targets, compareDetails.details, strict=True)
    ]
  )
  violations = summary.findViolations()
  # Blocked·N/A·Fail·미판정으로 끝나도 남도록 TC 판정 전에 기록한다.
  request.node.user_properties.extend(describeComparisonRecords(selection, summary))
  if any(isMismatch(violation) for violation in violations):
    request.node.user_properties.append(("defectStatus", DEFECT_STATUS))
  if selection.listLength == 0:
    resultRecorder.notApplicable("API-002 data가 빈 Array")
  if not selection.targets:
    reason = selection.describeNoTarget()
    LOGGER.warning("Blocked %s", reason)
    resultRecorder.blocked(reason, Cause.PREREQUISITE)
  aggregated = summary.aggregatedResult
  if aggregated is None:
    resultRecorder.declareNotJudged(summary.describeResult(None), Cause.UNKNOWN)
  if aggregated is QaResult.BLOCKED:
    reason = summary.describeResult(QaResult.BLOCKED)
    LOGGER.warning("Blocked %s", reason)
    resultRecorder.blocked(reason, Cause.UNKNOWN)
  if any(violation.path.endswith(" statusCode") for violation in violations):
    # Status Code만으로 인증 만료나 서비스 결함을 단정하지 않는다.
    resultRecorder.setFailureCause(Cause.UNKNOWN)
  return violations


def requireFieldComparison(
  compareDetails: CompareDetails,
  fields: tuple,
  resultRecorder: ResultRecorder,
  request: pytest.FixtureRequest,
) -> list[Violation]:
  __tracebackhide__ = True
  items = compareDetails.positions.value

  def judgeTarget(target: CompareTarget, detail: TargetDetail) -> TargetOutcome:
    return judgeFieldsTarget(items, fields, target, detail)

  return requireComparedTargets(compareDetails, judgeTarget, resultRecorder, request)


def test_listDetailJobId(
  compareDetails: CompareDetails,
  resultRecorder: ResultRecorder,
  request: pytest.FixtureRequest,
):
  """TC-API-031 목록·상세 공고 ID 연계 정합성 검증"""
  violations = requireComparedTargets(compareDetails, judgeJobIdTarget, resultRecorder, request)
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-031 기대결과 위반: {violations}"


def test_listDetailCompany(
  compareDetails: CompareDetails,
  resultRecorder: ResultRecorder,
  request: pytest.FixtureRequest,
):
  """TC-API-032 목록·상세 회사 식별 정합성 검증"""
  violations = requireFieldComparison(compareDetails, COMPANY_FIELDS, resultRecorder, request)
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-032 기대결과 위반: {violations}"


def test_listDetailAddress(
  compareDetails: CompareDetails,
  resultRecorder: ResultRecorder,
  request: pytest.FixtureRequest,
):
  """TC-API-033 목록·상세 근무지 정합성 검증"""
  violations = requireFieldComparison(compareDetails, ADDRESS_FIELDS, resultRecorder, request)
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-033 기대결과 위반: {violations}"


def test_listDetailPositionName(
  compareDetails: CompareDetails,
  resultRecorder: ResultRecorder,
  request: pytest.FixtureRequest,
):
  """TC-API-038 목록·상세 공고명 정합성 검증"""
  violations = requireFieldComparison(
    compareDetails, POSITION_NAME_FIELDS, resultRecorder, request
  )
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-038 기대결과 위반: {violations}"


def test_listDetailCareer(
  compareDetails: CompareDetails,
  resultRecorder: ResultRecorder,
  request: pytest.FixtureRequest,
):
  """TC-API-039 목록·상세 경력 정합성 검증"""
  violations = requireFieldComparison(compareDetails, CAREER_FIELDS, resultRecorder, request)
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-039 기대결과 위반: {violations}"


def test_listDetailEmploymentType(
  compareDetails: CompareDetails,
  resultRecorder: ResultRecorder,
  request: pytest.FixtureRequest,
):
  """TC-API-040 목록·상세 고용 형태 정합성 검증"""
  violations = requireFieldComparison(compareDetails, EMPLOYMENT_FIELDS, resultRecorder, request)
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-040 기대결과 위반: {violations}"
