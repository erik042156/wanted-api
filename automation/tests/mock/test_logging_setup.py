"""logging 마스킹 설정의 Mock 검증. 모든 비밀값은 가짜 시험 값이다."""

import io
import logging

import pytest

from support import logging_setup
from support.logging_setup import MaskingRecordFactory, configureLogging
from support.masking import MASK

SECRET = "FakeSecret0123456789"  # 시험 비밀값
LOGGER = logging.getLogger("tests.mock.masking")
# conftest.py가 실행 전체에 설치한 마스킹이 이 검증을 대신하지 않도록 처음 상태에서 시작한다.
pytestmark = pytest.mark.usefixtures("unmaskedFactory")


@pytest.fixture
def maskedLogging(caplog):
  restore = configureLogging()
  caplog.set_level(logging.DEBUG)
  try:
    yield caplog
  finally:
    restore()


@pytest.fixture
def streamOutput():
  """마스킹 설정 뒤에 추가한 일반 Handler의 출력."""
  stream = io.StringIO()
  handler = logging.StreamHandler(stream)
  rootLogger = logging.getLogger()
  rootLogger.addHandler(handler)
  try:
    yield stream
  finally:
    rootLogger.removeHandler(handler)


def assertMasked(caplog, stream) -> None:
  outputs = [caplog.text, stream.getvalue()]
  outputs.extend(record.getMessage() for record in caplog.records)
  assert caplog.records
  assert all(SECRET not in output for output in outputs)
  assert MASK in caplog.text
  assert MASK in stream.getvalue()


LOG_CALLS = {
  "plainMessage": lambda: LOGGER.info(f"Authorization: Bearer {SECRET}"),
  "headerArgument": lambda: LOGGER.debug("headers=%s", {"Authorization": SECRET}),
  "cookieArgument": lambda: LOGGER.info("요청 %s", {"request": {"Cookie": SECRET}}),
  "customKeyArgument": lambda: LOGGER.info("%r", {"X-Custom-Token": SECRET}),
  "mappingStyle": lambda: LOGGER.info("%(token)s %(id)d", {"token": SECRET, "id": 3}),
  "keyInTemplate": lambda: LOGGER.warning("access_token=%s", SECRET),
  "dictMessage": lambda: LOGGER.error({"Set-Cookie": SECRET}),
  "exceptionArgument": lambda: LOGGER.error("실패: %s", ValueError(f"token={SECRET}")),
  "badFormat": lambda: LOGGER.info("%d 건", f"token={SECRET}"),
  "tooManyArguments": lambda: LOGGER.info("없음", {"token": SECRET}, 1),
  "otherLogger": lambda: logging.getLogger("urllib3.connectionpool").debug(
    '%s://%s "%s %s HTTP/1.1"',
    "https", "hooks.slack.invalid", "POST", f"/services/T000/B000/{SECRET}",
  ),
  "rootLogger": lambda: logging.warning("password=%s", SECRET),
  "critical": lambda: LOGGER.critical("Webhook https://hooks.slack.invalid/%s", SECRET),
}


@pytest.mark.parametrize("caseName", LOG_CALLS)
def test_secretDoesNotReachLogOutput(maskedLogging, streamOutput, caseName):
  LOG_CALLS[caseName]()
  assertMasked(maskedLogging, streamOutput)


def raiseWithSecret():
  raise RuntimeError(f"Cookie: sid={SECRET}")


def test_tracebackIsMasked(maskedLogging, streamOutput):
  try:
    raiseWithSecret()
  except RuntimeError:
    LOGGER.exception("요청 처리 실패")
  assertMasked(maskedLogging, streamOutput)
  record = maskedLogging.records[-1]
  assert record.exc_info is None
  assert "RuntimeError" in record.exc_text
  assert "Traceback" in streamOutput.getvalue()


def test_stackInfoIsMasked(maskedLogging, streamOutput):
  # 같은 줄의 소스가 stack_info에 그대로 포함되므로 가짜 값을 문자열로 적는다.
  LOGGER.info("호출 위치", stack_info=True); marker = "password=LiteralFakeValue"  # noqa: E702
  assert marker
  record = maskedLogging.records[-1]
  assert f"password={MASK}" in record.stack_info.replace('"', "")
  for output in (record.stack_info, maskedLogging.text, streamOutput.getvalue()):
    assert "LiteralFakeValue" not in output


def test_originalArgumentsAreNotChanged(maskedLogging):
  headers = {"Authorization": SECRET, "nested": [{"token": SECRET}]}
  LOGGER.info("headers=%s", headers)
  assert headers == {"Authorization": SECRET, "nested": [{"token": SECRET}]}


def test_ordinaryMessageIsKept(maskedLogging):
  LOGGER.info("API 호출 %s %s status=%d", "API-000", "GET", 200)
  assert maskedLogging.records[-1].getMessage() == "API 호출 API-000 GET status=200"


def test_longMessageIsTruncated(maskedLogging):
  LOGGER.info("%s %s", "x" * 5000, "y" * 5000)
  message = maskedLogging.records[-1].getMessage()
  assert "자 중 일부" in message
  assert len(message) < logging_setup.MAX_MESSAGE_LENGTH + 100


def test_maskingFailureDoesNotExposeOriginal(maskedLogging, streamOutput, monkeypatch):
  def failingMask(*args, **kwargs):
    raise RuntimeError("시험 오류")

  monkeypatch.setattr(logging_setup, "maskText", failingMask)
  LOGGER.info("token=%s", SECRET)
  assertMasked(maskedLogging, streamOutput)
  assert "로그 마스킹 실패" in maskedLogging.text
  assert "RuntimeError" in maskedLogging.text


def test_configureIsIdempotentAndRestorable():
  originalFactory = logging.getLogRecordFactory()
  rootLevel = logging.getLogger().level
  restoreFirst = configureLogging(logging.ERROR)
  installed = logging.getLogRecordFactory()
  restoreSecond = configureLogging()
  try:
    assert isinstance(installed, MaskingRecordFactory)
    assert logging.getLogRecordFactory() is installed
    assert logging.getLogger().level == logging.ERROR
    restoreSecond()
    assert logging.getLogRecordFactory() is installed
  finally:
    restoreFirst()
  assert logging.getLogRecordFactory() is originalFactory
  assert logging.getLogger().level == rootLevel


def test_invalidLevelChangesNothing():
  originalFactory = logging.getLogRecordFactory()
  with pytest.raises(ValueError):
    configureLogging("NO_SUCH_LEVEL")
  assert logging.getLogRecordFactory() is originalFactory


def test_noHandlerOrFileIsCreated(tmp_path, monkeypatch):
  monkeypatch.chdir(tmp_path)
  handlers = list(logging.getLogger().handlers)
  restore = configureLogging()
  try:
    LOGGER.warning("파일을 만들지 않음")
    assert logging.getLogger().handlers == handlers
  finally:
    restore()
  assert list(tmp_path.iterdir()) == []


def test_pytestCapturedOutputIsMasked(pytester):
  """pytest 터미널 출력과 JUnit XML의 수집 로그에도 원문이 남지 않는다."""
  pytester.makeini("[pytest]\naddopts = --import-mode=importlib\n")
  pytester.makepyfile(
    test_capture="""
    import logging
    from support.logging_setup import configureLogging

    def test_fails_after_logging():
      restore = configureLogging(logging.DEBUG)
      try:
        value = "FakeSecret" + "0123456789"
        logging.getLogger("probe").error("headers=%s", {"Authorization": value})
      finally:
        restore()
      raise AssertionError("의도한 실패")
    """
  )
  result = pytester.runpytest_inprocess(
    "--junitxml=junit.xml", "-o", "junit_logging=all", "-o", "log_level=DEBUG"
  )
  result.assert_outcomes(failed=1)
  terminal = result.stdout.str() + result.stderr.str()
  report = (pytester.path / "junit.xml").read_text(encoding="utf-8")
  for output in (terminal, report):
    assert SECRET not in output
    assert MASK in output
