"""실행 거부의 Mock 검증(AUTOMATION_GUIDE 14.1절).

capture를 끄는 설정, live logging, 로그 파일 출력, --pastebin, record_xml_attribute, tests/api TC 함수의
parametrize, 등록한 비밀값이 들어간 테스트 ID를 거부하는지 실제 conftest.py를 쓰는 임시 프로젝트에서
확인한다. --pastebin의 전송 함수는 항상 가짜로 바꿔 실제 전송이 일어나지 않게 한다.
"""

import os
import socket
import urllib.request
from pathlib import Path

import pytest
from _pytest import pastebin

from support.secret_registry import SECRETS

# 임시 프로젝트의 ini. 차단 장치(network_guard)를 불러와야 실행할 수 있다.
NESTED_ADDOPTS = "--import-mode=importlib -p network_guard"
FAKE_VALUE = "Zk3vQ9pLm7Xw2RtY"
MARKER = "executed-marker"
# 실행되면 파일이 생겨 거부 뒤에 테스트가 실행되지 않았음을 확인할 수 있다.
PROBE = f"""
from pathlib import Path


def test_probe():
  \"\"\"TC-API-901\"\"\"
  Path("{MARKER}").write_text("x")
"""


@pytest.fixture(autouse=True)
def isolatedSecrets():
  snapshot = SECRETS.snapshot()
  yield
  SECRETS.restore(snapshot)


def write(project: pytest.Pytester, source: str, relativePath="tests/api/test_probe.py"):
  (project.path / relativePath).write_text(source, encoding="utf-8")


def run(project: pytest.Pytester, *options: str) -> pytest.RunResult:
  return project.runpytest_inprocess("-p", "no:cacheprovider", *options)


def assertRefused(project, result, *expected: str) -> None:
  output = result.stdout.str() + result.stderr.str()
  assert result.ret == pytest.ExitCode.USAGE_ERROR, output
  for text in expected:
    assert text in output
  assert not (project.path / MARKER).exists()
  assert FAKE_VALUE not in output


# capture를 끄는 설정


@pytest.mark.parametrize(
  "options",
  [
    ("-s",),
    ("-vs",),
    ("-sq",),
    ("--capture=no",),
    ("--capture", "no"),
    ("--capture=tee-sys",),
    ("--capture", "tee-sys"),
    ("--capture=fd", "-s"),
    ("-p", "no:capture"),
    ("-o", "addopts=-s"),
  ],
  ids=" ".join,
)
def test_disabledCaptureIsRefused(nestedProject, options):
  write(nestedProject, PROBE)
  assertRefused(nestedProject, run(nestedProject, *options), "capture를 끄거나")


@pytest.mark.parametrize("value", ["-s", "--capture=no", "--capture=tee-sys"])
def test_captureFromEnvironmentIsRefused(nestedProject, monkeypatch, value):
  write(nestedProject, PROBE)
  monkeypatch.setenv("PYTEST_ADDOPTS", value)
  assertRefused(nestedProject, run(nestedProject), "capture를 끄거나")


@pytest.mark.parametrize("value", ["-s", "--capture=no", "--capture=tee-sys"])
def test_captureFromIniIsRefused(nestedProject, value):
  nestedProject.makeini(f"[pytest]\naddopts = {NESTED_ADDOPTS} {value}\n")
  write(nestedProject, PROBE)
  assertRefused(nestedProject, run(nestedProject), "capture를 끄거나")


def test_refusalHappensBeforeLowerConftest(nestedProject):
  write(nestedProject, PROBE)
  write(
    nestedProject, f'from pathlib import Path\nPath("{MARKER}").write_text("x")\n',
    "tests/api/conftest.py",
  )
  assertRefused(nestedProject, run(nestedProject, "-s", "tests/api"), "capture를 끄거나")


@pytest.mark.parametrize("options", [(), ("--capture=fd",), ("--capture=sys",)], ids=str)
def test_capturingRunIsAllowed(nestedProject, options):
  write(nestedProject, PROBE)
  run(nestedProject, *options).assert_outcomes(passed=1)


# live logging

# 합성 값을 리포트의 마스킹을 거치지 않으면 보이는 방법(Handler 출력 시점의 등록)으로 기록한다.
LIVE_LOG_PROBE = f"""
import logging
from pathlib import Path

from support.secret_registry import registerSecret


def test_probe():
  \"\"\"TC-API-901\"\"\"
  logging.getLogger("probe").warning("value %s", "{FAKE_VALUE}")
  registerSecret("{FAKE_VALUE}")
  Path("{MARKER}").write_text("x")
"""


def assertLiveLoggingRefused(project, result):
  assertRefused(project, result, "live logging")


@pytest.mark.parametrize(
  "options",
  [
    ("--log-cli-level=DEBUG",),
    ("--log-cli-level=INFO",),
    ("--log-cli-level=WARNING",),
    ("--log-cli-level=CRITICAL",),
    ("--log-cli-level", "ERROR"),
    ("--log-cli-level=0",),
    ("-o", "log_cli=true"),
    ("-o", "log_cli=1"),
    ("--override-ini=log_cli=yes",),
    ("-o", "addopts=-p network_guard --log-cli-level=INFO"),
    ("-o", "log_cli=true", "-p", "no:terminal"),
  ],
  ids=" ".join,
)
def test_liveLoggingIsRefused(nestedProject, options):
  write(nestedProject, LIVE_LOG_PROBE)
  result = run(nestedProject, *options)
  if "no:terminal" in options:
    # 터미널 출력이 없어 사유는 확인하지 않고 실행되지 않은 것을 확인한다.
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    assert not (nestedProject.path / MARKER).exists()
    return
  assertLiveLoggingRefused(nestedProject, result)


@pytest.mark.parametrize("value", ["--log-cli-level=WARNING", "-o log_cli=true"])
def test_liveLoggingFromEnvironmentIsRefused(nestedProject, monkeypatch, value):
  write(nestedProject, LIVE_LOG_PROBE)
  monkeypatch.setenv("PYTEST_ADDOPTS", value)
  assertLiveLoggingRefused(nestedProject, run(nestedProject))


@pytest.mark.parametrize(
  "ini",
  [
    f"addopts = {NESTED_ADDOPTS} --log-cli-level=INFO\n",
    f"addopts = {NESTED_ADDOPTS}\nlog_cli = true\n",
    f"addopts = {NESTED_ADDOPTS}\nlog_cli = 1\nlog_cli_level = CRITICAL\n",
  ],
  ids=["addopts", "log_cli", "log_cli_with_level"],
)
def test_liveLoggingFromIniIsRefused(nestedProject, ini):
  nestedProject.makeini(f"[pytest]\n{ini}")
  write(nestedProject, LIVE_LOG_PROBE)
  assertLiveLoggingRefused(nestedProject, run(nestedProject))


@pytest.mark.parametrize(
  "options",
  [
    ("-o", "log_cli=false"),
    ("-o", "log_cli_level=DEBUG"),
    ("--log-level=DEBUG",),
    ("-p", "no:logging"),
  ],
  ids=" ".join,
)
def test_runWithoutLiveLoggingIsAllowed(nestedProject, options):
  """log_cli_level ini만으로는 live logging이 켜지지 않는다(출력 확인)."""
  write(nestedProject, LIVE_LOG_PROBE)
  result = run(nestedProject, *options)
  result.assert_outcomes(passed=1)
  output = result.stdout.str() + result.stderr.str()
  assert "live log" not in output and FAKE_VALUE not in output


# 로그 파일 출력

# 수집(import) 중과 실행 중에 합성 값을 기록한다. 거부되지 않으면 로그 파일에 값이 남는다.
LOG_FILE_PROBE = f"""
import logging
from pathlib import Path

logging.getLogger("probe").critical("value %s", "{FAKE_VALUE}")


def test_probe():
  \"\"\"TC-API-901\"\"\"
  logging.getLogger("probe").critical("value %s", "{FAKE_VALUE}")
  Path("{MARKER}").write_text("x")
"""
# 상위 디렉터리도 없는 경로. pytest는 로그 파일을 열기 전에 상위 디렉터리를 만든다.
LOG_PATH = "logOutput/run.log"
EXISTING_LOG = "existing-log-content\n"


def assertLogFileRefused(project, result):
  """거부 시점까지 로그 파일과 그 상위 디렉터리를 만들지 않아야 한다."""
  assertRefused(project, result, "로그 파일 출력")
  assert not (project.path / "logOutput").exists()


@pytest.mark.parametrize(
  "options",
  [
    (f"--log-file={LOG_PATH}",),
    ("--log-file", LOG_PATH),
    (f"--log-fil={LOG_PATH}",),
    ("-o", f"log_file={LOG_PATH}"),
    (f"--override-ini=log_file={LOG_PATH}",),
    (f"--log-file={LOG_PATH}", "--log-file-level=DEBUG"),
    (f"--log-file={LOG_PATH}", "--log-file-mode=a"),
    ("-o", f"addopts=-p network_guard --log-file={LOG_PATH}"),
    (f"--log-file={LOG_PATH}", "-p", "no:logging-plugin"),
    (f"--log-file={LOG_PATH}", "--collect-only"),
  ],
  ids=" ".join,
)
def test_logFileIsRefused(nestedProject, options):
  write(nestedProject, LOG_FILE_PROBE)
  result = run(nestedProject, *options)
  # 약어를 pytest가 받지 않는 경우에도 로그 파일이 생기면 안 된다.
  if options[0].startswith("--log-fil=") and "unrecognized arguments" in result.stderr.str():
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    assert not (nestedProject.path / "logOutput").exists()
    return
  assertLogFileRefused(nestedProject, result)


@pytest.mark.parametrize(
  "value", [f"--log-file={LOG_PATH}", f"-o log_file={LOG_PATH}"], ids=["option", "override"]
)
def test_logFileFromEnvironmentIsRefused(nestedProject, monkeypatch, value):
  write(nestedProject, LOG_FILE_PROBE)
  monkeypatch.setenv("PYTEST_ADDOPTS", value)
  assertLogFileRefused(nestedProject, run(nestedProject))


@pytest.mark.parametrize(
  "ini",
  [
    f"addopts = {NESTED_ADDOPTS} --log-file={LOG_PATH}\n",
    f"addopts = {NESTED_ADDOPTS}\nlog_file = {LOG_PATH}\n",
    f"addopts = {NESTED_ADDOPTS}\nlog_file = {LOG_PATH}\nlog_file_level = CRITICAL\n",
  ],
  ids=["addopts", "log_file", "log_file_with_level"],
)
def test_logFileFromIniIsRefused(nestedProject, ini):
  nestedProject.makeini(f"[pytest]\n{ini}")
  write(nestedProject, LOG_FILE_PROBE)
  assertLogFileRefused(nestedProject, run(nestedProject))


@pytest.mark.parametrize("mode", ["w", "a"])
def test_existingLogFileIsNotOpenedByRefusedRun(nestedProject, mode):
  """거부 전에 열면 w 방식은 내용을 비우고, 두 방식 모두 실행 중의 값을 쓸 수 있다."""
  write(nestedProject, LOG_FILE_PROBE)
  logPath = nestedProject.path / "run.log"
  logPath.write_text(EXISTING_LOG, encoding="utf-8")
  result = run(nestedProject, f"--log-file={logPath}", f"--log-file-mode={mode}")
  assertRefused(nestedProject, result, "로그 파일 출력")
  assert logPath.read_text("utf-8") == EXISTING_LOG


@pytest.mark.parametrize(
  "options",
  [
    ("--log-file-level=DEBUG",),
    ("-o", "log_file_level=DEBUG"),
    ("--log-file-mode=a",),
    ("--log-file-format=%(message)s", "--log-file-date-format=%H"),
    ("-o", "log_file="),
    ("--log-file=",),
    (f"--log-file={os.devnull}",),
    # 명령행의 빈 값은 ini 지정보다 우선하며 pytest는 파일을 열지 않는다.
    ("-o", f"log_file={LOG_PATH}", "--log-file="),
    ("-p", "no:logging", "-o", f"log_file={LOG_PATH}"),
  ],
  ids=" ".join,
)
def test_runWithoutLogFileIsAllowed(nestedProject, options):
  write(nestedProject, LOG_FILE_PROBE)
  before = {path.name for path in nestedProject.path.iterdir()}
  run(nestedProject, *options).assert_outcomes(passed=1)
  created = {path.name for path in nestedProject.path.iterdir()} - before
  assert created <= {MARKER, "__pycache__"}, created


# conftest.py를 읽지 않거나 늦게 읽는 실행: 차단 장치 모듈(network_guard)이 같은 조건으로 거부한다.

OUTPUT_OPTIONS = {
  "cliLevel": (("--log-cli-level=DEBUG",), "live logging"),
  "cliIni": (("-o", "log_cli=true"), "live logging"),
  "logFile": ((f"--log-file={LOG_PATH}",), "로그 파일 출력"),
  "logFileIni": (("-o", f"log_file={LOG_PATH}"), "로그 파일 출력"),
}
WITHOUT_CONFTEST = {
  "noconftest": ("--noconftest",),
  "confcutdirApi": ("--confcutdir=tests/api",),
  "confcutdirTests": ("--confcutdir=tests", "--rootdir=tests"),
}


@pytest.mark.parametrize("output", OUTPUT_OPTIONS)
@pytest.mark.parametrize("absence", WITHOUT_CONFTEST)
def test_outputIsRefusedWithoutConftest(nestedProject, absence, output):
  write(nestedProject, LOG_FILE_PROBE)
  options, expected = OUTPUT_OPTIONS[output]
  guarded = socket.getaddrinfo
  result = run(nestedProject, *WITHOUT_CONFTEST[absence], *options, "tests/api")
  assertRefused(nestedProject, result, expected)
  assert not (nestedProject.path / "logOutput").exists()
  # 거부로 끝난 중첩 실행의 차단 장치는 바깥 상태로 되돌린다.
  assert socket.getaddrinfo is guarded


@pytest.mark.parametrize("value", [f"--log-file={LOG_PATH}", "--log-cli-level=INFO"])
def test_outputFromEnvironmentIsRefusedWithoutConftest(nestedProject, monkeypatch, value):
  write(nestedProject, LOG_FILE_PROBE)
  monkeypatch.setenv("PYTEST_ADDOPTS", value)
  result = run(nestedProject, "--noconftest")
  assert result.ret == pytest.ExitCode.USAGE_ERROR
  assert not (nestedProject.path / MARKER).exists()
  assert not (nestedProject.path / "logOutput").exists()


@pytest.mark.parametrize(
  "options",
  [
    ("--log-level=DEBUG",),
    ("--log-file-level=DEBUG",),
    ("-o", "log_cli_level=DEBUG"),
    ("-o", "log_cli=false"),
    ("--log-file=",),
    (f"--log-file={os.devnull}",),
    ("-p", "no:logging", "-o", f"log_file={LOG_PATH}"),
  ],
  ids=" ".join,
)
def test_runWithoutConftestAndOutputIsAllowed(nestedProject, options):
  write(nestedProject, LOG_FILE_PROBE)
  run(nestedProject, "--noconftest", *options).assert_outcomes(passed=1)
  assert not (nestedProject.path / "logOutput").exists()


def makeLateProject(pytester: pytest.Pytester) -> Path:
  """상위 디렉터리에서 실행하면 conftest.py를 수집 중에야 읽는 구성. 읽으면 표시 파일이 생긴다."""
  projectDir = pytester.path / "service"
  (projectDir / "tests" / "api").mkdir(parents=True)
  (projectDir / "pytest.ini").write_text(
    f"[pytest]\naddopts = {NESTED_ADDOPTS}\n", encoding="utf-8"
  )
  (projectDir / "conftest.py").write_text(
    f'from pathlib import Path\nPath(__file__).with_name("{MARKER}").write_text("x")\n',
    encoding="utf-8",
  )
  (projectDir / "tests" / "api" / "test_probe.py").write_text(LOG_FILE_PROBE, encoding="utf-8")
  return projectDir


def runFromParent(pytester: pytest.Pytester, *options: str) -> pytest.RunResult:
  return pytester.runpytest_inprocess(
    "-c", "service/pytest.ini", "--rootdir=.", "-p", "no:cacheprovider", ".", *options
  )


@pytest.mark.parametrize("output", OUTPUT_OPTIONS)
def test_outputIsRefusedBeforeLateConftest(pytester, output):
  projectDir = makeLateProject(pytester)
  options, expected = OUTPUT_OPTIONS[output]
  result = runFromParent(pytester, *options)
  assertRefused(pytester, result, expected)
  assert not (pytester.path / "logOutput").exists()
  # 거부 시점에는 conftest.py도 테스트도 불러오지 않았다.
  assert not (projectDir / MARKER).exists()


def test_lateConftestProjectRunsWithoutOutputOptions(pytester):
  """위 구성이 실제로 conftest.py를 늦게 읽고 테스트를 실행하는지 확인한다."""
  projectDir = makeLateProject(pytester)
  runFromParent(pytester).assert_outcomes(passed=1)
  assert (projectDir / MARKER).exists()
  assert (pytester.path / MARKER).exists()


# --pastebin: 전송 시도는 가짜 함수에 기록하며 실제 전송 함수는 호출되지 않는다.

# 'failed' 방식도 보낼 내용이 생기도록 실패하는 테스트를 둔다.
PASTEBIN_PROBE = f"""
from pathlib import Path


def test_probe():
  \"\"\"TC-API-901\"\"\"
  Path("{MARKER}").write_text("x")
  assert False, "{FAKE_VALUE}"
"""
PASTEBIN_REFUSAL = "--pastebin은"
REPORT_OPTIONS = ("--html=out/report.html", "--self-contained-html", "--junitxml=out/junit.xml")


@pytest.fixture
def pasteAttempts(monkeypatch) -> list:
  """pytest의 전송 함수와 그 아래 urlopen을 기록용 함수로 바꾼다."""
  attempts: list = []

  def createPaste(contents):
    attempts.append("paste")
    return "https://paste.invalid/fake"

  def openUrl(*args, **kwargs):
    attempts.append("urlopen")
    raise OSError("Mock 검증에서는 전송하지 않습니다.")

  monkeypatch.setattr(pastebin, "create_new_paste", createPaste)
  monkeypatch.setattr(urllib.request, "urlopen", openUrl)
  return attempts


def assertPastebinRefused(project, result, attempts, networkGuard):
  assertRefused(project, result, PASTEBIN_REFUSAL)
  assert "Paste Service" not in result.stdout.str()
  assert attempts == [] and networkGuard.peekAttempts() == []
  assert not (project.path / "reports").exists()
  assert [path for path in (project.path / "out").rglob("*") if path.suffix != ".css"] == []


@pytest.mark.parametrize(
  "options",
  [
    ("--pastebin=failed",),
    ("--pastebin=all",),
    ("--pastebin", "failed"),
    ("--pastebin", "all"),
    ("--pastebi=all",),
    ("-o", "addopts=-p network_guard --pastebin=all"),
    ("-o", "addopts=-p network_guard --pastebin=failed"),
    ("--pastebin=all", "--report"),
    ("--pastebin=failed", "--report"),
    ("--pastebin=all", *REPORT_OPTIONS),
    ("--pastebin=failed", *REPORT_OPTIONS),
    ("--pastebin=all", "--collect-only"),
  ],
  ids=" ".join,
)
def test_pastebinIsRefused(nestedProject, pasteAttempts, networkGuard, options):
  write(nestedProject, PASTEBIN_PROBE)
  result = run(nestedProject, *options)
  if options[0].startswith("--pastebi=") and "unrecognized arguments" in result.stderr.str():
    assert result.ret == pytest.ExitCode.USAGE_ERROR and pasteAttempts == []
    return
  assertPastebinRefused(nestedProject, result, pasteAttempts, networkGuard)


@pytest.mark.parametrize("mode", ["failed", "all"])
def test_pastebinFromEnvironmentIsRefused(
  nestedProject, monkeypatch, pasteAttempts, networkGuard, mode
):
  write(nestedProject, PASTEBIN_PROBE)
  monkeypatch.setenv("PYTEST_ADDOPTS", f"--pastebin={mode}")
  result = run(nestedProject, "--report")
  assertPastebinRefused(nestedProject, result, pasteAttempts, networkGuard)


@pytest.mark.parametrize("mode", ["failed", "all"])
def test_pastebinFromIniIsRefused(nestedProject, pasteAttempts, networkGuard, mode):
  nestedProject.makeini(f"[pytest]\naddopts = {NESTED_ADDOPTS} --pastebin={mode}\n")
  write(nestedProject, PASTEBIN_PROBE)
  result = run(nestedProject, *REPORT_OPTIONS)
  assertPastebinRefused(nestedProject, result, pasteAttempts, networkGuard)


@pytest.mark.parametrize("mode", ["failed", "all"])
@pytest.mark.parametrize("absence", WITHOUT_CONFTEST)
def test_pastebinIsRefusedWithoutConftest(
  nestedProject, pasteAttempts, networkGuard, absence, mode
):
  write(nestedProject, PASTEBIN_PROBE)
  guarded = socket.getaddrinfo
  result = run(
    nestedProject, *WITHOUT_CONFTEST[absence], f"--pastebin={mode}", *REPORT_OPTIONS, "tests/api"
  )
  assertPastebinRefused(nestedProject, result, pasteAttempts, networkGuard)
  assert socket.getaddrinfo is guarded


@pytest.mark.parametrize("source", ["environment", "ini"])
def test_pastebinFromSettingsIsRefusedWithoutConftest(
  nestedProject, monkeypatch, pasteAttempts, networkGuard, source
):
  write(nestedProject, PASTEBIN_PROBE)
  if source == "environment":
    monkeypatch.setenv("PYTEST_ADDOPTS", "--pastebin=all")
  else:
    nestedProject.makeini(f"[pytest]\naddopts = {NESTED_ADDOPTS} --pastebin=all\n")
  result = run(nestedProject, "--noconftest", *REPORT_OPTIONS)
  assertPastebinRefused(nestedProject, result, pasteAttempts, networkGuard)


@pytest.mark.parametrize("mode", ["failed", "all"])
def test_pastebinIsRefusedBeforeLateConftest(pytester, pasteAttempts, networkGuard, mode):
  projectDir = makeLateProject(pytester)
  result = runFromParent(pytester, f"--pastebin={mode}", "--junitxml=out/junit.xml")
  assertRefused(pytester, result, PASTEBIN_REFUSAL)
  assert pasteAttempts == [] and networkGuard.peekAttempts() == []
  assert not (pytester.path / "out" / "junit.xml").exists()
  assert not (projectDir / MARKER).exists()


@pytest.mark.parametrize("options", [(), ("-p", "no:pastebin")], ids=str)
def test_runWithoutPastebinIsAllowed(nestedProject, pasteAttempts, options):
  write(nestedProject, PASTEBIN_PROBE)
  run(nestedProject, *options).assert_outcomes(failed=1)
  assert pasteAttempts == []


# record_xml_attribute

XML_PROBES = {
  "argument": "def test_probe(record_xml_attribute):\n  \"\"\"TC-API-901\"\"\"\n",
  "usefixtures": (
    "import pytest\n@pytest.mark.usefixtures('record_xml_attribute')\n"
    "def test_probe():\n  \"\"\"TC-API-901\"\"\"\n"
  ),
  "throughFixture": (
    "import pytest\n@pytest.fixture\ndef helper(record_xml_attribute):\n  return 1\n\n"
    "def test_probe(helper):\n  \"\"\"TC-API-901\"\"\"\n"
  ),
  "override": (
    "import pytest\n@pytest.fixture\ndef record_xml_attribute(record_xml_attribute):\n"
    "  return record_xml_attribute\n\n"
    "def test_probe(record_xml_attribute):\n  \"\"\"TC-API-901\"\"\"\n"
  ),
}


@pytest.mark.parametrize("location", ["tests/api/test_probe.py", "tests/mock/test_probe.py"])
@pytest.mark.parametrize("name", XML_PROBES)
def test_recordXmlAttributeIsRefused(nestedProject, name, location):
  write(nestedProject, XML_PROBES[name] + f"  open('{MARKER}', 'w').close()\n", location)
  result = run(nestedProject, "--junitxml=out/junit.xml")
  assertRefused(nestedProject, result, "record_xml_attribute는")


def test_deselectedUseOfRecordXmlAttributeIsRefused(nestedProject):
  write(nestedProject, PROBE)
  write(nestedProject, XML_PROBES["argument"], "tests/api/test_other.py")
  result = run(nestedProject, "-k", "test_probe.py")
  assertRefused(nestedProject, result, "record_xml_attribute는")


def test_dynamicRequestOfRecordXmlAttributeStopsRun(nestedProject):
  write(
    nestedProject,
    "def test_a(request):\n  \"\"\"TC-API-901\"\"\"\n"
    "  record = request.getfixturevalue('record_xml_attribute')\n"
    f"  record('name', '{FAKE_VALUE}')\n\n"
    f"def test_b():\n  \"\"\"TC-API-902\"\"\"\n  open('{MARKER}', 'w').close()\n",
  )
  result = run(nestedProject, "--junitxml=out/junit.xml")
  assert result.ret == pytest.ExitCode.USAGE_ERROR
  result.stdout.fnmatch_lines(["*record_xml_attribute*"])
  assert not (nestedProject.path / MARKER).exists()
  assert FAKE_VALUE not in (nestedProject.path / "out" / "junit.xml").read_text("utf-8")


# parametrize

PARAMETRIZE_PROBES = {
  "oneValue": (
    f"import pytest\n@pytest.mark.parametrize('v', ['{FAKE_VALUE}'])\n"
    "def test_probe(v):\n  \"\"\"TC-API-901\"\"\"\n"
  ),
  "emptyValues": (
    "import pytest\n@pytest.mark.parametrize('v', [])\n"
    "def test_probe(v):\n  \"\"\"TC-API-901\"\"\"\n"
  ),
  "classMark": (
    f"import pytest\n@pytest.mark.parametrize('v', ['{FAKE_VALUE}'])\nclass TestGroup:\n"
    "  def test_probe(self, v):\n    \"\"\"TC-API-901\"\"\"\n"
  ),
  "generateTests": (
    "def pytest_generate_tests(metafunc):\n"
    f"  metafunc.parametrize('v', ['{FAKE_VALUE}'])\n\n"
    "def test_probe(v):\n  \"\"\"TC-API-901\"\"\"\n"
  ),
  "fixtureParams": (
    f"import pytest\n@pytest.fixture(params=['{FAKE_VALUE}'])\ndef v(request):\n"
    "  return request.param\n\ndef test_probe(v):\n  \"\"\"TC-API-901\"\"\"\n"
  ),
}


@pytest.mark.parametrize("name", PARAMETRIZE_PROBES)
def test_apiTcParametrizeIsRefused(nestedProject, name):
  write(nestedProject, PARAMETRIZE_PROBES[name])
  result = run(
    nestedProject, "-v", "--junitxml=out/junit.xml", "--html=out/report.html",
    "--self-contained-html",
  )
  assertRefused(nestedProject, result, "parametrize를 사용할 수 없습니다")
  for path in (nestedProject.path / "out").glob("*"):
    assert FAKE_VALUE not in path.read_text("utf-8")


@pytest.mark.parametrize("name", PARAMETRIZE_PROBES)
def test_parametrizeOutsideApiIsAllowed(nestedProject, name):
  write(nestedProject, PARAMETRIZE_PROBES[name], "tests/mock/test_probe.py")
  result = run(nestedProject)
  outcomes = result.parseoutcomes()
  assert outcomes.get("passed", 0) + outcomes.get("skipped", 0) == 1
  assert result.ret == pytest.ExitCode.OK


@pytest.mark.parametrize("location", ["tests/mock/test_probe.py", "tests/api/test_probe.py"])
def test_registeredSecretInTestIdIsRefused(nestedProject, location):
  write(
    nestedProject,
    "import pytest\nfrom support.secret_registry import registerSecret\n"
    f"registerSecret('{FAKE_VALUE}')\n"
    f"@pytest.mark.parametrize('v', ['{FAKE_VALUE}'])\n"
    "def test_probe(v):\n  \"\"\"TC-API-901\"\"\"\n"
    f"  open('{MARKER}', 'w').close()\n",
    location,
  )
  result = run(nestedProject, "-v", "--junitxml=out/junit.xml")
  assertRefused(nestedProject, result, "등록한 비밀값이 테스트 ID에 있습니다")
  assert FAKE_VALUE not in (nestedProject.path / "out" / "junit.xml").read_text("utf-8")
