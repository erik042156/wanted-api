"""API-003 후보·비교 대상 TC(TC-API-026, 028).

기대결과는 docs/tc/api-tc.md, 판정 순서는 AUTOMATION_GUIDE 8.1, 8.5, 8.7, 11.2절을 따른다. 요청은
fixture가 확보하며 비교 대상의 응답은 다른 TC와 공유한다.
"""

import logging
from typing import Any

import pytest

from clients.job_detail_client import API_ID
from support.response_preconditions import (
  DETAIL_JOB_PATH,
  findResponseObject,
  requirePrerequisiteValue,
  requireResponseObject,
)
from support.result_recorder import Cause, QaResult, ResultRecorder
from support.target_aggregation import (
  TargetOutcome,
  describeComparisonRecords,
  summarizeTargets,
)
from support.target_selection import (
  CandidateDetail,
  CandidateStatus,
  CompareDetails,
  TargetDetail,
)
from validators.type_validator import JsonType, Violation, findFieldViolations

LOGGER = logging.getLogger(__name__)

APPLY_TYPE_PATH = f"{DETAIL_JOB_PATH}.additional_apply_type"
LANGUAGES_PATH = f"{DETAIL_JOB_PATH}.preferred_languages"
NO_ELEMENT_REASON = "null 또는 빈 Array"


def findStringArrayViolations(body: Any, fieldPath: str) -> tuple[Violation, ...]:
  """필드가 존재하는 Array 또는 null인지 확인하고, Array면 모든 요소가 String인지 확인한다.

  data.job에 도달한 본문에 사용한다.
  """
  violations = findFieldViolations(body, fieldPath, (JsonType.ARRAY, JsonType.NULL)).violations
  if violations or readFieldPath(body, fieldPath) is None:
    return violations
  return findFieldViolations(body, f"{fieldPath}[]", JsonType.STRING).violations


def readFieldPath(body: Any, fieldPath: str) -> Any:
  """존재와 타입을 확인한 Object 필드 경로의 값을 읽는다."""
  value = body
  for name in fieldPath.split("."):
    value = value[name]
  return value


def judgeLanguagesTarget(detail: TargetDetail) -> TargetOutcome:
  """TC-API-028의 대상 1건을 판정한다(8.7절). Content-Type은 판정하지 않는다."""
  target = findResponseObject(API_ID, detail.result, DETAIL_JOB_PATH)
  if not target.isReached:
    # 8.5절 표에 없는 요청 실패는 대상 미판정, 그 밖의 도달 불가는 대상 Blocked다.
    qaResult = None if target.isUnlistedFailure else QaResult.BLOCKED
    return TargetOutcome(detail.order, qaResult, target.problem)
  violations = findStringArrayViolations(detail.result.data, LANGUAGES_PATH)
  if violations:
    return TargetOutcome(detail.order, QaResult.FAIL, violations=violations)
  if not readFieldPath(detail.result.data, LANGUAGES_PATH):
    return TargetOutcome(
      detail.order, QaResult.NOT_APPLICABLE, f"{LANGUAGES_PATH}이 {NO_ELEMENT_REASON}"
    )
  return TargetOutcome(detail.order, QaResult.PASS)


def test_jobDetailAdditionalApplyTypeElements(
  candidateDetail: CandidateDetail, resultRecorder: ResultRecorder
):
  """TC-API-026 additional_apply_type 배열 요소 타입 검증"""
  requirePrerequisiteValue(candidateDetail.positions, resultRecorder)
  selection = candidateDetail.selection
  if selection.status is CandidateStatus.NOT_APPLICABLE:
    resultRecorder.notApplicable(selection.reason)
  if selection.status is CandidateStatus.BLOCKED:
    LOGGER.warning("Blocked %s", selection.reason)
    resultRecorder.blocked(selection.reason, Cause.PREREQUISITE)
  if candidateDetail.isExtraCallRefused:
    reason = "비교 대상 밖의 후보에 필요한 API-003 추가 호출을 설정에서 허용하지 않음"
    LOGGER.warning("Blocked %s", reason)
    # 선행 API의 실패가 아니므로 원인은 미확인이며 사유로 구분한다(20.5절).
    resultRecorder.blocked(reason, Cause.UNKNOWN)
  result = candidateDetail.result
  # API-003은 검증 대상이므로 도달 불가의 원인은 확인하지 못한 '미확인'이다.
  requireResponseObject(result, resultRecorder, API_ID, DETAIL_JOB_PATH, Cause.UNKNOWN)
  violations = findStringArrayViolations(result.data, APPLY_TYPE_PATH)
  if not violations and not readFieldPath(result.data, APPLY_TYPE_PATH):
    resultRecorder.notApplicable(f"{API_ID} {APPLY_TYPE_PATH}이 {NO_ELEMENT_REASON}")
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-026 기대결과 위반: {list(violations)}"


def test_jobDetailPreferredLanguagesElements(
  compareDetails: CompareDetails,
  resultRecorder: ResultRecorder,
  request: pytest.FixtureRequest,
):
  """TC-API-028 preferred_languages 배열 요소 타입 검증"""
  requirePrerequisiteValue(compareDetails.positions, resultRecorder)
  selection = compareDetails.selection
  summary = summarizeTargets([judgeLanguagesTarget(item) for item in compareDetails.details])
  # Blocked·N/A·Fail·미판정으로 끝나도 남도록 TC 판정 전에 기록한다.
  request.node.user_properties.extend(describeComparisonRecords(selection, summary))
  if selection.listLength == 0:
    resultRecorder.notApplicable("API-002 data가 빈 Array")
  if not selection.targets:
    reason = selection.describeNoTarget()
    LOGGER.warning("Blocked %s", reason)
    resultRecorder.blocked(reason, Cause.PREREQUISITE)
  aggregated = summary.aggregatedResult
  if aggregated is QaResult.NOT_APPLICABLE:
    resultRecorder.notApplicable(
      f"모든 대상의 {LANGUAGES_PATH}이 {NO_ELEMENT_REASON}(대상 {len(selection.targets)}건)"
    )
  # 일부 대상에만 데이터 상태가 없으면 미검증 항목으로 남긴다(8.1절).
  for outcome in summary.findOutcomes(QaResult.NOT_APPLICABLE):
    resultRecorder.unverified(f"대상 {outcome.order}", outcome.reason)
  if aggregated is None:
    resultRecorder.declareNotJudged(summary.describeResult(None), Cause.UNKNOWN)
  if aggregated is QaResult.BLOCKED:
    reason = summary.describeResult(QaResult.BLOCKED)
    LOGGER.warning("Blocked %s", reason)
    resultRecorder.blocked(reason, Cause.UNKNOWN)
  violations = summary.findViolations()
  with resultRecorder.expectedResult():
    assert not violations, f"TC-API-028 기대결과 위반: {violations}"
