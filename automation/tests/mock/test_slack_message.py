"""Slack 메시지 조립과 미리보기 도구(reporting/slack_message.py)의 Mock 검증."""

import ast
import json
import socket
from pathlib import Path

import pytest

from config.tc_catalog import TC_CATALOG
from reporting import slack_message
from reporting.report_gate import evaluateReports
from reporting.run_marker import formatHtmlMarker
from reporting.result_summary import parseRunSummary
from reporting.slack_message import (
  MAX_MESSAGE_LENGTH,
  OTHER_CAUSE,
  TRUNCATION_NOTICE,
  SlackMessage,
  buildGateMessage,
  buildLiveMessage,
  buildUnavailableMessage,
  finalizeText,
  main,
)
from support.report_privacy import LocalIdentity
from support.secret_registry import SECRETS

pytestmark = pytest.mark.exposure

AUTOMATION_DIR = Path(__file__).resolve().parents[2]
ALL_TARGETS = tuple(sorted(TC_CATALOG))
IDENTITY = LocalIdentity(
  frozenset({"synthacct7q"}), frozenset({"/Users/synthacct7q"}), frozenset({"synthbox42"})
)
MODULE = "tests.mock.test_sample"
CASES = [(MODULE, "test_first"), (MODULE, "test_second")]
REQUIRED = {MODULE: {"test_first": 1, "test_second": 1}}
# 메시지에 옮기면 안 되는 합성 원문(비밀값, 멘션, 경로, 응답 값)
RAW_PARTS = (
  "synthToken93kfQ2", "<!channel>", "<@U0SYNTH1>", "/Users/someone/private", "synthResponseValue77",
  "T0SYNTH1/B0SYNTH2/synthHookToken55",
)
RAW_TEXT = (
  "AssertionError token=synthToken93kfQ2 <!channel> <@U0SYNTH1> /Users/someone/private "
  "synthResponseValue77 https://hooks.slack.com/services/T0SYNTH1/B0SYNTH2/synthHookToken55"
)


RUN_ID = "2b" * 16


@pytest.fixture
def requiredPath(tmp_path) -> Path:
  path = tmp_path / "required.json"
  path.write_text(json.dumps(REQUIRED), encoding="utf-8")
  return path


@pytest.fixture
def makeReports(tmp_path, buildJunit):
  def make(cases=None, junit: bytes | None = None, html: str = "<html></html>", **options) -> Path:
    reportDir = tmp_path / "reports" / "mock"
    reportDir.mkdir(parents=True, exist_ok=True)
    options.setdefault("targets", ALL_TARGETS)
    content = junit
    if content is None:
      options.setdefault("runId", RUN_ID)
      content = buildJunit(CASES if cases is None else cases, **options)
    (reportDir / "junit.xml").write_bytes(content)
    marker = formatHtmlMarker("mock", RUN_ID, "Mock 검증")
    (reportDir / "report.html").write_text(html + marker, encoding="utf-8")
    return reportDir

  return make


@pytest.fixture
def build(requiredPath):
  def run(reportDir: Path, exitCode=0) -> str:
    gate = evaluateReports(exitCode, reportDir, requiredPath, IDENTITY, RUN_ID)
    return buildGateMessage(gate).text

  return run


def tcCase(
  tcId: str, name: str, qaResult: str, cause: str = "", outcomes: tuple = (),
  runMode: str = "실제 API(--live)", status: str = "판정",
) -> tuple:
  properties = [
    ("tcId", tcId), ("runMode", runMode), ("executionStatus", "실행"),
    ("judgementStatus", status), ("qaResult", qaResult), ("cause", cause), ("reason", RAW_TEXT),
  ]
  return ("tests.api.test_sample", name, outcomes, properties)


def test_successSeparatesMockResultFromActualQa(makeReports, build):
  text = build(makeReports())
  assert text.startswith("[성공] Mock 테스트(코드 검증). 실제 서비스 검증 결과가 아님\n")
  assert "실행 종류: Mock 검증" in text
  assert "Mock 테스트(코드 검증) 결과: 전체 2 | 통과 2 | 실패 0 | 오류 0 | skip 0" in text
  assert "Mock 결과는 QA Result가 아니며" in text
  assert "실제 QA TC 36건 미실행(실제 API 미실행)" in text
  assert "QA Result: Pass 0 | Fail 0 | Blocked 0 | N/A 0 / 미판정 0 / 미실행 36" in text
  assert "실패 TC ID(실제 QA TC): 없음(실제 API 미실행)" in text
  assert "원인 요약: 없음" in text
  assert "리포트 위치: 저장소 상대 위치 automation/reports/mock/ (report.html, junit.xml)" in text


def test_mockTcRecordsAreNotShownAsQaResult(makeReports, build):
  case = tcCase(
    "TC-API-001", "test_probe", "Fail", "Assertion 실패", ("failure",), runMode="Mock 검증"
  )
  text = build(makeReports([*CASES, case]), 1)
  assert "TC-API-001" not in text
  assert "Pass 0 | Fail 0" in text and "미실행 36" in text
  assert text.startswith("[실패]")


def test_failureMessageOmitsRawContent(makeReports, build, buildJunit, tmp_path):
  junit = buildJunit(
    [(*CASES[0], ("failure",)), CASES[1]], targets=ALL_TARGETS, runId=RUN_ID
  )
  escaped = RAW_TEXT.replace("<", "&lt;").replace(">", "&gt;")
  junit = junit.replace("합성 실패 원문".encode(), escaped.encode())
  assert b"synthToken93kfQ2" in junit
  text = build(makeReports(junit=junit), 1)
  assert text.startswith("[실패]")
  assert "실패 1 |" in text and "- Mock 테스트의 실패·오류·skip" in text
  for part in (*RAW_PARTS, "test_first", MODULE, str(tmp_path), "<", ">", "@"):
    assert part not in text


@pytest.mark.parametrize(
  "options, exitCode, cause",
  [
    ({}, 1, "pytest 종료 코드가 0이 아니거나 확인 불가"),
    ({}, None, "pytest 종료 코드가 0이 아니거나 확인 불가"),
    ({"cases": CASES[:1]}, 0, "필수 Mock 테스트의 누락·부분 실행 또는 목록 확인 실패"),
    ({"cases": []}, 0, "실행한 테스트 없음"),
    ({"cases": [CASES[0], (*CASES[1], ("skipped",))]}, 0, "Mock 테스트의 실패·오류·skip"),
    ({"targets": ALL_TARGETS[:-1]}, 0, "대상 TC 36건 불일치"),
    ({"html": "/Users/synthacct7q/x"}, 0, "업로드 게이트 불통과"),
  ],
  ids=["exit", "unknownExit", "partialRun", "noTests", "skip", "targets", "privacy"],
)
def test_gateFailureNeverLooksSuccessful(makeReports, build, options, exitCode, cause):
  text = build(makeReports(**options), exitCode)
  assert text.startswith("[실패]")
  assert "[성공]" not in text
  assert f"- {cause}" in text
  assert OTHER_CAUSE not in text
  assert "synthacct7q" not in text


def test_refusedUploadDoesNotPointToArtifact(makeReports, build):
  text = build(makeReports(), 2)
  assert "업로드 판정: 불가(거부 사유 1건)" in text
  assert "리포트 위치: 업로드 대상 아님" in text
  assert "automation/reports" not in text


def test_missingRequiredListIsReportedAsRequiredCheckFailure(makeReports, tmp_path):
  gate = evaluateReports(0, makeReports(), tmp_path / "none.json", IDENTITY, RUN_ID)
  text = buildGateMessage(gate).text
  assert text.startswith("[실패]")
  assert "필수 Mock 테스트의 누락·부분 실행 또는 목록 확인 실패" in text
  assert str(tmp_path) not in text


def test_partialTargetCountIsNotCalledThirtySix(makeReports, build):
  text = build(makeReports(targets=ALL_TARGETS[:3]))
  assert "실제 QA TC 3건 미실행(실제 API 미실행, 기준 36건과 다름)" in text


def test_missingTargetInformationIsUnknown(makeReports, build):
  text = build(makeReports(targets=None))
  assert "실제 QA TC: 대상 정보 확인 불가(실제 API 미실행)" in text
  assert "Pass 0" not in text and text.startswith("[실패]")


@pytest.mark.parametrize("damage", ["missingDirectory", "damagedJunit", "missingJunit"])
def test_unavailableResultShowsNoCounts(tmp_path, makeReports, build, damage):
  reportDir = tmp_path / "none"
  if damage != "missingDirectory":
    reportDir = makeReports(junit=b"<testsuites>synthToken93kfQ2")
  if damage == "missingJunit":
    (reportDir / "junit.xml").unlink()
  text = build(reportDir)
  assert text.startswith("[결과 확인 불가] 성공으로 판단하지 않음\n")
  assert "[성공]" not in text and "전체" not in text and "Pass" not in text
  assert "- JUnit 결과 확인 불가" in text
  assert "synthToken93kfQ2" not in text and str(tmp_path) not in text


def test_unavailableMessageStatesUnknown():
  text = buildUnavailableMessage().text
  assert "확인 불가" in text and "[성공]" not in text


def test_liveMessageShowsResultsAndCausesWithoutRawText(buildJunit):
  cases = [
    tcCase("TC-API-001", "test_a", "Pass"),
    tcCase("TC-API-002", "test_b", "Fail", "Assertion 실패", ("failure",)),
    tcCase("TC-API-003", "test_c", "Blocked", "네트워크 오류", ("skipped",)),
    tcCase("TC-API-007", "test_d", "N/A", "", ("skipped",)),
    tcCase("TC-API-008", "test_e", "", "미확인", ("failure",), status="미판정"),
  ]
  targets = ("TC-API-001", "TC-API-002", "TC-API-003", "TC-API-007", "TC-API-008", "TC-API-009")
  summary = parseRunSummary(buildJunit(cases, targets=targets, runMode="실제 API(--live)"))
  text = buildLiveMessage(summary).text
  assert text.startswith("[성공 판정 없음]")
  assert "[성공]" not in text
  assert "실행 종류: 실제 API(--live)" in text
  assert "QA Result: Pass 1 | Fail 1 | Blocked 1 | N/A 1 / 미판정 1 / 미실행 1" in text
  assert "실패 TC ID: TC-API-002\n" in text
  assert "- Fail - Assertion 실패: 1건" in text
  assert "- Blocked - 네트워크 오류: 1건" in text
  assert "- 미판정 - 미확인: 1건" in text
  assert "automation/reports/live/" in text
  for part in RAW_PARTS:
    assert part not in text


def test_liveSummaryThroughGateIsNotMockSuccess(makeReports, build, buildJunit):
  junit = buildJunit(
    [tcCase("TC-API-001", "test_a", "Pass")], targets=("TC-API-001",), runMode="실제 API(--live)",
    runId=RUN_ID,
  )
  text = build(makeReports(junit=junit))
  assert text.startswith("[성공 판정 없음]")
  assert "Mock" not in text


def test_liveBuilderRejectsMockSummary(buildJunit):
  summary = parseRunSummary(buildJunit(CASES, targets=ALL_TARGETS))
  with pytest.raises(ValueError):
    buildLiveMessage(summary)


def test_finalTextEscapesMrkdwnAndBlocksMentions():
  text = finalizeText(["<!channel> <@U0SYNTH1> <https://example.invalid|x> @here a&b"])
  assert "<" not in text and ">" not in text and "@" not in text
  assert "&lt;!channel&gt;" in text and "a&amp;b" in text


def test_finalTextUsesCommonMasking():
  SECRETS_SNAPSHOT = SECRETS.snapshot()
  try:
    SECRETS.register("synthRegistered81x")
    message = SlackMessage(
      ("값 synthRegistered81x", RAW_TEXT, "mail synth.user@example.invalid", "token=abc12345xyz")
    )
    text = message.text
  finally:
    SECRETS.restore(SECRETS_SNAPSHOT)
  for part in (
    "synthRegistered81x", "synthToken93kfQ2", "synthHookToken55", "synth.user", "abc12345xyz",
  ):
    assert part not in text
  assert "synthRegistered81x" not in repr(message) and "synthToken93kfQ2" not in repr(message)


@pytest.mark.parametrize(
  "lines",
  [["상태", *["<" * 90] * 80], ["상태", "&" * 5000]],
  ids=["manyLines", "longLine"],
)
def test_longTextIsCutAtLineBoundary(lines):
  text = finalizeText(lines)
  assert len(text) <= MAX_MESSAGE_LENGTH
  assert text.startswith("상태\n") and text.endswith(TRUNCATION_NOTICE)
  body = text.removesuffix(TRUNCATION_NOTICE)
  assert body.replace("&lt;", "").replace("&amp;", "").count("&") == 0


def test_longSingleFirstLineLeavesOnlyNotice():
  assert finalizeText(["가" * 5000]) == TRUNCATION_NOTICE


def test_allTargetsFailingFitsWithinLimit(buildJunit):
  cases = [
    tcCase(tcId, f"test_{index}", "Fail", "Assertion 실패", ("failure",))
    for index, tcId in enumerate(ALL_TARGETS)
  ]
  summary = parseRunSummary(buildJunit(cases, targets=ALL_TARGETS, runMode="실제 API(--live)"))
  text = buildLiveMessage(summary).text
  assert TRUNCATION_NOTICE not in text
  assert all(tcId in text for tcId in ALL_TARGETS)


def test_previewPrintsMessageOnly(makeReports, requiredPath, capsys):
  reportDir = makeReports()
  assert main(["--pytest-exit-code", "0", "--run-id", RUN_ID], reportDir, requiredPath) == 0
  captured = capsys.readouterr()
  assert captured.out.startswith("[미리보기: Slack으로 발송하지 않음]\n")
  # 실행 환경의 계정 정보로 판정하며 합성 리포트에는 그 정보가 없다.
  assert "[성공] Mock 테스트(코드 검증)" in captured.out
  assert str(reportDir) not in captured.out and captured.err == ""


@pytest.mark.parametrize(
  "runIdOptions", [[], ["--run-id", ""], ["--run-id", "3c" * 16]],
  ids=["missing", "empty", "otherRun"],
)
def test_previewNeverShowsPreviousReportAsSuccess(
  makeReports, requiredPath, capsys, runIdOptions
):
  argv = ["--pytest-exit-code", "0", *runIdOptions]
  assert main(argv, makeReports(), requiredPath) == 0
  output = capsys.readouterr().out
  assert "[성공]" not in output and "[결과 확인 불가]" in output
  assert "리포트가 이번 실행의 산출물로 확인되지 않음" in output
  # 이전 실행의 건수를 보여 주지 않는다.
  assert "전체 2" not in output


def test_previousHtmlIsNotShownAsSuccess(makeReports, requiredPath, capsys):
  reportDir = makeReports()
  (reportDir / "report.html").write_text("<html></html>", encoding="utf-8")
  assert main(["--pytest-exit-code", "0", "--run-id", RUN_ID], reportDir, requiredPath) == 0
  output = capsys.readouterr().out
  assert "[성공]" not in output and "업로드 판정: 불가" in output
  assert "리포트가 이번 실행의 산출물로 확인되지 않음" in output


def test_previewWithoutReportsShowsUnavailable(tmp_path, requiredPath, capsys):
  assert main([], tmp_path / "none", requiredPath) == 0
  output = capsys.readouterr().out
  assert "[결과 확인 불가]" in output and str(tmp_path) not in output


@pytest.mark.parametrize("errorType", [RuntimeError, KeyboardInterrupt])
def test_previewErrorShowsUnavailableWithoutDetail(monkeypatch, capsys, errorType):
  def fail(*args):
    raise errorType(RAW_TEXT)

  monkeypatch.setattr(slack_message, "evaluateReports", fail)
  assert main([]) == 2
  captured = capsys.readouterr()
  assert "[결과 확인 불가]" in captured.out
  assert errorType.__name__ in captured.err
  for part in RAW_PARTS:
    assert part not in captured.out + captured.err


@pytest.mark.parametrize(
  "option", ["--send", "--webhook-url", "--enable", "--report-dir", "--pytest-exit"]
)
def test_previewHasNoSendOption(option, capsys):
  with pytest.raises(SystemExit) as info:
    main([f"{option}=synthHookToken55"])
  assert info.value.code == 2
  captured = capsys.readouterr()
  assert "synthHookToken55" not in captured.out + captured.err


def test_previewBlocksNetworkWhileRunning(monkeypatch, networkGuard, capsys):
  original = socket.getaddrinfo

  def connect(*args):
    socket.getaddrinfo("hooks.slack.com", 443)

  monkeypatch.setattr(slack_message, "evaluateReports", connect)
  assert main([]) == 2
  # 실행 도구가 설치한 차단이 먼저 막으므로 바깥 차단 장치에는 기록이 없다.
  assert "ExternalNetworkBlockedError" in capsys.readouterr().err
  assert networkGuard.peekAttempts() == []
  assert socket.getaddrinfo is original


def collectLocalImports(moduleName: str, found: set[str]) -> set[str]:
  """automation 안의 모듈을 따라가며 import하는 모듈 이름을 모은다."""
  path = AUTOMATION_DIR.joinpath(*moduleName.split(".")).with_suffix(".py")
  if not path.is_file():
    return found
  for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
    names = []
    if isinstance(node, ast.Import):
      names = [alias.name for alias in node.names]
    elif isinstance(node, ast.ImportFrom) and node.module:
      names = [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
    for name in names:
      if name not in found:
        found.add(name)
        collectLocalImports(name, found)
  return found


def test_previewDoesNotImportSender():
  imports = collectLocalImports("reporting.slack_message", set())
  assert "reporting.report_gate" in imports
  assert "reporting.slack_sender" not in imports
