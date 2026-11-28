"""게이트·집계 결과로 Slack 알림 메시지를 조립한다(AUTOMATION_GUIDE 16.3, 16.4절).

- 메시지에는 고정 문구, 건수, TC ID, 원인 구분 값만 넣는다. 실패 메시지와 사유의 원문, 응답 값, 로컬
  경로, 게이트의 사유 문장은 옮기지 않는다.
- Mock 실행은 'Mock 테스트(코드 검증) 결과'와 실제 QA TC의 미실행을 구분하며, Mock 판정을 QA Result로
  표시하지 않는다.
- 이번 실행의 것으로 확인되지 않은 리포트의 결과는 표시하지 않는다(report_gate.py의 --run-id 확인).
- 성공 표시는 Mock 성공 판정과 업로드 게이트를 모두 통과한 경우뿐이다. 실제 API 실행의 성공·실패 처리
  기준은 미확정이므로(16.3절) 성공을 표시하지 않는다.
- 모든 메시지는 SlackMessage.text에서 공통 마스킹, 멘션 방지, mrkdwn 이스케이프, 길이 제한을 거친다.

실행 도구(automation/에서. 미리보기만 하며 발송 기능과 발송 옵션이 없다):
  python -m reporting.slack_message --run-id <식별값> --pytest-exit-code <코드>
식별값은 pytest 전에 실행한 준비 단계(python -m reporting.run_marker)의 출력이다. 없으면 '결과 확인 불가'다.
종료 코드 0은 미리보기를 만들었다는 뜻이며 테스트 성공이 아니다. 사용 오류나 확인 중 오류는 2다.

한계
- 이 모듈은 발송 모듈(slack_sender)을 import하지 않는다. 실행 도구는 pytest의 차단 장치가 없는 실행이므로
  network_guard의 차단을 실행하는 동안 설치한다. 차단은 Python socket·ssl 계층에만 적용된다.
- 게이트의 한계(reporting/report_gate.py)가 그대로 적용된다.
"""

import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from network_guard import NetworkGuard
from reporting.report_gate import (
  DEFAULT_REPORT_DIR,
  EXIT_ERROR,
  EXIT_PASSED,
  ORIGIN_FAILURE,
  TARGET_TC_COUNT,
  UPLOAD_NAMES,
  GateResult,
  QuietParser,
  evaluateReports,
  parseExitCode,
)
from reporting.required_tests import REQUIRED_TESTS_PATH
from reporting.result_summary import LABEL_BY_RUN_MODE, RunMode, RunSummary
from support import result_recorder as recording
from support.masking import maskText

# 알림 분량 제한. 판정 기준이 아니다.
MAX_MESSAGE_LENGTH = 3000
TRUNCATION_NOTICE = "(이하 생략: 리포트에서 확인)"
PREVIEW_HEADER = "[미리보기: Slack으로 발송하지 않음]"

UNAVAILABLE_TITLE = "[결과 확인 불가] 성공으로 판단하지 않음"
MOCK_SUCCESS_TITLE = "[성공] Mock 테스트(코드 검증). 실제 서비스 검증 결과가 아님"
MOCK_FAILURE_TITLE = "[실패] Mock 테스트(코드 검증). 성공으로 판단하지 않음"
LIVE_TITLE = "[성공 판정 없음] 실제 API 실행(성공·실패 처리 기준 미확정)"

MOCK_REPORT_LOCATION = f"저장소 상대 위치 automation/reports/mock/ ({', '.join(UPLOAD_NAMES)})"
LIVE_REPORT_LOCATION = "저장소 상대 위치 automation/reports/live/"

# 게이트의 성공 조건 사유(앞부분)를 원인 구분 값으로 바꾼다. 사유 문장은 메시지에 옮기지 않는다.
_GATE_CAUSES = (
  ("pytest 종료 코드", "pytest 종료 코드가 0이 아니거나 확인 불가"),
  ("JUnit 결과", "JUnit 결과 확인 불가"),
  ("실행한 테스트가 없음", "실행한 테스트 없음"),
  ("실패 ", "Mock 테스트의 실패·오류·skip"),
  ("대상 TC", f"대상 TC {TARGET_TC_COUNT}건 불일치"),
  ("필수", "필수 Mock 테스트의 누락·부분 실행 또는 목록 확인 실패"),
  ("업로드 게이트", "업로드 게이트 불통과"),
  (ORIGIN_FAILURE, "리포트가 이번 실행의 산출물로 확인되지 않음"),
)
OTHER_CAUSE = "그 밖의 성공 조건 불충족"


def finalizeText(lines: Sequence[str]) -> str:
  """마스킹, 멘션 방지, mrkdwn 이스케이프를 거친 뒤 줄 단위로 길이를 제한한다."""
  text = maskText("\n".join(lines), maxLength=None)
  # '@here' 같은 표기가 멘션으로 해석되지 않게 바꾼다. '<!channel>' 형식은 아래 이스케이프가 막는다.
  text = text.replace("@", "＠")
  text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
  if len(text) <= MAX_MESSAGE_LENGTH:
    return text
  # 줄 중간에서 자르지 않아 이스케이프 문자가 깨지지 않는다.
  limit = MAX_MESSAGE_LENGTH - len(TRUNCATION_NOTICE) - 1
  head = text[: limit + 1]
  kept = head[: head.rfind("\n")] if "\n" in head else ""
  return f"{kept}\n{TRUNCATION_NOTICE}" if kept else TRUNCATION_NOTICE


@dataclass(frozen=True)
class SlackMessage:
  """알림 메시지. 보내거나 보여 줄 때는 가공을 거친 text만 사용한다."""

  lines: tuple[str, ...] = field(repr=False)

  @property
  def text(self) -> str:
    return finalizeText(self.lines)


def buildUnavailableMessage() -> SlackMessage:
  """결과를 확인할 수 없을 때의 메시지. 건수를 0으로 채우지 않는다."""
  return SlackMessage(
    (
      UNAVAILABLE_TITLE,
      "실행 종류: 확인 불가",
      "테스트 결과 건수, QA Result, 미판정·미실행, 실패 TC ID: 확인 불가",
      "리포트 위치: 확인 필요(실행 로그에서 확인)",
    )
  )


def buildGateMessage(gate: GateResult) -> SlackMessage:
  """Mock 리포트 판정 결과의 메시지. 해석한 결과가 없으면 '결과 확인 불가'다."""
  summary = gate.summary
  if summary is None:
    base = buildUnavailableMessage()
    return SlackMessage((*base.lines, *_gateCauseLines(gate)))
  if summary.runMode is not RunMode.MOCK:
    return buildLiveMessage(summary)
  isSuccess = gate.isSuccess and gate.isUploadable
  counts = summary.pytestCounts
  lines = [
    MOCK_SUCCESS_TITLE if isSuccess else MOCK_FAILURE_TITLE,
    f"실행 종류: {LABEL_BY_RUN_MODE[summary.runMode]}",
    f"Mock 테스트(코드 검증) 결과: 전체 {counts.total} | 통과 {counts.passed} | "
    f"실패 {counts.failed} | 오류 {counts.errors} | skip {counts.skipped}",
    "- Mock 결과는 QA Result가 아니며 QA Result 집계에 포함하지 않음",
    *_notExecutedQaLines(summary),
    *_gateCauseLines(gate),
  ]
  if gate.isUploadable:
    lines.extend(["업로드 판정: 가능", f"리포트 위치: {MOCK_REPORT_LOCATION}"])
  else:
    lines.extend(
      [
        f"업로드 판정: 불가(거부 사유 {len(gate.uploadRefusals)}건)",
        "리포트 위치: 업로드 대상 아님(게이트 출력에서 사유 확인)",
      ]
    )
  return SlackMessage(tuple(lines))


def _notExecutedQaLines(summary: RunSummary) -> list[str]:
  """Mock 실행에서의 실제 QA TC 상태. Mock의 TC 판정 기록은 집계에 들어가지 않는다."""
  actual = summary.actualQaSummary
  if actual is None:
    return ["실제 QA TC: 대상 정보 확인 불가(실제 API 미실행)"]
  total = len(actual.targetTcIds)
  mismatch = "" if total == TARGET_TC_COUNT else f", 기준 {TARGET_TC_COUNT}건과 다름"
  return [
    f"실제 QA TC {total}건 미실행(실제 API 미실행{mismatch})",
    f"- {_formatQaCounts(actual)}",
    "실패 TC ID(실제 QA TC): 없음(실제 API 미실행)",
  ]


def _formatQaCounts(actual: recording.ResultSummary) -> str:
  results = " | ".join(f"{result.value} {count}" for result, count in actual.resultCounts.items())
  return (
    f"QA Result: {results} / 미판정 {len(actual.notJudgedTcIds)} / "
    f"미실행 {len(actual.notExecutedTcIds)}"
  )


def _gateCauseLines(gate: GateResult) -> list[str]:
  causes: dict[str, None] = {}
  for failure in gate.successFailures:
    label = next(
      (label for prefix, label in _GATE_CAUSES if failure.startswith(prefix)), OTHER_CAUSE
    )
    causes[label] = None
  if not causes:
    return ["원인 요약: 없음"]
  return ["원인 요약(구분만):", *(f"- {label}" for label in causes)]


def buildLiveMessage(summary: RunSummary) -> SlackMessage:
  """실제 API 실행 결과의 메시지. Mock 결과는 받지 않는다."""
  if summary.runMode is not RunMode.LIVE:
    raise ValueError("실제 API 실행의 결과만 사용할 수 있습니다.")
  counts = summary.pytestCounts
  lines = [
    LIVE_TITLE,
    f"실행 종류: {LABEL_BY_RUN_MODE[summary.runMode]}",
    f"pytest 실행 결과: 전체 {counts.total} | 통과 {counts.passed} | 실패 {counts.failed} | "
    f"오류 {counts.errors} | skip {counts.skipped}",
  ]
  actual = summary.actualQaSummary
  if actual is None:
    lines.append("실제 QA TC: 대상 정보 확인 불가")
  else:
    failedIds = [
      tcId
      for tcId, record in sorted(summary.tcRecords.items())
      if record.judgement.qaResult is recording.QaResult.FAIL
    ]
    lines.extend(
      [
        f"실제 QA TC {len(actual.targetTcIds)}건",
        f"- {_formatQaCounts(actual)} / 실행 오류 {len(actual.executionErrorTcIds)}",
        f"실패 TC ID: {', '.join(failedIds) if failedIds else '없음'}",
        *_liveCauseLines(summary),
      ]
    )
  lines.append(f"리포트 위치: {LIVE_REPORT_LOCATION}")
  return SlackMessage(tuple(lines))


def _liveCauseLines(summary: RunSummary) -> list[str]:
  """판정 구분과 원인 구분 값별 건수. 사유 원문은 사용하지 않는다."""
  causes = Counter()
  for record in summary.tcRecords.values():
    judgement = record.judgement
    if judgement.cause is None:
      continue
    result = judgement.qaResult
    label = judgement.judgementStatus.value if result is None else result.value
    causes[f"{label} - {judgement.cause.value}"] += 1
  if not causes:
    return ["원인 요약: 없음"]
  return ["원인 요약(구분만):", *(f"- {name}: {count}건" for name, count in sorted(causes.items()))]


def _formatPreview(message: SlackMessage) -> str:
  return f"{PREVIEW_HEADER}\n{message.text}"


def main(
  argv: Sequence[str] | None = None,
  reportDir: Path = DEFAULT_REPORT_DIR,
  requiredPath: Path = REQUIRED_TESTS_PATH,
) -> int:
  """미리보기 CLI. 리포트 위치는 명령행으로 바꿀 수 없다(두 인자는 Mock 검증에서 지정한다)."""
  parser = QuietParser(
    prog="python -m reporting.slack_message",
    description="Mock 결과의 Slack 알림을 미리 보여 준다. 발송하지 않는다.",
    allow_abbrev=False,
  )
  parser.add_argument(
    "--pytest-exit-code", default="", help="pytest 종료 코드. 생략하거나 비면 확인 불가"
  )
  parser.add_argument(
    "--run-id", default="", help="준비 단계(reporting.run_marker)의 식별값. 생략하거나 비면 확인 불가"
  )
  arguments = parser.parse_args(argv)
  guard = NetworkGuard()
  try:
    guard.install()
    result = evaluateReports(
      parseExitCode(arguments.pytest_exit_code), reportDir, requiredPath, None,
      arguments.run_id,
    )
    print(_formatPreview(buildGateMessage(result)))
  except (Exception, KeyboardInterrupt) as error:
    # 최상위에서는 traceback의 로컬 경로가 출력되지 않도록 타입만 알리고 '확인 불가'를 보여 준다.
    print(f"미리보기 생성 중 오류가 발생했습니다({type(error).__name__}).", file=sys.stderr)
    print(_formatPreview(buildUnavailableMessage()))
    return EXIT_ERROR
  finally:
    guard.restore()
  return EXIT_PASSED


if __name__ == "__main__":
  sys.exit(main())
