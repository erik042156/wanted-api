"""pytest의 리포트 객체에 공통 마스킹을 적용한다(AUTOMATION_GUIDE 13, 14.1절).

logging을 거치지 않는 출력(traceback, Assertion 비교 내용, 예외 메시지, 캡처 출력, skip 사유,
user_properties, 환경 정보)이 터미널, HTML, JUnit XML에 쓰이기 전에 마스킹한 값으로 바꾼다.
값을 마스킹한 뒤 자른다.

리포트 객체를 거치지 않는 출력 중 다음은 별도로 마스킹한다.
- 수집 오류(하위 conftest의 import 오류 포함), 경고, 내부 오류, pytest.exit·KeyboardInterrupt 사유
- 명령행에 지정한 경로의 conftest import 오류(pytest의 비공개 출력 함수를 감싼다)
- capsys.disabled()·capfd.disabled() 구간에서 sys.stdout·sys.stderr에 쓴 내용

가리는 값은 support.masking의 범위(등록한 비밀값, 정의된 민감정보 패턴)다. 다음은 가려지지 않는다.
- 위 범위 밖의 값, 테스트 ID(등록한 비밀값이 있으면 conftest가 실행을 거부한다)
- sys.__stdout__.write(버퍼가 남아 capture 밖에서 출력된다), capture를 끈 구간의 os.write, --capture=sys
  에서의 파일 descriptor 직접 쓰기, atexit 출력. 기본 capture(fd)의 os.write는 리포트에 수집돼
  마스킹된다.
- conftest의 configure·sessionfinish·unconfigure hook에서 처리되지 않은 예외, configure 단계의
  pytest.exit, 이 conftest보다 먼저 로드되는 코드의 오류
- --debug가 만드는 pytestdebug.log, --pdb에서 사용자가 직접 조회한 값 등 진단 옵션의 출력
- pytest-html의 이미지·영상 extra에 담긴 binary 데이터
"""

import io
import logging
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from _pytest import config as pytestConfig

from support.logging_setup import MAX_MESSAGE_LENGTH, MAX_TRACEBACK_LENGTH
from support.masking import MASK, maskData, maskText
from support.secret_registry import SECRETS

LOGGER = logging.getLogger(__name__)

# 이미 감싼 함수인지 확인하는 표시
_MASKED_MARKER = "isMaskedOutput"
# 출력 전에 등록이 해제되는 비밀값을 원인 예외에 잠시 보관하는 속성
_KEPT_SECRETS = "maskingSecrets"
# 내용이 문자열이나 구조 데이터인 pytest-html extra 형식
_TEXT_EXTRA_TYPES = frozenset({"text", "html", "json", "url"})


class MaskedCrash:
  """실패 위치와 마스킹한 메시지(터미널 요약과 JUnit의 message가 사용)."""

  def __init__(self, path: str, lineno: int, message: str) -> None:
    self.path = path
    self.lineno = lineno
    self.message = message

  def __str__(self) -> str:
    return f"{self.path}:{self.lineno}: {self.message}"


class MaskedRepr:
  """마스킹한 실패 내용. 원본 예외 정보와 값은 보관하지 않는다."""

  def __init__(self, text: str, crash: MaskedCrash | None) -> None:
    self.text = text
    # 원본에 실패 위치가 없으면 속성을 만들지 않아 pytest의 기본 처리를 따르게 한다.
    if crash is not None:
      self.reprcrash = crash

  def toterminal(self, writer: Any) -> None:
    for line in self.text.split("\n"):
      writer.line(line)

  def __str__(self) -> str:
    return self.text


def maskProperty(name: object, value: Any) -> tuple[str, Any]:
  """이름이 민감하면 값 전체를, 아니면 값 안의 알아볼 수 있는 부분을 가린다."""
  [(maskedName, maskedValue)] = maskData({str(name): value}).items()
  return maskedName, maskedValue


def maskReport(report: Any) -> None:
  """리포트의 실패 내용, 캡처 출력, 속성, xfail 사유, extra를 마스킹한 값으로 바꾼다.

  마스킹에 실패한 항목은 원문 대신 실패 사실만 남긴다.
  """
  _replace(
    report, "longrepr", lambda longrepr: _maskLongRepr(report, longrepr),
    lambda: f"{MASK} 실패 내용 마스킹 실패",
  )
  _replace(
    report, "sections", _maskSections,
    lambda: [("Captured output", f"{MASK} 캡처 출력 마스킹 실패")],
  )
  _replace(
    report, "user_properties",
    lambda properties: [maskProperty(name, value) for name, value in properties],
    list,
  )
  _replace(report, "wasxfail", _maskMessage, lambda: MASK)
  _replace(report, "extras", lambda extras: [_maskExtra(extra) for extra in extras], list)


def _replace(report: Any, name: str, mask: Any, fallback: Any) -> None:
  value = getattr(report, name, None)
  if value is None:
    return
  try:
    setattr(report, name, mask(value))
  except Exception as error:
    # 어떤 오류든 원문이 출력되면 안 되므로 넓게 처리하고, 실패 사실과 오류 타입을 남긴다.
    LOGGER.error("리포트 마스킹 실패 항목=%s 오류=%s", name, type(error).__name__)
    setattr(report, name, fallback())


def _maskMessage(text: object) -> str:
  return maskText(str(text), MAX_MESSAGE_LENGTH)


def _maskTrace(text: str) -> str:
  return maskText(text, MAX_TRACEBACK_LENGTH, keepEnd=True)


def _maskLongRepr(report: Any, longrepr: Any) -> Any:
  if isinstance(longrepr, MaskedRepr):
    return longrepr
  if isinstance(longrepr, tuple) and len(longrepr) == 3:
    path, lineno, reason = longrepr
    return (path, lineno, _maskMessage(reason))
  if not hasattr(longrepr, "toterminal"):
    return _maskTrace(str(longrepr))
  _dropArgumentValues(longrepr)
  # longreprtext는 longrepr를 색상 없는 문자열로 만든다.
  text = _maskTrace(report.longreprtext)
  original = getattr(longrepr, "reprcrash", None)
  crash = None
  if original is not None:
    crash = MaskedCrash(str(original.path), original.lineno, _maskMessage(original.message))
  return MaskedRepr(text, crash)


def _dropArgumentValues(longrepr: Any) -> None:
  """traceback의 함수 인자값과 지역 변수는 판정에 필요하지 않으므로 출력하지 않는다."""
  chain = getattr(longrepr, "chain", None)
  tracebacks = [item[0] for item in chain] if chain else [getattr(longrepr, "reprtraceback", None)]
  for traceback in tracebacks:
    for entry in getattr(traceback, "reprentries", ()):
      for name in ("reprfuncargs", "reprlocals"):
        if hasattr(entry, name):
          setattr(entry, name, None)


def _maskSections(sections: list) -> list:
  return [(_maskMessage(header), _maskTrace(content)) for header, content in sections]


def _maskExtra(extra: dict) -> dict:
  masked = dict(extra)
  if "name" in masked:
    masked["name"] = _maskMessage(masked["name"])
  content = masked.get("content")
  if masked.get("format_type") not in _TEXT_EXTRA_TYPES:
    # 이미지 등은 바꾸지 않되, 문자열에 가릴 값이 있으면 내용 전체를 남기지 않는다.
    if isinstance(content, str) and maskText(content, None) != content:
      masked["content"] = MASK
    return masked
  if isinstance(content, str):
    masked["content"] = _maskTrace(content)
  elif isinstance(content, bytes):
    masked["content"] = f"<bytes {len(content)}개>"
  else:
    masked["content"] = maskData(content)
  return masked


# 리포트 객체를 거치지 않는 출력


def maskTerminalRepr(excrepr: Any) -> None:
  """pytest가 직접 출력하는 실패 표현이 마스킹한 문장만 쓰도록 바꾼다."""
  try:
    _dropArgumentValues(excrepr)
    text = _maskTrace(str(excrepr))
    crash = getattr(excrepr, "reprcrash", None)
    if crash is not None:
      crash.message = _maskMessage(crash.message)
  except Exception as error:
    # 어떤 오류든 원문이 출력되면 안 되므로 넓게 처리한다.
    LOGGER.error("오류 출력 마스킹 실패 오류=%s", type(error).__name__)
    text = f"{MASK} 오류 내용 마스킹 실패"
    excrepr.reprcrash = MaskedCrash("(알 수 없음)", 0, text)
    excrepr.reprcrash.toterminal = lambda writer: writer.line(text)

  def writeMasked(writer: Any) -> None:
    for line in text.split("\n"):
      writer.line(line)

  excrepr.toterminal = writeMasked


def maskInterrupt(error: BaseException) -> None:
  """pytest.exit와 KeyboardInterrupt의 사유를 마스킹한다."""
  error.args = tuple(_maskMessage(arg) for arg in error.args)
  if hasattr(error, "msg"):
    error.msg = _maskMessage(error.msg)


class ReportMaskingPlugin:
  """conftest가 아닌 plugin으로 등록해야 하는 마스킹 hook.

  하위 conftest의 로드에 실패한 경로에서는 pytest가 모든 conftest의 hook을 제외하므로, conftest에
  hook을 두면 그 수집 오류가 마스킹되지 않는다.
  """

  def __init__(self, config: pytest.Config) -> None:
    self.config = config

  @pytest.hookimpl(tryfirst=True)
  def pytest_collectreport(self, report: pytest.CollectReport) -> None:
    maskReport(report)

  @pytest.hookimpl(tryfirst=True)
  def pytest_warning_recorded(self, warning_message: Any) -> None:
    warning_message.message = _maskMessage(warning_message.message)

  @pytest.hookimpl(tryfirst=True)
  def pytest_internalerror(self, excrepr: Any) -> None:
    maskTerminalRepr(excrepr)

  @pytest.hookimpl(tryfirst=True)
  def pytest_keyboard_interrupt(self, excinfo: Any) -> None:
    maskInterrupt(excinfo.value)

  @pytest.hookimpl(trylast=True, specname="pytest_keyboard_interrupt")
  def pytest_keyboard_interrupt_output(self) -> None:
    # 터미널 리포터가 만든 traceback 표현(--full-trace에서 출력)도 마스킹한다.
    reporter = self.config.pluginmanager.get_plugin("terminalreporter")
    memo = getattr(reporter, "_keyboardinterrupt_memo", None)
    if memo is not None:
      maskTerminalRepr(memo)

  @pytest.hookimpl(wrapper=True, tryfirst=True)
  def pytest_sessionstart(self):
    return (yield from _maskExitReason())

  @pytest.hookimpl(wrapper=True, tryfirst=True)
  def pytest_sessionfinish(self):
    return (yield from _maskExitReason())


def _maskExitReason():
  """keyboard_interrupt hook을 거치지 않는 단계의 pytest.exit 사유를 마스킹한다."""
  try:
    return (yield)
  except pytest.exit.Exception as error:
    maskInterrupt(error)
    raise


class _CollectingStream(io.StringIO):
  """쓰기를 모아 두는 표준 출력 대체물. 나눠 쓴 이름과 값을 합쳐서 마스킹하기 위한 것이다."""

  encoding = "utf-8"

  @property
  def buffer(self) -> Any:
    stream = self

    class BinaryWriter(io.RawIOBase):
      def writable(self) -> bool:
        return True

      def write(self, data: Any) -> int:
        stream.write(bytes(data).decode("utf-8", errors="replace"))
        return len(data)

    return BinaryWriter()


def maskDisabledCapture(captureManager: Any) -> Callable[[], None]:
  """capture를 끈 구간의 sys.stdout·sys.stderr 출력을 모아 마스킹해 쓴다.

  출력은 구간이 끝날 때 쓰인다. 되돌리는 함수를 반환한다.
  """
  original = captureManager.global_and_fixture_disabled

  @contextmanager
  def maskedDisabled() -> Iterator[None]:
    with original():
      targets = (sys.stdout, sys.stderr)
      collected = (_CollectingStream(), _CollectingStream())
      sys.stdout, sys.stderr = collected
      try:
        yield
      finally:
        sys.stdout, sys.stderr = targets
        for target, stream in zip(targets, collected):
          text = stream.getvalue()
          if text:
            target.write(_maskWholeText(text))
            target.flush()

  captureManager.global_and_fixture_disabled = maskedDisabled

  def restore() -> None:
    captureManager.global_and_fixture_disabled = original

  return restore


def _maskWholeText(text: str) -> str:
  """자르지 않고 마스킹한다. 실패하면 원문 대신 실패 사실을 반환한다."""
  try:
    masked = maskText(text, None)
  except Exception as error:
    LOGGER.error("출력 마스킹 실패 오류=%s", type(error).__name__)
    return f"{MASK} 출력 마스킹 실패\n"
  # JSON 형식은 다시 구성되므로 마지막 줄바꿈을 유지한다.
  return masked + "\n" if text.endswith("\n") and not masked.endswith("\n") else masked


def keepSecretsForImportError(error: BaseException | None, secrets: tuple[str, ...]) -> None:
  """error가 conftest import 실패면 그 오류를 출력할 때 secrets도 가리게 한다."""
  if isinstance(error, pytestConfig.ConftestImportFailure):
    setattr(error.cause, _KEPT_SECRETS, secrets)


@contextmanager
def _keptSecrets(cause: BaseException) -> Iterator[None]:
  """원인 예외에 보관한 비밀값을 이 구간에서만 추가로 등록한다."""
  kept = vars(cause).pop(_KEPT_SECRETS, ())
  current = SECRETS.snapshot()
  if kept:
    SECRETS.restore((*current, *kept))
  try:
    yield
  finally:
    if kept:
      SECRETS.restore(current)


def maskConftestImportError() -> Callable[[], None]:
  """명령행 경로의 conftest import 오류 출력을 마스킹한다. 되돌리는 함수를 반환한다.

  이 오류는 hook이 호출되기 전에 pytest의 비공개 함수가 바로 출력한다. 함수가 없으면 보호할 수
  없으므로 실행을 중단한다.
  """
  original = getattr(pytestConfig, "_print_import_error", None)
  if original is None:
    raise pytest.UsageError(
      "pytest의 conftest import 오류 출력 함수를 찾을 수 없어 마스킹할 수 없습니다."
    )
  if getattr(original, _MASKED_MARKER, False):
    return lambda: None

  def printMasked(message: str, cause: BaseException, file: Any) -> None:
    buffer = io.StringIO()
    try:
      original(message, cause, buffer)
      with _keptSecrets(cause):
        text = _maskTrace(buffer.getvalue())
    except Exception as error:
      LOGGER.error("conftest import 오류 마스킹 실패 오류=%s", type(error).__name__)
      text = f"{MASK} conftest import 오류 마스킹 실패({type(cause).__name__})\n"
    file.write(text)

  setattr(printMasked, _MASKED_MARKER, True)
  pytestConfig._print_import_error = printMasked

  def restore() -> None:
    if pytestConfig._print_import_error is printMasked:
      pytestConfig._print_import_error = original

  return restore
