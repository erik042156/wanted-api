"""Mock 리포트가 이번 실행의 산출물인지 확인하는 실행 식별값(AUTOMATION_GUIDE 16.4절 '리포트 출처').

흐름
1. 준비(이 모듈의 실행 도구): reports/mock의 report.html, junit.xml, 이전 표식을 삭제하고 새 식별값을
   만들어 표식 파일에 쓴다. 출력은 'run_id=<식별값>' 한 줄이다.
2. pytest(--report, Mock 실행): conftest.py가 표식을 한 번만 가져가(파일 삭제) 두 리포트에 기록한다.
3. 판정(report_gate, slack_message의 --run-id): 두 리포트에 같은 식별값이 있어야 이번 실행의 것이다.

실행 방법(automation/에서. 삭제 위치는 명령행으로 바꿀 수 없다)
  python -m reporting.run_marker
종료 코드 0은 준비 완료, 2는 실패다. 실패하면 식별값을 출력하지 않는다.

판단은 파일의 시각이 아니라 내용의 식별값으로 한다. 표식은 한 번만 쓸 수 있으므로 준비 없이 다시 실행한
리포트에는 식별값이 없다.

한계
- 식별값을 알아낸 코드나 사람이 리포트나 표식을 직접 만들고 고치는 의도적 조작은 막지 못한다.
- 같은 식별값의 리포트를 여러 번 판정하는 것은 허용한다(업로드와 성공 판정). 준비 없이 이전 식별값을 직접
  전달하면 그 식별값의 실행이 만든 리포트가 통과한다. CI는 작업마다 새 식별값을 사용한다.
"""

import argparse
import os
import re
import secrets
import sys
from collections.abc import Sequence
from pathlib import Path

DEFAULT_REPORT_DIR = Path(__file__).resolve().parents[1] / "reports" / "mock"
HTML_NAME = "report.html"
JUNIT_NAME = "junit.xml"
MARKER_NAME = ".run_marker"
# JUnit testsuite 전역 속성 이름
RUN_ID_PROPERTY = "reportRunId"
# HTML에 기록하는 실행 모드. 판정은 Mock 값만 통과시킨다.
MOCK_MODE = "mock"
OUTPUT_KEY = "run_id"

_RUN_ID = re.compile(r"[0-9a-f]{32}")
# 리포트의 테스트 출력은 escape되므로 태그 그대로의 표기는 conftest.py가 쓴 요약에만 나타난다.
_HTML_MARKER = re.compile(r'<p data-report-run-mode="([^"<>]*)" data-report-run-id="([^"<>]*)">')


class RunMarkerError(RuntimeError):
  """이번 실행을 준비하지 못했다. 메시지에 경로를 넣지 않는다."""


def isRunId(value: object) -> bool:
  return isinstance(value, str) and _RUN_ID.fullmatch(value) is not None


def formatHtmlMarker(mode: str, runId: str, label: str) -> str:
  """HTML 요약에 넣는 요소. label은 코드의 고정 문구만 전달한다."""
  return f'<p data-report-run-mode="{mode}" data-report-run-id="{runId}">실행 모드 표기: {label}</p>'


def findHtmlMarkers(text: str) -> list[tuple[str, str]]:
  """HTML에 기록된 (실행 모드, 식별값) 목록."""
  return _HTML_MARKER.findall(text)


def _isLinkedDirectory(reportDir: Path) -> bool:
  return reportDir.is_symlink() or reportDir.parent.is_symlink()


def prepareRun(reportDir: Path = DEFAULT_REPORT_DIR) -> str:
  """이전 리포트와 표식을 삭제하고 새 식별값의 표식을 만든다. 하나라도 삭제하지 못하면 실패한다.

  지정한 세 파일만 삭제한다. 파일이 심볼릭 링크면 링크만 삭제하고, 디렉터리가 링크면 아무것도 지우지 않는다.
  """
  try:
    if _isLinkedDirectory(reportDir):
      raise RunMarkerError("리포트 디렉터리가 심볼릭 링크임")
    reportDir.mkdir(parents=True, exist_ok=True)
  except OSError as error:
    raise RunMarkerError(f"리포트 디렉터리를 준비할 수 없음({type(error).__name__})") from None
  failures = []
  # 표식을 먼저 지워 리포트 삭제에 실패해도 이전 표식이 남지 않게 한다.
  for name in (MARKER_NAME, HTML_NAME, JUNIT_NAME):
    try:
      (reportDir / name).unlink(missing_ok=True)
    except OSError as error:
      failures.append(f"{name} 삭제 실패({type(error).__name__})")
  if failures:
    raise RunMarkerError(", ".join(failures))
  runId = secrets.token_hex(16)
  try:
    with open(reportDir / MARKER_NAME, "x", encoding="ascii") as marker:
      marker.write(runId)
  except OSError as error:
    raise RunMarkerError(f"표식을 만들 수 없음({type(error).__name__})") from None
  return runId


def claimRunId(reportDir: Path) -> str | None:
  """표식의 식별값을 가져가고 표식을 삭제한다. 없거나, 형식이 틀리거나, 삭제할 수 없으면 None이다."""
  path = reportDir / MARKER_NAME
  try:
    if _isLinkedDirectory(reportDir) or path.is_symlink() or not path.is_file():
      return None
    content = path.read_bytes()
    # 삭제에 성공한 실행만 사용한다(한 번만 사용).
    path.unlink()
  except OSError:
    return None
  runId = content.decode("ascii", errors="replace")
  return runId if isRunId(runId) else None


def main(argv: Sequence[str] | None = None, reportDir: Path = DEFAULT_REPORT_DIR) -> int:
  """준비 CLI. reportDir 인자는 Mock 검증에서 지정한다."""
  parser = argparse.ArgumentParser(
    prog="python -m reporting.run_marker",
    description="reports/mock의 이전 Mock 리포트를 삭제하고 이번 실행의 식별값을 만든다.",
    allow_abbrev=False,
  )
  _, unknown = parser.parse_known_args(argv)
  if unknown:
    # 입력 값(경로일 수 있음)을 되풀이하지 않는다.
    print("인자가 올바르지 않습니다.", file=sys.stderr)
    return 2
  try:
    runId = prepareRun(reportDir)
  except RunMarkerError as error:
    print(f"실행 준비 실패: {error}", file=sys.stderr)
    return 2
  except (Exception, KeyboardInterrupt) as error:
    # 최상위에서는 traceback의 로컬 경로가 출력되지 않도록 타입만 알린다.
    print(f"실행 준비 중 오류가 발생했습니다({type(error).__name__}).", file=sys.stderr)
    return 2
  # CI는 이 한 줄을 단계 출력 파일에 쓴다. 표준 출력에 다른 내용을 넣지 않는다.
  print(f"{OUTPUT_KEY}={runId}")
  return 0


if __name__ == "__main__":
  sys.exit(main())
