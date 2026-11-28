"""TC 테스트(tests/api)의 실행 연결(AUTOMATION_GUIDE 9, 20.1절).

- --live가 없는 실행에서는 tests/api를 선택 해제해 미실행으로 둔다(skip이 아님).
- --live를 지정한 실행에서만 Base API Client의 실행을 허용하며, Timeout, 호출 상한·간격, TC-API-026
  추가 호출 허용 여부는 config의 실행 설정만 사용한다. --live는 사용자의 실행 승인을 대체하지 않는다.
- Mock 검증은 가짜 전송을 설치한 실행기가 속성(MOCK_RUN_FLAG)을 가진 plugin 객체를 코드로 전달해
  TC 코드를 실행한다. 이를 켜는 명령행 옵션, 환경변수, ini 설정은 제공하지 않으며 --live와 함께 쓸 수
  없다. 외부 통신 차단(network_guard.py)은 그대로 유지되므로, 가짜 전송이 설치되지 않아도 실제 전송은
  일어나지 않는다. 차단 장치가 없는 실행에서는 Client를 만들지 않는다.
- 호출 상한이 비교 대상 수에 필요한 최소치보다 작으면 실행을 시작하지 않는다(20.5절).

fixture는 요청과 응답 확보만 하며 판정하지 않는다.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

import pytest

from clients.base_client import ApiResult, BaseApiClient, CallLimiter
from clients.job_detail_client import API_ID as DETAIL_API_ID
from clients.job_detail_client import JobDetailClient, buildJobDetailPath, formatPositionId
from clients.recommended_group_client import (
  API_ID,
  RECOMMENDED_GROUP_PATH,
  RecommendedGroupClient,
)
from clients.recommended_group_positions_client import API_ID as POSITIONS_API_ID
from clients.recommended_group_positions_client import (
  RecommendedGroupPositionsClient,
  buildPositionsPath,
  isUsableGroupId,
)
from config import settings
from network_guard import requireActiveGuard
from support.response_preconditions import (
  DetailResponse,
  PrerequisiteValue,
  findPrerequisiteArray,
  findPrerequisiteValue,
)
from support.response_store import ResponseStore, buildRequestCondition
from support.target_selection import (
  CandidateDetail,
  CandidateStatus,
  CompareDetails,
  TargetDetail,
  selectArrayCandidate,
  selectCompareTargets,
)

API_TEST_DIR = Path(__file__).parent
MOCK_RUN_FLAG = "runsTcWithFakeTransport"
# 호출 상한의 시작 검사에 쓰는 실행 설정
CAPACITY_SETTING_NAMES = ("compareTargetCount", "maxCallCount", "allowsExtraCandidateCall")


class ExecutionPolicy(NamedTuple):
  """Base API Client에 전달할 실행 허용 여부와 Timeout."""

  isExecutionEnabled: bool
  timeoutSeconds: float


def findMockRun(config: pytest.Config) -> Any | None:
  """가짜 전송 실행기의 plugin 객체를 반환한다. 없으면 None이다."""
  for plugin in config.pluginmanager.get_plugins():
    if getattr(plugin, MOCK_RUN_FLAG, False) is True:
      return plugin
  return None


def isLiveRun(config: pytest.Config) -> bool:
  return config.getoption("--live") is True


def resolveExecutionPolicy(config: pytest.Config) -> ExecutionPolicy:
  mockRun = findMockRun(config)
  isLive = isLiveRun(config)
  if mockRun is not None:
    if isLive:
      raise pytest.UsageError("가짜 전송 실행은 --live와 함께 사용할 수 없습니다.")
    return ExecutionPolicy(True, mockRun.timeoutSeconds)
  if isLive:
    runSettings = settings.requireLiveSettings(settings.RUN_SETTINGS)
    return ExecutionPolicy(True, runSettings.timeoutSeconds)
  # 선택 해제되어 실행되지 않지만, 실행되더라도 전송 전에 중단되도록 비활성으로 둔다. 비활성 상태의
  # Timeout은 전송에 쓰이지 않으며 실행값이 아니다.
  return ExecutionPolicy(False, 1.0)


def resolveRunSettings(config: pytest.Config, names: tuple[str, ...]) -> settings.RunSettings:
  """names의 실행 설정을 확인해 반환한다. 코드 기본값은 없다.

  가짜 전송 실행기가 있으면 실행기의 시험 값만, 없으면 config의 값만 사용한다.
  """
  mockRun = findMockRun(config)
  if mockRun is None:
    runSettings = settings.RUN_SETTINGS
  else:
    runSettings = settings.RunSettings(**{name: getattr(mockRun, name, None) for name in names})
  return settings.requireSettings(runSettings, names)


def resolveCallLimiter(config: pytest.Config) -> CallLimiter | None:
  """실행 1회의 호출 상한·간격. 전송이 비활성인 실행에는 적용 대상이 없어 None이다."""
  if findMockRun(config) is None and not isLiveRun(config):
    return None
  runSettings = resolveRunSettings(config, ("maxCallCount", "callIntervalSeconds"))
  return CallLimiter(runSettings.maxCallCount, runSettings.callIntervalSeconds)


def requireCallCapacity(config: pytest.Config) -> None:
  """호출 상한이 필요한 최소치보다 작으면 실행을 시작하지 않는다(20.5절).

  --live의 설정은 automation/conftest.py가 확인하며, 여기서는 가짜 전송 실행기의 시험 값을 확인한다.
  지정하지 않았거나 형식이 틀린 설정은 그 설정이 필요한 fixture에서 확인한다.
  """
  mockRun = findMockRun(config)
  runSettings = settings.RunSettings(
    **{name: getattr(mockRun, name, None) for name in CAPACITY_SETTING_NAMES}
  )
  problem = settings.findCallCapacityProblem(runSettings)
  if problem is not None:
    raise pytest.UsageError(problem)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
  """--live와 가짜 전송이 모두 없으면 이 디렉터리의 테스트를 선택 해제한다."""
  if findMockRun(config) is not None:
    if isLiveRun(config):
      raise pytest.UsageError("가짜 전송 실행은 --live와 함께 사용할 수 없습니다.")
    requireCallCapacity(config)
    return
  if isLiveRun(config):
    return
  selected, deselected = [], []
  for item in items:
    (deselected if item.path.is_relative_to(API_TEST_DIR) else selected).append(item)
  if deselected:
    config.hook.pytest_deselected(items=deselected)
    items[:] = selected


@pytest.fixture(scope="session")
def apiBaseClient(pytestconfig: pytest.Config) -> Iterator[BaseApiClient]:
  """실행 세션에서 공유하는 Base API Client. 인증 방식은 [미확정]이므로 주입하지 않는다."""
  requireActiveGuard(pytestconfig)
  policy = resolveExecutionPolicy(pytestconfig)
  with BaseApiClient(
    settings.BASE_URL,
    policy.timeoutSeconds,
    isExecutionEnabled=policy.isExecutionEnabled,
    callLimiter=resolveCallLimiter(pytestconfig),
  ) as client:
    yield client


@pytest.fixture(scope="session")
def recommendedGroupClient(apiBaseClient: BaseApiClient) -> RecommendedGroupClient:
  return RecommendedGroupClient(apiBaseClient)


@pytest.fixture(scope="session")
def recommendedGroupPositionsClient(
  apiBaseClient: BaseApiClient, pytestconfig: pytest.Config
) -> RecommendedGroupPositionsClient:
  # [미확정] 숫자 Query Key의 생성 방식. 가짜 전송 실행기만 시험 값을 주입하며 그 밖에는 보내지 않는다.
  provider = getattr(findMockRun(pytestconfig), "numericQueryKeyProvider", None)
  return RecommendedGroupPositionsClient(apiBaseClient, numericKeyProvider=provider)


@pytest.fixture
def recommendedGroupResult(
  responseStore: ResponseStore, recommendedGroupClient: RecommendedGroupClient
) -> ApiResult:
  """API-001 응답(data.id 포함). 실행 세션에서 처음 필요할 때 1회 확보해 공유하며 복사본을 전달한다.

  전송 전 차단은 예외로 전달되어 미판정이 된다(8.3절).
  """
  # [미확정] 인증 방식과 테스트 계정. 계정을 지정하지 않은 조건이다.
  condition = buildRequestCondition(API_ID, RECOMMENDED_GROUP_PATH, accountLabel=None)
  return responseStore.getOrFetch(condition, recommendedGroupClient.getRecommendedGroup)


@dataclass(frozen=True)
class PositionsResponse:
  """API-002 확보 결과. group_id를 확보하지 못하면 API-002를 호출하지 않아 result는 None이다."""

  groupId: PrerequisiteValue
  result: ApiResult | None = None


@pytest.fixture
def positionsResponse(
  recommendedGroupResult: ApiResult,
  responseStore: ResponseStore,
  recommendedGroupPositionsClient: RecommendedGroupPositionsClient,
) -> PositionsResponse:
  """API-001의 data.id로 확보한 API-002 응답. 실행 세션에서 1회 확보해 공유하며 복사본을 전달한다.

  선행 결과를 그대로 전달하고 판정은 Test Layer가 한다(8.6절). 전송 전 차단은 예외로 전달된다.
  """
  groupId = findPrerequisiteValue(recommendedGroupResult, API_ID, "data.id", isUsableGroupId)
  if groupId.value is None:
    return PositionsResponse(groupId)
  client = recommendedGroupPositionsClient
  query = client.buildQuery()
  # 요청마다 달라지는 숫자 Query Key는 요청 조건에서 제외한다(9절). [미확정] 인증 계정 미지정.
  condition = buildRequestCondition(
    POSITIONS_API_ID,
    buildPositionsPath(groupId.value),
    query.params,
    accountLabel=None,
    excludedKeys=query.numericKeys,
  )
  result = responseStore.getOrFetch(
    condition, lambda: client.getRecommendedGroupPositions(groupId.value, query)
  )
  return PositionsResponse(groupId, result)


@pytest.fixture(scope="session")
def jobDetailClient(apiBaseClient: BaseApiClient, pytestconfig: pytest.Config) -> JobDetailClient:
  # [미확정] Referer 등 요청 Header와 숫자 Query Key. 가짜 전송 실행기만 시험 Key를 주입한다.
  provider = getattr(findMockRun(pytestconfig), "numericQueryKeyProvider", None)
  return JobDetailClient(apiBaseClient, numericKeyProvider=provider)


@pytest.fixture(scope="session")
def compareTargetCount(pytestconfig: pytest.Config) -> int:
  """비교 대상 수. 실제 실행은 config의 compareTargetCount만 사용하며 코드 기본값이 없다.

  가짜 전송 실행기는 자신의 시험 값을 전달한다.
  """
  return resolveRunSettings(pytestconfig, ("compareTargetCount",)).compareTargetCount


def findPositionList(positionsResponse: PositionsResponse) -> PrerequisiteValue:
  """API-003의 선행 값인 API-002 data Array를 확보한다. 판정하지 않는다."""
  if positionsResponse.groupId.value is None:
    return PrerequisiteValue(problem=positionsResponse.groupId.problem)
  return findPrerequisiteArray(positionsResponse.result, POSITIONS_API_ID, "data")


def fetchJobDetail(
  responseStore: ResponseStore, client: JobDetailClient, positionId: int | float
) -> ApiResult:
  """API-003 응답을 position_id별로 실행 세션에서 1회 확보해 복사본을 반환한다."""
  query = client.buildQuery()
  # 요청마다 달라지는 숫자 Query Key는 요청 조건에서 제외한다(9절). [미확정] 인증 계정 미지정.
  condition = buildRequestCondition(
    DETAIL_API_ID,
    buildJobDetailPath(positionId),
    query.params,
    accountLabel=None,
    excludedKeys=query.numericKeys,
  )
  return responseStore.getOrFetch(condition, lambda: client.getJobDetail(positionId, query))


@pytest.fixture
def firstTargetDetail(
  positionsResponse: PositionsResponse,
  responseStore: ResponseStore,
  jobDetailClient: JobDetailClient,
) -> DetailResponse:
  """API-002 목록 순서상 첫 유효 공고의 API-003 응답. 비교 대상 1번과 같은 응답이다.

  선행 값을 확보하지 못하면 API-003을 호출하지 않는다. 전송 전 차단은 예외로 전달된다.
  """
  positions = findPositionList(positionsResponse)
  if positions.value is None:
    return DetailResponse(positions)
  selection = selectCompareTargets(positions.value, 1)
  if not selection.targets:
    problem = (
      f"{POSITIONS_API_ID} data[].id 미확보: 유효한 공고 ID 없음(목록 {selection.listLength}건, "
      f"제외 {selection.describeExclusions()})"
    )
    return DetailResponse(PrerequisiteValue(problem=problem))
  positionId = selection.targets[0].positionId
  result = fetchJobDetail(responseStore, jobDetailClient, positionId)
  return DetailResponse(PrerequisiteValue(value=positionId), result)


@pytest.fixture
def compareDetails(
  compareTargetCount: int,
  positionsResponse: PositionsResponse,
  responseStore: ResponseStore,
  jobDetailClient: JobDetailClient,
) -> CompareDetails:
  """비교 대상 선정 결과와 대상별 API-003 응답.

  대상별 요청 실패는 결과 객체로 전달한다. 전송 전 차단은 예외로 전달되며 남은 대상은 요청하지 않는다.
  """
  positions = findPositionList(positionsResponse)
  if positions.value is None:
    return CompareDetails(positions)
  selection = selectCompareTargets(positions.value, compareTargetCount)
  details = tuple(
    TargetDetail(target.order, fetchJobDetail(responseStore, jobDetailClient, target.positionId))
    for target in selection.targets
  )
  return CompareDetails(positions, selection, details)


def isCompareTarget(items: list, positionId: int | float, targetCount: int) -> bool:
  """positionId가 비교 대상(첫 대상 포함)과 같은 요청이 되는지 확인한다."""
  targets = selectCompareTargets(items, targetCount).targets
  return formatPositionId(positionId) in {formatPositionId(item.positionId) for item in targets}


@pytest.fixture
def candidateDetail(
  positionsResponse: PositionsResponse,
  responseStore: ResponseStore,
  jobDetailClient: JobDetailClient,
  request: pytest.FixtureRequest,
) -> CandidateDetail:
  """TC-API-026 후보 선정 결과와 후보의 API-003 응답.

  후보가 첫 대상·비교 대상이면 저장한 응답을 재사용하고, 아니면 이 후보 1건만 추가로 요청한다.
  추가 호출을 허용하지 않으면 비교 대상 밖의 후보는 요청하지 않는다(20.5절). 대상 여부는 실행 순서와
  관계없이 같도록 저장 상태가 아닌 비교 대상 선정으로 확인한다.
  """
  positions = findPositionList(positionsResponse)
  if positions.value is None:
    return CandidateDetail(positions)
  selection = selectArrayCandidate(positions.value, "additional_apply_type")
  if selection.status is not CandidateStatus.FOUND:
    return CandidateDetail(positions, selection)
  allowed = resolveRunSettings(request.config, ("allowsExtraCandidateCall",))
  if not allowed.allowsExtraCandidateCall and not isCompareTarget(
    positions.value, selection.positionId, request.getfixturevalue("compareTargetCount")
  ):
    return CandidateDetail(positions, selection, isExtraCallRefused=True)
  result = fetchJobDetail(responseStore, jobDetailClient, selection.positionId)
  return CandidateDetail(positions, selection, result)
