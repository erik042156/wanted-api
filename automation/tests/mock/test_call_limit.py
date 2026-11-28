"""호출 상한·호출 간격·TC-API-026 추가 호출 허용의 Mock 검증(AUTOMATION_GUIDE 7, 20.5절).

전송은 가짜 전송이 대신하고 시간은 가짜 시계를 써서 실제로 기다리지 않는다. 모든 상한·간격·ID는
시험 값이며 실행값이 아니다.
"""

import importlib.util
import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from urllib3.exceptions import NewConnectionError, ReadTimeoutError

from clients import base_client
from clients.base_client import (
  BaseApiClient,
  CallLimiter,
  CallLimitExceededError,
  ClientConfigurationError,
  ExecutionDisabledError,
  GuardedSession,
  RequestBlockedError,
  RequestFailureCause,
  TargetBlockedError,
  parseOrigin,
)
from config import settings
from support.response_store import ResponseStore, buildRequestCondition

BASE_URL = "https://api.invalid"
API_ID = "API-000"
API_CONFTEST = Path(__file__).resolve().parents[1] / "api" / "conftest.py"
GROUP_PATH = "/api/chaos/recruit/v1/positions/recommended-group"
GROUP_ID = "synthetic-group-limit"
POSITIONS_PATH = f"{GROUP_PATH}/{GROUP_ID}/positions"
IDS = (912340001, 912340002, 912340003, 912340004, 912340005)
TARGET_FILE = "tests/api/test_job_detail_targets.py"
CANDIDATE_TC = f"{TARGET_FILE}::test_jobDetailAdditionalApplyTypeElements"
COMPARE_TC = f"{TARGET_FILE}::test_jobDetailPreferredLanguagesElements"

PASS = ("passed", "판정", "Pass", "")
# 추가 호출 거부는 선행 API 실패가 아니므로 원인이 미확인이다(20.5절).
REFUSED = ("skipped", "판정", "Blocked", "미확인")
SETUP_ERROR = ("error", "미판정", "", "미확인")


class FakeTime:
  """sleep이 시각만 앞당기는 가짜 시계."""

  def __init__(self) -> None:
    self.now = 1000.0
    self.sleeps: list[float] = []

  def monotonic(self) -> float:
    return self.now

  def perf_counter(self) -> float:
    return self.now

  def sleep(self, seconds: float) -> None:
    self.sleeps.append(seconds)
    self.now += seconds


@pytest.fixture
def fakeTime(monkeypatch) -> FakeTime:
  """Client 모듈이 쓰는 time만 바꿔 다른 코드의 시간에는 영향을 주지 않는다."""
  clock = FakeTime()
  monkeypatch.setattr(base_client, "time", clock)
  return clock


def makeClient(limiter: CallLimiter | None) -> BaseApiClient:
  return BaseApiClient(BASE_URL, 1.0, isExecutionEnabled=True, callLimiter=limiter)


# 제한기 필수


def test_enabledClientRequiresLimiter(fakeTransport):
  """실행이 활성인데 제한기가 없으면 구성 오류이며 아무것도 전송하지 않는다. 기본 제한은 없다."""
  with pytest.raises(ClientConfigurationError, match="callLimiter"):
    makeClient(None)
  with pytest.raises(ClientConfigurationError, match="callLimiter"):
    GuardedSession(parseOrigin(BASE_URL), 1.0, isExecutionEnabled=True)
  assert fakeTransport.sent == []


@pytest.mark.parametrize("enabled", [False, "true", 1])
def test_disabledClientAllowsNoLimiter(fakeTransport, enabled):
  with BaseApiClient(BASE_URL, 1.0, isExecutionEnabled=enabled) as client:
    assert client.session.callLimiter is None
    with pytest.raises(ExecutionDisabledError):
      client.get(API_ID, "/a")
  assert fakeTransport.sent == []


def removeLimiter(client: BaseApiClient) -> None:
  client.session.callLimiter = None


def enableAfterCreation(client: BaseApiClient) -> None:
  client.session.isExecutionEnabled = True


@pytest.mark.parametrize(
  "enabled, change",
  [(True, removeLimiter), (False, enableAfterCreation)],
  ids=["limiterRemoved", "enabledAfterCreation"],
)
def test_sendRequiresLimiterAfterCreation(fakeTransport, enabled, change):
  """생성 뒤에 상태가 바뀌어도 전송 시점에 확인해 전송하지 않는다."""
  fakeTransport.reply()
  limiter = CallLimiter(10, 0) if enabled else None
  with BaseApiClient(BASE_URL, 1.0, isExecutionEnabled=enabled, callLimiter=limiter) as client:
    change(client)
    with pytest.raises(ClientConfigurationError, match="callLimiter"):
      client.get(API_ID, "/a")
    with pytest.raises(ClientConfigurationError, match="callLimiter"):
      client.session.get(f"{BASE_URL}/b")
  assert fakeTransport.sent == []


def test_redirectStepRequiresLimiter(fakeTransport):
  """리다이렉트 단계에서도 확인하며, 해석 오류의 차단으로 바뀌지 않는다."""
  fakeTransport.redirect("/b")
  fakeTransport.reply()
  with makeClient(CallLimiter(10, 0)) as client:

    def removeAfterResponse(response, **kwargs):
      removeLimiter(client)

    client.session.hooks["response"].append(removeAfterResponse)
    with pytest.raises(ClientConfigurationError, match="callLimiter"):
      client.get(API_ID, "/a")
  assert [sent.path for sent in fakeTransport.sent] == ["/a"]


# 상한


def test_limitBlocksBeforeSending(fakeTransport, fakeTime):
  limiter = CallLimiter(2, 0)
  fakeTransport.reply()
  fakeTransport.reply()
  with makeClient(limiter) as client:
    client.get(API_ID, "/a")
    client.get(API_ID, "/b")
    for path in ("/c", "/d"):
      with pytest.raises(CallLimitExceededError) as raised:
        client.get(API_ID, path)
      # 네트워크 오류로 흡수되지 않는 차단 계열이며 대상 제한과 구분한다.
      assert isinstance(raised.value, RequestBlockedError)
      assert not isinstance(raised.value, (TargetBlockedError, OSError))
  assert [sent.path for sent in fakeTransport.sent] == ["/a", "/b"]
  assert limiter.sentCount == 2
  assert fakeTime.sleeps == []


def test_limitIsSharedByClientsOfOneRun(fakeTransport):
  limiter = CallLimiter(1, 0)
  fakeTransport.reply()
  with makeClient(limiter) as first, makeClient(limiter) as second:
    first.get(API_ID, "/a")
    with pytest.raises(CallLimitExceededError):
      second.session.get(f"{BASE_URL}/b")
  assert len(fakeTransport.sent) == 1


def test_failedSendCountsAndPreSendBlockDoesNot(fakeTransport):
  limiter = CallLimiter(2, 0)
  fakeTransport.fail(lambda pool, conn, url: NewConnectionError(conn, "refused"))
  fakeTransport.reply()
  with makeClient(limiter) as client:
    with pytest.raises(TargetBlockedError):
      client.session.get("https://other.invalid/a")
    assert limiter.sentCount == 0
    assert client.get(API_ID, "/a").failureCause is RequestFailureCause.CONNECTION_ERROR
    assert client.get(API_ID, "/b").statusCode == 200
    with pytest.raises(CallLimitExceededError):
      client.get(API_ID, "/c")
  assert len(fakeTransport.sent) == 2


def test_disabledClientDoesNotCount(fakeTransport):
  limiter = CallLimiter(1, 0)
  with BaseApiClient(BASE_URL, 1.0, callLimiter=limiter) as client:
    with pytest.raises(RequestBlockedError):
      client.get(API_ID, "/a")
  assert limiter.sentCount == 0
  assert fakeTransport.sent == []


@pytest.mark.parametrize("limit, sentCount", [(1, 1), (2, 2), (3, 3)])
def test_everyRedirectStepCounts(fakeTransport, fakeTime, limit, sentCount):
  fakeTransport.redirect("/b")
  fakeTransport.redirect("/c")
  fakeTransport.reply()
  with makeClient(CallLimiter(limit, 0)) as client:
    if limit < 3:
      with pytest.raises(CallLimitExceededError):
        client.get(API_ID, "/a")
    else:
      assert client.get(API_ID, "/a").redirectCount == 2
  assert [sent.path for sent in fakeTransport.sent] == ["/a", "/b", "/c"][:sentCount]


def test_limitBlockStateIsStored(fakeTransport):
  store = ResponseStore()
  condition = buildRequestCondition(API_ID, "/b", accountLabel=None)
  fakeTransport.reply()
  with makeClient(CallLimiter(1, 0)) as client:
    client.get(API_ID, "/a")
    for _ in range(2):
      with pytest.raises(CallLimitExceededError):
        store.getOrFetch(condition, lambda: client.get(API_ID, "/b"))
  assert len(fakeTransport.sent) == 1


# 간격


def test_intervalAppliesToEverySendIncludingRedirect(fakeTransport, fakeTime):
  fakeTransport.redirect("/b")
  fakeTransport.reply()
  fakeTransport.reply()
  fakeTransport.reply()
  with makeClient(CallLimiter(10, 5)) as client:
    redirected = client.get(API_ID, "/a")
    assert fakeTime.sleeps == [5]
    fakeTime.now += 2
    waited = client.get(API_ID, "/c")
    fakeTime.now += 7
    client.get(API_ID, "/d")
  # 이미 지난 시간만큼 줄여 기다리고, 간격이 지났으면 기다리지 않는다.
  assert fakeTime.sleeps == [5, 3]
  # 대기 시간은 응답 소요 시간에 넣지 않는다.
  assert (redirected.elapsedSeconds, waited.elapsedSeconds) == (0, 0)


def test_failureElapsedExcludesWait(fakeTransport, fakeTime):
  fakeTransport.reply()
  fakeTransport.fail(lambda pool, conn, url: ReadTimeoutError(pool, url, "timed out"))
  with makeClient(CallLimiter(10, 4)) as client:
    client.get(API_ID, "/a")
    failed = client.get(API_ID, "/b")
  assert failed.failureCause is RequestFailureCause.TIMEOUT
  assert fakeTime.sleeps == [4]
  assert failed.elapsedSeconds == 0


@pytest.mark.parametrize(
  "maxCallCount, interval",
  [(0, 0), (True, 0), (1.5, 0), (None, 0), (1, -1), (1, None), (1, float("nan")), (1, True)],
)
def test_invalidLimitIsRejected(maxCallCount, interval):
  with pytest.raises(ClientConfigurationError):
    CallLimiter(maxCallCount, interval)


# 자동 재시도 없음


@pytest.mark.parametrize("scenario", ["connection", "timeout", "429", "503", "500"])
def test_noAutomaticRetry(fakeTransport, fakeTime, scenario):
  if scenario == "connection":
    fakeTransport.fail(lambda pool, conn, url: NewConnectionError(conn, "refused"))
  elif scenario == "timeout":
    fakeTransport.fail(lambda pool, conn, url: ReadTimeoutError(pool, url, "timed out"))
  else:
    fakeTransport.reply(int(scenario), headers={"Retry-After": "1"})
  limiter = CallLimiter(10, 0)
  with makeClient(limiter) as client:
    assert all(adapter.max_retries.total == 0 for adapter in client.session.adapters.values())
    client.get(API_ID, "/a")
  assert (len(fakeTransport.sent), limiter.sentCount) == (1, 1)


# 실행 설정 연결


def loadApiConftest():
  spec = importlib.util.spec_from_file_location("apiConftestForLimit", API_CONFTEST)
  module = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(module)
  return module


def fakeConfig(isLive: bool, plugins=()):
  return SimpleNamespace(
    getoption=lambda name: {"--live": isLive}[name],
    pluginmanager=SimpleNamespace(get_plugins=lambda: list(plugins)),
  )


def test_limiterUsesOnlyConfiguredValues(monkeypatch):
  module = loadApiConftest()
  assert module.resolveCallLimiter(fakeConfig(False)) is None
  monkeypatch.setattr(settings, "RUN_SETTINGS", settings.RunSettings())
  with pytest.raises(settings.ConfigurationError, match="maxCallCount, callIntervalSeconds"):
    module.resolveCallLimiter(fakeConfig(True))
  # 시험 값(실행값 아님)
  monkeypatch.setattr(
    settings, "RUN_SETTINGS", settings.RunSettings(maxCallCount=4, callIntervalSeconds=2)
  )
  limiter = module.resolveCallLimiter(fakeConfig(True))
  assert (limiter.maxCallCount, limiter.intervalSeconds) == (4, 2)
  # 가짜 전송 실행은 config의 값을 빌리지 않는다.
  mockRun = SimpleNamespace(runsTcWithFakeTransport=True)
  with pytest.raises(settings.ConfigurationError):
    module.resolveCallLimiter(fakeConfig(False, [mockRun]))


# TC 실행 경로


def replyJson(transport, value, status: int = 200):
  transport.reply(status, json.dumps(value).encode("utf-8"), {"Content-Type": "application/json"})


def replyList(transport, data):
  replyJson(transport, {"data": {"id": GROUP_ID}})
  replyJson(transport, {"data": data})


def replyDetails(transport, count: int):
  job = {"preferred_languages": ["a"], "additional_apply_type": ["b"]}
  for _ in range(count):
    replyJson(transport, {"data": {"job": job}})


def candidateList(candidateIndex: int) -> list:
  data = [{"id": positionId, "additional_apply_type": []} for positionId in IDS]
  data[candidateIndex]["additional_apply_type"] = ["synthetic"]
  return data


def sentPaths(transport) -> list[str]:
  return [sent.path.split("?")[0] for sent in transport.sent]


def paths(*positionIds) -> list[str]:
  return [
    GROUP_PATH, POSITIONS_PATH,
    *(f"/api/chaos/jobs/v5/{positionId}/details" for positionId in positionIds),
  ]


def judgements(run) -> dict:
  names = ("judgementStatus", "qaResult", "cause")
  return {
    tcId: (outcome, *(properties[name][0] for name in names))
    for tcId, (outcome, properties, _) in run.cases.items()
  }


def addGroupRedirects(transport, count: int) -> None:
  """API-001의 응답 전에 같은 대상 안의 리다이렉트를 count번 넣어 전송 수를 늘린다."""
  for step in range(count):
    transport.redirect(f"{GROUP_PATH}?step={step + 1}")


# 비교 대상 3건과 추가 호출 허용의 필요 최소치(3 + 2 + 1)
MINIMUM = 6


@pytest.mark.parametrize("redirects", [1, 3, 5, 6, 9])
def test_redirectsNeverExceedLimitDuringRun(runApiTests, fakeTransport, redirects):
  """시작 검사를 통과한 설정이어도 리다이렉트를 포함한 전송이 상한을 넘기 전에 실행 중 차단한다."""
  addGroupRedirects(fakeTransport, redirects)
  replyList(fakeTransport, candidateList(0))
  replyDetails(fakeTransport, 3)
  run = runApiTests(targets=(COMPARE_TC,), maxCallCount=MINIMUM)
  needed = redirects + 5
  assert len(fakeTransport.sent) == min(needed, MINIMUM)
  expectedState = PASS if needed <= MINIMUM else SETUP_ERROR
  assert judgements(run) == {"TC-API-028": expectedState}
  if needed > MINIMUM:
    assert "호출 상한" in run.cases["TC-API-028"][2]


def test_limitCountsWholeRunAcrossTcs(runApiTests, fakeTransport):
  addGroupRedirects(fakeTransport, 3)
  replyList(fakeTransport, candidateList(4))
  replyDetails(fakeTransport, 4)
  run = runApiTests(maxCallCount=MINIMUM)
  # 실행 전체에서 6회만 전송하고, 이후 필요한 TC는 Blocked·Fail이 아닌 미판정이다.
  assert len(fakeTransport.sent) == MINIMUM
  results = judgements(run)
  assert len(results) == 36
  assert results["TC-API-028"] == SETUP_ERROR
  assert results["TC-API-026"] == SETUP_ERROR
  assert results["TC-API-016"] == PASS


def test_redirectStepCountsInTcRun(runApiTests, fakeTransport):
  addGroupRedirects(fakeTransport, 1)
  replyList(fakeTransport, candidateList(0))
  replyDetails(fakeTransport, 1)
  run = runApiTests(
    targets=(CANDIDATE_TC,), maxCallCount=3, compareTargetCount=1, allowsExtraCandidateCall=False
  )
  assert judgements(run) == {"TC-API-026": SETUP_ERROR}
  assert len(fakeTransport.sent) == 3


@pytest.mark.parametrize(
  "compareCount, allowsExtra, minimum", [(1, False, 3), (1, True, 4), (3, False, 5), (3, True, 6)]
)
def test_runDoesNotStartBelowMinimumLimit(
  runApiTests, fakeTransport, compareCount, allowsExtra, minimum
):
  options = {"compareTargetCount": compareCount, "allowsExtraCandidateCall": allowsExtra}
  refused = runApiTests(maxCallCount=minimum - 1, **options)
  assert refused.result.ret == pytest.ExitCode.USAGE_ERROR
  assert "호출 상한 부족" in refused.result.stdout.str() + refused.result.stderr.str()
  assert refused.cases == {}
  assert fakeTransport.sent == []
  # 최소치와 같으면 시작한다.
  replyList(fakeTransport, candidateList(0))
  replyDetails(fakeTransport, compareCount)
  started = runApiTests(targets=(COMPARE_TC,), maxCallCount=minimum, **options)
  assert judgements(started) == {"TC-API-028": PASS}


@pytest.mark.parametrize(
  "compareCount, allowsExtra, minimum", [(1, False, 3), (1, True, 4), (5, False, 7), (5, True, 8)]
)
def test_liveSettingsRequireMinimumLimit(compareCount, allowsExtra, minimum):
  values = {
    "timeoutSeconds": 1, "compareTargetCount": compareCount, "maxRetryCount": 0,
    "callIntervalSeconds": 0, "allowsExtraCandidateCall": allowsExtra,
  }
  accepted = settings.RunSettings(maxCallCount=minimum, **values)
  assert settings.requireLiveSettings(accepted) is accepted
  with pytest.raises(settings.ConfigurationError, match="호출 상한 부족"):
    settings.requireLiveSettings(settings.RunSettings(maxCallCount=minimum - 1, **values))


@pytest.mark.parametrize("retryCount", [1, 3])
def test_liveSettingsRefuseRetryCount(retryCount):
  runSettings = settings.RunSettings(
    timeoutSeconds=1, compareTargetCount=1, maxCallCount=3, maxRetryCount=retryCount,
    callIntervalSeconds=0, allowsExtraCandidateCall=False,
  )
  with pytest.raises(settings.ConfigurationError, match="maxRetryCount는 0이어야"):
    settings.requireLiveSettings(runSettings)


# 간격: 응답 완료 기준


class SlowBody(io.BytesIO):
  """본문을 처음 읽을 때 가짜 시계를 앞당긴다."""

  def __init__(self, clock: FakeTime, seconds: float) -> None:
    super().__init__(b"{}")
    self.clock = clock
    self.seconds = seconds

  def read(self, *args):
    data = super().read(*args)
    if data:
      self.clock.now += self.seconds
    return data


def makeSlowTransport(transport, monkeypatch, clock: FakeTime, headerSeconds, bodySeconds):
  """전송마다 응답 대기와 본문 수신에 시간이 걸리게 하고 전송 시작·본문 완료 시각을 기록한다."""
  original = transport.makeRequest
  starts: list[float] = []
  ends: list[float] = []

  def makeRequest(pool, conn, method, url, **kwargs):
    starts.append(clock.now)
    clock.now += headerSeconds
    try:
      response = original(pool, conn, method, url, **kwargs)
    except Exception:
      ends.append(clock.now)
      raise
    body = response._fp.read()
    slow = SlowBody(clock, bodySeconds if body else 0)
    slow.write(body)
    slow.seek(0)
    slow.truncate(len(body))
    response._fp = slow
    ends.append(clock.now + (bodySeconds if body else 0))
    return response

  monkeypatch.setattr(transport, "makeRequest", makeRequest)
  return starts, ends


@pytest.mark.parametrize("redirects", [False, True], ids=["direct", "redirect"])
def test_intervalStartsAfterResponseCompletes(fakeTransport, fakeTime, monkeypatch, redirects):
  if redirects:
    fakeTransport.reply(302, b"{}", {"Location": "/b"})
  else:
    fakeTransport.reply()
  fakeTransport.reply()
  starts, ends = makeSlowTransport(fakeTransport, monkeypatch, fakeTime, 3, 4)
  with makeClient(CallLimiter(10, 5)) as client:
    client.get(API_ID, "/a")
    if not redirects:
      client.get(API_ID, "/b")
  # 응답 대기 3초와 본문 수신 4초가 끝난 뒤 5초를 모두 기다린다.
  assert ends[0] - starts[0] == 7
  assert starts[1] - ends[0] == 5
  assert fakeTime.sleeps == [5]


def test_intervalStartsAfterFailureIsFinal(fakeTransport, fakeTime, monkeypatch):
  fakeTransport.fail(lambda pool, conn, url: ReadTimeoutError(pool, url, "timed out"))
  fakeTransport.reply()
  starts, ends = makeSlowTransport(fakeTransport, monkeypatch, fakeTime, 8, 0)
  with makeClient(CallLimiter(10, 5)) as client:
    assert client.get(API_ID, "/a").failureCause is RequestFailureCause.TIMEOUT
    client.get(API_ID, "/b")
  assert starts[1] - ends[0] == 5
  assert fakeTime.sleeps == [5]


def test_timeAfterCompletionReducesWaitAndBlockedRedirectCompletes(
  fakeTransport, fakeTime, monkeypatch
):
  """차단한 리다이렉트로 끝난 요청도 앞 응답의 완료를 기준으로 하고, 지난 시간만큼 덜 기다린다."""
  fakeTransport.redirect("https://other.invalid/b")
  fakeTransport.reply()
  starts, ends = makeSlowTransport(fakeTransport, monkeypatch, fakeTime, 6, 0)
  with makeClient(CallLimiter(10, 5)) as client:
    with pytest.raises(TargetBlockedError):
      client.get(API_ID, "/a")
    fakeTime.now += 2
    client.get(API_ID, "/b")
  assert starts[1] - ends[0] == 5
  assert fakeTime.sleeps == [3]


def test_streamRequestStillCompletesWithBody(fakeTransport, fakeTime, monkeypatch):
  fakeTransport.reply()
  fakeTransport.reply()
  starts, ends = makeSlowTransport(fakeTransport, monkeypatch, fakeTime, 1, 4)
  with makeClient(CallLimiter(10, 5)) as client:
    client.session.get(f"{BASE_URL}/a", stream=True)
    client.session.get(f"{BASE_URL}/b", stream=True)
  assert starts[1] - ends[0] == 5


def test_intervalAppliesToRun(runApiTests, fakeTransport, fakeTime):
  replyList(fakeTransport, candidateList(0))
  replyDetails(fakeTransport, 3)
  run = runApiTests(targets=(COMPARE_TC, CANDIDATE_TC), callIntervalSeconds=9)
  assert set(judgements(run).values()) == {PASS}
  # 5회 전송 사이에만 기다리고 재사용한 응답에는 기다리지 않는다.
  assert len(fakeTransport.sent) == 5
  assert fakeTime.sleeps == [9] * 4


@pytest.mark.parametrize("name", ["maxCallCount", "callIntervalSeconds"])
def test_runWithoutLimitSettingSendsNothing(runApiTests, fakeTransport, name):
  run = runApiTests(targets=(COMPARE_TC,), **{name: None})
  assert judgements(run) == {"TC-API-028": SETUP_ERROR}
  assert name in run.cases["TC-API-028"][2]
  assert fakeTransport.sent == []


# TC-API-026 추가 호출


def test_disallowedExtraCallBlocksWithoutSending(runApiTests, fakeTransport):
  replyList(fakeTransport, candidateList(4))
  fakeTransport.reply()
  run = runApiTests(targets=(CANDIDATE_TC,), allowsExtraCandidateCall=False)
  assert judgements(run) == {"TC-API-026": REFUSED}
  assert "추가 호출을 설정에서 허용하지 않음" in run.cases["TC-API-026"][1]["reason"][0]
  assert sentPaths(fakeTransport) == paths()


@pytest.mark.parametrize("reverses", [False, True], ids=["026first", "028first"])
@pytest.mark.parametrize("candidateIndex", [0, 2, 3, 4])
def test_disallowedExtraCallKeepsSharedTargets(
  runApiTests, fakeTransport, candidateIndex, reverses
):
  """비교 대상(3건) 안의 후보는 순서와 관계없이 판정하고, 밖의 후보만 요청 없이 Blocked다."""
  order = [CANDIDATE_TC, COMPARE_TC]
  if reverses:
    order.reverse()
  isTarget = candidateIndex < 3
  replyList(fakeTransport, candidateList(candidateIndex))
  replyDetails(fakeTransport, 3)
  run = runApiTests(targets=tuple(order), allowsExtraCandidateCall=False)
  assert judgements(run) == {
    "TC-API-026": PASS if isTarget else REFUSED,
    "TC-API-028": PASS,
  }
  assert sorted(sentPaths(fakeTransport)) == sorted(paths(*IDS[:3]))


@pytest.mark.parametrize("candidateIndex", [0, 2])
def test_disallowedExtraCallAloneFetchesTargetCandidate(
  runApiTests, fakeTransport, candidateIndex
):
  replyList(fakeTransport, candidateList(candidateIndex))
  replyDetails(fakeTransport, 1)
  run = runApiTests(targets=(CANDIDATE_TC,), allowsExtraCandidateCall=False)
  assert judgements(run) == {"TC-API-026": PASS}
  assert sentPaths(fakeTransport) == paths(IDS[candidateIndex])


def test_sameIdAsTargetIsNotExtraCall(runApiTests, fakeTransport):
  """후보의 위치가 비교 대상 밖이어도 같은 공고 ID(1.0과 1 형태 포함)면 추가 호출이 아니다."""
  data = candidateList(4)
  data[4]["id"] = float(IDS[1])
  replyList(fakeTransport, data)
  replyDetails(fakeTransport, 1)
  run = runApiTests(targets=(CANDIDATE_TC,), allowsExtraCandidateCall=False)
  assert judgements(run) == {"TC-API-026": PASS}
  assert sentPaths(fakeTransport) == paths(IDS[1])


@pytest.mark.parametrize("value", [None, 0, "false"], ids=repr)
def test_unspecifiedPermissionDoesNotSendCandidate(runApiTests, fakeTransport, value):
  replyList(fakeTransport, candidateList(4))
  fakeTransport.reply()
  run = runApiTests(targets=(CANDIDATE_TC,), allowsExtraCandidateCall=value)
  assert judgements(run) == {"TC-API-026": SETUP_ERROR}
  assert sentPaths(fakeTransport) == paths()
