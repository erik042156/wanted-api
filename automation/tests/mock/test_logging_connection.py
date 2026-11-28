"""conftest.py의 로깅 마스킹 실행 연결 검증. 모든 비밀값은 가짜 시험 값이다."""

import logging

import pytest

from support.logging_setup import MaskingRecordFactory
from support.masking import MASK

SECRET = "FakeSecret0123456789"
LOGGER = logging.getLogger("tests.mock.connection")


def test_logsAreMaskedWithoutExplicitSetup(caplog):
  """일반 실행에서는 테스트가 configureLogging을 호출하지 않아도 마스킹된다."""
  assert isinstance(logging.getLogRecordFactory(), MaskingRecordFactory)
  LOGGER.warning("headers=%s", {"Authorization": SECRET})
  assert SECRET not in caplog.text
  assert MASK in caplog.text


PROBE = """
import logging

LOGGER = logging.getLogger("probe")
SECRET = "FakeSecret" + "0123456789"
LOGGER.error("수집 단계 token=%s", SECRET)

def test_probe():
  LOGGER.error("headers=%s", {"Authorization": SECRET})
  LOGGER.error("%s", "x" * 480 + " password=" + SECRET + " " + "y" * 3000)
  raise AssertionError("의도한 실패")
"""


def test_runInstallsMaskingAndRestoresIt(nestedProject, unmaskedFactory):
  (nestedProject.path / "tests" / "mock" / "test_probe.py").write_text(PROBE, encoding="utf-8")
  records = []

  class Collector(logging.Handler):
    def emit(self, record):
      records.append(record.getMessage())

  handler = Collector()
  logging.getLogger().addHandler(handler)
  try:
    result = nestedProject.runpytest_inprocess(
      "--junitxml=junit.xml", "-o", "junit_logging=all"
    )
  finally:
    logging.getLogger().removeHandler(handler)

  result.assert_outcomes(failed=1)
  assert logging.getLogRecordFactory() is unmaskedFactory
  probeRecords = [message for message in records if "token=" in message or "headers=" in message]
  assert len(probeRecords) == 2  # 수집(import) 단계와 테스트 단계
  assert any("자 중 일부" in message for message in records)
  report = (nestedProject.path / "junit.xml").read_text(encoding="utf-8")
  terminal = result.stdout.str() + result.stderr.str()
  for output in (*records, report, terminal):
    assert "FakeSecret0" not in output
  assert MASK in terminal
  assert MASK in report


def test_masksSubConftestImportLog(nestedProject, unmaskedFactory, caplog):
  probeDir = nestedProject.path / "tests" / "mock" / "logProbe"
  probeDir.mkdir()
  (probeDir / "conftest.py").write_text(
    "import logging\nlogging.getLogger('probe').error('token=%s', 'FakeSecret' + '0123456789')\n",
    encoding="utf-8",
  )
  (probeDir / "test_ok.py").write_text("def test_ok():\n  pass\n", encoding="utf-8")
  nestedProject.runpytest_inprocess("tests/mock/logProbe").assert_outcomes(passed=1)
  assert SECRET not in caplog.text
  assert f"token={MASK}" in caplog.text
  assert logging.getLogRecordFactory() is unmaskedFactory


def test_nestedRunKeepsOuterMasking(nestedProject):
  outer = logging.getLogRecordFactory()
  (nestedProject.path / "tests" / "mock" / "test_ok.py").write_text(
    "def test_ok():\n  pass\n", encoding="utf-8"
  )
  nestedProject.runpytest_inprocess().assert_outcomes(passed=1)
  assert logging.getLogRecordFactory() is outer
  assert isinstance(outer, MaskingRecordFactory)


def test_usageErrorAfterInstallStillRestores(nestedProject, unmaskedFactory, monkeypatch):
  """설정 부족으로 --live 실행이 시작되지 않아도 설치한 마스킹을 되돌린다."""
  from config import settings

  monkeypatch.setattr(settings, "RUN_SETTINGS", settings.RunSettings())
  result = nestedProject.runpytest_inprocess("--live")
  assert result.ret == pytest.ExitCode.USAGE_ERROR
  assert logging.getLogRecordFactory() is unmaskedFactory
