"""--live 옵션의 Mock 검증.

외부에 연결하는 검증은 하지 않는다. 임시 프로젝트의 '허용' 경로는 바깥 실행의 차단 장치가
받아내는지로 확인하며, 대상은 예약 도메인(.invalid)의 이름 조회뿐이다.
"""

import pytest

from config import settings

# 임시 프로젝트의 ini. 차단 장치(network_guard)를 불러와야 실행할 수 있다.
NESTED_ADDOPTS = "--import-mode=importlib -p network_guard"
FAKE_HOST = "external.invalid"

# 실행 설정 확인을 통과시키기 위한 시험 값(실행값 아님)
TEST_RUN_SETTINGS = settings.RunSettings(
  timeoutSeconds=1,
  compareTargetCount=1,
  maxCallCount=3,
  maxRetryCount=0,
  callIntervalSeconds=0,
  allowsExtraCandidateCall=False,
)

# 임시 프로젝트의 차단 장치가 직접 차단했는지 확인하는 테스트
BLOCKED_BY_INNER = """
import socket
import pytest

def test_blocked(networkGuard):
  \"\"\"TC-API-901 시험용 TC ID(tests/api에 필요).\"\"\"
  assert networkGuard.isAllowed is False
  with pytest.raises(networkGuard.blockedError):
    socket.getaddrinfo("external.invalid", 443)
  assert len(networkGuard.consumeAttempts()) == 1
"""

# 임시 프로젝트의 차단 장치가 통과시킨 경우. 호출은 바깥 차단 장치에서 멈춘다.
ALLOWED_BY_INNER = """
import socket

def test_allowed(networkGuard):
  \"\"\"TC-API-902 시험용 TC ID(tests/api에 필요).\"\"\"
  assert networkGuard.isAllowed is True
  try:
    socket.getaddrinfo("external.invalid", 443)
  except RuntimeError:
    pass
  else:
    raise AssertionError("바깥 차단 장치가 동작하지 않음")
  assert networkGuard.consumeAttempts() == []
"""


def writeTest(project: pytest.Pytester, relativePath: str, source: str) -> None:
  (project.path / relativePath).write_text(source, encoding="utf-8")


def assertNotStarted(result: pytest.RunResult) -> None:
  """사용법 오류로 끝났고 수집과 테스트 실행이 시작되지 않았는지 확인한다."""
  assert result.ret == pytest.ExitCode.USAGE_ERROR
  output = result.stdout.str()
  assert "collected" not in output
  assert "passed" not in output


@pytest.fixture
def testRunSettings(monkeypatch):
  monkeypatch.setattr(settings, "RUN_SETTINGS", TEST_RUN_SETTINGS)


@pytest.mark.parametrize("testDir", ["mock", "api"])
def test_defaultRunIsBlocked(nestedProject, testDir):
  writeTest(nestedProject, f"tests/{testDir}/test_default.py", BLOCKED_BY_INNER)
  result = nestedProject.runpytest_inprocess()
  result.assert_outcomes(passed=1)
  result.stdout.fnmatch_lines(["실행 모드: Mock*"])


@pytest.mark.parametrize("name", ["LIVE", "PYTEST_LIVE", "API_LIVE", "RUN_LIVE"])
def test_environmentVariableDoesNotEnableLive(nestedProject, monkeypatch, name):
  monkeypatch.setenv(name, "1")
  writeTest(nestedProject, "tests/api/test_default.py", BLOCKED_BY_INNER)
  nestedProject.runpytest_inprocess().assert_outcomes(passed=1)


def test_addoptsEnvironmentCannotEnableLive(nestedProject, monkeypatch, testRunSettings):
  monkeypatch.setenv("PYTEST_ADDOPTS", "--live")
  writeTest(nestedProject, "tests/api/test_default.py", ALLOWED_BY_INNER)
  result = nestedProject.runpytest_inprocess()
  assertNotStarted(result)
  result.stderr.fnmatch_lines(["*명령행에서 직접 지정해야 합니다*"])


def test_iniAddoptsCannotEnableLive(nestedProject, testRunSettings):
  nestedProject.makeini(f"[pytest]\naddopts = {NESTED_ADDOPTS} --live\n")
  writeTest(nestedProject, "tests/api/test_default.py", ALLOWED_BY_INNER)
  result = nestedProject.runpytest_inprocess()
  assertNotStarted(result)


def test_liveStopsWhenSettingsMissing(nestedProject, monkeypatch):
  monkeypatch.setattr(settings, "RUN_SETTINGS", settings.RunSettings())
  writeTest(nestedProject, "tests/api/test_default.py", ALLOWED_BY_INNER)
  result = nestedProject.runpytest_inprocess("--live")
  assertNotStarted(result)
  result.stderr.fnmatch_lines([
    "*누락: timeoutSeconds, compareTargetCount, maxCallCount, maxRetryCount, callIntervalSeconds, "
    "allowsExtraCandidateCall*"
  ])


def test_liveReportsOnlyMissingNames(nestedProject, monkeypatch):
  partial = settings.RunSettings(
    compareTargetCount=1, maxCallCount=3, maxRetryCount=0, callIntervalSeconds=0,
    allowsExtraCandidateCall=False,
  )
  monkeypatch.setattr(settings, "RUN_SETTINGS", partial)
  writeTest(nestedProject, "tests/api/test_default.py", ALLOWED_BY_INNER)
  result = nestedProject.runpytest_inprocess("--live")
  assertNotStarted(result)
  result.stderr.fnmatch_lines(["*누락: timeoutSeconds"])
  assert "compareTargetCount" not in result.stderr.str()


def test_liveKeepsMockTestsBlocked(nestedProject, testRunSettings):
  writeTest(nestedProject, "tests/mock/test_blocked.py", BLOCKED_BY_INNER)
  result = nestedProject.runpytest_inprocess("--live")
  result.assert_outcomes(passed=1)
  result.stdout.fnmatch_lines(["실행 모드: --live*실행 승인을 대체하지 않음*"])


def test_liveKeepsTestsOutsideApiBlocked(nestedProject, testRunSettings):
  writeTest(nestedProject, "tests/test_outside.py", BLOCKED_BY_INNER)
  nestedProject.runpytest_inprocess("--live").assert_outcomes(passed=1)


def test_liveKeepsCollectionBlocked(nestedProject, testRunSettings):
  writeTest(
    nestedProject,
    "tests/api/test_import.py",
    "import socket\nsocket.getaddrinfo('external.invalid', 443)\ndef test_none():\n  pass\n",
  )
  result = nestedProject.runpytest_inprocess("--live")
  assert result.ret != pytest.ExitCode.OK
  result.stdout.fnmatch_lines(["*테스트 수집 중 차단된 외부 통신 시도 1건*"])


def test_liveAllowsOnlyApiTests(nestedProject, networkGuard, testRunSettings):
  """api 테스트만 임시 프로젝트의 차단을 통과하고, 뒤이은 mock 테스트는 다시 차단된다."""
  writeTest(nestedProject, "tests/api/test_allowed.py", ALLOWED_BY_INNER)
  writeTest(nestedProject, "tests/mock/test_blocked.py", BLOCKED_BY_INNER)

  result = nestedProject.runpytest_inprocess("--live")
  # 바깥 장치에 도달한 시도를 소비해 이 테스트의 의도한 검증으로 처리한다.
  reachedOuter = networkGuard.consumeAttempts()
  result.assert_outcomes(passed=2)
  assert [(item.operation, item.target) for item in reachedOuter] == [
    ("getaddrinfo", f"{FAKE_HOST}:443")
  ]


def test_liveKeepsApiTeardownBlocked(nestedProject, testRunSettings):
  writeTest(
    nestedProject,
    "tests/api/test_teardown.py",
    "import socket, pytest\n"
    "@pytest.fixture\n"
    "def sendingAtExit(networkGuard):\n"
    "  yield\n"
    "  assert networkGuard.isAllowed is False\n"
    "  socket.getaddrinfo('external.invalid', 443)\n"
    "def test_ok(sendingAtExit):\n"
    "  '''TC-API-903 시험용 TC ID(tests/api에 필요).'''\n"
    "  pass\n",
  )
  result = nestedProject.runpytest_inprocess("--live")
  result.assert_outcomes(passed=1, errors=1)


def test_liveHelpStatesApprovalIsStillRequired(nestedProject):
  result = nestedProject.runpytest_inprocess("--help")
  helpText = " ".join(result.stdout.str().split())
  assert "--live" in helpText
  assert "실행 승인을 대체하지 않는다" in helpText


@pytest.mark.parametrize(("sourceDir", "linkDir"), [("api", "mock"), ("mock", "api")])
def test_symlinkAcrossBoundaryIsNotAllowed(nestedProject, testRunSettings, sourceDir, linkDir):
  """원래 경로와 실제 경로 중 하나라도 tests/api 밖이면 차단한다."""
  target = nestedProject.path / "tests" / sourceDir / "sharedCase.py"
  target.write_text(BLOCKED_BY_INNER, encoding="utf-8")
  (nestedProject.path / "tests" / linkDir / "test_link.py").symlink_to(target)
  nestedProject.runpytest_inprocess("--live").assert_outcomes(passed=1)
