"""실행 식별값(reporting/run_marker.py)과 이번 실행 리포트 확인의 Mock 검증(CR-P7A-01).

리포트는 pytester의 임시 프로젝트에서 실제 conftest.py로 만든다. 원본 reports/ 는 사용하지 않는다.
"""

import json
import os
from pathlib import Path

import pytest
from _pytest.junitxml import LogXML
from pytest_html.basereport import BaseReport

from config import settings
from reporting import run_marker
from reporting.report_gate import ORIGIN_FAILURE, evaluateReports
from reporting.run_marker import (
  RunMarkerError,
  claimRunId,
  findHtmlMarkers,
  formatHtmlMarker,
  prepareRun,
)
from support.report_privacy import LocalIdentity

NAMES = ("report.html", "junit.xml")
IDENTITY = LocalIdentity(
  frozenset({"synthacct7q"}), frozenset({"/Users/synthacct7q"}), frozenset({"synthbox42"})
)
OTHER_ID = "4d" * 16
ONE_TEST = 'def test_a():\n  """TC-API-901"""\n'


def writeOld(reportDir: Path) -> None:
  reportDir.mkdir(parents=True, exist_ok=True)
  for name in (*NAMES, run_marker.MARKER_NAME):
    (reportDir / name).write_text("old", encoding="utf-8")


# 준비 단계


def test_prepareRemovesOnlyReportFilesAndWritesMarker(tmp_path):
  reportDir = tmp_path / "reports" / "mock"
  writeOld(reportDir)
  kept = [reportDir / "other.xml", reportDir.parent / "report.html"]
  for path in kept:
    path.write_text("keep", encoding="utf-8")
  runId = prepareRun(reportDir)
  assert run_marker.isRunId(runId)
  assert not any((reportDir / name).exists() for name in NAMES)
  assert (reportDir / run_marker.MARKER_NAME).read_text("ascii") == runId
  assert [path.read_text("utf-8") for path in kept] == ["keep", "keep"]


def test_prepareCreatesDirectoryAndNewIdEachTime(tmp_path):
  reportDir = tmp_path / "reports" / "mock"
  first, second = prepareRun(reportDir), prepareRun(reportDir)
  assert first != second
  assert claimRunId(reportDir) == second


@pytest.mark.parametrize("name", [*NAMES, run_marker.MARKER_NAME])
def test_prepareRemovesLinkAndKeepsTarget(tmp_path, name):
  reportDir = tmp_path / "reports" / "mock"
  reportDir.mkdir(parents=True)
  target = tmp_path / "target"
  target.write_text("keep", encoding="utf-8")
  (reportDir / name).symlink_to(target)
  prepareRun(reportDir)
  assert target.read_text("utf-8") == "keep"
  assert not (reportDir / name).is_symlink()


@pytest.mark.parametrize("level", ["mock", "reports"])
def test_prepareRefusesLinkedDirectoryWithoutDeleting(tmp_path, level):
  reportDir = tmp_path / "reports" / "mock"
  writeOld(reportDir)
  linked = reportDir if level == "mock" else reportDir.parent
  moved = tmp_path / "moved"
  linked.rename(moved)
  linked.symlink_to(moved, target_is_directory=True)
  with pytest.raises(RunMarkerError):
    prepareRun(reportDir)
  assert [(reportDir / name).read_text("utf-8") for name in NAMES] == ["old", "old"]
  assert claimRunId(reportDir) is None


@pytest.mark.parametrize("name", NAMES)
def test_prepareFailsWhenReportCannotBeDeleted(tmp_path, capsys, name):
  reportDir = tmp_path / "reports" / "mock"
  writeOld(reportDir)
  (reportDir / name).unlink()
  (reportDir / name).mkdir()
  assert run_marker.main([], reportDir) == 2
  captured = capsys.readouterr()
  assert captured.out == ""
  assert name in captured.err and str(tmp_path) not in captured.err
  # 이전 표식도 남기지 않는다.
  assert claimRunId(reportDir) is None


@pytest.mark.parametrize("errorType", [PermissionError, KeyboardInterrupt])
def test_prepareUnlinkErrorIssuesNoId(tmp_path, monkeypatch, capsys, errorType):
  reportDir = tmp_path / "reports" / "mock"
  writeOld(reportDir)

  def fail(*args, **kwargs):
    raise errorType("/Users/synthacct7q/x")

  monkeypatch.setattr(Path, "unlink", fail)
  assert run_marker.main([], reportDir) == 2
  captured = capsys.readouterr()
  assert captured.out == "" and "synthacct7q" not in captured.err


def test_prepareCommandPrintsOnlyOutputLine(tmp_path, capsys):
  reportDir = tmp_path / "reports" / "mock"
  assert run_marker.main([], reportDir) == 0
  captured = capsys.readouterr()
  assert captured.err == ""
  assert captured.out == f"run_id={claimRunId(reportDir)}\n"


@pytest.mark.parametrize(
  "argv", [["--report-dir=/Users/synthacct7q"], ["/Users/synthacct7q"]], ids=["option", "path"]
)
def test_prepareCommandHasNoLocationArgument(tmp_path, capsys, argv):
  reportDir = tmp_path / "reports" / "mock"
  writeOld(reportDir)
  assert run_marker.main(argv, reportDir) == 2
  captured = capsys.readouterr()
  assert captured.out == "" and "synthacct7q" not in captured.err
  assert (reportDir / "report.html").exists()


def test_defaultDirectoryIsMockReports():
  automationDir = Path(__file__).resolve().parents[2]
  assert run_marker.DEFAULT_REPORT_DIR == automationDir / "reports" / "mock"


# 표식의 사용


def test_markerIsUsedOnce(tmp_path):
  reportDir = tmp_path / "reports" / "mock"
  runId = prepareRun(reportDir)
  assert claimRunId(reportDir) == runId
  assert claimRunId(reportDir) is None
  assert not (reportDir / run_marker.MARKER_NAME).exists()


@pytest.mark.parametrize(
  "content", [b"", b"synthetic", b"A" * 32, b"1" * 31, b"1" * 33, b"1" * 32 + b"\n", b"\xff" * 32]
)
def test_invalidMarkerIsNotUsed(tmp_path, content):
  (tmp_path / run_marker.MARKER_NAME).write_bytes(content)
  assert claimRunId(tmp_path) is None


def test_linkedMarkerIsNotUsed(tmp_path):
  target = tmp_path / "target"
  target.write_text(OTHER_ID, encoding="ascii")
  (tmp_path / run_marker.MARKER_NAME).symlink_to(target)
  assert claimRunId(tmp_path) is None
  assert target.exists()


def test_markerThatCannotBeRemovedIsNotUsed(tmp_path, monkeypatch):
  reportDir = tmp_path / "reports" / "mock"
  prepareRun(reportDir)

  def fail(*args, **kwargs):
    raise PermissionError

  monkeypatch.setattr(Path, "unlink", fail)
  assert claimRunId(reportDir) is None


def test_htmlMarkerRoundTripAndEscapedTextIsIgnored():
  marker = formatHtmlMarker("mock", OTHER_ID, "Mock 검증")
  assert findHtmlMarkers(f"<div>{marker}</div>") == [("mock", OTHER_ID)]
  escaped = marker.replace("<", "&lt;").replace(">", "&gt;").replace('"', "&#34;")
  assert findHtmlMarkers(f'<div data-jsonblob="{escaped}"></div>') == []


# 실제 pytest가 만든 리포트의 판정


@pytest.fixture
def project(nestedProject):
  (nestedProject.path / "tests" / "api" / "test_probe.py").write_text(ONE_TEST, encoding="utf-8")
  return nestedProject


def reportDirOf(project) -> Path:
  return project.path / "reports" / "mock"


def runReport(project, *options) -> None:
  result = project.runpytest_inprocess("-p", "no:cacheprovider", "--report", *options)
  result.assert_outcomes(passed=1)


def gateOf(project, runId):
  required = project.path / "required.json"
  required.write_text(json.dumps({"tests.api.test_probe": {"test_a": 1}}), encoding="utf-8")
  return evaluateReports(0, reportDirOf(project), required, IDENTITY, runId)


def assertRefused(project, runId, *names) -> None:
  """업로드와 성공을 모두 거부하고, 지정한 파일이 거부 사유에 있어야 한다."""
  gate = gateOf(project, runId)
  assert not gate.isUploadable and not gate.isSuccess
  assert gate.uploadFiles == ()
  assert ORIGIN_FAILURE in gate.successFailures
  for name in names:
    assert any(reason.startswith(f"{name}: 이번 실행") for reason in gate.uploadRefusals)


def test_preparedRunIsAcceptedAndRecordedInBothReports(project):
  runId = prepareRun(reportDirOf(project))
  runReport(project)
  gate = gateOf(project, runId)
  assert gate.uploadRefusals == ()
  assert gate.summary.runIds == (runId,)
  html = (reportDirOf(project) / "report.html").read_text("utf-8")
  assert findHtmlMarkers(html) == [("mock", runId)]
  assert not (reportDirOf(project) / run_marker.MARKER_NAME).exists()
  # 같은 실행의 리포트는 업로드와 성공 판정에서 다시 확인할 수 있다.
  assert gateOf(project, runId).uploadRefusals == ()


def test_runWithoutPreparationIsRefused(project):
  runReport(project)
  assertRefused(project, None)
  assertRefused(project, "")
  assertRefused(project, OTHER_ID, *NAMES)


def test_previousReportsAreRefusedWhenPreparationIsSkipped(project):
  firstId = prepareRun(reportDirOf(project))
  runReport(project)
  assertRefused(project, "")
  assertRefused(project, OTHER_ID, *NAMES)
  # 준비 없이 다시 실행하면 표식이 없어 새 리포트에는 식별값이 없다.
  runReport(project)
  assertRefused(project, firstId, *NAMES)


def disableWriter(monkeypatch, name: str) -> None:
  """리포트 plugin은 켜 둔 채 해당 파일만 쓰지 않는 실행을 만든다."""
  if name == "report.html":
    monkeypatch.setattr(BaseReport, "_write_report", lambda self, rendered: None)
  else:
    monkeypatch.setattr(LogXML, "pytest_sessionfinish", lambda self: None)


@pytest.mark.parametrize("stale", NAMES)
def test_oneSideWrittenAfterPreparationSkippedIsRefused(project, monkeypatch, stale):
  """삭제 단계 없이 이전 파일이 남고(표식만 새로 생성) 한쪽만 새로 쓰인 경우."""
  prepareRun(reportDirOf(project))
  runReport(project)
  (reportDirOf(project) / run_marker.MARKER_NAME).write_text(OTHER_ID, encoding="ascii")
  disableWriter(monkeypatch, stale)
  runReport(project)
  gate = gateOf(project, OTHER_ID)
  assert not gate.isUploadable and not gate.isSuccess
  assert [reason for reason in gate.uploadRefusals if reason.startswith(f"{stale}: ")]


def test_preparedRunWithoutHtmlIsRefused(project, monkeypatch):
  runId = prepareRun(reportDirOf(project))
  disableWriter(monkeypatch, "report.html")
  runReport(project)
  assert not (reportDirOf(project) / "report.html").exists()
  gate = gateOf(project, runId)
  assert not gate.isUploadable and not gate.isSuccess


def test_markerIsNotReusedBySecondRunWithoutHtml(project, monkeypatch):
  runId = prepareRun(reportDirOf(project))
  runReport(project)
  disableWriter(monkeypatch, "report.html")
  runReport(project)
  assertRefused(project, runId, "junit.xml")


@pytest.mark.parametrize("plugin", ["html", "junitxml"])
def test_blockedReportPluginDoesNotUseMarker(project, plugin):
  """-p no:html은 실행이 오류로 끝나고, -p no:junitxml은 JUnit을 쓰지 않는다."""
  prepareRun(reportDirOf(project))
  runReport(project)
  old = (reportDirOf(project) / "report.html").read_bytes()
  (reportDirOf(project) / run_marker.MARKER_NAME).write_text(OTHER_ID, encoding="ascii")
  project.runpytest_inprocess("-p", "no:cacheprovider", "--report", "-p", f"no:{plugin}")
  assert (reportDirOf(project) / run_marker.MARKER_NAME).is_file()
  if plugin == "html":
    assert (reportDirOf(project) / "report.html").read_bytes() == old
  for name in NAMES:
    assert OTHER_ID not in (reportDirOf(project) / name).read_text("utf-8")
  gate = gateOf(project, OTHER_ID)
  assert not gate.isUploadable and not gate.isSuccess


def test_touchedPreviousReportsAreRefused(project):
  firstId = prepareRun(reportDirOf(project))
  runReport(project)
  old = {name: (reportDirOf(project) / name).read_bytes() for name in NAMES}
  runId = prepareRun(reportDirOf(project))
  for name, content in old.items():
    path = reportDirOf(project) / name
    path.write_bytes(content)
    os.utime(path)
  assert firstId != runId
  assertRefused(project, runId, *NAMES)


@pytest.mark.parametrize("name", NAMES)
def test_singlePreviousFileIsRefused(project, name):
  prepareRun(reportDirOf(project))
  runReport(project)
  old = (reportDirOf(project) / name).read_bytes()
  runId = prepareRun(reportDirOf(project))
  runReport(project)
  (reportDirOf(project) / name).write_bytes(old)
  assertRefused(project, runId, name)


@pytest.mark.parametrize(
  "markers, expected",
  [
    ([], "이번 실행에서 생성한 리포트가 아님"),
    ([("live", None)], "Mock 실행 표기가 아님"),
    ([("", None)], "Mock 실행 표기가 아님"),
    ([("mock", None), ("mock", None)], "이번 실행에서 생성한 리포트가 아님"),
    ([("mock", None), ("live", None)], "이번 실행에서 생성한 리포트가 아님"),
  ],
  ids=["noMarker", "live", "emptyMode", "duplicate", "mixed"],
)
def test_htmlWithoutSingleMockMarkerIsRefused(project, markers, expected):
  runId = prepareRun(reportDirOf(project))
  runReport(project)
  body = "".join(formatHtmlMarker(mode, runId, "합성") for mode, _ in markers)
  (reportDirOf(project) / "report.html").write_text(f"<html>{body}</html>", encoding="utf-8")
  gate = gateOf(project, runId)
  assert not gate.isUploadable and not gate.isSuccess
  assert [reason for reason in gate.uploadRefusals if expected in reason]


def test_extraRunIdPropertyIsRefused(project):
  (project.path / "tests" / "api" / "test_probe.py").write_text(
    "def test_a(record_testsuite_property):\n"
    '  """TC-API-901"""\n'
    f"  record_testsuite_property('reportRunId', '{OTHER_ID}')\n",
    encoding="utf-8",
  )
  runId = prepareRun(reportDirOf(project))
  runReport(project)
  assertRefused(project, runId, "junit.xml")


def test_liveRunKeepsMarkerAndWritesNoRunId(project, monkeypatch):
  monkeypatch.setattr(
    run_marker, "claimRunId", lambda reportDir: pytest.fail("Live 실행은 표식을 사용하지 않는다")
  )
  monkeypatch.setattr(
    settings, "RUN_SETTINGS",
    settings.RunSettings(
      timeoutSeconds=1, compareTargetCount=1, maxCallCount=3, maxRetryCount=0,
      callIntervalSeconds=0, allowsExtraCandidateCall=False,
    ),
  )
  runId = prepareRun(reportDirOf(project))
  runReport(project, "--live")
  liveDir = project.path / "reports" / "live"
  assert findHtmlMarkers((liveDir / "report.html").read_text("utf-8")) == []
  assert runId not in (liveDir / "junit.xml").read_text("utf-8")
  assert (reportDirOf(project) / run_marker.MARKER_NAME).is_file()
  gate = gateOf(project, runId)
  assert not gate.isUploadable and not gate.isSuccess


def test_runWithoutReportOptionKeepsMarker(project):
  prepareRun(reportDirOf(project))
  project.runpytest_inprocess(
    "-p", "no:cacheprovider", "--junitxml=out/junit.xml"
  ).assert_outcomes(passed=1)
  assert (reportDirOf(project) / run_marker.MARKER_NAME).is_file()
