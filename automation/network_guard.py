"""외부 통신 차단 장치와 출력 옵션 거부, 리포트 치환 연결(AUTOMATION_GUIDE 20.1, 20.5절). PYTEST_DONT_REWRITE

pytest.ini의 '-p network_guard'로 conftest보다 먼저 불러오는 plugin이다. conftest를 읽지 않는 실행
(--noconftest, --confcutdir)에서도 설치되며 기본은 모든 외부 통신 차단이다.

- 통신 허용은 automation/conftest.py가 --live의 실행 조건을 확인한 뒤 permitLive()로 알린 범위의 테스트
  setup·call 단계뿐이다. 이를 알리지 않으면 어떤 테스트도 허용하지 않는다.
- 이 plugin이 등록되지 않은 실행(ini의 -p 항목 부재, -o addopts, 다른 ini, -p no:network_guard)은
  automation/conftest.py와 tests/api의 Client fixture가 거부한다.
- live logging과 로그 파일 출력이 켜진 실행도 여기에서 거부한다. conftest를 읽지 않거나 수집 중에 늦게
  읽는 실행에서도 로그 파일이 열리기 전에 거부하기 위해서다. 이 plugin이 없는 실행에는 적용되지 않는다.
- 터미널 출력을 외부 서비스로 보내는 --pastebin도 같은 이유로 여기에서 거부한다. 이 plugin이 없는
  실행에서는 conftest.py의 확인만 적용되며, conftest.py도 없으면 거부되지 않는다.
- --html·--junitxml의 로컬 계정 정보 치환(support/report_privacy.py)이 conftest.py로 연결되지 않은
  실행(미로딩, 늦은 로딩)은 여기에서 연결한다. 이 plugin이 없는 실행에는 적용되지 않는다.
- 차단은 이 pytest 프로세스의 Python socket·ssl 계층에만 적용된다. 하위 프로세스에는 닿지 않으므로
  테스트에서 외부 통신을 수행하는 하위 프로세스를 사용하지 않는다.
- plugin 이름 조회에 pytest가 등록한 'pytestconfig' plugin을 사용한다(14.1절의 내부 의존).
- --pastebin 확인은 pytest pastebin plugin의 옵션 이름과, 그 plugin이 trylast configure에서 터미널
  출력 수집을 시작하는 순서에 의존한다.
"""

import logging
import os
import socket
import ssl
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType
from typing import Any, NamedTuple

import pytest

from support.report_privacy import installReportPrivacy, rememberReportState

LOGGER = logging.getLogger(__name__)

# pytest.ini의 -p에 지정하는 plugin 이름
PLUGIN_NAME = "network_guard"
# 중첩 실행(pytester) 여부를 판별하기 위한 차단 함수 표시
GUARD_MARKER = "isNetworkGuard"
GUARD_MISSING_MESSAGE = (
  "외부 통신 차단 장치(network_guard)가 불러와지지 않아 실행할 수 없습니다. "
  "automation/pytest.ini의 '-p network_guard'를 사용하고 해제하지 마세요."
)


class ExternalNetworkBlockedError(RuntimeError):
  """차단 상태에서 외부 통신을 시도했을 때 발생한다.

  OSError·RequestException 계열이 아니므로 네트워크 오류(Blocked 원인)로 흡수되지 않는다.
  """

  # 판정 기록에서 처리되지 않은 요청 차단(미판정·원인 미확인)으로 구분한다.
  isRequestBlock = True


class BlockedAttempt(NamedTuple):
  """차단한 시도. 전송 데이터는 보관하지 않고 동작과 대상 주소만 남긴다."""

  operation: str
  target: str


def describeResolverTarget(args: tuple, kwargs: dict) -> str:
  host = args[0] if args else kwargs.get("host")
  port = args[1] if len(args) > 1 else kwargs.get("port")
  return f"{host}" if port is None else f"{host}:{port}"


def describeConnectTarget(args: tuple, kwargs: dict) -> str:
  # args[0]은 socket 객체, args[1]은 주소
  return f"{args[1]}" if len(args) > 1 else "(주소 없음)"


def describeSendtoTarget(args: tuple, kwargs: dict) -> str:
  # sendto(data, [flags,] address): 마지막 인자가 주소
  return f"{args[-1]}" if len(args) > 2 else "(주소 없음)"


def describeSendmsgTarget(args: tuple, kwargs: dict) -> str:
  # sendmsg(buffers, ancdata, flags, address)
  return f"{args[4]}" if len(args) > 4 else "(연결된 소켓)"


def describeStreamTarget(args: tuple, kwargs: dict) -> str:
  return "(연결된 소켓)"


class NetworkGuard:
  """socket·ssl의 DNS 조회, 연결, 전송 지점을 감싸 허용 상태가 아니면 차단한다."""

  RESOLVER_NAMES = (
    "getaddrinfo",
    "gethostbyname",
    "gethostbyname_ex",
    "gethostbyaddr",
    "getnameinfo",
  )

  def __init__(self, socketModule: ModuleType = socket, sslModule: ModuleType = ssl) -> None:
    self.socketModule = socketModule
    self.sslModule = sslModule
    self.blockedError = ExternalNetworkBlockedError
    self.isNested = False
    self.isAllowed = False
    # 통신을 허용할 수 있는 테스트의 위치. permitLive()를 호출하기 전에는 없다.
    self.liveTestDir: Path | None = None
    self._attempts: list[BlockedAttempt] = []
    self._patches: list[tuple[Any, str, Callable, bool]] = []
    self._lock = threading.Lock()

  def install(self) -> None:
    """차단 함수를 설치한다."""
    self.isNested = getattr(self.socketModule.getaddrinfo, GUARD_MARKER, False)
    for name in self.RESOLVER_NAMES:
      self._patch(self.socketModule, name, name, describeResolverTarget)
    socketClass = self.socketModule.socket
    self._patch(socketClass, "connect", "connect", describeConnectTarget)
    self._patch(socketClass, "connect_ex", "connect_ex", describeConnectTarget)
    self._patch(socketClass, "sendto", "sendto", describeSendtoTarget)
    self._patch(socketClass, "sendmsg", "sendmsg", describeSendmsgTarget)
    # 이미 연결된 소켓(연결 풀 재사용)으로의 전송도 차단한다. 로컬 IPC 소켓은 제외한다.
    self._patch(socketClass, "send", "send", describeStreamTarget, inetOnly=True)
    self._patch(socketClass, "sendall", "sendall", describeStreamTarget, inetOnly=True)
    # TLS 전송은 socket.send를 거치지 않으므로 별도로 감싼다.
    self._patch(self.sslModule.SSLSocket, "send", "ssl.send", describeStreamTarget, inetOnly=True)

  def restore(self) -> None:
    """설치 전 함수로 되돌린다."""
    while self._patches:
      owner, name, original, hadOwnAttribute = self._patches.pop()
      if hadOwnAttribute:
        setattr(owner, name, original)
      else:
        delattr(owner, name)

  def peekAttempts(self) -> list[BlockedAttempt]:
    with self._lock:
      return list(self._attempts)

  def consumeAttempts(self) -> list[BlockedAttempt]:
    """기록을 반환하고 비운다. 의도한 차단 검증은 이 호출로 기록을 소비한다."""
    with self._lock:
      attempts, self._attempts = self._attempts, []
    return attempts

  def permitLive(self, liveTestDir: Path) -> None:
    """실행 조건을 확인한 실행에서 liveTestDir 아래 테스트의 통신을 허용할 수 있게 한다."""
    self.liveTestDir = liveTestDir

  def isLiveTarget(self, path: Path) -> bool:
    """통신을 허용할 테스트인지 확인한다.

    심볼릭 링크로 범위를 벗어나지 않도록 원래 경로와 실제 경로를 모두 확인한다.
    """
    liveDir = self.liveTestDir
    if liveDir is None:
      return False
    return path.absolute().is_relative_to(liveDir.absolute()) and (
      path.resolve().is_relative_to(liveDir.resolve())
    )

  @contextmanager
  def allowWhen(self, condition: bool) -> Iterator[None]:
    """조건이 참인 구간에서만 통신을 허용하고, 벗어나면 차단 상태로 되돌린다."""
    self.isAllowed = condition
    try:
      yield
    finally:
      self.isAllowed = False

  def _patch(
    self,
    owner: Any,
    name: str,
    operation: str,
    describeTarget: Callable[[tuple, dict], str],
    inetOnly: bool = False,
  ) -> None:
    if not hasattr(owner, name):
      # 플랫폼에 없는 함수(예: sendmsg)는 호출될 수 없으므로 감싸지 않는다.
      LOGGER.debug("차단 대상 함수가 없어 건너뜀: %s", operation)
      return
    original = getattr(owner, name)
    hadOwnAttribute = name in vars(owner)

    def guarded(*args: Any, **kwargs: Any) -> Any:
      inetFamilies = (self.socketModule.AF_INET, self.socketModule.AF_INET6)
      if self.isAllowed or (inetOnly and args[0].family not in inetFamilies):
        return original(*args, **kwargs)
      attempt = BlockedAttempt(operation, describeTarget(args, kwargs))
      with self._lock:
        self._attempts.append(attempt)
      raise ExternalNetworkBlockedError(
        f"외부 통신이 차단되었습니다: {attempt.operation} {attempt.target}"
      )

    setattr(guarded, GUARD_MARKER, True)
    setattr(owner, name, guarded)
    self._patches.append((owner, name, original, hadOwnAttribute))


GUARD_KEY = pytest.StashKey[NetworkGuard]()


def formatAttempts(stage: str, attempts: list[BlockedAttempt]) -> str:
  details = ", ".join(f"{attempt.operation} {attempt.target}" for attempt in attempts)
  return (
    f"{stage} 중 차단된 외부 통신 시도 {len(attempts)}건이 있습니다"
    f"(예외를 처리했더라도 실패): {details}"
  )


def findActiveGuard(config: pytest.Config) -> NetworkGuard | None:
  """이 실행에 plugin으로 등록되어 동작하는 장치를 반환한다. 없으면 None이다."""
  if config.pluginmanager.get_plugin(PLUGIN_NAME) is not sys.modules[__name__]:
    return None
  return config.stash.get(GUARD_KEY, None)


def requireActiveGuard(config: pytest.Config) -> NetworkGuard:
  """장치가 없으면 실행을 거부한다."""
  guard = findActiveGuard(config)
  if guard is None:
    LOGGER.critical("%s", GUARD_MISSING_MESSAGE)
    raise pytest.UsageError(GUARD_MISSING_MESSAGE)
  return guard


def pytest_addoption(pluginmanager: pytest.PytestPluginManager) -> None:
  """plugin 등록 시점에 설치해 모든 conftest와 테스트 모듈의 import 중 시도도 차단한다."""
  guard = NetworkGuard()
  guard.install()
  # 이 시점의 hook은 config를 받지 않아 pytest가 등록한 'pytestconfig' plugin으로 얻는다.
  config = pluginmanager.get_plugin("pytestconfig")
  config.stash[GUARD_KEY] = guard
  # 중첩 실행은 설정 단계에 도달하지 못하고 끝나도 바깥 상태로 되돌려야 하므로 설치 직후에 복원을
  # 등록한다. 최상위 실행은 프로세스가 끝날 때까지 차단을 유지한다.
  if guard.isNested:
    config.add_cleanup(guard.restore)


def requireNoLiveLogging(config: pytest.Config) -> None:
  """live logging이 켜진 실행을 거부한다(14.1, 20.5절).

  live logging은 로그를 터미널에 바로 써서 리포트의 마스킹을 거치지 않는다. pytest가 켜는 조건(명령행에
  적용된 --log-cli-level, ini의 log_cli. 환경변수·ini addopts·-o 지정 포함)을 레벨과 관계없이 확인한다.
  """
  if not config.pluginmanager.has_plugin("logging"):
    return
  if config.getoption("log_cli_level") is None and not config.getini("log_cli"):
    return
  message = (
    "live logging(--log-cli-level, log_cli)은 로그가 리포트 마스킹을 거치지 않고 출력될 수 있어 "
    "사용할 수 없습니다."
  )
  LOGGER.critical(message)
  raise pytest.UsageError(message)


def requireNoLogFile(config: pytest.Config) -> None:
  """로그 파일 출력이 켜진 실행을 거부한다(14.1, 20.5절).

  로그 파일은 리포트의 마스킹을 거치지 않고 남는다. pytest가 파일을 여는 조건(명령행의 --log-file,
  없으면 ini의 log_file. 값이 비어 있지 않고 os.devnull이 아님)을 확인한다. pytest의 logging
  plugin은 pytest_configure의 마지막(trylast)에 파일을 열므로, 여기에서 거부하면 파일과 상위
  디렉터리가 만들어지지 않고 기존 파일도 바뀌지 않는다.
  """
  if not config.pluginmanager.has_plugin("logging"):
    return
  path = config.getoption("log_file")
  if path is None:
    path = config.getini("log_file")
  if not path or path == os.devnull:
    return
  message = (
    "로그 파일 출력(--log-file, log_file)은 로그가 리포트 마스킹을 거치지 않고 파일에 남을 수 있어 "
    "사용할 수 없습니다."
  )
  LOGGER.critical(message)
  raise pytest.UsageError(message)


def requireNoPastebin(config: pytest.Config) -> None:
  """--pastebin이 적용된 실행을 거부한다.

  터미널 출력이 외부 서비스(bpa.st)로 전송된다. 지정 방법(명령행, PYTEST_ADDOPTS, ini addopts)과
  관계없이 실제 적용된 값을 확인한다. pytest의 pastebin plugin은 pytest_configure의 마지막(trylast)에
  출력 수집을 시작하고 종료할 때 보내므로, 여기에서 거부하면 수집과 전송이 일어나지 않는다.
  """
  if getattr(config.option, "pastebin", None) is None:
    return
  message = "--pastebin은 실행 출력을 외부 서비스로 전송하므로 사용할 수 없습니다."
  LOGGER.critical(message)
  raise pytest.UsageError(message)


@pytest.hookimpl(tryfirst=True, specname="pytest_configure")
def pytest_configure_report_state(config: pytest.Config) -> None:
  # pytest-html은 설정 단계에서 asset 파일을 쓰므로 그보다 먼저 리포트 경로의 상태를 남긴다.
  rememberReportState(config)


def pytest_configure(config: pytest.Config) -> None:
  # conftest의 pytest_configure(설치와 복원 등록) 뒤, pytest logging plugin의 configure(trylast) 앞에서
  # 실행되도록 순서 표시를 두지 않는다.
  requireNoLiveLogging(config)
  requireNoLogFile(config)
  requireNoPastebin(config)
  # conftest가 먼저 연결했으면 아무것도 하지 않는다.
  installReportPrivacy(config)


def pytest_collection_finish(session: pytest.Session) -> None:
  attempts = session.config.stash[GUARD_KEY].consumeAttempts()
  if attempts:
    message = formatAttempts("테스트 수집", attempts)
    LOGGER.error("%s", message)
    pytest.exit(message, returncode=pytest.ExitCode.TESTS_FAILED)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_setup(item: pytest.Item):
  guard = item.config.stash[GUARD_KEY]
  with guard.allowWhen(guard.isLiveTarget(item.path)):
    return (yield)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_call(item: pytest.Item):
  guard = item.config.stash[GUARD_KEY]
  with guard.allowWhen(guard.isLiveTarget(item.path)):
    return (yield)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_teardown(item: pytest.Item):
  # 상위 scope fixture의 정리가 다른 테스트의 허용 상태를 빌리지 않도록 teardown은 항상 차단한다.
  try:
    return (yield)
  finally:
    attempts = item.config.stash[GUARD_KEY].consumeAttempts()
    if attempts:
      pytest.fail(formatAttempts("테스트 실행", attempts), pytrace=False)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_sessionfinish(session: pytest.Session):
  try:
    return (yield)
  finally:
    guard = session.config.stash.get(GUARD_KEY, None)
    attempts = guard.consumeAttempts() if guard else []
    if attempts:
      message = formatAttempts("세션 종료", attempts)
      LOGGER.error("%s", message)
      reporter = session.config.pluginmanager.get_plugin("terminalreporter")
      if reporter:
        reporter.write_line(message, red=True)
      session.exitstatus = pytest.ExitCode.TESTS_FAILED


@pytest.fixture
def networkGuard(request: pytest.FixtureRequest) -> NetworkGuard:
  """현재 실행에 설치된 차단 장치."""
  return request.config.stash[GUARD_KEY]
