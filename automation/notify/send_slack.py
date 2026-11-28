"""Mock 결과 알림의 발송·수신 시험 도구(AUTOMATION_GUIDE 16.4절 7A-S).

발송 조건(모두 정확히 일치해야 한다. 하나라도 아니면 전송 객체를 만들지 않는다)
- GitHub Actions의 workflow_dispatch 실행, ref가 refs/heads/main, 실행 시도 1
- 환경변수 SLACK_WEBHOOK_URL이 있고 허용한 Webhook 형식
저장소 변수 SLACK_VERIFY_RUN(실행 번호)은 Workflow의 job 조건이 확인한다.

보내는 메시지는 정확히 2건이다.
1. 이번 실행의 게이트 결과. 맨 앞에 '[발송 시험]'을 표시한다.
2. 같은 리포트를 pytest 종료 코드 1로 판정한 모의 실패. 맨 앞에 실제 테스트 실패가 아님을 표시한다.
이번 실행의 결과가 Mock 성공 판정이 아니거나('확인 불가' 포함) 두 메시지를 의도대로 만들지 못하면 한 건도
보내지 않는다. 승인 범위는 성공 1건과 모의 실패 1건이며 실제 실패 알림은 범위가 아니다. 첫 발송이 실패하면
두 번째를 보내지 않고, 재시도하지 않는다.

실행 방법(automation/에서)
  python -m notify.send_slack --run-id <식별값> --pytest-exit-code <코드>
종료 코드는 두 건 모두 발송이면 0, 결과 때문에 보내지 않았거나 발송 실패면 1, 발송 조건 미충족·사용 오류·
실행 중 오류는 2다. 출력에는 고정 문구, 발송 상태, Status Code, 예외 타입 이름만 쓰며 URL, 응답 본문, 로컬
경로를 쓰지 않는다.

네트워크: 실행하는 동안 network_guard의 차단을 설치하고 발송 구간에서만 연다. 열린 구간에도 이름 조회는
hooks.slack.com:443만 허용한다.

한계
- 이름 조회를 거치지 않는 IP 주소 직접 연결은 발송 구간에서 막지 못한다. 이름 조회 결과의 진위는 확인하지
  않으며 TLS 인증서 확인에 의존한다. 차단은 이 프로세스의 Python socket·ssl 계층에만 적용된다.
- 발송 조건의 환경변수는 호출자가 바꿀 수 있다. 실수로 인한 실행을 막는 확인이며 권한 통제가 아니다.
- 중복 발송 방지는 Workflow의 실행 번호 조건과 실행 시도 확인에 의존한다. 이 도구는 이전 발송을 기록하지
  않는다.
- 전송 중 응답을 받지 못한 실패는 Slack에 전달됐는지 알 수 없다.
"""

import os
import socket
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path

from network_guard import ExternalNetworkBlockedError, NetworkGuard
from reporting.report_gate import (
  DEFAULT_REPORT_DIR,
  EXIT_ERROR,
  EXIT_NOT_PASSED,
  EXIT_PASSED,
  GateResult,
  QuietParser,
  evaluateReports,
  parseExitCode,
)
from reporting.required_tests import REQUIRED_TESTS_PATH
from reporting.result_summary import RunMode
from reporting.slack_message import (
  MOCK_FAILURE_TITLE,
  MOCK_SUCCESS_TITLE,
  SlackMessage,
  buildGateMessage,
)
from reporting.slack_sender import (
  RequestsSlackTransport,
  SendStatus,
  SlackTransport,
  isAllowedWebhookUrl,
  sendSlackMessage,
)

WEBHOOK_VARIABLE = "SLACK_WEBHOOK_URL"
WEBHOOK_HOST = "hooks.slack.com"
WEBHOOK_PORT = 443
TIMEOUT_SECONDS = 10
# (환경변수, 필요한 값, 충족하지 않을 때의 고정 문구)
REQUIRED_ENVIRONMENT = (
  ("GITHUB_ACTIONS", "true", "GitHub Actions 실행이 아님"),
  ("GITHUB_EVENT_NAME", "workflow_dispatch", "workflow_dispatch 실행이 아님"),
  ("GITHUB_REF", "refs/heads/main", "ref가 refs/heads/main이 아님"),
  ("GITHUB_RUN_ATTEMPT", "1", "첫 실행 시도가 아님"),
)

TEST_HEADER = "[발송 시험] 이번 실행의 Mock 게이트 결과"
SIMULATED_HEADER = "[모의 실패 · 발송 시험 · 실제 테스트 실패 아님]"
SIMULATED_NOTE = "같은 리포트를 pytest 종료 코드 1로 가정해 만든 알림이며 실제 종료 코드가 아님"
SIMULATED_EXIT_CODE = 1
MESSAGE_NAMES = ("발송 시험 결과", "모의 실패")


def findUnmetConditions(environ: Mapping[str, str]) -> list[str]:
  """충족하지 않은 발송 조건의 고정 문구 목록. 환경변수의 값은 넣지 않는다."""
  unmet = [
    label for name, expected, label in REQUIRED_ENVIRONMENT if environ.get(name) != expected
  ]
  webhookUrl = environ.get(WEBHOOK_VARIABLE)
  if not webhookUrl:
    unmet.append(f"환경변수 {WEBHOOK_VARIABLE} 없음")
  elif not isAllowedWebhookUrl(webhookUrl):
    unmet.append(f"환경변수 {WEBHOOK_VARIABLE}가 허용한 형식이 아님")
  return unmet


def _isReadableMockResult(gate: GateResult) -> bool:
  """업로드 게이트를 통과한 이번 실행의 Mock 리포트인지 확인한다."""
  summary = gate.summary
  return summary is not None and summary.runMode is RunMode.MOCK and gate.isUploadable


def buildTestMessages(
  exitCode: int | None, reportDir: Path, requiredPath: Path, runId: str
) -> tuple[SlackMessage, SlackMessage] | None:
  """(발송 시험 결과, 모의 실패) 메시지. 의도한 두 메시지를 만들 수 없으면 None이다."""

  def evaluate(code: int | None) -> GateResult:
    return evaluateReports(code, reportDir, requiredPath, None, runId)

  actual = evaluate(exitCode)
  if not (_isReadableMockResult(actual) and actual.isSuccess):
    return None
  simulated = evaluate(SIMULATED_EXIT_CODE)
  if not _isReadableMockResult(simulated) or simulated.isSuccess:
    return None
  testMessage = SlackMessage((TEST_HEADER, *buildGateMessage(actual).lines))
  failureMessage = SlackMessage(
    (SIMULATED_HEADER, SIMULATED_NOTE, *buildGateMessage(simulated).lines)
  )
  # 두 메시지의 제목이 서로 바뀌거나 섞이지 않았는지 보낼 문자열로 확인한다.
  isDistinct = (
    MOCK_SUCCESS_TITLE in testMessage.text
    and MOCK_FAILURE_TITLE not in testMessage.text
    and failureMessage.text.startswith(SIMULATED_HEADER)
    and MOCK_FAILURE_TITLE in failureMessage.text
    and MOCK_SUCCESS_TITLE not in failureMessage.text
  )
  return (testMessage, failureMessage) if isDistinct else None


@contextmanager
def _guardedNetwork() -> Iterator[NetworkGuard]:
  """모든 외부 통신을 막고, 연 구간에서도 Webhook Host의 이름 조회만 통과시킨다."""
  originalResolver = socket.getaddrinfo

  def resolveWebhookOnly(host, port, *args, **kwargs):
    if (host, port) != (WEBHOOK_HOST, WEBHOOK_PORT):
      raise ExternalNetworkBlockedError("허용 대상이 아닌 이름 조회를 차단했습니다.")
    return originalResolver(host, port, *args, **kwargs)

  guard = NetworkGuard()
  # 차단 장치가 이 제한을 감싸므로 차단 상태에서는 차단 장치가, 연 구간에서는 이 제한이 적용된다.
  socket.getaddrinfo = resolveWebhookOnly
  try:
    guard.install()
    yield guard
  finally:
    guard.restore()
    socket.getaddrinfo = originalResolver


def _createTransport() -> SlackTransport:
  return RequestsSlackTransport(allowSend=True)


def _sendInOrder(
  messages: tuple[SlackMessage, SlackMessage],
  webhookUrl: str,
  transport: SlackTransport,
  guard: NetworkGuard,
) -> int:
  """메시지를 순서대로 한 번씩 보낸다. 실패하면 남은 메시지를 보내지 않는다."""
  __tracebackhide__ = True
  total = len(messages)
  for number, (name, message) in enumerate(zip(MESSAGE_NAMES, messages, strict=True), 1):
    with guard.allowWhen(True):
      result = sendSlackMessage(
        message,
        webhookUrl,
        transport=transport,
        timeoutSeconds=TIMEOUT_SECONDS,
        allowSend=True,
      )
    print(f"{number}/{total} {name}: {result.status.value} - {result.detail}")
    if result.status is not SendStatus.SENT:
      print(f"발송에 실패해 중단합니다. 남은 {total - number}건은 보내지 않으며 재시도하지 않습니다.")
      return EXIT_NOT_PASSED
  print(f"{total}건 발송 완료. 실제 수신은 채널에서 확인해야 합니다.")
  return EXIT_PASSED


def main(
  argv: Sequence[str] | None = None,
  reportDir: Path = DEFAULT_REPORT_DIR,
  requiredPath: Path = REQUIRED_TESTS_PATH,
  environ: Mapping[str, str] | None = None,
  transportFactory: Callable[[], SlackTransport] = _createTransport,
) -> int:
  """발송 CLI. Webhook, 리포트 위치, 발송 조건은 명령행으로 바꿀 수 없다(뒤의 네 인자는 Mock 검증용)."""
  __tracebackhide__ = True
  parser = QuietParser(
    prog="python -m notify.send_slack",
    description="Mock 결과의 발송 시험 2건(결과, 모의 실패)을 승인된 수동 실행에서만 보낸다.",
    allow_abbrev=False,
  )
  parser.add_argument(
    "--pytest-exit-code", default="", help="pytest 종료 코드. 생략하거나 비면 확인 불가"
  )
  parser.add_argument(
    "--run-id", default="", help="준비 단계(reporting.run_marker)의 식별값. 생략하거나 비면 확인 불가"
  )
  arguments = parser.parse_args(argv)
  try:
    source = os.environ if environ is None else environ
    unmet = findUnmetConditions(source)
    if unmet:
      print("발송 조건을 충족하지 않아 보내지 않습니다.", file=sys.stderr)
      for label in unmet:
        print(f"  - {label}", file=sys.stderr)
      return EXIT_ERROR
    with _guardedNetwork() as guard:
      messages = buildTestMessages(
        parseExitCode(arguments.pytest_exit_code), reportDir, requiredPath, arguments.run_id
      )
      if messages is None:
        print(
          "이번 실행의 결과가 Mock 성공 판정으로 확인되지 않아 보내지 않습니다(발송 0건).",
          file=sys.stderr,
        )
        return EXIT_NOT_PASSED
      return _sendInOrder(messages, source[WEBHOOK_VARIABLE], transportFactory(), guard)
  except (Exception, KeyboardInterrupt) as error:
    # 예외의 메시지와 traceback에 URL이나 로컬 경로가 담길 수 있으므로 타입 이름만 알린다.
    print(f"발송 도구 오류로 중단합니다({type(error).__name__}).", file=sys.stderr)
    return EXIT_ERROR


if __name__ == "__main__":
  sys.exit(main())
