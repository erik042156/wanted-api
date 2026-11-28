"""발송 도구(notify/send_slack.py)의 Mock 검증. 실제 전송은 하지 않는다.

발송 조건의 환경변수는 합성 값을 인자로 전달하며, 전송은 가짜 전송 객체나 가짜 송신 지점으로 대신한다.
바깥 실행의 외부 통신 차단은 유지된다.
"""

import ast
import json
import logging
import socket
from pathlib import Path

import pytest
import requests

from config.tc_catalog import TC_CATALOG
from network_guard import ExternalNetworkBlockedError
from notify import send_slack
from notify.send_slack import (
  SIMULATED_HEADER,
  TEST_HEADER,
  buildTestMessages,
  findUnmetConditions,
  main,
)
from reporting import slack_sender
from reporting.run_marker import formatHtmlMarker
from reporting.slack_message import MOCK_FAILURE_TITLE, MOCK_SUCCESS_TITLE, SlackMessage
from support.secret_registry import SECRETS

pytestmark = pytest.mark.exposure

AUTOMATION_DIR = Path(__file__).resolve().parents[2]
ALL_TARGETS = tuple(sorted(TC_CATALOG))
MODULE = "tests.mock.test_sample"
CASES = [(MODULE, "test_first"), (MODULE, "test_second")]
REQUIRED = {MODULE: {"test_first": 1, "test_second": 1}}
RUN_ID = "4d" * 16
# 합성 값이며 실제 Webhook이 아니다.
SECRET_PART = "synthNotifyToken77qz"
WEBHOOK_PATH = f"/services/T0NOTIFY1/B0NOTIFY2/{SECRET_PART}"
WEBHOOK_URL = f"https://hooks.slack.com{WEBHOOK_PATH}"
ENVIRON = {
  "GITHUB_ACTIONS": "true",
  "GITHUB_EVENT_NAME": "workflow_dispatch",
  "GITHUB_REF": "refs/heads/main",
  "GITHUB_RUN_ATTEMPT": "1",
  "SLACK_WEBHOOK_URL": WEBHOOK_URL,
}
ARGUMENTS = ("--pytest-exit-code", "0", "--run-id", RUN_ID)


@pytest.fixture(autouse=True)
def isolatedSecrets():
  snapshot = SECRETS.snapshot()
  yield
  SECRETS.restore(snapshot)


class RecordingFactory:
  """전송 객체의 생성과 전송을 기록한다. outcomes는 전송 순서의 Status Code나 예외다."""

  def __init__(self, *outcomes) -> None:
    self.outcomes = list(outcomes) or [200, 200]
    self.createdCount = 0
    self.calls: list[tuple[str, dict, float]] = []

  def __call__(self):
    self.createdCount += 1
    return self

  def post(self, url: str, payload: dict, timeoutSeconds: float) -> int:
    self.calls.append((url, payload, timeoutSeconds))
    outcome = self.outcomes.pop(0)
    if isinstance(outcome, BaseException):
      raise outcome
    return outcome


class ProbingFactory(RecordingFactory):
  """전송하는 동안 지정한 이름을 조회해 발송 구간의 네트워크 제한을 확인한다."""

  def __init__(self, host: str, port: int) -> None:
    super().__init__()
    self.address = (host, port)

  def post(self, url: str, payload: dict, timeoutSeconds: float) -> int:
    self.calls.append((url, payload, timeoutSeconds))
    socket.getaddrinfo(*self.address)
    return 200


@pytest.fixture
def requiredPath(tmp_path) -> Path:
  path = tmp_path / "required.json"
  path.write_text(json.dumps(REQUIRED), encoding="utf-8")
  return path


@pytest.fixture
def makeReports(tmp_path, buildJunit):
  def make(cases=None, junit: bytes | None = None, **options) -> Path:
    reportDir = tmp_path / "reports" / "mock"
    reportDir.mkdir(parents=True, exist_ok=True)
    options.setdefault("targets", ALL_TARGETS)
    content = junit
    if content is None:
      options.setdefault("runId", RUN_ID)
      content = buildJunit(CASES if cases is None else cases, **options)
    (reportDir / "junit.xml").write_bytes(content)
    marker = formatHtmlMarker("mock", RUN_ID, "Mock 검증")
    (reportDir / "report.html").write_text(f"<html></html>{marker}", encoding="utf-8")
    return reportDir

  return make


@pytest.fixture
def run(requiredPath, capfd, caplog):
  """도구를 실행하고 (종료 코드, 표준 출력·오류·로그를 합친 문자열)을 반환한다."""
  caplog.set_level(logging.DEBUG)

  def execute(reportDir: Path, factory=None, environ=ENVIRON, argv=ARGUMENTS) -> tuple[int, str]:
    options = {} if factory is None else {"transportFactory": factory}
    code = main(list(argv), reportDir, requiredPath, environ, **options)
    captured = capfd.readouterr()
    output = captured.out + captured.err + caplog.text
    assertNoLeak(output, reportDir)
    return code, output

  return execute


def assertNoLeak(output: str, reportDir: Path) -> None:
  for part in (SECRET_PART, "T0NOTIFY1", "hooks.slack.com/services", "Traceback", str(reportDir)):
    assert part not in output
  assert str(AUTOMATION_DIR) not in output


def test_sendsResultThenSimulatedFailure(makeReports, run):
  factory = RecordingFactory()
  code, output = run(makeReports(), factory)
  assert code == 0
  assert factory.createdCount == 1
  assert [(url, timeout) for url, _, timeout in factory.calls] == [(WEBHOOK_URL, 10)] * 2
  first, second = (payload["text"] for _, payload, _ in factory.calls)
  assert first.startswith(f"{TEST_HEADER}\n{MOCK_SUCCESS_TITLE}\n")
  assert TEST_HEADER.startswith("[발송 시험]")
  assert MOCK_FAILURE_TITLE not in first and "모의 실패" not in first
  assert second.startswith("[모의 실패 · 발송 시험 · 실제 테스트 실패 아님]\n")
  assert MOCK_FAILURE_TITLE in second
  assert MOCK_SUCCESS_TITLE not in second and "[성공]" not in second
  assert "실제 종료 코드가 아님" in second
  for text in (first, second):
    assert "Mock 테스트(코드 검증) 결과: 전체 2 | 통과 2 | 실패 0 | 오류 0 | skip 0" in text
    assert "실제 QA TC 36건 미실행(실제 API 미실행)" in text
    assert SECRET_PART not in text
  assert "1/2 발송 시험 결과: 발송 - Status 200" in output
  assert "2/2 모의 실패: 발송 - Status 200" in output
  assert slack_sender.SEND_ENABLED is False


@pytest.mark.parametrize(
  "name, value",
  [
    ("GITHUB_ACTIONS", None),
    ("GITHUB_ACTIONS", "false"),
    ("GITHUB_ACTIONS", "True"),
    ("GITHUB_EVENT_NAME", None),
    ("GITHUB_EVENT_NAME", "push"),
    ("GITHUB_EVENT_NAME", "pull_request"),
    ("GITHUB_EVENT_NAME", "schedule"),
    ("GITHUB_REF", None),
    ("GITHUB_REF", "refs/heads/feature"),
    ("GITHUB_REF", "refs/tags/main"),
    ("GITHUB_REF", "main"),
    ("GITHUB_RUN_ATTEMPT", None),
    ("GITHUB_RUN_ATTEMPT", ""),
    ("GITHUB_RUN_ATTEMPT", "2"),
    ("GITHUB_RUN_ATTEMPT", "01"),
    ("SLACK_WEBHOOK_URL", None),
    ("SLACK_WEBHOOK_URL", ""),
    ("SLACK_WEBHOOK_URL", f"https://example.invalid{WEBHOOK_PATH}"),
    ("SLACK_WEBHOOK_URL", f"http://hooks.slack.com{WEBHOOK_PATH}"),
    ("SLACK_WEBHOOK_URL", f"{WEBHOOK_URL}\n"),
    ("SLACK_WEBHOOK_URL", f"{WEBHOOK_URL}?a=1"),
  ],
  ids=[
    "noActions", "actionsFalse", "actionsCase", "noEvent", "push", "pullRequest", "schedule",
    "noRef", "branch", "tag", "shortRef", "noAttempt", "emptyAttempt", "rerun", "paddedAttempt",
    "noUrl", "emptyUrl", "otherHost", "http", "newline", "query",
  ],
)
def test_unmetConditionNeverCreatesTransport(makeReports, run, name, value):
  environ = {key: item for key, item in ENVIRON.items() if key != name}
  if value is not None:
    environ[name] = value
  assert len(findUnmetConditions(environ)) == 1
  factory = RecordingFactory()
  code, output = run(makeReports(), factory, environ)
  assert code == 2
  assert factory.createdCount == 0 and factory.calls == []
  assert "발송 조건을 충족하지 않아 보내지 않습니다." in output
  assert "example.invalid" not in output


def test_defaultEnvironmentIsProcessEnvironment(makeReports, run, monkeypatch):
  for name in ENVIRON:
    monkeypatch.delenv(name, raising=False)
  factory = RecordingFactory()
  assert run(makeReports(), factory, environ=None)[0] == 2
  assert factory.createdCount == 0
  for name, value in ENVIRON.items():
    monkeypatch.setenv(name, value)
  assert run(makeReports(), factory, environ=None)[0] == 0
  assert len(factory.calls) == 2


@pytest.mark.parametrize(
  "options, argv",
  [
    ({}, ("--pytest-exit-code", "1", "--run-id", RUN_ID)),
    ({}, ("--pytest-exit-code", "2", "--run-id", RUN_ID)),
    ({}, ("--pytest-exit-code", "", "--run-id", RUN_ID)),
    ({}, ("--pytest-exit-code", "0")),
    ({}, ("--pytest-exit-code", "0", "--run-id", "5e" * 16)),
    ({"cases": [CASES[0], (*CASES[1], ("failure",))]}, ARGUMENTS),
    ({"cases": [CASES[0], (*CASES[1], ("skipped",))]}, ARGUMENTS),
    ({"cases": CASES[:1]}, ARGUMENTS),
    ({"targets": ALL_TARGETS[:-1]}, ARGUMENTS),
    ({"junit": b"<testsuites>"}, ARGUMENTS),
    ({"runMode": "실제 API(--live)"}, ARGUMENTS),
  ],
  ids=[
    "exitFailure", "exitInterrupted", "exitUnknown", "noRunId", "otherRun", "failure", "skip",
    "partialRun", "targets", "damaged", "live",
  ],
)
def test_nonSuccessResultSendsNothing(makeReports, run, options, argv):
  factory = RecordingFactory()
  code, output = run(makeReports(**options), factory, argv=argv)
  assert code == 1
  assert factory.createdCount == 0 and factory.calls == []
  assert "발송 0건" in output


def test_missingReportsSendNothing(tmp_path, run):
  factory = RecordingFactory()
  assert run(tmp_path / "none", factory)[0] == 1
  assert factory.createdCount == 0


def test_indistinctMessagesAreNotBuilt(makeReports, requiredPath, monkeypatch):
  """모의 실패 메시지가 성공 제목을 갖는 구성이면 두 메시지를 만들지 않는다."""
  reportDir = makeReports()
  assert buildTestMessages(0, reportDir, requiredPath, RUN_ID) is not None
  monkeypatch.setattr(send_slack, "SIMULATED_EXIT_CODE", 0)
  assert buildTestMessages(0, reportDir, requiredPath, RUN_ID) is None
  monkeypatch.setattr(send_slack, "SIMULATED_EXIT_CODE", 1)
  monkeypatch.setattr(send_slack, "SIMULATED_NOTE", MOCK_SUCCESS_TITLE)
  assert buildTestMessages(0, reportDir, requiredPath, RUN_ID) is None


def test_successCheckDoesNotDependOnMessageTitle(
  makeReports, requiredPath, monkeypatch
):
  """제목 조립이 잘못되어도 성공 판정이 아닌 결과로는 메시지를 만들지 않는다."""
  titles = iter((MOCK_SUCCESS_TITLE, MOCK_FAILURE_TITLE))
  monkeypatch.setattr(
    send_slack, "buildGateMessage", lambda gate: SlackMessage((next(titles),))
  )
  assert buildTestMessages(1, makeReports(), requiredPath, RUN_ID) is None


@pytest.mark.parametrize(
  "outcome",
  [201, 302, 404, 429, 500, requests.Timeout(WEBHOOK_URL), RuntimeError(WEBHOOK_URL)],
  ids=["created", "redirect", "notFound", "rateLimit", "serverError", "timeout", "runtime"],
)
def test_firstFailureStopsWithoutSecondOrRetry(makeReports, run, outcome):
  factory = RecordingFactory(outcome, 200)
  code, output = run(makeReports(), factory)
  assert code == 1
  assert len(factory.calls) == 1
  assert "남은 1건은 보내지 않으며" in output


@pytest.mark.parametrize(
  "outcome", [500, requests.ConnectionError(WEBHOOK_URL)], ids=["serverError", "connection"]
)
def test_secondFailureIsNotRetried(makeReports, run, outcome):
  factory = RecordingFactory(200, outcome)
  code, output = run(makeReports(), factory)
  assert code == 1
  assert len(factory.calls) == 2
  assert "2/2 모의 실패: 실패" in output and "남은 0건" in output


def test_interruptDuringSendStopsWithTypeOnly(makeReports, run):
  factory = RecordingFactory(KeyboardInterrupt(WEBHOOK_URL), 200)
  code, output = run(makeReports(), factory)
  assert code == 2
  assert len(factory.calls) == 1
  assert "KeyboardInterrupt" in output


@pytest.mark.parametrize("target", ["evaluate", "factory"])
def test_unexpectedErrorShowsTypeOnly(makeReports, run, monkeypatch, target):
  def fail(*args):
    raise ValueError(f"실패 {WEBHOOK_URL} {AUTOMATION_DIR}")

  factory = RecordingFactory()
  if target == "evaluate":
    monkeypatch.setattr(send_slack, "evaluateReports", fail)
  code, output = run(makeReports(), fail if target == "factory" else factory)
  assert code == 2
  assert factory.calls == []
  assert "발송 도구 오류로 중단합니다(ValueError)." in output


def test_defaultTransportSendsTwiceThroughRequests(makeReports, run, fakeTransport):
  fakeTransport.reply(200, b"synthResponseBody91")
  fakeTransport.reply(200, b"synthResponseBody91")
  code, output = run(makeReports())
  assert code == 0
  assert [
    (sent.scheme, sent.host, sent.port, sent.method, sent.path) for sent in fakeTransport.sent
  ] == [("https", "hooks.slack.com", 443, "POST", WEBHOOK_PATH)] * 2
  assert {(sent.connectTimeout, sent.readTimeout) for sent in fakeTransport.sent} == {(10, 10)}
  assert "synthResponseBody91" not in output


@pytest.mark.parametrize(
  "status, headers",
  [(302, {"Location": WEBHOOK_URL}), (503, {"Retry-After": "0"})],
  ids=["redirect", "retryAfter"],
)
def test_defaultTransportDoesNotFollowOrRetry(makeReports, run, fakeTransport, status, headers):
  fakeTransport.reply(status, b"synthResponseBody91", headers)
  code, output = run(makeReports())
  assert code == 1
  assert len(fakeTransport.sent) == 1
  assert f"Status {status}" in output and "synthResponseBody91" not in output


def test_defaultTransportIsNotUsedWithoutConditions(makeReports, run, fakeTransport):
  assert run(makeReports(), environ={**ENVIRON, "GITHUB_EVENT_NAME": "push"})[0] == 2
  assert fakeTransport.sent == []


@pytest.mark.parametrize(
  "host, port",
  [("example.invalid", 443), ("hooks.slack.com", 80), ("www.wanted.co.kr", 443)],
  ids=["otherHost", "otherPort", "wanted"],
)
def test_sendWindowResolvesOnlyWebhookHost(makeReports, run, networkGuard, host, port):
  original = socket.getaddrinfo
  factory = ProbingFactory(host, port)
  code, output = run(makeReports(), factory)
  assert code == 1
  assert "ExternalNetworkBlockedError" in output and len(factory.calls) == 1
  # 도구의 제한에서 막혀 바깥 차단 장치에는 닿지 않는다.
  assert networkGuard.peekAttempts() == []
  assert socket.getaddrinfo is original


def test_sendWindowPassesWebhookHostToOuterGuard(makeReports, run, networkGuard):
  """허용 Host는 도구의 차단을 지나며, 시험에서는 바깥 차단 장치가 막는다."""
  code, _ = run(makeReports(), ProbingFactory("hooks.slack.com", 443))
  assert code == 1
  attempts = networkGuard.consumeAttempts()
  assert [(item.operation, item.target) for item in attempts] == [
    ("getaddrinfo", "hooks.slack.com:443")
  ]


def test_networkIsBlockedOutsideSendWindow(makeReports, run, monkeypatch, networkGuard):
  original = socket.getaddrinfo

  def connect(*args):
    socket.getaddrinfo("hooks.slack.com", 443)

  monkeypatch.setattr(send_slack, "evaluateReports", connect)
  factory = RecordingFactory()
  code, output = run(makeReports(), factory)
  assert code == 2
  assert ExternalNetworkBlockedError.__name__ in output
  assert networkGuard.peekAttempts() == [] and factory.calls == []
  assert socket.getaddrinfo is original


def test_networkIsOpenOnlyWhileSending(makeReports, run, monkeypatch):
  """메시지 조립, 발송 사이의 출력 시점에는 닫혀 있고 전송 중에만 열린다."""
  guards = []
  states = []
  originalInstall = send_slack.NetworkGuard.install
  originalEvaluate = send_slack.evaluateReports

  def install(guard):
    guards.append(guard)
    originalInstall(guard)

  def evaluate(*args):
    states.append(("build", guards[0].isAllowed))
    return originalEvaluate(*args)

  def record(*args, **options):
    states.append(("print", guards[0].isAllowed))

  class Factory(RecordingFactory):
    def post(self, url, payload, timeoutSeconds):
      states.append(("post", guards[0].isAllowed))
      return super().post(url, payload, timeoutSeconds)

  monkeypatch.setattr(send_slack.NetworkGuard, "install", install)
  monkeypatch.setattr(send_slack, "evaluateReports", evaluate)
  monkeypatch.setattr(send_slack, "print", record, raising=False)
  assert run(makeReports(), Factory())[0] == 0
  assert states == [
    ("build", False), ("build", False), ("post", True), ("print", False),
    ("post", True), ("print", False), ("print", False),
  ]
  assert [guard.isAllowed for guard in guards] == [False]


@pytest.mark.parametrize(
  "option", ["--webhook-url", "--send", "--allow-send", "--report-dir", "--run", "--timeout"]
)
def test_commandLineCannotChangeTarget(makeReports, requiredPath, capsys, option):
  factory = RecordingFactory()
  with pytest.raises(SystemExit) as info:
    main([f"{option}={WEBHOOK_URL}"], makeReports(), requiredPath, ENVIRON, factory)
  assert info.value.code == 2
  captured = capsys.readouterr()
  assert SECRET_PART not in captured.out + captured.err
  assert factory.createdCount == 0


def findAllowSendUsers() -> list[str]:
  """시험 코드 밖에서 allowSend에 상수 True를 전달하는 파일."""
  users = set()
  for path in AUTOMATION_DIR.rglob("*.py"):
    relative = path.relative_to(AUTOMATION_DIR)
    if relative.parts[0] in ("tests", "reports"):
      continue
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
      if isinstance(node, ast.keyword) and node.arg == "allowSend":
        if isinstance(node.value, ast.Constant) and node.value.value is True:
          users.add(relative.as_posix())
  return sorted(users)


def test_onlySendToolAllowsSending():
  assert findAllowSendUsers() == ["notify/send_slack.py"]


def test_otherCodeDoesNotImportSendTool():
  importers = []
  for path in AUTOMATION_DIR.rglob("*.py"):
    relative = path.relative_to(AUTOMATION_DIR)
    if relative.parts[0] in ("tests", "reports", "notify"):
      continue
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
      names = []
      if isinstance(node, ast.Import):
        names = [alias.name for alias in node.names]
      elif isinstance(node, ast.ImportFrom):
        names = [node.module or ""]
      if any(name.split(".")[0] == "notify" for name in names):
        importers.append(relative.as_posix())
  assert importers == []
