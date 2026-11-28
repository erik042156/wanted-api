"""원티드 API 자동화의 Host와 실행 설정.

실행 설정(Timeout, 비교 대상 수, 호출·재시도 상한, 호출 간격, TC-API-026 추가 호출 허용 여부)은
아직 확정되지 않았다.
설계 기본값을 실행값으로 자동 적용하지 않으며, 하나라도 지정되지 않으면 실제 API 실행을
시작하지 않는다(AUTOMATION_GUIDE 7절). Mock 검증은 각 테스트의 시험 값을 사용한다.
"""

import math
from dataclasses import dataclass, fields

# 원티드 전용 값. 범용 모듈에는 넣지 않는다(AUTOMATION_GUIDE 6절).
BASE_URL = "https://www.wanted.co.kr"


class ConfigurationError(Exception):
  """실행에 필요한 설정이 없거나 형식이 맞지 않는다."""


@dataclass(frozen=True)
class RunSettings:
  """실제 API 실행 설정. None은 '지정되지 않음'을 뜻한다."""

  timeoutSeconds: float | None = None
  compareTargetCount: int | None = None
  maxCallCount: int | None = None
  maxRetryCount: int | None = None
  callIntervalSeconds: float | None = None
  # TC-API-026 후보가 비교 대상 밖일 때의 추가 호출 1회를 허용하는지 여부
  allowsExtraCandidateCall: bool | None = None


# [미확정] 사용자가 값을 확정하기 전까지 모두 지정하지 않는다.
RUN_SETTINGS = RunSettings()

# 설정별 형식 조건: (정수만 허용, 최솟값, 최솟값 포함 여부)
_VALUE_RULES = {
  "timeoutSeconds": (False, 0, False),
  "compareTargetCount": (True, 1, True),
  "maxCallCount": (True, 1, True),
  "maxRetryCount": (True, 0, True),
  "callIntervalSeconds": (False, 0, True),
}
# True 또는 False만 허용하는 설정
_FLAG_NAMES = ("allowsExtraCandidateCall",)


def findMissingSettingNames(runSettings: RunSettings) -> list[str]:
  """지정되지 않은 설정 이름을 반환한다."""
  return [field.name for field in fields(runSettings) if getattr(runSettings, field.name) is None]


def findInvalidSettingNames(runSettings: RunSettings) -> list[str]:
  """지정되었지만 형식이나 범위가 맞지 않는 설정 이름을 반환한다."""
  invalidNames = []
  for name, (integerOnly, minimum, inclusive) in _VALUE_RULES.items():
    value = getattr(runSettings, name)
    if value is None:
      continue
    allowedTypes = (int,) if integerOnly else (int, float)
    # bool은 int의 하위 타입이므로 별도로 제외한다.
    if isinstance(value, bool) or not isinstance(value, allowedTypes):
      invalidNames.append(name)
    elif not math.isfinite(value) or value < minimum or (value == minimum and not inclusive):
      invalidNames.append(name)
  for name in _FLAG_NAMES:
    value = getattr(runSettings, name)
    if value is not None and not isinstance(value, bool):
      invalidNames.append(name)
  return invalidNames


def findCallCapacityProblem(runSettings: RunSettings) -> str | None:
  """호출 상한이 필요한 최소치보다 작으면 사유를 반환한다(AUTOMATION_GUIDE 20.5절).

  최소치는 비교 대상 수 + 2(API-001·002)이며 TC-API-026의 추가 호출을 허용하면 1을 더한다. 관련 설정이
  없거나 형식이 틀리면 비교할 수 없으므로 None이다(누락·형식 확인은 다른 함수가 한다). 리다이렉트로 늘어나는
  전송은 실행 중의 상한 차단이 담당한다. 값은 사유에 넣지 않는다.
  """
  names = {"compareTargetCount", "maxCallCount", "allowsExtraCandidateCall"}
  if names & (set(findMissingSettingNames(runSettings))
              | set(findInvalidSettingNames(runSettings))):
    return None
  minimum = runSettings.compareTargetCount + 2 + int(runSettings.allowsExtraCandidateCall)
  if runSettings.maxCallCount >= minimum:
    return None
  return (
    "호출 상한 부족: maxCallCount가 필요한 최소치(compareTargetCount + 2, "
    "allowsExtraCandidateCall이면 + 1)보다 작습니다"
  )


def requireSettings(runSettings: RunSettings, names: tuple[str, ...]) -> RunSettings:
  """names의 설정이 지정되고 형식이 맞는지 확인한다. 값은 메시지에 넣지 않는다."""
  problemNames = set(findMissingSettingNames(runSettings)) | set(
    findInvalidSettingNames(runSettings)
  )
  failedNames = [name for name in names if name in problemNames]
  if failedNames:
    raise ConfigurationError(f"실행 설정을 확인할 수 없습니다: {', '.join(failedNames)}")
  return runSettings


def requireLiveSettings(runSettings: RunSettings) -> RunSettings:
  """실제 실행에 필요한 설정을 확인한다. 값은 메시지에 넣지 않고 이름만 알린다."""
  problems = []
  missingNames = findMissingSettingNames(runSettings)
  if missingNames:
    problems.append(f"누락: {', '.join(missingNames)}")
  invalidNames = findInvalidSettingNames(runSettings)
  if invalidNames:
    problems.append(f"형식 오류: {', '.join(invalidNames)}")
  # 자동 재시도는 구현하지 않았으므로 0 외의 값은 적용되지 않는 설정이다(20.5절).
  if "maxRetryCount" not in (*missingNames, *invalidNames) and runSettings.maxRetryCount != 0:
    problems.append("자동 재시도 미지원: maxRetryCount는 0이어야 합니다")
  capacityProblem = findCallCapacityProblem(runSettings)
  if capacityProblem is not None:
    problems.append(capacityProblem)
  if problems:
    raise ConfigurationError(f"실제 API 실행 설정을 확인할 수 없습니다. {' / '.join(problems)}")
  return runSettings
