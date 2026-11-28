"""응답 저장소의 Mock 검증: 호출 횟수, 실패·차단 상태 재사용, 조건 구분, 원본 보호, 격리.

대상은 예약 도메인(.invalid)이며 전송은 fakeTransport가 대신한다. 모든 비밀값은 가짜 시험 값이다.
"""

import ast
import logging
from pathlib import Path

import pytest
import requests
from urllib3.exceptions import ReadTimeoutError

from clients.base_client import (
  NO_DATA,
  ApiResult,
  BaseApiClient,
  CallLimiter,
  ExecutionDisabledError,
  JsonParseStatus,
  RequestBlockedError,
  RequestFailureCause,
  TargetBlockedError,
)
from support.masking import MASK
from support.response_store import (
  PreviousFetchError,
  RequestConditionError,
  ResponseStore,
  buildRequestCondition,
)

BASE_URL = "https://api.invalid"
TEST_TIMEOUT_SECONDS = 1.5  # 시험 값(실행 설정 아님)
SECRET = "FakeSecret0123456789"
API_ID = "API-000"
STORE_SOURCE = Path(__file__).resolve().parents[2] / "support" / "response_store.py"


def makeClient(isExecutionEnabled: bool = True) -> BaseApiClient:
  # 활성 Client에 필요한 호출 제한의 시험 값(실행값 아님)
  return BaseApiClient(
    BASE_URL,
    TEST_TIMEOUT_SECONDS,
    isExecutionEnabled=isExecutionEnabled,
    callLimiter=CallLimiter(100, 0),
  )


@pytest.fixture
def client():
  with makeClient() as instance:
    yield instance


class CountingFetch:
  """Client 호출 횟수를 세는 fetch."""

  def __init__(self, action) -> None:
    self.action = action
    self.count = 0

  def __call__(self):
    self.count += 1
    return self.action()


def condition(path: str = "/items", params=None, accountLabel=None, apiId=API_ID, excluded=()):
  return buildRequestCondition(
    apiId, path, params, accountLabel=accountLabel, excludedKeys=excluded
  )


def clientFetch(client, path: str = "/items", params=None) -> CountingFetch:
  return CountingFetch(lambda: client.get(API_ID, path, params=params))


def makeResult(data=None, apiId: str = API_ID) -> ApiResult:
  return ApiResult(
    apiId=apiId,
    elapsedSeconds=0.0,
    statusCode=200,
    headers={"X-Probe": "value"},
    data=data,
    parseStatus=JsonParseStatus.PARSED,
  )


# 호출 횟수와 성공·실패 저장


def test_fetchIsLazyAndHappensOnce(responseStore, client, fakeTransport):
  fakeTransport.reply(200, b'{"data": [1]}')
  fetch = clientFetch(client)
  key = condition()
  assert fetch.count == 0
  results = [responseStore.getOrFetch(key, fetch) for _ in range(4)]
  assert fetch.count == 1
  assert len(fakeTransport.sent) == 1
  assert all(result == results[0] for result in results)
  assert results[-1].data == {"data": [1]}


@pytest.mark.parametrize("status", [404, 500])
def test_errorStatusIsStored(responseStore, client, fakeTransport, status):
  fakeTransport.reply(status, b'{"error_code": 1}')
  fetch = clientFetch(client)
  statuses = [responseStore.getOrFetch(condition(), fetch).statusCode for _ in range(3)]
  assert statuses == [status] * 3
  assert (fetch.count, len(fakeTransport.sent)) == (1, 1)


def test_requestFailureIsStored(responseStore, client, fakeTransport):
  fakeTransport.fail(lambda pool, conn, path: ReadTimeoutError(pool, path, "시험 지연"))
  fetch = clientFetch(client)
  results = [responseStore.getOrFetch(condition(), fetch) for _ in range(3)]
  assert [result.failureCause for result in results] == [RequestFailureCause.TIMEOUT] * 3
  assert all(result.hasResponse is False and result.data is NO_DATA for result in results)
  assert (fetch.count, len(fakeTransport.sent)) == (1, 1)


def test_parseFailureKeepsNoDataIdentity(responseStore, client, fakeTransport):
  fakeTransport.reply(200, b"not json")
  fetch = clientFetch(client)
  for _ in range(2):
    result = responseStore.getOrFetch(condition(), fetch)
    assert result.parseStatus is JsonParseStatus.FAILED
    assert result.data is NO_DATA
    assert result.body == b"not json"
  assert fetch.count == 1


@pytest.mark.parametrize("data", [None, [], {}, 0, False, ""])
def test_emptyValuesAreStoredAsIs(responseStore, data):
  fetch = CountingFetch(lambda: makeResult(data))
  for _ in range(2):
    stored = responseStore.getOrFetch(condition(), fetch).data
    assert type(stored) is type(data) and stored == data
  assert fetch.count == 1


# 원본 보호


def test_callerChangesDoNotReachStoredResponse(responseStore, client, fakeTransport):
  fakeTransport.reply(200, b'{"data": [{"id": 1}]}', {"X-Probe": "value"})
  fetch = clientFetch(client)
  for _ in range(3):
    result = responseStore.getOrFetch(condition(), fetch)
    assert result.data == {"data": [{"id": 1}]}
    assert result.headers["x-probe"] == "value"
    result.data["data"][0]["id"] = 999
    result.data["data"].append({"id": 2})
    result.headers["X-Probe"] = "changed"
    del result.headers["x-probe"]
  assert fetch.count == 1


# 조건 구분


@pytest.mark.parametrize(
  "other",
  [
    {"apiId": "API-999"},
    {"path": "/items/2"},
    {"params": {"offset": 100, "limit": 100}},
    {"params": {"offset": 0}},
    {"params": {"offset": 0, "limit": 100, "extra": ""}},
    {"accountLabel": "accountB"},
    {"accountLabel": None},
  ],
)
def test_differentConditionIsFetchedSeparately(responseStore, other):
  base = {"params": {"offset": 0, "limit": 100}, "accountLabel": "accountA"}
  changed = {**base, **other}
  first = CountingFetch(lambda: makeResult("first"))
  second = CountingFetch(lambda: makeResult("second", changed.get("apiId", API_ID)))
  assert responseStore.getOrFetch(condition(**base), first).data == "first"
  assert responseStore.getOrFetch(condition(**changed), second).data == "second"
  assert responseStore.getOrFetch(condition(**base), first).data == "first"
  assert (first.count, second.count) == (1, 1)


@pytest.mark.parametrize(
  "params",
  [
    {"limit": 100, "offset": 0},
    {"offset": "0", "limit": "100"},
    {"offset": 0, "limit": 100, "unused": None},
    [("offset", 0), ("limit", 100)],
    {"offset": [0], "limit": 100},
  ],
)
def test_equivalentParamsShareCondition(params):
  assert condition(params=params) == condition(params={"offset": 0, "limit": 100})


def test_repeatedKeyOrderIsMeaningful():
  assert condition(params={"tag": [1, 2]}) != condition(params={"tag": [2, 1]})
  assert condition(params=[("tag", 1), ("tag", 2)]) == condition(params={"tag": [1, 2]})


def test_volatileNumericKeyIsExcluded(responseStore, client, fakeTransport):
  fakeTransport.reply(200, b'{"data": 1}')
  fetches = []
  for volatileKey in ("1700000000001", "1700000000002"):  # 통제된 시험 값
    params = {volatileKey: "", "offset": 0}
    fetch = clientFetch(client, params=params)
    fetches.append(fetch)
    responseStore.getOrFetch(condition(params=params, excluded=[volatileKey]), fetch)
  assert [fetch.count for fetch in fetches] == [1, 0]
  [sent] = fakeTransport.sent
  assert sent.path == "/items?1700000000001=&offset=0"


def test_numericKeyIsMeaningfulUnlessExcluded():
  assert condition(params={"1700000000001": ""}) != condition(params={"1700000000002": ""})


@pytest.mark.parametrize(
  "params, excluded",
  [
    ({"offset": ""}, ["offset"]),
    ({"100": "x"}, ["100"]),
    ({"100": ["", ""]}, ["100"]),
    ({"offset": 0}, ["100"]),
    ({"100": None}, ["100"]),
    ({"100": ""}, "100"),
    ({"100": ""}, [100]),
    ({"１００": ""}, ["１００"]),
  ],
)
def test_onlyEmptyNumericKeyCanBeExcluded(params, excluded):
  with pytest.raises(RequestConditionError):
    condition(params=params, excluded=excluded)


@pytest.mark.parametrize(
  "params", ["offset=0", b"offset=0", [("offset",)], {1: ""}, {"a": {"b": 1}}, {"a": b"x"}]
)
def test_unsupportedParamsAreRejected(params):
  with pytest.raises(RequestConditionError):
    condition(params=params)


def test_accountLabelMustBeStatedExplicitly():
  with pytest.raises(TypeError):
    buildRequestCondition(API_ID, "/items")


def test_conditionReprHidesParamsAndAccount():
  text = repr(condition(params={"token": SECRET}, accountLabel="accountA"))
  assert SECRET not in text and "accountA" not in text


# 차단 상태


def blockDisabled(fakeTransport):
  return makeClient(isExecutionEnabled=False), "/items", ExecutionDisabledError, 0


def blockInitialTarget(fakeTransport):
  return makeClient(), "//other.invalid/items", TargetBlockedError, 0


def blockRedirect(fakeTransport):
  fakeTransport.redirect("https://other.invalid/next?token=" + SECRET)
  return makeClient(), "/items", TargetBlockedError, 1


def blockUnparsableRedirect(fakeTransport):
  fakeTransport.redirect("https://[broken")
  return makeClient(), "/items", TargetBlockedError, 1


@pytest.mark.parametrize(
  "prepare", [blockDisabled, blockInitialTarget, blockRedirect, blockUnparsableRedirect]
)
def test_blockedStateIsStoredAndReplayed(responseStore, fakeTransport, caplog, prepare):
  client, path, errorType, expectedSent = prepare(fakeTransport)
  fetch = clientFetch(client, path)
  key = condition(path)
  raised = []
  with client:
    for _ in range(3):
      with pytest.raises(RequestBlockedError) as info:
        responseStore.getOrFetch(key, fetch)
      raised.append(info.value)
      assert len(fakeTransport.sent) == expectedSent
  assert fetch.count == 1
  first = raised[0]
  for replayed in raised[1:]:
    assert replayed is not first
    assert type(replayed) is errorType
    assert replayed.args == first.args
    assert str(replayed) == str(first)
    assert vars(replayed) == vars(first)
    assert replayed.__cause__ is None
  assert raised[1] is not raised[2]
  if errorType is TargetBlockedError:
    assert {error.isRedirect for error in raised} == {expectedSent == 1}
    assert raised[-1].reason and raised[-1].target
  assert "차단 상태 재사용" in caplog.text
  assert SECRET not in caplog.text


def test_blockedStateSurvivesChangesByCaller(responseStore):
  def fetch():
    raise TargetBlockedError("시험 사유", "https://other.invalid")

  for _ in range(3):
    with pytest.raises(TargetBlockedError) as info:
      responseStore.getOrFetch(condition(), fetch)
    assert (info.value.reason, info.value.isRedirect) == ("시험 사유", False)
    info.value.reason = "바꾼 값"
    info.value.isRedirect = True


def test_blockedStateIsNotSharedWithOtherConditions(responseStore, client, fakeTransport):
  fakeTransport.redirect("https://other.invalid/next")
  fakeTransport.reply(200, b'{"data": 1}')
  fakeTransport.reply(200, b'{"data": 2}')
  blocked = clientFetch(client, "/blocked")
  with pytest.raises(TargetBlockedError):
    responseStore.getOrFetch(condition("/blocked"), blocked)
  otherPath = clientFetch(client, "/other")
  assert responseStore.getOrFetch(condition("/other"), otherPath).data == {"data": 1}
  otherParams = clientFetch(client, "/blocked", {"offset": 1})
  key = condition("/blocked", {"offset": 1})
  assert responseStore.getOrFetch(key, otherParams).data == {"data": 2}
  with pytest.raises(TargetBlockedError):
    responseStore.getOrFetch(condition("/blocked"), blocked)
  assert (blocked.count, otherPath.count, otherParams.count) == (1, 1, 1)
  assert len(fakeTransport.sent) == 3


def test_blockedStateIsNotTurnedIntoResultOrNetworkError(responseStore):
  with makeClient(isExecutionEnabled=False) as client:
    for _ in range(2):
      try:
        responseStore.getOrFetch(condition(), clientFetch(client))
      except (OSError, requests.exceptions.RequestException):
        pytest.fail("차단이 네트워크 오류로 전달됨")
      except ExecutionDisabledError:
        continue
      pytest.fail("차단이 결과 객체로 바뀜")


# 차단 이외의 예외


@pytest.mark.parametrize("errorType", [KeyError, ValueError, RuntimeError, OSError])
def test_unexpectedErrorIsRaisedAndNotRetried(responseStore, errorType, caplog):
  original = errorType(f"token={SECRET}")

  def action():
    raise original

  fetch = CountingFetch(action)
  with pytest.raises(errorType) as first:
    responseStore.getOrFetch(condition(), fetch)
  assert first.value is original
  for _ in range(2):
    with pytest.raises(PreviousFetchError) as replayed:
      responseStore.getOrFetch(condition(), fetch)
    message = str(replayed.value)
    assert errorType.__name__ in message
    assert SECRET not in message and MASK in message
    assert not isinstance(replayed.value, (RequestBlockedError, OSError, AssertionError))
  assert fetch.count == 1
  assert SECRET not in caplog.text


def test_interruptedFetchIsNotRetried(responseStore):
  class Interrupted(BaseException):
    pass

  def action():
    raise Interrupted

  fetch = CountingFetch(action)
  with pytest.raises(Interrupted):
    responseStore.getOrFetch(condition(), fetch)
  with pytest.raises(PreviousFetchError):
    responseStore.getOrFetch(condition(), fetch)
  assert fetch.count == 1


def test_reentrantFetchDoesNotStartSecondCall(responseStore):
  inner = CountingFetch(makeResult)

  def action():
    return responseStore.getOrFetch(condition(), inner)

  with pytest.raises(PreviousFetchError):
    responseStore.getOrFetch(condition(), action)
  assert inner.count == 0


@pytest.mark.parametrize(
  "returned, errorType", [(None, TypeError), (makeResult(apiId="API-999"), ValueError)]
)
def test_wrongFetchResultIsError(responseStore, returned, errorType):
  fetch = CountingFetch(lambda: returned)
  with pytest.raises(errorType):
    responseStore.getOrFetch(condition(), fetch)
  with pytest.raises(PreviousFetchError):
    responseStore.getOrFetch(condition(), fetch)
  assert fetch.count == 1


def test_reuseIsLoggedAtInfo(responseStore, caplog):
  caplog.set_level(logging.INFO)
  for _ in range(2):
    responseStore.getOrFetch(condition(), makeResult)
  assert [
    record.levelno for record in caplog.records if "응답 재사용" in record.getMessage()
  ] == [logging.INFO]


# 시나리오 격리와 fixture 연결


def test_storesDoNotShareState():
  first, second = ResponseStore(), ResponseStore()
  assert first.getOrFetch(condition(), lambda: makeResult("first")).data == "first"
  assert second.getOrFetch(condition(), lambda: makeResult("second")).data == "second"


@pytest.mark.parametrize("scenario", ["scenarioA", "scenarioB", "scenarioC"])
def test_mockScenariosDoNotMix(responseStore, scenario):
  fetch = CountingFetch(lambda: makeResult(scenario))
  assert responseStore.getOrFetch(condition(), fetch).data == scenario
  assert fetch.count == 1


SESSION_PROBE = '''
import pytest

from clients.base_client import ApiResult, ExecutionDisabledError, BaseApiClient
from support.response_store import buildRequestCondition

CALLS = []
STORES = []
KEY = buildRequestCondition("API-000", "/items", accountLabel=None)
BLOCKED_KEY = buildRequestCondition("API-000", "/blocked", accountLabel=None)


def fetch():
  CALLS.append("ok")
  return ApiResult(apiId="API-000", elapsedSeconds=0.0, statusCode=200, data=@VALUE@)


def fetchBlocked():
  CALLS.append("blocked")
  with BaseApiClient("https://api.invalid", 1.0) as client:
    return client.get("API-000", "/blocked")


def useStore(responseStore):
  STORES.append(responseStore)
  assert responseStore.getOrFetch(KEY, fetch).data == @VALUE@
  with pytest.raises(ExecutionDisabledError):
    responseStore.getOrFetch(BLOCKED_KEY, fetchBlocked)


def test_sharedFirst(responseStore):
  """TC-API-901 시험용 TC ID."""
  useStore(responseStore)


def test_sharedSecond(responseStore):
  """TC-API-902 시험용 TC ID."""
  useStore(responseStore)


def test_sharedThird(responseStore):
  """TC-API-903 시험용 TC ID."""
  useStore(responseStore)


def test_counts():
  """TC-API-904 시험용 TC ID."""
  assert CALLS == ["ok", "blocked"]
  assert len({id(store) for store in STORES}) == 1
'''


def test_sessionFixtureSharesWithinRunOnly(nestedProject):
  """실제 conftest.py의 fixture는 한 실행 안에서 공유하고 다음 실행과는 섞이지 않는다."""
  testFile = nestedProject.path / "tests" / "api" / "test_probe.py"
  for value in ("'firstRun'", "'secondRunValue'"):
    testFile.write_text(SESSION_PROBE.replace("@VALUE@", value), encoding="utf-8")
    nestedProject.runpytest_inprocess("-p", "no:cacheprovider").assert_outcomes(passed=4)


# 판정 코드가 없어야 한다


def test_storeCodeHasNoJudgement():
  tree = ast.parse(STORE_SOURCE.read_text(encoding="utf-8"))
  imported = {
    (node.module if isinstance(node, ast.ImportFrom) else alias.name).split(".")[0]
    for node in ast.walk(tree)
    if isinstance(node, (ast.Import, ast.ImportFrom))
    for alias in node.names
  }
  assert "pytest" not in imported
  assert not [node for node in ast.walk(tree) if isinstance(node, ast.Assert)]
  names = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
  # blocked는 저장 상태의 필드 이름이므로 기록기 호출 이름에서 제외한다.
  assert not names & {"skip", "fail", "xfail", "sleep", "notApplicable"}
