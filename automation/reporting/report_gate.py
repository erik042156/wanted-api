"""Mock 리포트의 업로드 가능 여부와 Mock CI 성공 여부를 각각 판정한다(AUTOMATION_GUIDE 16.4절).

업로드 가능: pytest 종료 코드가 0 또는 1, report.html과 junit.xml이 심볼릭 링크가 아닌 일반 파일, JUnit
XML 정상, Mock 실행, 로컬 계정명·홈 경로·호스트명 부재, 두 파일이 이번 실행의 산출물(--run-id와 같은 실행
식별값, HTML의 Mock 실행 표기). 업로드 대상은 이 두 파일뿐이다. 이번 실행의 것으로 확인되지 않은 JUnit
XML의 결과는 표시하지 않는다.

성공: 업로드 가능하고 pytest 종료 코드 0, 테스트 1건 이상, 실패·오류·skip 0, 대상 TC 36건, 필수 Mock
테스트의 누락·부분 실행 없음. Mock 성공은 코드 검증 결과이며 실제 QA TC의 결과가 아니다.

실행 방법(automation/에서. 준비 단계를 생략하면 거부한다):
  python -m reporting.run_marker                  # 이전 리포트 삭제, 'run_id=<식별값>' 출력
  python -m pytest --report                       # 표식을 한 번만 사용해 리포트에 식별값 기록
  python -m reporting.report_gate --run-id <식별값> --pytest-exit-code <코드> --check upload|success
종료 코드는 --check로 고른 판정을 통과하면 0, 통과하지 못하면 1, 사용 오류나 확인 중 오류는 2다.

리포트는 고치지 않으며 로컬 정보가 남아 있으면 거부한다. 네트워크를 사용하지 않는다.

한계
- 로컬 정보는 판정을 실행한 환경의 값만, support/report_privacy.py의 범위와 한계 안에서 찾는다. 다른
  장치에서 만든 리포트의 값은 찾지 못한다. 비밀값·인증 정보의 노출은 여기에서 다시 검사하지 않는다.
- 이번 실행의 확인은 기록된 식별값의 비교다. 리포트를 직접 만들거나 고치는 의도적 조작은 찾지 못하며,
  전달한 식별값이 이번 실행의 것인지는 호출자를 믿는다(run_marker.py의 한계).
- HTML의 결과 내용이 JUnit과 같은지는 확인하지 못한다. 종료 코드는 호출자가 전달한 값을 믿는다.
- 확인한 뒤에 파일이 바뀌는 것은 막지 못한다. 업로드 단계는 확인 직후에 두 파일만 지정해야 한다.
"""

import argparse
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn
from xml.etree import ElementTree

from config.tc_catalog import TC_CATALOG
from reporting.required_tests import (
  REQUIRED_TESTS_PATH,
  RequiredTestsError,
  compareRequiredTests,
  loadRequiredTests,
  summarizeProblems,
)
from reporting.run_marker import (
  DEFAULT_REPORT_DIR,
  HTML_NAME,
  JUNIT_NAME,
  MOCK_MODE,
  findHtmlMarkers,
  isRunId,
)
from reporting.result_summary import (
  ResultSummaryError,
  RunMode,
  RunSummary,
  formatRunSummary,
  parseRunSummary,
)
from support.report_privacy import (
  HOST_MASK,
  IdentityScrubber,
  LocalIdentity,
  ReportPrivacyError,
  collectIdentity,
)

UPLOAD_NAMES = (HTML_NAME, JUNIT_NAME)
UPLOADABLE_EXIT_CODES = (0, 1)
TARGET_TC_COUNT = 36

EXIT_PASSED = 0
EXIT_NOT_PASSED = 1
EXIT_ERROR = 2

# 성공 조건 사유. 알림의 원인 구분(slack_message.py)이 앞부분을 사용한다.
ORIGIN_FAILURE = "이번 실행의 리포트로 확인되지 않음"

_EXIT_CODE = re.compile(r"-?[0-9]{1,9}")


@dataclass(frozen=True)
class GateResult:
  summary: RunSummary | None
  uploadRefusals: tuple[str, ...]
  successFailures: tuple[str, ...]
  reportFiles: tuple[Path, ...]

  @property
  def isUploadable(self) -> bool:
    return not self.uploadRefusals

  @property
  def isSuccess(self) -> bool:
    return not self.successFailures

  @property
  def uploadFiles(self) -> tuple[Path, ...]:
    return self.reportFiles if self.isUploadable else ()


def _readReports(reportDir: Path, refusals: list[str]) -> dict[str, bytes]:
  """업로드 대상 두 파일을 읽는다. 읽을 수 없는 항목은 거부 사유로 남긴다."""
  contents: dict[str, bytes] = {}
  try:
    if reportDir.is_symlink() or reportDir.parent.is_symlink():
      refusals.append("리포트 디렉터리가 심볼릭 링크임")
      return contents
    for name in UPLOAD_NAMES:
      path = reportDir / name
      if path.is_symlink():
        refusals.append(f"{name}: 심볼릭 링크는 업로드할 수 없음")
      elif not path.is_file():
        refusals.append(f"{name}: 파일이 없거나 일반 파일이 아님")
      else:
        content = path.read_bytes()
        if content:
          contents[name] = content
        else:
          refusals.append(f"{name}: 빈 파일")
  except OSError as error:
    refusals.append(f"리포트를 확인할 수 없음({type(error).__name__})")
  return contents


def _findPrivacyRefusals(
  contents: dict[str, bytes], identity: LocalIdentity | None
) -> list[str]:
  """로컬 정보가 남은 리포트를 찾는다. 확인할 수 없어도 거부한다. 값은 사유에 넣지 않는다."""
  try:
    scrubber = IdentityScrubber(identity or collectIdentity())
  except (ReportPrivacyError, OSError) as error:
    return [f"로컬 정보를 확인할 수 없음({type(error).__name__})"]
  refusals = []
  for name, content in contents.items():
    try:
      text = content.decode("utf-8")
    except UnicodeDecodeError:
      refusals.append(f"{name}: UTF-8이 아니어서 로컬 정보를 확인할 수 없음")
      continue
    remaining = scrubber.countRemaining(text)
    if remaining:
      refusals.append(f"{name}: 로컬 계정명·홈 경로·호스트명 {remaining}건이 남아 있음")
  return refusals


def _hasUnmaskedHostname(junit: bytes) -> bool:
  """해석이 확인된 JUnit XML의 hostname 속성은 값과 관계없이 치환 표시여야 한다."""
  root = ElementTree.fromstring(junit)
  return any(
    element.get("hostname", HOST_MASK) != HOST_MASK for element in root.iter("testsuite")
  )


def _findHtmlOriginRefusals(content: bytes, runId: str) -> list[str]:
  """HTML에 이번 실행의 식별값과 Mock 실행 표기가 정확히 하나 있어야 한다."""
  markers = findHtmlMarkers(content.decode("utf-8", errors="replace"))
  if len(markers) != 1 or markers[0][1] != runId:
    return [f"{HTML_NAME}: 이번 실행에서 생성한 리포트가 아님(실행 식별값 없음 또는 불일치)"]
  if markers[0][0] != MOCK_MODE:
    return [f"{HTML_NAME}: Mock 실행 표기가 아님"]
  return []


def _findSuccessFailures(
  exitCode: int | None, summary: RunSummary | None, requiredPath: Path
) -> list[str]:
  failures = []
  if exitCode != 0:
    failures.append("pytest 종료 코드가 0이 아니거나 확인되지 않음")
  if summary is None:
    return [*failures, "JUnit 결과를 확인할 수 없음"]
  counts = summary.pytestCounts
  if counts.total < 1:
    failures.append("실행한 테스트가 없음")
  if counts.failed or counts.errors or counts.skipped:
    failures.append(
      f"실패 {counts.failed}, 오류 {counts.errors}, skip {counts.skipped}(모두 0이어야 함)"
    )
  targets = summary.targetTcIds or ()
  if len(targets) != TARGET_TC_COUNT or set(targets) != set(TC_CATALOG):
    failures.append(
      f"대상 TC가 {TARGET_TC_COUNT}건의 카탈로그와 일치하지 않음(결과 {len(targets)}건)"
    )
  try:
    problems = compareRequiredTests(summary.testKeys, loadRequiredTests(requiredPath))
  except RequiredTestsError as error:
    failures.append(str(error))
  else:
    failures.extend(
      f"필수 Mock 테스트 불일치: {problem}" for problem in summarizeProblems(problems)
    )
  return failures


def evaluateReports(
  pytestExitCode: int | None,
  reportDir: Path = DEFAULT_REPORT_DIR,
  requiredPath: Path = REQUIRED_TESTS_PATH,
  identity: LocalIdentity | None = None,
  runId: str | None = None,
) -> GateResult:
  """두 판정을 수행한다. 종료 코드를 모르면 None을 전달한다. identity를 생략하면 현재 환경이다.

  runId는 이번 실행의 준비 단계가 만든 식별값이다. 없으면 통과하지 않는다.
  """
  # bool 등 정수가 아닌 값은 확인되지 않은 것으로 본다.
  exitCode = pytestExitCode if type(pytestExitCode) is int else None
  refusals: list[str] = []
  if exitCode not in UPLOADABLE_EXIT_CODES:
    refusals.append("pytest 종료 코드가 0 또는 1이 아니거나 확인되지 않음(중단·강제 종료 포함)")
  contents = _readReports(reportDir, refusals)
  summary = None
  if JUNIT_NAME in contents:
    try:
      summary = parseRunSummary(contents[JUNIT_NAME])
    except ResultSummaryError as error:
      refusals.append(f"{JUNIT_NAME}: {error}")
    else:
      if summary.runMode is not RunMode.MOCK:
        refusals.append("Mock 실행의 리포트가 아님")
      if _hasUnmaskedHostname(contents[JUNIT_NAME]):
        refusals.append(f"{JUNIT_NAME}: 치환되지 않은 hostname 속성이 있음")
  if contents:
    refusals.extend(_findPrivacyRefusals(contents, identity))
  originRefusals = []
  if not isRunId(runId):
    originRefusals.append("이번 실행의 식별값(--run-id)이 없거나 형식이 틀림")
    summary = None
  else:
    if summary is not None and summary.runIds != (runId,):
      originRefusals.append(
        f"{JUNIT_NAME}: 이번 실행에서 생성한 리포트가 아님(실행 식별값 없음 또는 불일치)"
      )
      # 이전 실행의 결과를 이번 결과로 표시하지 않는다.
      summary = None
    if HTML_NAME in contents:
      originRefusals.extend(_findHtmlOriginRefusals(contents[HTML_NAME], runId))
  refusals.extend(originRefusals)
  failures = _findSuccessFailures(exitCode, summary, requiredPath)
  if originRefusals:
    failures.append(ORIGIN_FAILURE)
  if refusals:
    failures.append("업로드 게이트를 통과하지 못함")
  return GateResult(
    summary, tuple(refusals), tuple(failures), tuple(reportDir / name for name in UPLOAD_NAMES)
  )


def formatGateResult(result: GateResult) -> list[str]:
  """판정 문장. 로컬 경로와 리포트의 원문을 넣지 않는다."""
  lines = [] if result.summary is None else formatRunSummary(result.summary)
  lines.append(f"업로드 판정: {'가능' if result.isUploadable else '불가'}")
  lines.extend(f"  - {reason}" for reason in result.uploadRefusals)
  if result.isUploadable:
    lines.append(f"  업로드 대상: automation/reports/mock/의 {', '.join(UPLOAD_NAMES)}만")
  lines.append(f"Mock CI 성공 판정(코드 검증): {'성공' if result.isSuccess else '실패'}")
  lines.extend(f"  - {reason}" for reason in result.successFailures)
  return lines


class QuietParser(argparse.ArgumentParser):
  """입력 값(경로일 수 있음)을 오류 출력에 되풀이하지 않는다. reporting의 실행 도구가 함께 쓴다."""

  def error(self, message: str) -> NoReturn:
    self.print_usage(sys.stderr)
    self.exit(EXIT_ERROR, "인자가 올바르지 않습니다.\n")


def parseExitCode(text: str) -> int | None:
  """정수 표기가 아니면(빈 값 포함) 확인되지 않은 종료 코드다."""
  return int(text) if _EXIT_CODE.fullmatch(text) else None


def main(
  argv: Sequence[str] | None = None,
  reportDir: Path = DEFAULT_REPORT_DIR,
  requiredPath: Path = REQUIRED_TESTS_PATH,
) -> int:
  """CLI. 리포트와 필수 목록의 위치는 명령행으로 바꿀 수 없다(두 인자는 Mock 검증에서 지정한다)."""
  parser = QuietParser(
    prog="python -m reporting.report_gate",
    description="Mock 리포트의 업로드 가능 여부와 Mock CI 성공 여부를 판정한다.",
    allow_abbrev=False,
  )
  parser.add_argument(
    "--pytest-exit-code", default="", help="pytest 종료 코드. 생략하거나 비면 확인 불가"
  )
  parser.add_argument(
    "--run-id", default="", help="준비 단계(reporting.run_marker)의 식별값. 생략하거나 비면 통과 불가"
  )
  parser.add_argument(
    "--check", required=True, choices=("upload", "success"), help="종료 코드에 반영할 판정"
  )
  arguments = parser.parse_args(argv)
  try:
    result = evaluateReports(
      parseExitCode(arguments.pytest_exit_code), reportDir, requiredPath, None,
      arguments.run_id,
    )
    print("\n".join(formatGateResult(result)))
  except (Exception, KeyboardInterrupt) as error:
    # 최상위에서는 traceback의 로컬 경로가 출력되지 않도록 타입만 알리고 통과시키지 않는다.
    print(f"판정 중 오류가 발생해 통과시키지 않습니다({type(error).__name__}).", file=sys.stderr)
    return EXIT_ERROR
  isPassed = result.isUploadable if arguments.check == "upload" else result.isSuccess
  return EXIT_PASSED if isPassed else EXIT_NOT_PASSED


if __name__ == "__main__":
  sys.exit(main())
