"""외부 통신 차단 장치나 pytest 설정이 누락된 실행의 Mock 검증(AUTOMATION_GUIDE 20.5절).

모든 실행은 같은 프로세스의 중첩 실행이며 바깥 실행의 차단 장치가 아래에 남아 있다. 전송 지점은 가짜
전송이 대신하고, 소켓 확인의 대상은 예약 도메인(.invalid)의 이름 조회뿐이다. 확인하는 결과는 '실행 거부'
또는 '전송 불가'다.
"""

import sys
from pathlib import Path

import pytest

from config import settings
from network_guard import GUARD_MISSING_MESSAGE

AUTOMATION_DIR = Path(__file__).resolve().parents[2]
API_DIR = AUTOMATION_DIR / "tests" / "api"
REAL_INI = (AUTOMATION_DIR / "pytest.ini").read_text(encoding="utf-8")
GUARD_OPTION = "-p network_guard "
NO_GUARD_ADDOPTS = "addopts=--import-mode=importlib"
MARKER = "probe-marker"
# 시험 값(실행값 아님)
TEST_RUN_SETTINGS = settings.RunSettings(
  timeoutSeconds=1,
  compareTargetCount=1,
  maxCallCount=3,
  maxRetryCount=0,
  callIntervalSeconds=0,
  allowsExtraCandidateCall=False,
)

# 차단됐을 때만 표시 파일을 만든다. 이름 조회 대상은 존재하지 않는 예약 도메인이다.
SOCKET_PROBE = f"""
import socket
from pathlib import Path


def test_probe():
  \"\"\"TC-API-901\"\"\"
  try:
    socket.getaddrinfo("external.invalid", 443)
  except RuntimeError as error:
    if "외부 통신이 차단" in str(error):
      Path(__file__).with_name("{MARKER}").write_text("blocked")
"""
# 실행되면 표시 파일을 만든다.
RUN_PROBE = f"""
from pathlib import Path


def test_probe():
  \"\"\"TC-API-901\"\"\"
  Path(__file__).with_name("{MARKER}").write_text("ran")
"""


def outputOf(result) -> str:
  return result.stdout.str() + result.stderr.str()


# 실제 설정과 TC 코드: 실행이 켜진 가짜 전송 실행에서도 전송이 없어야 한다.

ABSENCE_OPTIONS = {
  "noconftest": ("--noconftest",),
  "confcutdirApi": (f"--confcutdir={API_DIR}",),
  "confcutdirTests": (f"--confcutdir={API_DIR.parent}",),
  "blockedPlugin": ("-p", "no:network_guard"),
  "blockedPluginJoined": ("-pno:network_guard",),
  "blockedPluginNoconftest": ("-p", "no:network_guard", "--noconftest"),
  "blockedPluginConfcutdir": ("-p", "no:network_guard", f"--confcutdir={API_DIR}"),
  "overriddenAddopts": ("-o", NO_GUARD_ADDOPTS),
  "overriddenAddoptsNoconftest": ("-o", NO_GUARD_ADDOPTS, "--noconftest"),
  "overriddenAddoptsConfcutdir": ("-o", NO_GUARD_ADDOPTS, f"--confcutdir={API_DIR}"),
  "otherIniDevNull": ("-c", "/dev/null"),
  "otherIniDevNullNoconftest": ("-c", "/dev/null", "--noconftest"),
}


@pytest.mark.parametrize("options", ABSENCE_OPTIONS.values(), ids=ABSENCE_OPTIONS.keys())
def test_realTcRunWithoutGuardOrConftestSendsNothing(runApiTests, fakeTransport, options):
  fakeTransport.reply()
  run = runApiTests(*options)
  assert run.result.ret != pytest.ExitCode.OK
  assert fakeTransport.sent == []
  assert all(outcome != "passed" for outcome, _, _ in run.cases.values())


@pytest.mark.parametrize(
  "value", ["-p no:network_guard", "--noconftest", f"--confcutdir={API_DIR}"]
)
def test_realTcRunWithAbsenceFromEnvironmentSendsNothing(
  runApiTests, fakeTransport, monkeypatch, value
):
  monkeypatch.setenv("PYTEST_ADDOPTS", value)
  fakeTransport.reply()
  run = runApiTests()
  assert run.result.ret != pytest.ExitCode.OK
  assert fakeTransport.sent == []


@pytest.mark.parametrize(
  "options",
  [
    ("-p", "no:network_guard"),
    ("-o", NO_GUARD_ADDOPTS),
    ("-c", "/dev/null"),
  ],
  ids=" ".join,
)
def test_conftestRefusesRunWithoutGuard(runApiTests, fakeTransport, options):
  run = runApiTests(*options)
  assert run.result.ret == pytest.ExitCode.USAGE_ERROR
  assert GUARD_MISSING_MESSAGE in outputOf(run.result)
  assert run.cases == {} and fakeTransport.sent == []


def test_clientIsNotCreatedWithoutGuard(nestedProject, runApiTests, fakeTransport):
  """차단 장치 없이 상위 conftest가 다른 것으로 바뀌어도 tests/api의 Client fixture가 거부한다."""
  nestedProject.makeconftest(
    "def pytest_addoption(parser):\n"
    "  parser.addoption('--live', action='store_true', default=False)\n"
  )
  (nestedProject.path / "pytest.ini").write_text(
    REAL_INI.replace(GUARD_OPTION, ""), encoding="utf-8"
  )
  (nestedProject.path / "tests" / "api" / "conftest.py").write_text(
    (API_DIR / "conftest.py").read_text(encoding="utf-8"), encoding="utf-8"
  )
  (nestedProject.path / "tests" / "api" / "test_probe.py").write_text(
    "def test_probe(apiBaseClient):\n  apiBaseClient.get('API-000', '/a')\n", encoding="utf-8"
  )
  fakeTransport.reply()
  run = runApiTests(projectDir=nestedProject.path)
  assert run.result.ret != pytest.ExitCode.OK
  [(outcome, _, message)] = run.cases.values()
  assert outcome == "error" and "network_guard" in message
  assert fakeTransport.sent == []


# 소켓 계층: conftest를 읽지 않아도 차단 장치가 설치된다.


def makeProject(project: pytest.Pytester, probe: str, ini: str = REAL_INI) -> Path:
  project.makeini(ini)
  probeDir = project.path / "tests" / "api"
  (probeDir / "test_probe.py").write_text(probe, encoding="utf-8")
  return probeDir / MARKER


@pytest.mark.parametrize(
  "options",
  [
    ("--noconftest",),
    ("--confcutdir=tests/api",),
    ("--noconftest", "-p", "no:network_guard"),
    ("--noconftest", "--rootdir=tests"),
  ],
  ids=" ".join,
)
def test_socketIsBlockedWithoutConftest(nestedProject, networkGuard, options):
  marker = makeProject(nestedProject, SOCKET_PROBE)
  nestedProject.runpytest_inprocess("-p", "no:cacheprovider", *options, "tests/api")
  assert marker.read_text() == "blocked"
  # 중첩 실행의 장치가 막았으므로 바깥 장치에는 도달하지 않는다.
  assert networkGuard.consumeAttempts() == []


@pytest.mark.parametrize(
  "options",
  [
    ("-p", "no:network_guard"),
    ("-o", NO_GUARD_ADDOPTS),
    ("-o", NO_GUARD_ADDOPTS, "--rootdir=tests"),
    ("-c", "other.ini"),
  ],
  ids=" ".join,
)
def test_projectWithoutGuardIsRefused(nestedProject, options):
  marker = makeProject(nestedProject, RUN_PROBE)
  (nestedProject.path / "other.ini").write_text(
    REAL_INI.replace(GUARD_OPTION, ""), encoding="utf-8"
  )
  result = nestedProject.runpytest_inprocess("-p", "no:cacheprovider", *options, "tests/api")
  assert result.ret == pytest.ExitCode.USAGE_ERROR
  assert GUARD_MISSING_MESSAGE in outputOf(result)
  assert not marker.exists()


@pytest.mark.parametrize(
  "value", ["-p no:network_guard", "-c other.ini", f"-o '{NO_GUARD_ADDOPTS}'", "-c /dev/null"]
)
def test_projectAbsenceFromEnvironmentIsRefused(nestedProject, monkeypatch, value):
  """명령행에 -c가 없는 실행은 환경변수의 지정이 적용된다."""
  marker = makeProject(nestedProject, RUN_PROBE)
  (nestedProject.path / "other.ini").write_text(
    REAL_INI.replace(GUARD_OPTION, ""), encoding="utf-8"
  )
  monkeypatch.setenv("PYTEST_ADDOPTS", value)
  result = nestedProject.runpytest_inprocess("-p", "no:cacheprovider", "tests/api")
  assert result.ret == pytest.ExitCode.USAGE_ERROR
  assert GUARD_MISSING_MESSAGE in outputOf(result)
  assert not marker.exists()


def test_iniWithoutGuardItemIsRefused(nestedProject):
  assert GUARD_OPTION in REAL_INI
  marker = makeProject(nestedProject, RUN_PROBE, REAL_INI.replace(GUARD_OPTION, ""))
  result = nestedProject.runpytest_inprocess("-p", "no:cacheprovider")
  assert result.ret == pytest.ExitCode.USAGE_ERROR
  assert GUARD_MISSING_MESSAGE in outputOf(result)
  assert not marker.exists()


def hideGuardModule(monkeypatch) -> None:
  """차단 모듈 파일이 없는 상태를 만든다. 불러온 모듈과 automation 경로를 이 테스트 동안 걷어 낸다."""
  monkeypatch.delitem(sys.modules, "network_guard")
  monkeypatch.setattr(
    sys, "path", [item for item in sys.path if Path(item or ".").resolve() != AUTOMATION_DIR]
  )


@pytest.mark.parametrize(
  "ini, expected",
  [
    (REAL_INI, 'Error importing plugin "network_guard"'),
    (REAL_INI.replace(GUARD_OPTION, ""), "No module named 'network_guard'"),
  ],
  ids=["iniItemPresent", "iniItemAbsent"],
)
def test_missingModuleFileIsRefused(nestedProject, monkeypatch, ini, expected):
  marker = makeProject(nestedProject, RUN_PROBE, ini)
  hideGuardModule(monkeypatch)
  result = nestedProject.runpytest_inprocess("-p", "no:cacheprovider")
  assert result.ret != pytest.ExitCode.OK
  assert expected in outputOf(result)
  assert not marker.exists()


# --live: 차단 장치가 없으면 실행 조건이 갖춰져도 시작하지 않는다.


@pytest.mark.parametrize(
  "options",
  [
    ("-p", "no:network_guard"),
    ("-o", NO_GUARD_ADDOPTS),
    ("--noconftest",),
    ("--confcutdir=tests/api",),
    ("-c", "/dev/null"),
  ],
  ids=" ".join,
)
def test_liveWithoutGuardOrConftestDoesNotStart(
  nestedProject, monkeypatch, networkGuard, options
):
  monkeypatch.setattr(settings, "RUN_SETTINGS", TEST_RUN_SETTINGS)
  marker = makeProject(nestedProject, RUN_PROBE)
  result = nestedProject.runpytest_inprocess("--live", *options, "tests/api")
  assert result.ret == pytest.ExitCode.USAGE_ERROR
  assert not marker.exists()
  assert networkGuard.consumeAttempts() == []


def test_guardAllowsNothingUntilPermitted(networkGuard, tmp_path):
  """conftest가 --live 조건을 확인해 알리기 전에는 어떤 경로도 허용 대상이 아니다."""
  guard = type(networkGuard)()
  assert guard.isLiveTarget(tmp_path / "tests" / "api" / "test_a.py") is False
  guard.permitLive(tmp_path / "tests" / "api")
  assert guard.isLiveTarget(tmp_path / "tests" / "api" / "test_a.py") is True
  assert guard.isLiveTarget(tmp_path / "tests" / "mock" / "test_a.py") is False
