"""업로드 가능 판정과 Mock CI 성공 판정(reporting/report_gate.py)의 Mock 검증."""

import ast
import json
from pathlib import Path

import pytest

from config.tc_catalog import TC_CATALOG
from reporting import report_gate
from reporting.report_gate import evaluateReports, formatGateResult, main
from reporting.run_marker import formatHtmlMarker
from support.report_privacy import LocalIdentity, ReportPrivacyError

ALL_TARGETS = tuple(sorted(TC_CATALOG))
IDENTITY = LocalIdentity(
  frozenset({"synthacct7q"}), frozenset({"/Users/synthacct7q"}), frozenset({"synthbox42"})
)
MODULE = "tests.mock.test_sample"
OTHER = "tests.mock.test_other"
CASES = [
  (MODULE, "test_first[a]"), (MODULE, "test_first[b]"), (MODULE, "test_second"),
  (OTHER, "test_third"),
]
REQUIRED = {MODULE: {"test_first": 2, "test_second": 1}, OTHER: {"test_third": 1}}
HTML = "<html><body>합성 리포트</body></html>"
RUN_ID = "1a" * 16
MARKER = formatHtmlMarker("mock", RUN_ID, "Mock 검증")


@pytest.fixture
def requiredPath(tmp_path) -> Path:
  path = tmp_path / "required.json"
  path.write_text(json.dumps(REQUIRED), encoding="utf-8")
  return path


@pytest.fixture
def makeReports(tmp_path, buildJunit):
  def make(cases=None, html: str | bytes = HTML, junit: bytes | None = None, **options) -> Path:
    reportDir = tmp_path / "reports" / "mock"
    reportDir.mkdir(parents=True, exist_ok=True)
    options.setdefault("targets", ALL_TARGETS)
    content = junit
    if content is None:
      options.setdefault("runId", RUN_ID)
      content = buildJunit(CASES if cases is None else cases, **options)
    (reportDir / "junit.xml").write_bytes(content)
    # 문자열 HTML에는 이번 실행의 표기를 붙이고, bytes는 그대로 쓴다.
    (reportDir / "report.html").write_bytes(
      (html + MARKER).encode() if isinstance(html, str) else html
    )
    return reportDir

  return make


@pytest.fixture
def evaluate(requiredPath):
  def run(reportDir: Path, exitCode=0):
    return evaluateReports(exitCode, reportDir, requiredPath, IDENTITY, RUN_ID)

  return run


def test_completeMockRunPassesBothChecks(makeReports, evaluate):
  reportDir = makeReports()
  (reportDir / "extra.log").write_text("synthacct7q", encoding="utf-8")
  result = evaluate(reportDir)
  assert result.uploadRefusals == ()
  assert result.successFailures == ()
  assert result.uploadFiles == (reportDir / "report.html", reportDir / "junit.xml")
  text = "\n".join(formatGateResult(result))
  assert "업로드 판정: 가능" in text
  assert "Mock CI 성공 판정(코드 검증): 성공" in text
  assert "[실제 QA TC 상태] 대상 36 | 미실행 36" in text
  assert str(reportDir) not in text and "extra.log" not in text


def test_testFailureIsUploadableButNotSuccess(makeReports, evaluate):
  cases = [(*CASES[0], ("failure",)), *CASES[1:]]
  result = evaluate(makeReports(cases), 1)
  assert result.isUploadable
  assert not result.isSuccess
  assert "합성 실패 원문" not in "\n".join(formatGateResult(result))


@pytest.mark.parametrize(
  "exitCode", [None, 2, 3, 4, 5, -9, -15, 130, 137, True, False, "0"], ids=repr
)
def test_unfinishedOrUnknownExitIsRefused(makeReports, evaluate, exitCode):
  result = evaluate(makeReports(), exitCode)
  assert not result.isUploadable
  assert not result.isSuccess
  assert result.uploadFiles == ()


@pytest.mark.parametrize("name", ["report.html", "junit.xml"])
@pytest.mark.parametrize("damage", ["missing", "empty", "directory", "symlink"])
def test_unusableReportFileIsRefused(tmp_path, makeReports, evaluate, name, damage):
  reportDir = makeReports()
  path = reportDir / name
  original = path.read_bytes()
  path.unlink()
  if damage == "empty":
    path.write_bytes(b"")
  elif damage == "directory":
    path.mkdir()
  elif damage == "symlink":
    target = tmp_path / "target"
    target.write_bytes(original)
    path.symlink_to(target)
  result = evaluate(reportDir)
  assert any(name in reason for reason in result.uploadRefusals)
  assert not result.isSuccess


@pytest.mark.parametrize("level", ["mock", "reports"])
def test_symlinkedReportDirectoryIsRefused(tmp_path, makeReports, evaluate, level):
  reportDir = makeReports()
  linked = reportDir if level == "mock" else reportDir.parent
  moved = tmp_path / "moved"
  linked.rename(moved)
  linked.symlink_to(moved, target_is_directory=True)
  result = evaluate(reportDir)
  assert result.uploadRefusals[0] == "리포트 디렉터리가 심볼릭 링크임"
  assert result.uploadFiles == ()


def test_missingDirectoryIsRefused(tmp_path, evaluate):
  result = evaluate(tmp_path / "none")
  assert not result.isUploadable and not result.isSuccess


@pytest.mark.parametrize("junit", [b"<testsuites>", b"synthetic"], ids=["truncated", "text"])
def test_damagedJunitIsRefused(makeReports, evaluate, junit):
  result = evaluate(makeReports(junit=junit))
  assert not result.isUploadable
  assert "JUnit 결과를 확인할 수 없음" in result.successFailures


def test_contradictingJunitIsRefused(makeReports, evaluate):
  result = evaluate(makeReports(suiteAttributes={"tests": 99}))
  assert not result.isUploadable and not result.isSuccess


def test_liveReportIsRefused(makeReports, evaluate):
  result = evaluate(makeReports(runMode="실제 API(--live)"))
  assert result.uploadRefusals == ("Mock 실행의 리포트가 아님",)


def test_unmaskedHostnameAttributeIsRefused(makeReports, evaluate):
  result = evaluate(makeReports(hostname="unrelated-host"))
  assert result.uploadRefusals == ("junit.xml: 치환되지 않은 hostname 속성이 있음",)


@pytest.mark.parametrize(
  "leak",
  ["synthacct7q", "/Users/synthacct7q/project/a.py", "synthbox42", "%2FUsers%2Fsynthacct7q"],
  ids=["account", "home", "host", "encodedHome"],
)
@pytest.mark.parametrize("name", ["report.html", "junit.xml"])
def test_remainingLocalInformationIsRefusedWithoutRewrite(makeReports, evaluate, name, leak):
  if name == "report.html":
    reportDir = makeReports(html=f"<html>{leak}</html>")
  else:
    reportDir = makeReports([*CASES[:-1], (OTHER, f"test_third[{leak}]")])
  before = (reportDir / name).read_bytes()
  result = evaluate(reportDir)
  assert [reason.split(":")[0] for reason in result.uploadRefusals] == [name]
  assert not result.isSuccess
  assert (reportDir / name).read_bytes() == before
  assert "synth" not in "\n".join(formatGateResult(result))


def test_nonUtf8HtmlIsRefused(makeReports, evaluate):
  result = evaluate(makeReports(html=b"\xff\xfe"))
  assert not result.isUploadable


def test_unknownIdentityIsRefused(makeReports, requiredPath, monkeypatch):
  def fail():
    raise ReportPrivacyError("synthetic")

  monkeypatch.setattr(report_gate, "collectIdentity", fail)
  result = evaluateReports(0, makeReports(), requiredPath, runId=RUN_ID)
  assert result.uploadRefusals == ("로컬 정보를 확인할 수 없음(ReportPrivacyError)",)


def test_currentIdentityIsUsedByDefault(makeReports, requiredPath):
  home = str(Path.home())
  result = evaluateReports(
    0, makeReports(html=f"<html>{home}/x</html>"), requiredPath, runId=RUN_ID
  )
  assert not result.isUploadable
  assert home not in "\n".join(formatGateResult(result))


@pytest.mark.parametrize("runId", ["", "synthetic", "1a" * 15], ids=["empty", "text", "short"])
def test_malformedRunIdIsRefusedEvenIfReportsMatch(makeReports, requiredPath, runId):
  marker = formatHtmlMarker("mock", runId, "Mock 검증")
  reportDir = makeReports(html=f"<html>{marker}</html>".encode(), runId=runId)
  result = evaluateReports(0, reportDir, requiredPath, IDENTITY, runId)
  assert not result.isUploadable and not result.isSuccess
  assert result.summary is None


NOT_COMPLETE = {
  "missingParameter": CASES[1:],
  "missingModule": CASES[:3],
  "extraParameter": [*CASES, (MODULE, "test_first[c]")],
  "extraModule": [*CASES, ("tests.mock.test_new", "test_new")],
  "apiModule": [*CASES, ("tests.api.test_sample", "test_extra")],
  "swappedFunction": [*CASES[:2], (MODULE, "test_replaced"), CASES[3]],
  "movedModule": [*CASES[:3], (MODULE, "test_third")],
}


@pytest.mark.parametrize("cases", NOT_COMPLETE.values(), ids=NOT_COMPLETE.keys())
def test_requiredTestMismatchIsNotSuccess(makeReports, evaluate, cases):
  result = evaluate(makeReports(cases))
  assert result.isUploadable
  assert result.successFailures
  assert all(reason.startswith("필수 Mock 테스트 불일치") for reason in result.successFailures)


@pytest.mark.parametrize("outcome", ["failure", "error", "skipped"])
def test_nonPassingResultIsNotSuccessEvenWithZeroExit(makeReports, evaluate, outcome):
  result = evaluate(makeReports([(*CASES[0], (outcome,)), *CASES[1:]]))
  assert len(result.successFailures) == 1
  assert "모두 0이어야 함" in result.successFailures[0]


def test_noTestsIsNotSuccess(makeReports, evaluate):
  result = evaluate(makeReports([]))
  assert "실행한 테스트가 없음" in result.successFailures


@pytest.mark.parametrize(
  "targets",
  [None, ALL_TARGETS[1:], (*ALL_TARGETS, "TC-API-999"), (*ALL_TARGETS[1:], "TC-API-999")],
  ids=["absent", "fewer", "more", "replaced"],
)
def test_targetTcMismatchIsNotSuccess(makeReports, evaluate, targets):
  result = evaluate(makeReports(targets=targets))
  assert result.isUploadable
  assert len(result.successFailures) == 1
  assert "대상 TC가 36건" in result.successFailures[0]


def test_targetTcCountIsFixedEvenIfCatalogShrinks(makeReports, evaluate, monkeypatch):
  monkeypatch.setattr(report_gate, "TC_CATALOG", dict.fromkeys(ALL_TARGETS[1:]))
  result = evaluate(makeReports(targets=ALL_TARGETS[1:]))
  assert len(result.successFailures) == 1
  assert "대상 TC가 36건" in result.successFailures[0]


@pytest.mark.parametrize("content", [None, "{}", "[]", "synthetic"], ids=repr)
def test_unusableRequiredListIsNotSuccess(makeReports, requiredPath, content):
  if content is None:
    requiredPath.unlink()
  else:
    requiredPath.write_text(content, encoding="utf-8")
  result = evaluateReports(0, makeReports(), requiredPath, IDENTITY, RUN_ID)
  assert result.isUploadable
  assert not result.isSuccess


@pytest.mark.parametrize(
  "exitText, check, expected",
  [
    ("0", "upload", 0), ("0", "success", 0), ("1", "upload", 0), ("1", "success", 1),
    ("2", "upload", 1), ("", "upload", 1), ("synthetic", "upload", 1), ("-9", "upload", 1),
    (None, "upload", 1), (None, "success", 1),
  ],
)
def test_commandLineExitCodeFollowsSelectedCheck(
  makeReports, requiredPath, capsys, exitText, check, expected
):
  reportDir = makeReports()
  argv = ["--check", check, "--run-id", RUN_ID]
  if exitText is not None:
    argv.append(f"--pytest-exit-code={exitText}")
  assert main(argv, reportDir, requiredPath) == expected
  output = capsys.readouterr()
  assert "업로드 판정" in output.out
  assert str(reportDir) not in output.out + output.err


@pytest.mark.parametrize(
  "argv",
  [
    [], ["--check", "/Users/synthacct7q"], ["--check", "upload", "/Users/synthacct7q"],
    ["--check", "upload", "--report-dir=/Users/synthacct7q"], ["--pytest-exit-code"],
  ],
  ids=["noCheck", "badChoice", "extraArgument", "directoryOption", "noValue"],
)
def test_commandLineUsageErrorDoesNotEchoInput(capsys, argv):
  with pytest.raises(SystemExit) as info:
    main(argv)
  assert info.value.code == 2
  output = capsys.readouterr()
  assert "synthacct7q" not in output.out + output.err


@pytest.mark.parametrize("errorType", [RuntimeError, OSError, KeyboardInterrupt])
def test_commandLineUnexpectedErrorDoesNotPass(monkeypatch, capsys, errorType):
  def fail(*args):
    raise errorType("/Users/synthacct7q/secret")

  monkeypatch.setattr(report_gate, "evaluateReports", fail)
  assert main(["--check", "upload", "--pytest-exit-code", "0"]) == 2
  output = capsys.readouterr()
  assert errorType.__name__ in output.err
  assert "synthacct7q" not in output.out + output.err


def test_defaultReportDirectoryIsMockReports():
  automationDir = Path(__file__).resolve().parents[2]
  assert report_gate.DEFAULT_REPORT_DIR == automationDir / "reports" / "mock"


def test_reportingDoesNotImportNetworkModules():
  """네트워크 모듈은 비활성 발송 코드(slack_sender.py)에만 두며 다른 모듈은 그것을 import하지 않는다."""
  sources = sorted(Path(report_gate.__file__).parent.glob("*.py"))
  imported = set()
  names = set()
  for path in sources:
    if path.name == "slack_sender.py":
      continue
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
      if isinstance(node, ast.Import):
        imported.update(alias.name.split(".")[0] for alias in node.names)
        names.update(alias.name for alias in node.names)
      elif isinstance(node, ast.ImportFrom):
        imported.add((node.module or "").split(".")[0])
        names.update([node.module or "", *(alias.name for alias in node.names)])
  assert sources
  assert not imported & {"requests", "urllib3", "urllib", "http", "socket", "ssl", "clients"}
  assert not names & {"slack_sender", "reporting.slack_sender"}
