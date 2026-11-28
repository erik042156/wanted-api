"""응답 확보 상황의 공통 판정(AUTOMATION_GUIDE 8.3, 8.5, 8.6절).

Test Layer가 호출하는 선행 조건 확인이며 기대결과의 Assertion은 하지 않는다. find로 시작하는 함수는
판정하지 않고 확인 결과만 반환하므로 fixture에서도 사용할 수 있고, require로 시작하는 함수는 테스트
함수 실행 중에 Blocked 또는 미판정을 기록하며 테스트를 끝낸다.

- 검증 대상 API(requireNormalJson): 정상 JSON 응답이 없으면 Blocked다. 8.5절 표에 없는 요청 실패는
  8.3절에 따라 미판정이다. 응답 안의 Object까지 필요한 TC(requireResponseObject)는 도달할 수 없으면
  Blocked다(8.7절). 대상별로 집계하는 TC는 판정하지 않는 findResponseObject를 사용한다.
- 선행 API(findPrerequisiteValue, requirePrerequisiteValue): 선행 값을 확보하지 못하면 요청 실패의
  종류와 관계없이 Blocked(선행 API 실패)다. Content-Type 위반은 값 확보를 막지 않는다. 전송 전 차단은
  요청 결과가 아닌 예외이므로 여기에 오지 않고 미판정이 된다.

사유에는 응답의 값을 넣지 않는다.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from clients.base_client import ApiResult, JsonParseStatus, RequestFailureCause
from clients.job_detail_client import API_ID as DETAIL_API_ID
from support.result_recorder import Cause, ResultRecorder
from validators.type_validator import JsonType, describeValue, findFieldViolations

LOGGER = logging.getLogger(__name__)

# 8.5절에서 '응답 없음(Timeout·연결 오류)'으로 정한 요청 실패
NO_RESPONSE_FAILURES = (RequestFailureCause.TIMEOUT, RequestFailureCause.CONNECTION_ERROR)
# API-003 TC가 판정 대상에 도달하려면 Object여야 하는 경로(8.7절)
DETAIL_JOB_PATH = "data.job"


def describeNoResponse(apiId: str, result: ApiResult) -> str:
  return f"{apiId} 응답 미확보: {result.failureCause.value} ({result.errorType})"


def findNormalJsonProblem(apiId: str, result: ApiResult) -> str | None:
  """정상 JSON 응답(HTTP 200, JSON 해석 가능)이 아닌 사유를 반환한다. 정상이면 None이다."""
  if not result.hasResponse:
    return describeNoResponse(apiId, result)
  if result.statusCode != 200:
    return f"{apiId} 정상 JSON 응답 미확보: Status Code {result.statusCode}"
  if result.parseStatus is not JsonParseStatus.PARSED:
    return f"{apiId} 정상 JSON 응답 미확보: 응답 본문의 JSON 해석 실패"
  return None


def isUnlistedRequestFailure(result: ApiResult) -> bool:
  """8.5절 표에 없는 요청 실패(응답이 없고 Timeout·연결 오류가 아님)인지 확인한다."""
  return not result.hasResponse and result.failureCause not in NO_RESPONSE_FAILURES


def requireNormalJson(
  result: ApiResult, resultRecorder: ResultRecorder, apiId: str, cause: Cause
) -> None:
  """검증 대상 API의 정상 JSON 응답이 필요한 TC의 선행 조건. 충족하지 않으면 테스트가 끝난다.

  Status Code만으로 원인을 단정하지 않으며, 원인은 호출자가 전달한다.
  """
  __tracebackhide__ = True
  reason = findNormalJsonProblem(apiId, result)
  if reason is None:
    return
  if isUnlistedRequestFailure(result):
    # 8.5절 표에 없는 요청 실패는 8.3절에 따라 미판정이다.
    resultRecorder.declareNotJudged(reason, cause)
  LOGGER.warning("Blocked %s", reason)
  resultRecorder.blocked(reason, cause)


@dataclass(frozen=True)
class ResponseObject:
  """검증 대상 응답에서 Object에 도달한 결과. problem이 있으면 도달하지 못한 것이며 value는 None이다.

  isUnlistedFailure가 참이면 8.5절 표에 없는 요청 실패(미판정 대상)이고, 거짓인 problem은 Blocked
  대상이다.
  """

  value: Any = field(default=None, repr=False)
  problem: str = ""
  isUnlistedFailure: bool = False

  @property
  def isReached(self) -> bool:
    return not self.problem


def findResponseObject(apiId: str, result: ApiResult, fieldPath: str) -> ResponseObject:
  """정상 JSON 응답의 최상위부터 fieldPath까지 모두 Object인지 확인한다. 판정하지 않는다.

  fieldPath는 Object 필드를 '.'로 이은 경로이며 ""는 최상위다.
  """
  problem = findNormalJsonProblem(apiId, result)
  if problem is not None:
    return ResponseObject(problem=problem, isUnlistedFailure=isUnlistedRequestFailure(result))
  violations = findFieldViolations(result.data, fieldPath, JsonType.OBJECT).violations
  if violations:
    first = violations[0]
    target = fieldPath or "최상위"
    return ResponseObject(
      problem=(
        f"{apiId} {target} 도달 불가: {first.path} 기대 {first.expected}, 실제 {first.actual}"
      )
    )
  return ResponseObject(value=_readPath(result.data, fieldPath))


def requireResponseObject(
  result: ApiResult, resultRecorder: ResultRecorder, apiId: str, fieldPath: str, cause: Cause
) -> Any:
  """검증 대상 응답의 Object가 필요한 TC의 선행 조건. 도달하면 그 Object를 반환한다.

  정상 JSON 응답이 아니면 requireNormalJson과 같고, 구조 때문에 도달할 수 없으면 Blocked다.
  """
  __tracebackhide__ = True
  requireNormalJson(result, resultRecorder, apiId, cause)
  target = findResponseObject(apiId, result, fieldPath)
  if not target.isReached:
    LOGGER.warning("Blocked %s", target.problem)
    resultRecorder.blocked(target.problem, cause)
  return target.value


@dataclass(frozen=True)
class PrerequisiteValue:
  """선행 API에서 확보한 값. value가 None이면 problem에 확보하지 못한 사유가 있다."""

  value: Any = field(default=None, repr=False)
  problem: str = ""


def findPrerequisiteValue(
  result: ApiResult, apiId: str, fieldPath: str, isUsable: Callable[[Any], bool]
) -> PrerequisiteValue:
  """선행 API의 정상 JSON 응답에서 String 값을 확보한다. 판정하지 않는다.

  isUsable은 후속 요청에 사용할 수 있는 값인지를 정한다. fieldPath는 Object 필드를 '.'로 이은 경로다.
  """
  found = _findPrerequisiteField(result, apiId, fieldPath, JsonType.STRING)
  if found.value is None or isUsable(found.value):
    return found
  # 값 자체는 남기지 않는다.
  return PrerequisiteValue(
    problem=(
      f"{apiId} {fieldPath} 미확보: 후속 요청에 사용할 수 없는 {describeValue(found.value)} 값"
    )
  )


def findPrerequisiteArray(result: ApiResult, apiId: str, fieldPath: str) -> PrerequisiteValue:
  """선행 API의 정상 JSON 응답에서 Array를 확보한다. 빈 Array도 확보한 값이다. 판정하지 않는다."""
  return _findPrerequisiteField(result, apiId, fieldPath, JsonType.ARRAY)


def _findPrerequisiteField(
  result: ApiResult, apiId: str, fieldPath: str, jsonType: JsonType
) -> PrerequisiteValue:
  problem = findNormalJsonProblem(apiId, result)
  if problem is not None:
    return PrerequisiteValue(problem=problem)
  violations = findFieldViolations(result.data, fieldPath, jsonType).violations
  if violations:
    first = violations[0]
    return PrerequisiteValue(
      problem=f"{apiId} {fieldPath} 미확보: {first.path} 기대 {first.expected}, 실제 {first.actual}"
    )
  return PrerequisiteValue(value=_readPath(result.data, fieldPath))


def _readPath(data: Any, fieldPath: str) -> Any:
  """존재와 타입을 확인한 Object 필드 경로의 값을 읽는다."""
  value = data
  for name in fieldPath.split(".") if fieldPath else ():
    value = value[name]
  return value


def requirePrerequisiteValue(
  prerequisite: PrerequisiteValue, resultRecorder: ResultRecorder
) -> Any:
  """선행 값이 없으면 Blocked(선행 API 실패)로 테스트를 끝내고, 있으면 값을 반환한다."""
  __tracebackhide__ = True
  if prerequisite.value is None:
    LOGGER.warning("Blocked %s", prerequisite.problem)
    resultRecorder.blocked(prerequisite.problem, Cause.PREREQUISITE)
  return prerequisite.value


@dataclass(frozen=True)
class DetailResponse:
  """첫 유효 대상의 API-003 확보 결과.

  position의 값은 position_id다. 확보하지 못하면 API-003을 호출하지 않아 result는 None이다.
  """

  position: PrerequisiteValue
  result: ApiResult | None = None


def requireDetailResult(detail: DetailResponse, resultRecorder: ResultRecorder) -> ApiResult:
  """선행 조건(position_id 확보)을 확인하고 API-003 요청 결과를 반환한다."""
  __tracebackhide__ = True
  requirePrerequisiteValue(detail.position, resultRecorder)
  return detail.result


def requireDetailBody(detail: DetailResponse, resultRecorder: ResultRecorder) -> Any:
  """정상 JSON 응답이 필요한 TC의 선행 조건. API-003 응답 본문(타입 미확인)을 반환한다."""
  __tracebackhide__ = True
  result = requireDetailResult(detail, resultRecorder)
  # API-003은 검증 대상이므로 원인은 확인하지 못한 '미확인'이다.
  requireNormalJson(result, resultRecorder, DETAIL_API_ID, Cause.UNKNOWN)
  return result.data


def requireDetailJob(detail: DetailResponse, resultRecorder: ResultRecorder) -> Any:
  """data.job이 필요한 TC의 선행 조건. data.job Object를 반환한다."""
  __tracebackhide__ = True
  result = requireDetailResult(detail, resultRecorder)
  return requireResponseObject(
    result, resultRecorder, DETAIL_API_ID, DETAIL_JOB_PATH, Cause.UNKNOWN
  )
