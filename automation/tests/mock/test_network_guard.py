"""외부 네트워크·Slack 전송 차단 장치의 Mock 검증.

대상 주소는 예약 도메인(.invalid)과 문서용 주소(192.0.2.0/24, 2001:db8::/32)만 사용한다.
차단 장치가 동작하지 않아도 실제 서비스나 실제 Webhook에는 도달하지 않는다.
"""

import socket
import ssl
import urllib.request
from contextlib import closing
from types import SimpleNamespace

import pytest
import requests
from _pytest import config as pytestConfig

from support.secret_registry import SECRETS

TEST_TIMEOUT_SECONDS = 1  # 차단 검증용 시험 값(실행 설정 아님)
FAKE_HOST = "external.invalid"
FAKE_URL = f"https://{FAKE_HOST}/"
FAKE_SLACK_URL = "https://hooks.slack.invalid/services/TFAKE0000/BFAKE0000/fake-test-value"
DOC_IPV4 = "192.0.2.1"
DOC_IPV6 = "2001:db8::1"


def requestWithRequests(method: str, url: str) -> None:
  with requests.Session() as session:
    # 환경의 Proxy 설정에 영향받지 않게 한다.
    session.trust_env = False
    session.request(method, url, json={"text": "test"}, timeout=TEST_TIMEOUT_SECONDS)


def openWithUrllib() -> None:
  opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
  opener.open(FAKE_URL, timeout=TEST_TIMEOUT_SECONDS)


def useSocket(action, family=socket.AF_INET, kind=socket.SOCK_STREAM) -> None:
  with closing(socket.socket(family, kind)) as client:
    client.settimeout(TEST_TIMEOUT_SECONDS)
    action(client)


def useTlsSocket(action) -> None:
  context = ssl.create_default_context()
  rawSocket = socket.socket()
  with context.wrap_socket(rawSocket, server_hostname=FAKE_HOST) as client:
    client.settimeout(TEST_TIMEOUT_SECONDS)
    action(client)


BLOCKED_CASES = {
  "requestsGet": (lambda: requestWithRequests("GET", FAKE_URL), "getaddrinfo"),
  "slackWebhookPost": (lambda: requestWithRequests("POST", FAKE_SLACK_URL), "getaddrinfo"),
  "requestsIpAddress": (
    lambda: requestWithRequests("GET", f"http://{DOC_IPV4}/"),
    "getaddrinfo",
  ),
  "urllib": (openWithUrllib, "getaddrinfo"),
  "createConnection": (
    lambda: socket.create_connection((DOC_IPV4, 80), timeout=TEST_TIMEOUT_SECONDS),
    "getaddrinfo",
  ),
  "getaddrinfo": (lambda: socket.getaddrinfo(FAKE_HOST, 443), "getaddrinfo"),
  "gethostbyname": (lambda: socket.gethostbyname(FAKE_HOST), "gethostbyname"),
  "gethostbynameEx": (lambda: socket.gethostbyname_ex(FAKE_HOST), "gethostbyname_ex"),
  "gethostbyaddr": (lambda: socket.gethostbyaddr(DOC_IPV4), "gethostbyaddr"),
  "getnameinfo": (lambda: socket.getnameinfo((DOC_IPV4, 80), 0), "getnameinfo"),
  "connect": (lambda: useSocket(lambda s: s.connect((DOC_IPV4, 80))), "connect"),
  "connectIpv6": (
    lambda: useSocket(lambda s: s.connect((DOC_IPV6, 80)), family=socket.AF_INET6),
    "connect",
  ),
  "connectEx": (lambda: useSocket(lambda s: s.connect_ex((DOC_IPV4, 80))), "connect_ex"),
  "udpSendto": (
    lambda: useSocket(lambda s: s.sendto(b"test", (DOC_IPV4, 9)), kind=socket.SOCK_DGRAM),
    "sendto",
  ),
  "udpSendmsg": (
    lambda: useSocket(
      lambda s: s.sendmsg([b"test"], [], 0, (DOC_IPV4, 9)), kind=socket.SOCK_DGRAM
    ),
    "sendmsg",
  ),
  "streamSend": (lambda: useSocket(lambda s: s.send(b"test")), "send"),
  "streamSendall": (lambda: useSocket(lambda s: s.sendall(b"test")), "sendall"),
  "tlsConnect": (lambda: useTlsSocket(lambda s: s.connect((DOC_IPV4, 443))), "connect"),
  "tlsSend": (lambda: useTlsSocket(lambda s: s.send(b"test")), "ssl.send"),
}


@pytest.mark.parametrize("caseName", BLOCKED_CASES)
def test_externalTrafficIsBlocked(caseName, networkGuard):
  action, expectedOperation = BLOCKED_CASES[caseName]
  with pytest.raises(networkGuard.blockedError):
    action()
  attempts = networkGuard.consumeAttempts()
  assert [attempt.operation for attempt in attempts] == [expectedOperation]


def test_mockTestIsNeverAllowed(networkGuard):
  # --live 지정 여부와 관계없이 tests/mock은 차단 상태다.
  assert networkGuard.isAllowed is False


def test_blockedErrorIsNotNetworkError(networkGuard):
  assert not issubclass(networkGuard.blockedError, OSError)
  assert not issubclass(networkGuard.blockedError, requests.exceptions.RequestException)


def test_attemptKeepsHostOnly(networkGuard):
  """차단 기록과 예외 메시지에 Webhook 경로나 전송 데이터가 남지 않는다."""
  with pytest.raises(networkGuard.blockedError) as errorInfo:
    requestWithRequests("POST", FAKE_SLACK_URL)
  attempts = networkGuard.consumeAttempts()
  recorded = f"{errorInfo.value} {attempts}"
  assert "hooks.slack.invalid:443" in recorded
  assert "fake-test-value" not in recorded


def test_localIpcSocketIsNotAffected(networkGuard):
  left, right = socket.socketpair()
  with closing(left), closing(right):
    left.sendall(b"ok")
    assert right.recv(2) == b"ok"
  assert networkGuard.consumeAttempts() == []


def makeFakeModules(reached: list) -> tuple[SimpleNamespace, SimpleNamespace]:
  """실제 통신 함수 대신 호출 여부만 기록하는 가짜 socket·ssl 모듈."""

  class FakeSocket:
    family = socket.AF_INET

    def connect(self, address):
      reached.append(("connect", address))

    def send(self, data):
      reached.append(("send", data))

  class FakeSslSocket(FakeSocket):
    pass

  fakeSocket = SimpleNamespace(
    socket=FakeSocket,
    AF_INET=socket.AF_INET,
    AF_INET6=socket.AF_INET6,
    getaddrinfo=lambda *args: reached.append(("getaddrinfo", args)),
  )
  return fakeSocket, SimpleNamespace(SSLSocket=FakeSslSocket)


def test_allowOnlyInsideAllowedSection(networkGuard):
  reached = []
  fakeSocket, fakeSsl = makeFakeModules(reached)
  originalResolver = fakeSocket.getaddrinfo
  guard = type(networkGuard)(socketModule=fakeSocket, sslModule=fakeSsl)
  guard.install()

  with guard.allowWhen(True):
    fakeSocket.getaddrinfo(FAKE_HOST, 443)
    fakeSocket.socket().connect((DOC_IPV4, 80))
  assert [operation for operation, _ in reached] == ["getaddrinfo", "connect"]

  # 허용 구간을 벗어나면 다시 차단하며 원래 함수에 도달하지 않는다.
  with pytest.raises(guard.blockedError):
    fakeSocket.socket().connect((DOC_IPV4, 80))
  with guard.allowWhen(False), pytest.raises(guard.blockedError):
    fakeSocket.socket().send(b"test")
  assert len(reached) == 2
  assert len(guard.consumeAttempts()) == 2

  guard.restore()
  assert fakeSocket.getaddrinfo is originalResolver


def test_allowedSectionIsClosedAfterError(networkGuard):
  guard = type(networkGuard)()
  with pytest.raises(ValueError), guard.allowWhen(True):
    raise ValueError("시험 예외")
  assert guard.isAllowed is False


SWALLOW_BODY = """
  try:
    socket.getaddrinfo("external.invalid", 443)
  except Exception:
    pass
"""


@pytest.mark.parametrize(
  "source",
  [
    pytest.param(f"import socket\ndef test_swallow():{SWALLOW_BODY}", id="call"),
    pytest.param(
      "import socket, pytest\n"
      f"@pytest.fixture\ndef swallowing():{SWALLOW_BODY}"
      "def test_swallow(swallowing):\n  pass\n",
      id="setup",
    ),
    pytest.param(
      "import socket, pytest\n"
      "@pytest.fixture(scope='session')\n"
      f"def swallowing():\n  yield{SWALLOW_BODY}"
      "def test_swallow(swallowing):\n  pass\n",
      id="sessionTeardown",
    ),
  ],
)
def test_swallowedAttemptFailsInTeardown(nestedProject, source):
  (nestedProject.path / "tests" / "mock" / "test_swallow.py").write_text(source, encoding="utf-8")
  result = nestedProject.runpytest_inprocess()
  result.assert_outcomes(passed=1, errors=1)
  assert result.ret == pytest.ExitCode.TESTS_FAILED
  result.stdout.fnmatch_lines(["*차단된 외부 통신 시도 1건*getaddrinfo external.invalid:443*"])


def test_consumedAttemptPasses(nestedProject):
  (nestedProject.path / "tests" / "mock" / "test_consume.py").write_text(
    "import socket, pytest\n"
    "def test_consume(networkGuard):\n"
    "  with pytest.raises(networkGuard.blockedError):\n"
    "    socket.getaddrinfo('external.invalid', 443)\n"
    "  assert len(networkGuard.consumeAttempts()) == 1\n",
    encoding="utf-8",
  )
  result = nestedProject.runpytest_inprocess()
  result.assert_outcomes(passed=1)
  assert result.ret == pytest.ExitCode.OK


def test_swallowedAttemptDuringCollectionFails(nestedProject):
  (nestedProject.path / "tests" / "mock" / "test_import.py").write_text(
    "import socket\n"
    "try:\n"
    "  socket.getaddrinfo('external.invalid', 443)\n"
    "except Exception:\n"
    "  pass\n"
    "def test_nothing():\n"
    "  pass\n",
    encoding="utf-8",
  )
  result = nestedProject.runpytest_inprocess()
  assert result.ret == pytest.ExitCode.TESTS_FAILED
  result.assert_outcomes()
  result.stdout.fnmatch_lines(["*테스트 수집 중 차단된 외부 통신 시도 1건*"])


def keepGuardedFunctions(monkeypatch) -> None:
  """현재 설치된 차단 함수를 저장해 테스트 종료 시 복원한다."""
  targets = [
    (socket, ("getaddrinfo", "gethostbyname", "gethostbyname_ex", "gethostbyaddr", "getnameinfo")),
    (socket.socket, ("connect", "connect_ex", "sendto", "sendmsg", "send", "sendall")),
    (ssl.SSLSocket, ("send",)),
  ]
  for owner, names in targets:
    for name in names:
      monkeypatch.setattr(owner, name, getattr(owner, name))


@pytest.mark.parametrize("swallowed", [True, False])
def test_subConftestImportIsBlocked(nestedProject, monkeypatch, swallowed):
  """pytest_configure보다 먼저 읽히는 하위 conftest의 import 중 시도도 차단한다."""
  lookup = "socket.getaddrinfo('external.invalid', 443)\n"
  body = f"try:\n  {lookup}except Exception:\n  pass\n" if swallowed else lookup
  # 설정 단계에 도달하지 못하는 실행의 복원이 잘못돼도 다음 테스트에 장치가 남지 않게, 이 테스트가
  # 끝날 때 바깥 상태로 되돌린다. 복원 자체는 아래의 별도 테스트가 확인한다.
  keepGuardedFunctions(monkeypatch)
  # 바깥 실행의 conftest 모듈 이름과 겹치지 않는 하위 디렉터리를 사용한다.
  probeDir = nestedProject.path / "tests" / "mock" / "importProbe"
  probeDir.mkdir()
  (probeDir / "conftest.py").write_text(f"import socket\n{body}", encoding="utf-8")
  (probeDir / "test_probe.py").write_text("def test_ok():\n  pass\n", encoding="utf-8")
  result = nestedProject.runpytest_inprocess("tests/mock/importProbe")
  assert result.ret != pytest.ExitCode.OK
  assert "external.invalid:443" in result.stdout.str() + result.stderr.str()


def writeBrokenConftest(nestedProject) -> str:
  """import에 실패하는 하위 conftest를 만들고 실행할 경로를 반환한다."""
  probeDir = nestedProject.path / "tests" / "mock" / "brokenProbe"
  probeDir.mkdir()
  (probeDir / "conftest.py").write_text(
    "raise RuntimeError('시험용 import 오류')\n", encoding="utf-8"
  )
  (probeDir / "test_probe.py").write_text("def test_ok():\n  pass\n", encoding="utf-8")
  return "tests/mock/brokenProbe"


def test_abortedNestedRunRestoresOuterGuard(nestedProject, monkeypatch, networkGuard):
  """설정 단계 전에 중단된 중첩 실행도 차단 장치를 남기지 않아 이후 시도가 바깥 장치에 기록된다."""
  keepGuardedFunctions(monkeypatch)
  outerResolver = socket.getaddrinfo
  result = nestedProject.runpytest_inprocess(writeBrokenConftest(nestedProject))
  assert result.ret != pytest.ExitCode.OK
  assert socket.getaddrinfo is outerResolver
  with pytest.raises(networkGuard.blockedError):
    socket.getaddrinfo(FAKE_HOST, 443)
  assert [item.target for item in networkGuard.consumeAttempts()] == [f"{FAKE_HOST}:443"]


def test_abortedNestedRunRestoresSecretsAndImportErrorOutput(nestedProject, monkeypatch):
  """설정 단계 전에 중단된 중첩 실행의 등록값은 남지 않지만, 그 import 오류 출력에서는 가린다."""
  keepGuardedFunctions(monkeypatch)
  value = "Qm4tZ8rW1xK6vB2n"
  path = writeBrokenConftest(nestedProject)
  (nestedProject.path / path / "conftest.py").write_text(
    "from support.secret_registry import registerSecret\n"
    f"registerSecret('{value}')\n"
    f"raise RuntimeError('시험용 import 오류 {value}')\n",
    encoding="utf-8",
  )
  outerSecrets = SECRETS.snapshot()
  outerOutput = pytestConfig._print_import_error
  # 복원이 잘못돼도 다음 테스트에 등록값이 남지 않게 한다.
  try:
    result = nestedProject.runpytest_inprocess(path)
    assert SECRETS.snapshot() == outerSecrets
    assert pytestConfig._print_import_error is outerOutput
  finally:
    SECRETS.restore(outerSecrets)
  output = result.stdout.str() + result.stderr.str()
  assert result.ret != pytest.ExitCode.OK
  assert "시험용 import 오류" in output
  assert value not in output


def test_abortedNestedRunRestoresImportErrorOutputItReplaced(nestedProject, monkeypatch):
  """바깥에 교체가 없던 중첩 실행은 설정 단계 전에 중단돼도 자신의 교체를 되돌린다."""
  keepGuardedFunctions(monkeypatch)

  def unmaskedOutput(header, cause, file):
    file.write(f"{header}\n")

  monkeypatch.setattr(pytestConfig, "_print_import_error", unmaskedOutput)
  nestedProject.runpytest_inprocess(writeBrokenConftest(nestedProject))
  assert pytestConfig._print_import_error is unmaskedOutput


def test_abortedTopLevelRunKeepsBlocking(nestedProject, monkeypatch):
  """바깥 장치가 없는 최상위 실행은 설정 단계 전에 중단돼도 차단을 해제하지 않는다."""
  keepGuardedFunctions(monkeypatch)

  def unguardedResolver(*args, **kwargs):
    raise AssertionError("차단 장치를 거치지 않은 이름 조회")

  # 표시가 없는 함수를 두어 최상위 실행으로 판별되게 한다. 이 함수는 통신하지 않는다.
  monkeypatch.setattr(socket, "getaddrinfo", unguardedResolver)
  result = nestedProject.runpytest_inprocess(writeBrokenConftest(nestedProject))
  assert result.ret != pytest.ExitCode.OK
  assert socket.getaddrinfo is not unguardedResolver
  with pytest.raises(RuntimeError, match="외부 통신이 차단되었습니다"):
    socket.getaddrinfo(FAKE_HOST, 443)


def test_swallowedAttemptAtSessionFinishFails(nestedProject):
  (nestedProject.path / "tests" / "mock" / "test_ok.py").write_text(
    "def test_ok():\n  pass\n", encoding="utf-8"
  )

  class LateSender:
    def pytest_sessionfinish(self, session):
      try:
        socket.getaddrinfo(FAKE_HOST, 443)
      except Exception:
        pass

  result = nestedProject.runpytest_inprocess(plugins=[LateSender()])
  result.assert_outcomes(passed=1)
  assert result.ret == pytest.ExitCode.TESTS_FAILED
  result.stdout.fnmatch_lines(["*세션 종료 중 차단된 외부 통신 시도 1건*"])


def test_nestedRunUsesItsOwnConftest(nestedProject):
  """임시 프로젝트 실행이 바깥 conftest 모듈을 재사용하지 않고 복사본을 사용한다."""
  (nestedProject.path / "tests" / "mock" / "test_source.py").write_text(
    "from pathlib import Path\n"
    "def test_source(request):\n"
    "  root = request.config.rootpath.resolve()\n"
    "  sources = [\n"
    "    Path(plugin.__file__).resolve() for plugin in request.config.pluginmanager.get_plugins()\n"
    "    if getattr(plugin, '__file__', '').endswith('/conftest.py')\n"
    "  ]\n"
    "  assert sources == [root / 'conftest.py']\n",
    encoding="utf-8",
  )
  nestedProject.runpytest_inprocess().assert_outcomes(passed=1)


def test_nestedRunRestoresOuterGuard(nestedProject, networkGuard):
  outerResolver = socket.getaddrinfo
  (nestedProject.path / "tests" / "mock" / "test_ok.py").write_text(
    "def test_ok():\n  pass\n", encoding="utf-8"
  )
  nestedProject.runpytest_inprocess().assert_outcomes(passed=1)
  assert socket.getaddrinfo is outerResolver
  with pytest.raises(networkGuard.blockedError):
    socket.getaddrinfo(FAKE_HOST, 443)
  assert len(networkGuard.consumeAttempts()) == 1
