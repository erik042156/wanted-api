"""API-002 목록에서 API-003 대상과 후보를 선정한다(AUTOMATION_GUIDE 8.7, 11.2절).

판정하지 않고 선정 결과, 제외 개수·사유, 확인 범위만 반환한다. N/A·Blocked 등의 QA Result는 Test
Layer가 정한다. position_id는 repr과 사유에 넣지 않으며 대상은 순번과 목록 위치로 구분한다.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum

from clients.base_client import ApiResult
from clients.job_detail_client import formatPositionId, isUsablePositionId
from support.response_preconditions import PrerequisiteValue
from validators.type_validator import MISSING, JsonType, getJsonType, readField


class ExclusionReason(Enum):
  MISSING = "누락"
  NULL = "null"
  TYPE = "타입 위반"
  DUPLICATE = "중복"


@dataclass(frozen=True)
class CompareTarget:
  """비교 대상 1건. order는 1부터의 대상 순번, index는 API-002 data의 위치다."""

  order: int
  index: int
  positionId: int | float = field(repr=False)


@dataclass(frozen=True)
class CompareSelection:
  """비교 대상 선정 결과.

  checkedCount는 요청한 대상 수를 채울 때까지 확인한 목록 요소 수이며, 제외 개수는 그 범위의 것이다.
  excludedCounts에는 모든 사유가 있고 없으면 0이다.
  """

  targets: tuple[CompareTarget, ...]
  excludedCounts: Mapping[ExclusionReason, int]
  checkedCount: int
  listLength: int
  requestedCount: int

  @property
  def excludedCount(self) -> int:
    return sum(self.excludedCounts.values())

  def describeExclusions(self) -> str:
    """'누락 0, null 1, 타입 위반 0, 중복 0' 형식."""
    return ", ".join(f"{reason.value} {self.excludedCounts[reason]}" for reason in ExclusionReason)

  def describeNoTarget(self) -> str:
    """유효한 비교 대상이 없을 때의 사유."""
    return (
      f"API-002 data[].id 미확보: 유효한 공고 ID 없음(목록 {self.listLength}건, "
      f"제외 {self.describeExclusions()})"
    )


def selectCompareTargets(items: Sequence, targetCount: int) -> CompareSelection:
  """목록 순서대로 유효한 공고 ID를 중복 없이 최대 targetCount건 선정한다.

  Object가 아닌 요소는 id를 가질 수 없는 타입 위반으로 센다.
  """
  _requireArray(items)
  # bool은 int의 하위 타입이므로 별도로 제외한다.
  if isinstance(targetCount, bool) or not isinstance(targetCount, int) or targetCount < 1:
    raise ValueError("targetCount는 1 이상의 정수여야 합니다.")
  targets: list[CompareTarget] = []
  excludedCounts = dict.fromkeys(ExclusionReason, 0)
  selectedIds: set[str] = set()
  checkedCount = 0
  for index, item in enumerate(items):
    if len(targets) == targetCount:
      break
    checkedCount += 1
    value, reason = _readPositionId(item)
    if reason is None:
      # 경로에 쓰는 문자열로 비교한다(1.0과 1은 같은 ID다).
      formatted = formatPositionId(value)
      if formatted in selectedIds:
        reason = ExclusionReason.DUPLICATE
    if reason is not None:
      excludedCounts[reason] += 1
      continue
    selectedIds.add(formatted)
    targets.append(CompareTarget(len(targets) + 1, index, value))
  return CompareSelection(
    tuple(targets), excludedCounts, checkedCount, len(items), targetCount
  )


class CandidateStatus(Enum):
  """후보 선정 상태. QA Result가 아니라 TC의 후보 조건 중 어디에 해당하는지를 나타낸다."""

  FOUND = "후보 있음"
  NOT_APPLICABLE = "N/A 조건"
  BLOCKED = "Blocked 조건"


@dataclass(frozen=True)
class CandidateSelection:
  """후보 선정 결과. FOUND면 index와 positionId가 있고, 그 밖에는 reason이 있다."""

  status: CandidateStatus
  reason: str = ""
  index: int | None = None
  positionId: int | float | None = field(default=None, repr=False)


def selectArrayCandidate(items: Sequence, fieldName: str) -> CandidateSelection:
  """fieldName이 요소를 가진 Array인 첫 유효 공고를 찾는다(TC-API-026, 8.7절).

  후보가 없으면 다음 순서로 구분한다. 목록이 비었거나 모든 값이 null 또는 빈 Array면 N/A 조건이다.
  Object가 아닌 요소, 필드 누락, 타입 위반이 있거나 요소가 있는 Array가 유효한 ID가 없는 요소에만
  있으면 Blocked 조건이다.
  """
  _requireArray(items)
  problemCounts: dict[str, int] = {}
  for index, item in enumerate(items):
    if getJsonType(item) is not JsonType.OBJECT:
      problem = "Object가 아닌 요소"
    else:
      value = readField(item, fieldName)
      if value is MISSING:
        problem = "필드 누락"
      elif value is None:
        continue
      elif getJsonType(value) is not JsonType.ARRAY:
        problem = "타입 위반"
      elif not value:
        continue
      else:
        positionId, reason = _readPositionId(item)
        if reason is None:
          return CandidateSelection(CandidateStatus.FOUND, index=index, positionId=positionId)
        problem = "유효한 공고 ID가 없는 후보"
    problemCounts[problem] = problemCounts.get(problem, 0) + 1
  if problemCounts:
    summary = ", ".join(f"{name} {count}" for name, count in problemCounts.items())
    return CandidateSelection(
      CandidateStatus.BLOCKED, f"data[].{fieldName} 후보 없음(목록 {len(items)}건: {summary})"
    )
  state = "data가 빈 Array" if not items else f"모든 data[].{fieldName}이 null 또는 빈 Array"
  return CandidateSelection(CandidateStatus.NOT_APPLICABLE, state)


@dataclass(frozen=True)
class TargetDetail:
  """비교 대상 1건의 API-003 요청 결과. 요청 실패도 result에 담긴다."""

  order: int
  result: ApiResult


@dataclass(frozen=True)
class CompareDetails:
  """비교 대상의 API-003 확보 결과.

  positions의 값은 API-002 data Array다. 확보하지 못하면 selection이 None이다.
  details는 selection.targets와 같은 순서다.
  """

  positions: PrerequisiteValue
  selection: CompareSelection | None = None
  details: tuple[TargetDetail, ...] = ()


@dataclass(frozen=True)
class CandidateDetail:
  """TC-API-026 후보의 API-003 확보 결과.

  positions를 확보하지 못하면 selection이 None이고, 후보를 요청한 경우에만 result가 있다.
  isExtraCallRefused는 추가 호출이 필요하지만 설정에서 허용하지 않아 요청하지 않았음을 뜻한다.
  """

  positions: PrerequisiteValue
  selection: CandidateSelection | None = None
  result: ApiResult | None = None
  isExtraCallRefused: bool = False


def _readPositionId(item: object) -> tuple[int | float | None, ExclusionReason | None]:
  """목록 요소의 유효한 id와, 유효하지 않으면 제외 사유를 반환한다."""
  if getJsonType(item) is not JsonType.OBJECT:
    return None, ExclusionReason.TYPE
  value = readField(item, "id")
  if value is MISSING:
    return None, ExclusionReason.MISSING
  if value is None:
    return None, ExclusionReason.NULL
  if not isUsablePositionId(value):
    return None, ExclusionReason.TYPE
  return value, None


def _requireArray(items: object) -> None:
  if getJsonType(items) is not JsonType.ARRAY:
    raise ValueError("items는 Array여야 합니다.")
