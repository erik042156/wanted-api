"""API-001 Client와 tests/api 실행 연결의 Mock 검증(AUTOMATION_GUIDE 6, 9, 20.1절).

외부에 연결하지 않는다. Client는 가짜 전송 지점으로, 실행 연결은 임시 프로젝트와 수집 전용 실행으로
확인한다. TC-API-9xx는 시험용 ID이며 승인된 TC가 아니다.
"""

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

from clients.base_client import BaseApiClient, CallLimiter, ExecutionDisabledError
from clients.recommended_group_client import (
  API_ID,
  RECOMMENDED_GROUP_PATH,
  RecommendedGroupClient,
)
from config import settings
from config.tc_catalog import TC_CATALOG

AUTOMATION_DIR = Path(__file__).resolve().parents[2]
API_CONFTEST = AUTOMATION_DIR / "tests" / "api" / "conftest.py"
TEST_BASE_URL = "https://api.invalid"
# 시험 값(실행값 아님)
TEST_RUN_SETTINGS = settings.RunSettings(
  timeoutSeconds=7,
  compareTargetCount=1,
  maxCallCount=3,
  maxRetryCount=0,
  callIntervalSeconds=0,
  allowsExtraCandidateCall=False,
)

PROBE = """
import socket


def test_probe(recommendedGroupClient, apiBaseClient, networkGuard):
  \"\"\"TC-API-901\"\"\"
  assert apiBaseClient.session.isExecutionEnabled is True
  assert apiBaseClient.session.timeoutSeconds == 1.0
  # 가짜 전송 실행에서도 외부 통신 차단은 유지된다.
  assert networkGuard.isAllowed is False
  result = recommendedGroupClient.getRecommendedGroup()
  assert result.statusCode == 200
"""


def makeLimiter() -> CallLimiter:
  # 활성 Client에 필요한 호출 제한의 시험 값(실행값 아님)
  return CallLimiter(100, 0)


def loadApiConftest():
  """실행 정책 함수를 확인하기 위해 별도 이름으로 읽는다."""
  spec = importlib.util.spec_from_file_location("apiConftestUnderTest", API_CONFTEST)
  module = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(module)
  return module


def fakeConfig(isLive: bool, plugins=()):
  return SimpleNamespace(
    getoption=lambda name: {"--live": isLive}[name],
    pluginmanager=SimpleNamespace(get_plugins=lambda: list(plugins)),
  )


def makeProbeProject(project: pytest.Pytester, source: str) -> Path:
  (project.path / "pytest.ini").write_text(
    (AUTOMATION_DIR / "pytest.ini").read_text(encoding="utf-8"), encoding="utf-8"
  )
  (project.path / "tests" / "api" / "conftest.py").write_text(
    API_CONFTEST.read_text(encoding="utf-8"), encoding="utf-8"
  )
  (project.path / "tests" / "api" / "test_probe.py").write_text(source, encoding="utf-8")
  return project.path


@pytest.mark.parametrize("headers", [None, {"X-Probe": "probe"}], ids=["default", "injected"])
def test_requestIsComposedAsApproved(fakeTransport, headers):
  fakeTransport.reply(200, b"{}")
  with BaseApiClient(settings.BASE_URL, 3.0, True, callLimiter=makeLimiter()) as baseClient:
    result = RecommendedGroupClient(baseClient, headers).getRecommendedGroup()
    defaultHeaders = dict(baseClient.session.headers)
  [sent] = fakeTransport.sent
  assert (sent.scheme, sent.host, sent.port) == ("https", "www.wanted.co.kr", 443)
  # Query Parameter가 없어야 한다.
  assert (sent.method, sent.path) == (
    "GET", "/api/chaos/recruit/v1/positions/recommended-group"
  )
  assert (sent.connectTimeout, sent.readTimeout) == (3.0, 3.0)
  # 지정하지 않으면 Requests 기본 Header만 보내고, 지정하면 그대로 더한다. 인증 값은 만들지 않는다.
  assert sent.headers == {**defaultHeaders, **(headers or {})}
  assert (result.apiId, API_ID) == ("API-001", "API-001")
  assert RECOMMENDED_GROUP_PATH == sent.path


def test_clientReturnsResultWithoutJudging(fakeTransport):
  fakeTransport.reply(500, b"not json")
  with BaseApiClient(TEST_BASE_URL, 1.0, True, callLimiter=makeLimiter()) as baseClient:
    result = RecommendedGroupClient(baseClient).getRecommendedGroup()
  assert result.statusCode == 500


def test_disabledClientDoesNotSend(fakeTransport):
  with BaseApiClient(TEST_BASE_URL, 1.0) as baseClient:
    with pytest.raises(ExecutionDisabledError):
      RecommendedGroupClient(baseClient).getRecommendedGroup()
  assert fakeTransport.sent == []


def test_endpointIsDefinedOnlyInClient():
  owners = [
    path.relative_to(AUTOMATION_DIR).as_posix()
    for path in AUTOMATION_DIR.rglob("*.py")
    if "mock" not in path.parts and "recommended-group" in path.read_text(encoding="utf-8")
  ]
  assert owners == ["clients/recommended_group_client.py"]


@pytest.mark.parametrize("plugins", [(), (SimpleNamespace(runsTcWithFakeTransport="true"),)])
def test_defaultPolicyIsDisabled(monkeypatch, plugins):
  # 실행 설정이 채워져 있어도 --live가 없으면 비활성이다.
  monkeypatch.setattr(settings, "RUN_SETTINGS", TEST_RUN_SETTINGS)
  module = loadApiConftest()
  assert module.resolveExecutionPolicy(fakeConfig(False, plugins)).isExecutionEnabled is False


def test_livePolicyUsesConfiguredTimeout(monkeypatch):
  monkeypatch.setattr(settings, "RUN_SETTINGS", TEST_RUN_SETTINGS)
  module = loadApiConftest()
  assert module.resolveExecutionPolicy(fakeConfig(True)) == (True, 7)


def test_livePolicyRequiresSettings(monkeypatch):
  monkeypatch.setattr(settings, "RUN_SETTINGS", settings.RunSettings())
  module = loadApiConftest()
  with pytest.raises(settings.ConfigurationError):
    module.resolveExecutionPolicy(fakeConfig(True))


def test_fakeTransportPolicyCannotBeLive():
  module = loadApiConftest()
  mockRun = SimpleNamespace(runsTcWithFakeTransport=True, timeoutSeconds=2.0)
  assert module.resolveExecutionPolicy(fakeConfig(False, [mockRun])) == (True, 2.0)
  with pytest.raises(pytest.UsageError):
    module.resolveExecutionPolicy(fakeConfig(True, [mockRun]))


def test_fakeTransportRunExecutesTcCode(nestedProject, runApiTests, fakeTransport):
  fakeTransport.reply(200, b"{}")
  projectDir = makeProbeProject(nestedProject, PROBE)
  run = runApiTests(projectDir=projectDir)
  run.result.assert_outcomes(passed=1)
  assert [sent.host for sent in fakeTransport.sent] == ["www.wanted.co.kr"]


def test_defaultRunDeselectsApiTests(pytester, fakeTransport):
  """실제 automation 설정에서 옵션 없이 실행하면 tests/api는 실행되지 않는다(skip 아님)."""
  junitPath = pytester.path / "junit.xml"
  result = pytester.runpytest_inprocess(
    "-c", str(AUTOMATION_DIR / "pytest.ini"), "--rootdir", str(AUTOMATION_DIR),
    "-p", "no:cacheprovider", f"--junitxml={junitPath}", str(AUTOMATION_DIR / "tests" / "api"),
  )
  # 구현한 TC 전체(카탈로그와의 일치는 test_tc_catalog가 확인)가 미실행이어야 한다.
  tcIds = sorted(TC_CATALOG)
  result.assert_outcomes(deselected=len(tcIds))
  result.stdout.fnmatch_lines([
    f"*대상 TC {len(tcIds)} *미판정 0 | 미실행 {len(tcIds)} *",
    f"미실행: {', '.join(tcIds)}",
  ])
  assert "<testcase" not in junitPath.read_text(encoding="utf-8")
  assert fakeTransport.sent == []


def test_defaultRunLeavesProbeUnsent(nestedProject, fakeTransport):
  """가짜 전송 실행기가 없으면 임시 프로젝트의 TC도 선택 해제되고 전송하지 않는다."""
  makeProbeProject(nestedProject, PROBE)
  result = nestedProject.runpytest_inprocess("-p", "no:cacheprovider")
  result.assert_outcomes(deselected=1)
  result.stdout.fnmatch_lines(["*미실행 1*", "미실행: TC-API-901"])
  assert fakeTransport.sent == []
