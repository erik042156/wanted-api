"""리포트의 로컬 계정 정보 치환의 Mock 검증(AUTOMATION_GUIDE 14.1절).

합성 계정명·홈·호스트로 치환 규칙과 실제 conftest.py를 쓰는 임시 프로젝트의 리포트를 확인한다.
실행 환경의 실제 값을 확인하는 테스트는 값을 실행 시점에 조회하며, 실패해도 값을 출력하지 않고 건수만
비교한다.
"""

import base64
import html
import json
import os
import re
from pathlib import Path
from urllib.parse import quote, unquote
from xml.etree import ElementTree

import pytest

import network_guard
from support import report_privacy as privacy

pytestmark = pytest.mark.exposure

AUTOMATION_DIR = Path(__file__).resolve().parents[2]
ACCOUNT = "synthacct7q"
HOME = f"/Users/{ACCOUNT}"
OTHER_HOME = "/srv/synthdata9/zzfolder"
HOST = "synthbox42.corp.invalid"
SHORT_HOST = "synthbox42"
IDENTITY = privacy.LocalIdentity(
  frozenset({ACCOUNT}), frozenset({HOME, OTHER_HOME}), frozenset({HOST, SHORT_HOST})
)
# 합성 값에만 있는 조각. 치환 뒤에는 어떤 표기로도 남지 않아야 한다.
NEEDLES = (ACCOUNT, "hacct7q", "synthac", OTHER_HOME, "synthbox")
DATA_URI = re.compile(r"base64,([A-Za-z0-9+/]+={0,2})")


def identityOf(accounts=(), homes=(), hosts=()) -> privacy.LocalIdentity:
  return privacy.LocalIdentity(frozenset(accounts), frozenset(homes), frozenset(hosts))


def expand(text: str) -> str:
  """escape·인코딩을 풀어 검색 대상을 만든다(치환 규칙과 독립된 방법)."""
  layers = [text]
  for payload in DATA_URI.findall(text):
    layers.append(base64.b64decode(payload).decode("utf-8", errors="replace"))
  for blob in re.findall(r'data-jsonblob="([^"]*)"', text):
    pending = [json.loads(html.unescape(blob))]
    while pending:
      value = pending.pop()
      if isinstance(value, dict):
        pending.extend([*value.keys(), *value.values()])
      elif isinstance(value, list):
        pending.extend(value)
      elif isinstance(value, str):
        layers.append(value)
        layers.extend(
          base64.b64decode(payload).decode("utf-8", errors="replace")
          for payload in DATA_URI.findall(value)
        )
  return "\n".join(unquote(html.unescape(html.unescape(layer))) for layer in layers)


def countNeedles(text: str, needles=NEEDLES) -> int:
  lowered = expand(text).lower() + "\n" + text.lower()
  return sum(lowered.count(needle.lower()) for needle in needles)


# 값 조회


def test_identityIsReadAtRunTime(monkeypatch):
  class Entry:
    pw_name = "synthpwname"
    pw_dir = "/home/synthpwdir/"

  monkeypatch.setattr(privacy.getpass, "getuser", lambda: "synthgetuser")
  monkeypatch.setattr(privacy.pwd, "getpwuid", lambda uid: Entry())
  for name, value in (("USER", "synthenvuser"), ("LOGNAME", ""), ("HOME", "/home/synthenvhome")):
    monkeypatch.setenv(name, value)
  monkeypatch.delenv("USERNAME", raising=False)
  monkeypatch.setattr(privacy.platform, "node", lambda: "synthnode.corp.invalid")
  monkeypatch.setattr(privacy.socket, "gethostname", lambda: "localhost")
  identity = privacy.collectIdentity()
  assert identity.accounts == {"synthgetuser", "synthpwname", "synthenvuser"}
  assert {"/home/synthpwdir", "/home/synthenvhome"} <= identity.homes
  assert identity.hosts == {"synthnode.corp.invalid", "synthnode"}


@pytest.mark.parametrize("node", ["192.168.0.12", ""])
def test_numericOrEmptyHostIsNotShortened(monkeypatch, node):
  monkeypatch.setattr(privacy.platform, "node", lambda: node)
  monkeypatch.setattr(privacy.socket, "gethostname", lambda: node)
  assert privacy.collectIdentity().hosts == ({node} if node else set())


def test_unknownIdentityIsRejected(monkeypatch):
  def fail(*args):
    raise OSError("조회 실패")

  monkeypatch.setattr(privacy.getpass, "getuser", fail)
  monkeypatch.setattr(privacy.pwd, "getpwuid", fail)
  monkeypatch.setattr(privacy.Path, "home", fail)
  for name in ("USER", "LOGNAME", "USERNAME", "HOME"):
    monkeypatch.delenv(name, raising=False)
  with pytest.raises(privacy.ReportPrivacyError):
    privacy.collectIdentity()


# 치환 규칙


@pytest.mark.parametrize(
  "text",
  [
    f"{HOME}/automation/x.py:3",
    f"../../../..{HOME}/automation",
    f"rootdir/../Users/{ACCOUNT}/automation",
    f"Users/{ACCOUNT}/automation",
    f"{OTHER_HOME}/logs",
    f"/private/var/T/pytest-of-{ACCOUNT}/pytest-1/test0",
    f"file://{quote(HOME)}/report.html",
    f"?path={quote(OTHER_HOME, safe='')}",
    f"_Users_{ACCOUNT}_report.txt",
    f"-Users-{ACCOUNT}-automation",
    f"owner={ACCOUNT.upper()} {ACCOUNT}@{HOST} on {SHORT_HOST}",
    f"prefix{ACCOUNT}suffix",
    json.dumps({"log": f"\n{ACCOUNT}\t{HOME}\n{HOST}"}),
    html.escape(json.dumps({"log": html.escape(f"File \"{HOME}/a.py\"")})),
    "(총 9000자 중 일부)...hacct7q/automation/x.py",
    f"'{HOME[:-4]}...utomation/x.py'",
    f"/Users/{ACCOUNT[:5]}...(총 9000자 중 일부)",
    "data:text/plain;charset=utf-8;base64,"
    + base64.b64encode(f"cwd={HOME} host={HOST}".encode()).decode(),
  ],
)
def test_identityIsReplacedInEveryForm(text):
  scrubber = privacy.IdentityScrubber(IDENTITY)
  scrubbed = scrubber.scrub(text)
  assert countNeedles(scrubbed, (*NEEDLES, "/Users/synth")) == 0, scrubbed
  assert scrubber.countRemaining(scrubbed) == 0
  assert scrubber.scrub(scrubbed) == scrubbed


def test_remainingValuesAreCounted():
  scrubber = privacy.IdentityScrubber(IDENTITY)
  encoded = base64.b64encode(HOST.encode()).decode()
  assert scrubber.countRemaining(f"{HOME}") > 0
  assert scrubber.countRemaining(f"data:text/plain;base64,{encoded}") > 0
  assert scrubber.countRemaining("[HOME] [USER] [HOST] synthetic account") == 0


def test_escapeSequencesStayValid():
  """escape 표기의 글자와 겹치는 위치에서도 JSON은 해석된다."""
  scrubber = privacy.IdentityScrubber(identityOf(accounts=["nsynthname"]))
  # 줄바꿈 뒤의 'synthname'은 원문에서 '\\nsynthname'이 된다.
  scrubbed = scrubber.scrub(json.dumps({"log": "line\nsynthname"}))
  assert json.loads(scrubbed) == {"log": "line\n[USER]"}


def test_nonAsciiNameIsReplaced():
  name = "합성계정이름"
  scrubber = privacy.IdentityScrubber(identityOf([name], [f"/Users/{name}"]))
  text = json.dumps({"a": f"/Users/{name}/x", "b": json.dumps(name)}) + " " + quote(f"/U/{name}")
  scrubbed = scrubber.scrub(text)
  for form in (name, json.dumps(name)[1:-1], quote(name)):
    assert form not in scrubbed
  json.loads(scrubbed.split(" /U/")[0])


# 일반적이거나 짧은 계정명은 다른 식별자를 훼손하지 않는다.

UNRELATED = (
  "TestRunner runner.py test_runner pytest-runner the runner was started root_dir /api/root "
  "rootdir: testroot runner:main kimchi akim kim_value x-kim"
)


@pytest.mark.parametrize("name", ["runner", "root", "user", "ci"])
def test_genericNameKeepsUnrelatedText(name):
  home = "/root" if name == "root" else f"/home/{name}"
  scrubber = privacy.IdentityScrubber(identityOf([name], [home], ["runner"]))
  assert scrubber.scrub(UNRELATED) == UNRELATED


@pytest.mark.parametrize(
  ("text", "expected"),
  [
    ("/home/runner/work/repo", "[HOME]/work/repo"),
    ("../../home/runner/work", "../..[HOME]/work"),
    ("Users/runner/work", "Users/[USER]/work"),
    ("/tmp/pytest-of-runner/pytest-0", "/tmp/pytest-of-[USER]/pytest-0"),
    ("~runner/x", "~[USER]/x"),
    ("USER=runner", "USER=[USER]"),
    ("'LOGNAME': 'runner'", "'LOGNAME': '[USER]'"),
    ("username: runner", "username: [USER]"),
    ("&#x27;USER&#x27;: &#x27;runner&#x27;", "&#x27;USER&#x27;: &#x27;[USER]&#x27;"),
    ("runner@synthbox42", "[USER]@[HOST]"),
    ("/home/runner-old/x /home/runners", "[HOME]-old/x /home/runners"),
  ],
)
def test_genericNameIsReplacedInContext(text, expected):
  scrubber = privacy.IdentityScrubber(identityOf(["runner"], ["/home/runner"], [SHORT_HOST]))
  assert scrubber.scrub(text) == expected


def test_singleSegmentHomeDoesNotChangeOtherPaths():
  scrubber = privacy.IdentityScrubber(identityOf(["root"], ["/root"]))
  # '../root'는 홈의 상대 표현일 수 있어 치환한다.
  assert scrubber.scrub("/root/a /api/root /rootfs ../root") == (
    "[HOME]/a /api/root /rootfs ..[HOME]"
  )


def test_shortNameIsReplacedAsWord():
  scrubber = privacy.IdentityScrubber(identityOf(["kim"], ["/home/kim"], ["box"]))
  assert scrubber.scrub("owner kim, 'kim' \\nkim") == "owner [USER], '[USER]' \\n[USER]"
  assert scrubber.scrub("kimchi akim kim_value x-kim sandbox") == (
    "kimchi akim kim_value x-kim sandbox"
  )


def test_genericHostIsReplacedOnlyInContext():
  scrubber = privacy.IdentityScrubber(identityOf(["synthacct7q"], ["/home/z9"], ["ubuntu"]))
  assert scrubber.scrub("ubuntu-latest ubuntu@ubuntu HOSTNAME=ubuntu") == (
    "ubuntu-latest ubuntu@[HOST] HOSTNAME=[HOST]"
  )


# 실제 conftest.py를 쓰는 임시 프로젝트의 리포트

PROBE = f"""
import os
import sys

import pytest
import pytest_html

VALUES = "{HOME} {OTHER_HOME} {HOST} {SHORT_HOST} {ACCOUNT} /tmp/pytest-of-{ACCOUNT}"


def test_output(record_property, record_testsuite_property, extras):
  \"\"\"TC-API-901\"\"\"
  print(VALUES)
  print(VALUES, file=sys.stderr)
  record_property("where", VALUES)
  record_testsuite_property("suiteWhere", VALUES)
  extras.append(pytest_html.extras.text(VALUES, name="{ACCOUNT}"))
  extras.append(pytest_html.extras.json({{"home": "{HOME}"}}))
  extras.append(pytest_html.extras.html("<p>" + VALUES + "</p>"))
  extras.append(pytest_html.extras.url("file://{HOME}/x"))
  assert "ASSERT" == VALUES


def test_longTraceback():
  \"\"\"TC-API-902\"\"\"
  raise RuntimeError(("{HOME}/automation/" + "{ACCOUNT} " ) * 900)


def test_skip():
  \"\"\"TC-API-903\"\"\"
  pytest.skip(VALUES)
"""
PASSING = f"""
def test_pass(record_property):
  \"\"\"TC-API-901\"\"\"
  record_property("where", "{HOME} {HOST}")
  print("{ACCOUNT}")
"""
OUTPUTS = ("--html=out/report.html", "--junitxml=out/junit.xml")


@pytest.fixture
def synthetic(monkeypatch) -> None:
  monkeypatch.setattr(privacy, "collectIdentity", lambda: IDENTITY)


@pytest.fixture
def project(nestedProject: pytest.Pytester, synthetic) -> pytest.Pytester:
  nestedProject.makeini((AUTOMATION_DIR / "pytest.ini").read_text(encoding="utf-8"))
  return nestedProject


def write(project, source: str) -> None:
  (project.path / "tests" / "api" / "test_probe.py").write_text(source, encoding="utf-8")


def run(project, *options: str) -> pytest.RunResult:
  return project.runpytest_inprocess("-p", "no:cacheprovider", *options)


def reportFiles(directory: Path) -> list[Path]:
  return sorted(path for path in directory.rglob("*") if path.is_file())


def assertClean(directory: Path, expected=("report.html", "junit.xml"), needles=NEEDLES) -> None:
  files = reportFiles(directory)
  assert set(expected) <= {path.name for path in files}
  for path in files:
    text = path.read_text("utf-8")
    assert countNeedles(text, needles) == 0, path.name
    assert not any(needle.lower() in path.name.lower() for needle in needles)
    if path.suffix == ".xml":
      [suite] = ElementTree.fromstring(text.encode()).iter("testsuite")
      assert suite.get("hostname") == "[HOST]"
    if path.suffix == ".html":
      for blob in re.findall(r'data-jsonblob="([^"]*)"', text):
        assert json.loads(html.unescape(blob))["tests"] is not None


@pytest.mark.parametrize(
  "options",
  [
    (*OUTPUTS, "--self-contained-html"),
    (*OUTPUTS,),
    (*OUTPUTS, "--self-contained-html", "-o", "junit_logging=all", "--full-trace", "-vv"),
    (*OUTPUTS, "-o", "generate_report_on_test=true", "--metadata", "where", HOME),
    (
      "--junit-xml=out/junit.xml", "--html", "out/report.html", "--tb=long", "-l",
      "--no-showlocals",
    ),
  ],
  ids=["selfContained", "assets", "junitAll", "onTest", "longTrace"],
)
def test_directReportsAreScrubbed(project, options):
  write(project, PROBE)
  result = run(project, *options)
  result.assert_outcomes(failed=2, skipped=1)
  assertClean(project.path / "out")
  combined = expand((project.path / "out" / "report.html").read_text("utf-8"))
  assert "[HOME]" in combined and "[USER]" in combined and "[HOST]" in combined


def test_assetFilesAreScrubbed(project):
  write(project, PROBE)
  run(project, *OUTPUTS)
  assets = reportFiles(project.path / "out" / "assets")
  assert len(assets) > 1
  assert any("[HOME]" in path.read_text("utf-8") for path in assets)


def test_reportOptionIsScrubbed(project):
  write(project, PROBE)
  run(project, "--report", "-o", "junit_logging=all")
  assertClean(project.path / "reports" / "mock")


@pytest.mark.parametrize("source", ["environment", "ini"])
def test_reportFromOtherSettingsIsScrubbed(project, monkeypatch, source):
  write(project, PROBE)
  options = " ".join(OUTPUTS)
  if source == "environment":
    monkeypatch.setenv("PYTEST_ADDOPTS", options)
    run(project)
  else:
    run(project, "-o", f"addopts=--import-mode=importlib -p network_guard {options}")
  assertClean(project.path / "out")


@pytest.mark.parametrize(
  "stop",
  [
    "raise KeyboardInterrupt",
    "pytest.exit('stop " + HOME + "', returncode=5)",
    "raise SystemExit(3)",
  ],
  ids=["interrupt", "exit", "systemExit"],
)
def test_interruptedRunIsScrubbed(project, stop):
  write(
    project,
    f"{PASSING}\n\nimport pytest\n\ndef test_stop():\n  \"\"\"TC-API-902\"\"\"\n  {stop}\n",
  )
  if stop == "raise KeyboardInterrupt":
    # pytester는 중단으로 끝난 실행을 KeyboardInterrupt로 다시 알린다.
    with pytest.raises(KeyboardInterrupt):
      run(project, *OUTPUTS, "--self-contained-html")
  else:
    result = run(project, *OUTPUTS, "--self-contained-html")
    assert result.ret != pytest.ExitCode.OK
  assertClean(project.path / "out")


@pytest.mark.parametrize(
  "source",
  [f'raise RuntimeError("{HOME} {HOST}")\n', f"def test_noId():\n  print('{ACCOUNT}')\n"],
  ids=["collectionError", "usageError"],
)
def test_refusedCollectionReportIsScrubbed(project, source):
  write(project, source)
  result = run(project, *OUTPUTS, "--self-contained-html")
  assert result.ret != pytest.ExitCode.OK
  assertClean(project.path / "out")


def test_unscrubbedHtmlIsNotWrittenDuringRun(project):
  write(
    project,
    f"""
from pathlib import Path


def test_first():
  \"\"\"TC-API-901\"\"\"
  print("{HOME}")


def test_second():
  \"\"\"TC-API-902\"\"\"
  assert not Path("out/report.html").exists()
""",
  )
  run(project, *OUTPUTS, "-o", "generate_report_on_test=true").assert_outcomes(passed=2)
  assertClean(project.path / "out")


def test_symlinkedReportTargetIsScrubbed(project):
  write(project, PASSING)
  (project.path / "out").mkdir()
  (project.path / "real").mkdir()
  (project.path / "out" / "junit.xml").symlink_to(project.path / "real" / "target.xml")
  run(project, "--junitxml=out/junit.xml").assert_outcomes(passed=1)
  text = (project.path / "real" / "target.xml").read_text("utf-8")
  assert countNeedles(text) == 0 and "[HOST]" in text


def test_unrelatedAssetFileIsNotChanged(project):
  write(project, PASSING)
  (project.path / "out" / "assets").mkdir(parents=True)
  unrelated = project.path / "out" / "assets" / "unrelated.txt"
  unrelated.write_text(HOME, encoding="utf-8")
  run(project, *OUTPUTS).assert_outcomes(passed=1)
  assert unrelated.read_text("utf-8") == HOME


@pytest.mark.parametrize("option", ["--junitxml=out", "--html=out"])
def test_nonRegularReportPathIsRefused(project, option):
  write(project, PASSING)
  (project.path / "out").mkdir()
  result = run(project, option)
  assert result.ret == pytest.ExitCode.USAGE_ERROR
  # --junitxml의 디렉터리 지정은 pytest가 먼저 거부한다.
  if option.startswith("--html"):
    assert "일반 파일" in result.stderr.str()


def test_nullDeviceIsAllowed(project):
  write(project, PASSING)
  result = run(project, f"--html={os.devnull}", "--self-contained-html")
  result.assert_outcomes(passed=1)


def test_runWithoutReportDoesNotReadIdentity(project, monkeypatch):
  def fail():
    raise AssertionError("리포트가 없는 실행에서는 조회하지 않는다")

  monkeypatch.setattr(privacy, "collectIdentity", fail)
  write(project, PASSING)
  run(project).assert_outcomes(passed=1)


def test_identityLookupFailureRefusesReport(project, monkeypatch):
  def fail():
    raise privacy.ReportPrivacyError("조회 불가")

  monkeypatch.setattr(privacy, "collectIdentity", fail)
  write(project, PASSING)
  result = run(project, *OUTPUTS)
  assert result.ret == pytest.ExitCode.USAGE_ERROR
  assert not (project.path / "out" / "report.html").exists()
  assert not (project.path / "out" / "junit.xml").exists()


@pytest.mark.parametrize(
  "options",
  [("--junitxml=out/junit.xml",), OUTPUTS, (*OUTPUTS, "--self-contained-html")],
  ids=["junit", "assets", "selfContained"],
)
def test_lateConftestReportsAreScrubbed(pytester, synthetic, options):
  """상위 디렉터리에서 실행해 conftest.py를 수집 중에 읽어도 직접 지정한 리포트를 치환한다.

  이 구성의 --html은 conftest의 표 컬럼 추가 때문에 내부 오류로 끝나지만 리포트는 만들어진다.
  """
  projectDir = pytester.path / "service"
  (projectDir / "tests" / "api").mkdir(parents=True)
  (projectDir / "pytest.ini").write_text(
    (AUTOMATION_DIR / "pytest.ini").read_text(encoding="utf-8"), encoding="utf-8"
  )
  (projectDir / "conftest.py").write_text(
    (AUTOMATION_DIR / "conftest.py").read_text(encoding="utf-8"), encoding="utf-8"
  )
  (projectDir / "tests" / "api" / "test_probe.py").write_text(PROBE, encoding="utf-8")
  result = pytester.runpytest_inprocess(
    "-c", "service/pytest.ini", "--rootdir=.", "-p", "no:cacheprovider", ".", *options
  )
  if len(options) == 1:
    result.assert_outcomes(failed=2, skipped=1)
    assertClean(pytester.path / "out", ("junit.xml",))
  else:
    assert result.ret != pytest.ExitCode.OK
    assertClean(pytester.path / "out")


@pytest.mark.parametrize("selfContained", [True, False], ids=["selfContained", "assets"])
def test_lateConftestAbortLeavesNoRawReport(pytester, synthetic, selfContained):
  """늦게 읽는 구성에서 실행 중에 중단해도 치환 전 리포트가 남지 않는다."""
  projectDir = pytester.path / "service"
  (projectDir / "tests" / "api").mkdir(parents=True)
  for name in ("pytest.ini", "conftest.py"):
    (projectDir / name).write_text((AUTOMATION_DIR / name).read_text("utf-8"), encoding="utf-8")
  (projectDir / "tests" / "api" / "test_probe.py").write_text(
    f'import pytest\n\ndef test_stop():\n  """TC-API-901"""\n'
    f'  pytest.exit("{HOME}", returncode=5)\n',
    encoding="utf-8",
  )
  options = ("--self-contained-html",) if selfContained else ()
  pytester.runpytest_inprocess(
    "-c", "service/pytest.ini", "--rootdir=.", "-p", "no:cacheprovider", ".", *OUTPUTS,
    "--metadata", "where", HOME, "-o", "generate_report_on_test=1", *options,
  )
  files = reportFiles(pytester.path / "out")
  assert {"report.html", "junit.xml"} <= {path.name for path in files}
  for path in files:
    assert countNeedles(path.read_text("utf-8")) == 0, path.name


def test_conftestConnectsPrivacyByItself(project, monkeypatch):
  """network_guard의 연결이 없어도 conftest.py의 연결만으로 치환한다(이중 보호)."""
  monkeypatch.setattr(network_guard, "installReportPrivacy", lambda config: None)
  write(project, PASSING)
  run(project, *OUTPUTS, "--self-contained-html").assert_outcomes(passed=1)
  assertClean(project.path / "out")


# 치환·확인 실패: 원문 리포트를 남기지 않고 실행이 실패한다.


def raiseError(error):
  def fail(*args, **kwargs):
    raise error

  return fail


FAILURES = {
  "scrubError": ("scrub", raiseError(RuntimeError(HOME))),
  "remaining": ("scrub", lambda self, text: text),
  "brokenStructure": ("scrub", lambda self, text: text.replace("<testsuite ", "<broken ").replace(
    'data-jsonblob="', 'data-jsonblob="x'
  ).replace(HOME, "").replace(ACCOUNT, "").replace(SHORT_HOST, "").replace(OTHER_HOME, "")),
  "verifyError": ("countRemaining", raiseError(ValueError("확인 실패"))),
}


@pytest.mark.parametrize("selfContained", [True, False], ids=["selfContained", "assets"])
@pytest.mark.parametrize("failure", FAILURES)
def test_failedScrubRemovesReportsAndFailsRun(project, monkeypatch, failure, selfContained):
  name, replacement = FAILURES[failure]
  monkeypatch.setattr(privacy.IdentityScrubber, name, replacement)
  write(project, PASSING)
  options = ("--self-contained-html",) if selfContained else ()
  result = run(project, *OUTPUTS, *options)
  assert result.ret == pytest.ExitCode.TESTS_FAILED
  result.stdout.fnmatch_lines(["*리포트를 삭제했습니다*"])
  remaining = reportFiles(project.path / "out")
  assert [path for path in remaining if path.suffix in (".html", ".xml")] == []
  assert all(countNeedles(path.read_text("utf-8")) == 0 for path in remaining)


def test_interruptDuringScrubRemovesReports(project, monkeypatch):
  monkeypatch.setattr(privacy.IdentityScrubber, "scrub", raiseError(KeyboardInterrupt()))
  write(project, PASSING)
  with pytest.raises(KeyboardInterrupt):
    run(project, *OUTPUTS, "--self-contained-html")
  assert reportFiles(project.path / "out") == []


def test_assetNameWithIdentityRemovesReports(project):
  write(
    project,
    f"""
import pytest
import pytest_html


@pytest.mark.parametrize("value", ["{ACCOUNT}"])
def test_asset(value, extras):
  \"\"\"TC-API-901\"\"\"
  extras.append(pytest_html.extras.text("x"))
""",
  )
  (project.path / "tests" / "mock" / "test_probe_asset.py").write_text(
    (project.path / "tests" / "api" / "test_probe.py").read_text("utf-8"), encoding="utf-8"
  )
  (project.path / "tests" / "api" / "test_probe.py").unlink()
  result = run(project, *OUTPUTS)
  assert result.ret == pytest.ExitCode.TESTS_FAILED
  assert not any(ACCOUNT in path.name for path in reportFiles(project.path / "out"))
  assert not (project.path / "out" / "report.html").exists()


RAW_XML = f'<testsuites><testsuite hostname="x">{HOME}</testsuite></testsuites>'
SCRUBBED_XML = '<testsuites><testsuite hostname="[HOST]">[HOME]</testsuite></testsuites>'


class StubConfig:
  option = None


def makePlugin(path: Path) -> privacy.ReportPrivacyPlugin:
  """path에 쓰기 전의 상태를 기록한 plugin."""
  reports = [(path, privacy.XML_KIND)]
  return privacy.ReportPrivacyPlugin(
    StubConfig(), IDENTITY, reports, privacy.takeSnapshot(reports)
  )


def writeOld(path: Path, text: str) -> None:
  """과거 시각의 기존 파일을 만든다. 파일 시각의 해상도와 관계없이 다시 쓴 것을 구분할 수 있다."""
  path.write_text(text, "utf-8")
  os.utime(path, ns=(1_000_000_000, 1_000_000_000))


@pytest.mark.parametrize("fails", [False, True], ids=["scrubbed", "removed"])
@pytest.mark.parametrize("before", [None, "old content", RAW_XML], ids=["new", "changed", "same"])
def test_cleanupHandlesReportWrittenWithoutSessionFinish(
  tmp_path, monkeypatch, synthetic, before, fails
):
  """sessionfinish에 도달하지 못해도 이 실행이 쓴 파일은 설정 정리 때 치환하거나 삭제한다.

  같은 내용·크기로 다시 쓴 파일도 대상이다.
  """
  path = tmp_path / "junit.xml"
  if before is not None:
    writeOld(path, before)
  plugin = makePlugin(path)
  path.write_text(RAW_XML, "utf-8")
  if fails:
    monkeypatch.setattr(privacy.IdentityScrubber, "scrub", raiseError(OSError()))
    with pytest.raises(pytest.UsageError):
      plugin.cleanup()
    assert not path.exists()
    return
  plugin.cleanup()
  assert path.read_text("utf-8") == SCRUBBED_XML


@pytest.mark.parametrize("before", ["not xml " + HOME, RAW_XML], ids=["notXml", "validXml"])
def test_cleanupKeepsFileNotWrittenByRun(tmp_path, monkeypatch, synthetic, before):
  path = tmp_path / "junit.xml"
  writeOld(path, before)
  plugin = makePlugin(path)
  monkeypatch.setattr(privacy.IdentityScrubber, "scrub", raiseError(OSError()))
  state = privacy.readState(path)
  plugin.cleanup()
  assert path.read_text("utf-8") == before and privacy.readState(path) == state


def test_failedScrubRemovesOnlyWrittenReports(tmp_path, monkeypatch, synthetic):
  kept, written = tmp_path / "keep.html", tmp_path / "junit.xml"
  writeOld(kept, HOME)
  reports = [(kept, privacy.HTML_KIND), (written, privacy.XML_KIND)]
  plugin = privacy.ReportPrivacyPlugin(
    StubConfig(), IDENTITY, reports, privacy.takeSnapshot(reports)
  )
  written.write_text(RAW_XML, "utf-8")
  monkeypatch.setattr(privacy.IdentityScrubber, "scrub", raiseError(OSError()))
  with pytest.raises(pytest.UsageError):
    plugin.cleanup()
  assert not written.exists() and kept.read_text("utf-8") == HOME


def test_retargetedLinkIsTreatedAsWritten(tmp_path):
  # 같은 파일의 다른 이름(hard link)으로 바꿔 링크 대상만 달라지게 한다.
  writeOld(tmp_path / "first", "content")
  os.link(tmp_path / "first", tmp_path / "second")
  link = tmp_path / "link.xml"
  link.symlink_to(tmp_path / "first")
  before = privacy.readState(link)
  assert not privacy.isWritten(link, before)
  link.unlink()
  link.symlink_to(tmp_path / "second")
  assert privacy.isWritten(link, before)


def test_unreadableStateIsTreatedAsWritten(tmp_path, monkeypatch):
  monkeypatch.setattr(privacy, "readState", raiseError(PermissionError()))
  assert privacy.isWritten(tmp_path / "junit.xml", None)


# 이 실행이 쓰지 않은 기존 파일은 중단·거부 경로와 sessionfinish 경로 모두에서 바꾸지 않는다.

BROKEN_HTML = f'<div data-jsonblob="{{broken">{HOME}</div>'
KEPT_FILES = {
  "notXml": ("keep.xml", f"not xml {HOME}", "--junitxml"),
  "validXml": ("keep.xml", RAW_XML, "--junitxml"),
  "brokenHtml": ("keep.html", BROKEN_HTML, "--html"),
  "linkTarget": ("important.txt", f"important {HOME}", "--junitxml"),
}


def prepareKept(project, case: str) -> tuple[list[str], dict]:
  """기존 파일을 만들고 (리포트 옵션, 파일별 기대 상태)를 반환한다."""
  name, content, option = KEPT_FILES[case]
  directory = project.path / "out"
  (directory / "assets").mkdir(parents=True)
  writeOld(directory / name, content)
  reportPath = directory / name
  if case == "linkTarget":
    reportPath = directory / "link.xml"
    reportPath.symlink_to(directory / name)
  paths = [directory / name, reportPath]
  if option == "--html":
    for asset in ("style.css", "unrelated.txt"):
      writeOld(directory / "assets" / asset, HOME)
    paths.append(directory / "assets" / "unrelated.txt")
  return [f"{option}={reportPath}"], {
    path: (privacy.readState(path), path.read_bytes()) for path in paths
  }


def assertKept(kept: dict) -> None:
  for path, (state, content) in kept.items():
    assert path.exists(), path.name
    assert (privacy.readState(path), path.read_bytes()) == (state, content), path.name


class AbortAtSessionStart:
  def pytest_sessionstart(self):
    pytest.exit("stop", returncode=5)


class AbortBeforeWriters:
  """리포트를 쓰기 전의 sessionfinish에서 중단한다."""

  @pytest.hookimpl(tryfirst=True)
  def pytest_sessionfinish(self):
    raise pytest.exit.Exception("stop", returncode=5)


# --css는 --html 실행에서만 확인한다.
ABORT_CASES = [
  *(
    (case, abort)
    for case in KEPT_FILES
    for abort in ("logLevel", "sessionStart", "sessionFinish")
  ),
  ("brokenHtml", "missingCss"),
]


@pytest.mark.parametrize("absence", [(), ("--noconftest",)], ids=["conftest", "noconftest"])
@pytest.mark.parametrize(("case", "abort"), ABORT_CASES)
def test_abortedRunKeepsExistingFiles(project, case, abort, absence):
  write(project, PASSING)
  options, kept = prepareKept(project, case)
  plugins = []
  if abort == "logLevel":
    options.append("--log-level=BOGUSLEVEL")
  elif abort == "missingCss":
    options.append("--css=missing.css")
  else:
    plugins = [AbortAtSessionStart() if abort == "sessionStart" else AbortBeforeWriters()]
  try:
    result = project.runpytest_inprocess(
      "-p", "no:cacheprovider", *absence, *options, plugins=plugins
    )
  except OSError:
    # pytest-html의 --css 누락은 예외로 전달된다.
    assert abort == "missingCss"
  else:
    assert result.ret != pytest.ExitCode.OK
  assertKept(kept)


@pytest.mark.parametrize("absence", [(), ("--noconftest",)], ids=["conftest", "noconftest"])
def test_assetWrittenByAbortedRunIsScrubbed(project, absence):
  """설정 단계에서 pytest-html이 새로 쓴 style.css는 중단해도 치환한다."""
  write(project, PASSING)
  (project.path / "extra.css").write_text(f"/* {HOME} */", "utf-8")
  (project.path / "out" / "assets").mkdir(parents=True)
  writeOld(project.path / "out" / "assets" / "style.css", "old")
  result = run(
    project, *absence, "--html=out/report.html", "--css=extra.css", "--log-level=BOGUSLEVEL"
  )
  assert result.ret != pytest.ExitCode.OK
  text = (project.path / "out" / "assets" / "style.css").read_text("utf-8")
  assert countNeedles(text) == 0 and "[HOME]" in text


@pytest.mark.parametrize("absence", [(), ("--noconftest",)], ids=["conftest", "noconftest"])
def test_overwrittenReportIsScrubbed(project, absence):
  """기존 파일을 덮어쓴 리포트와 같은 경로의 반복 실행은 치환한다."""
  write(project, PASSING)
  (project.path / "out").mkdir()
  for name in ("report.html", "junit.xml"):
    writeOld(project.path / "out" / name, "old " + HOME)
  for _ in range(2):
    run(project, *absence, *OUTPUTS, "--self-contained-html").assert_outcomes(passed=1)
    assertClean(project.path / "out")


# conftest.py를 읽지 않는 실행: 차단 장치(network_guard)가 치환을 연결한다.

WITHOUT_CONFTEST = {
  "noconftest": ("--noconftest",),
  "confcutdirApi": ("--confcutdir=tests/api",),
  "confcutdirTests": ("--confcutdir=tests", "--rootdir=tests"),
}


@pytest.mark.parametrize(
  "options",
  [(*OUTPUTS, "--self-contained-html"), OUTPUTS, (*OUTPUTS, "-o", "generate_report_on_test=1")],
  ids=["selfContained", "assets", "onTest"],
)
@pytest.mark.parametrize("absence", WITHOUT_CONFTEST)
def test_reportsWithoutConftestAreScrubbed(project, absence, options):
  write(project, PROBE)
  result = run(project, *WITHOUT_CONFTEST[absence], *options, "tests/api")
  result.assert_outcomes(failed=2, skipped=1)
  # --rootdir=tests인 실행도 상대 경로 리포트는 작업 디렉터리 기준이다.
  assertClean(project.path / "out")


@pytest.mark.parametrize("source", ["environment", "ini"])
def test_reportSettingsWithoutConftestAreScrubbed(project, monkeypatch, source):
  write(project, PROBE)
  options = " ".join(OUTPUTS)
  if source == "environment":
    monkeypatch.setenv("PYTEST_ADDOPTS", options)
    run(project, "--noconftest")
  else:
    addopts = f"addopts=--import-mode=importlib -p network_guard {options}"
    run(project, "--noconftest", "-o", addopts)
  assertClean(project.path / "out")


@pytest.mark.parametrize("failure", ["scrubError", "remaining", "verifyError"])
def test_failedScrubWithoutConftestRemovesReports(project, monkeypatch, failure):
  name, replacement = FAILURES[failure]
  monkeypatch.setattr(privacy.IdentityScrubber, name, replacement)
  write(project, PASSING)
  result = run(project, "--noconftest", *OUTPUTS, "--self-contained-html")
  assert result.ret == pytest.ExitCode.TESTS_FAILED
  assert reportFiles(project.path / "out") == []


def test_identityLookupFailureRefusesReportWithoutConftest(project, monkeypatch):
  monkeypatch.setattr(privacy, "collectIdentity", raiseError(privacy.ReportPrivacyError("불가")))
  write(project, PASSING)
  result = run(project, "--noconftest", *OUTPUTS)
  assert result.ret == pytest.ExitCode.USAGE_ERROR
  assert not (project.path / "out" / "report.html").exists()
  assert not (project.path / "out" / "junit.xml").exists()


@pytest.mark.parametrize("absence", [(), ("--noconftest",)], ids=["conftest", "noconftest"])
def test_blockedPrivacyPluginIsRefused(project, absence):
  write(project, PASSING)
  result = run(project, *absence, "-p", "no:reportPrivacy", *OUTPUTS)
  assert result.ret == pytest.ExitCode.USAGE_ERROR
  assert not (project.path / "out" / "report.html").exists()
  assert not (project.path / "out" / "junit.xml").exists()


def test_realIdentityIsNotLeftWithoutConftest(nestedProject):
  nestedProject.makeini((AUTOMATION_DIR / "pytest.ini").read_text(encoding="utf-8"))
  write(
    nestedProject,
    "import sys\n\ndef test_real(tmp_path):\n  print(sys.executable, tmp_path)\n  assert 0\n",
  )
  scrubber = privacy.IdentityScrubber(privacy.collectIdentity())
  run(nestedProject, "--noconftest", *OUTPUTS, "--self-contained-html")
  files = reportFiles(nestedProject.path / "out")
  assert len(files) == 2
  remaining = [scrubber.countRemaining(path.read_text("utf-8")) for path in files]
  assert sum(remaining) == 0


def test_undeletableReportIsEmptied(tmp_path, monkeypatch):
  path = tmp_path / "junit.xml"
  path.write_text(HOME, "utf-8")
  monkeypatch.setattr(privacy.Path, "unlink", raiseError(PermissionError()))
  privacy.removeReports([path])
  assert path.read_bytes() == b""


# 실패 처리 중의 오류는 다른 리포트의 삭제를 건너뛰게 하지 않는다.


def makeAssetRun(directory: Path, selfContained: bool = False):
  """쓰기 전 상태를 기록한 뒤 HTML, JUnit, asset을 쓴 plugin과 파일들."""

  class Option:
    self_contained_html = selfContained

  class Config:
    option = Option()

  assets = directory / "assets"
  assets.mkdir(exist_ok=True)
  writeOld(assets / "kept.txt", HOME)
  reports = [
    (directory / "report.html", privacy.HTML_KIND), (directory / "junit.xml", privacy.XML_KIND),
  ]
  # 먼저 만들어 둔 파일은 쓰기 전 상태에 포함된다.
  plugin = privacy.ReportPrivacyPlugin(
    Config(), IDENTITY, reports, privacy.takeSnapshot(reports)
  )
  (directory / "report.html").write_text(f"<p>{HOME}</p>", "utf-8")
  (directory / "junit.xml").write_text(RAW_XML, "utf-8")
  (assets / "new.txt").write_text(HOME, "utf-8")
  return plugin, [path for path, _ in reports], assets


@pytest.fixture
def restoreModes():
  """권한을 바꾼 디렉터리를 정리할 수 있게 되돌린다."""
  changed: list[Path] = []

  def change(path: Path, mode: int) -> None:
    changed.append(path)
    path.chmod(mode)

  yield change
  for path in reversed(changed):
    path.chmod(0o755)


@pytest.mark.parametrize("mode", [0o000, 0o600, 0o300], ids=["noAccess", "noSearch", "noList"])
def test_unreadableAssetDirectoryStillRemovesReports(tmp_path, restoreModes, synthetic, mode):
  plugin, reports, assets = makeAssetRun(tmp_path)
  restoreModes(assets, mode)
  with pytest.raises(pytest.UsageError):
    plugin.cleanup()
  assert [path for path in reports if path.exists()] == []
  assets.chmod(0o755)
  # 바꾸지 않은 기존 파일은 남는다. 접근할 수 없던 새 파일은 남을 수 있다(한계).
  if mode == 0o300:
    assert (assets / "kept.txt").read_text("utf-8") == HOME


LISTING_ERRORS = {
  "vanished": FileNotFoundError(),
  "denied": PermissionError(),
  "unexpected": RuntimeError(),
}


@pytest.mark.parametrize("error", LISTING_ERRORS)
def test_listingFailureRemovesWrittenFiles(tmp_path, monkeypatch, synthetic, error):
  writeOld(tmp_path / "report.html", "old")
  (tmp_path / "assets").mkdir()
  writeOld(tmp_path / "assets" / "style.css", "old")
  plugin, reports, assets = makeAssetRun(tmp_path)
  (assets / "style.css").write_text(HOME, "utf-8")
  monkeypatch.setattr(privacy, "listFiles", raiseError(LISTING_ERRORS[error]))
  assert plugin.finalize() is False
  assert [path for path in [*reports, assets / "style.css"] if path.exists()] == []
  # 목록을 읽지 못해도 이름을 아는 기존 파일은 상태를 확인해 보존한다.
  assert (assets / "kept.txt").read_text("utf-8") == HOME


def test_partiallyListedAssetsAreRemoved(tmp_path, monkeypatch, synthetic):
  plugin, reports, assets = makeAssetRun(tmp_path)

  def listPartly(directory):
    yield assets / "new.txt"
    raise FileNotFoundError()

  monkeypatch.setattr(privacy, "listFiles", listPartly)
  assert plugin.finalize() is False
  assert [path for path in [*reports, assets / "new.txt"] if path.exists()] == []


def test_directoryRemovedAfterCheckFailsRun(tmp_path, monkeypatch, synthetic):
  """디렉터리 확인 직후에 사라지는 경우."""
  plugin, reports, _ = makeAssetRun(tmp_path)
  monkeypatch.setattr(privacy.Path, "iterdir", raiseError(FileNotFoundError()))
  assert plugin.finalize() is False
  assert [path for path in reports if path.exists()] == []


def test_unverifiableEntryIsRemoved(tmp_path, monkeypatch, synthetic):
  plugin, reports, assets = makeAssetRun(tmp_path)
  original = privacy.Path.is_file

  def isFile(path):
    if path.name == "new.txt":
      raise PermissionError()
    return original(path)

  monkeypatch.setattr(privacy.Path, "is_file", isFile)
  assert plugin.finalize() is False
  assert [path for path in [*reports, assets / "new.txt"] if path.exists()] == []


@pytest.mark.parametrize("error", [OSError(), RuntimeError()], ids=repr)
def test_unverifiableStateIsTreatedAsWritten(tmp_path, monkeypatch, synthetic, error):
  """상태를 확인할 수 없는 파일은 이 실행이 쓴 파일로 보고 치환한다."""
  plugin, reports, assets = makeAssetRun(tmp_path)
  monkeypatch.setattr(privacy, "readState", raiseError(error))
  assert plugin.finalize() is True
  for path in [*reports, assets / "new.txt", assets / "kept.txt"]:
    assert countNeedles(path.read_text("utf-8")) == 0


@pytest.mark.parametrize("function", ["collectIdentity", "sanitizeReport"])
@pytest.mark.parametrize("error", [OSError(), RuntimeError(), UnicodeError()], ids=repr)
def test_failureInAnyStepRemovesReports(tmp_path, monkeypatch, synthetic, function, error):
  plugin, reports, assets = makeAssetRun(tmp_path)
  monkeypatch.setattr(privacy, function, raiseError(error))
  assert plugin.finalize() is False
  assert [path for path in [*reports, assets / "new.txt"] if path.exists()] == []


@pytest.mark.parametrize(
  ("owner", "name"),
  [("Path", "is_file"), ("Path", "unlink"), ("os.path", "realpath")],
  ids=["isFile", "unlink", "realpath"],
)
@pytest.mark.parametrize("error", [PermissionError(), RuntimeError()], ids=repr)
def test_removalFailureDoesNotSkipOtherReports(tmp_path, monkeypatch, owner, name, error):
  paths = [tmp_path / f"{index}.xml" for index in range(3)]
  for path in paths:
    path.write_text(HOME, "utf-8")
  target = privacy.Path if owner == "Path" else privacy.os.path
  original = getattr(target, name)

  def failForFirst(path, *args, **kwargs):
    if str(path).endswith("0.xml"):
      raise error
    return original(path, *args, **kwargs)

  with monkeypatch.context() as patch:
    patch.setattr(target, name, failForFirst)
    privacy.removeReports(paths)
  assert [path for path in paths[1:] if path.exists()] == []
  # 첫 항목도 삭제하거나 내용을 비운다.
  assert not paths[0].exists() or paths[0].read_bytes() == b""


def test_interruptDuringRemovalRemovesOthersFirst(tmp_path, monkeypatch):
  paths = [tmp_path / f"{index}.xml" for index in range(3)]
  for path in paths:
    path.write_text(HOME, "utf-8")
  original = privacy.Path.unlink

  def interruptFirst(path):
    if path.name == "0.xml":
      raise KeyboardInterrupt
    original(path)

  monkeypatch.setattr(privacy.Path, "unlink", interruptFirst)
  with pytest.raises(KeyboardInterrupt):
    privacy.removeReports(paths)
  assert [path for path in paths[1:] if path.exists()] == []


def test_failureLogDoesNotSkipRemoval(tmp_path, monkeypatch):
  """실패 기록이 실패해도 삭제는 이미 끝나 있다."""
  paths = [tmp_path / f"{index}.xml" for index in range(2)]
  for path in paths:
    path.write_text(HOME, "utf-8")
  original = privacy.Path.unlink

  def denyFirst(path):
    if path.name == "0.xml":
      raise PermissionError()
    original(path)

  monkeypatch.setattr(privacy.Path, "unlink", denyFirst)
  monkeypatch.setattr(privacy.LOGGER, "critical", raiseError(ValueError()))
  with pytest.raises(ValueError):
    privacy.removeReports(paths)
  assert paths[0].read_bytes() == b"" and not paths[1].exists()


@pytest.mark.parametrize("absence", [(), ("--noconftest",)], ids=["conftest", "noconftest"])
@pytest.mark.parametrize("mode", [0o000, 0o300], ids=["noAccess", "noList"])
def test_assetDirectoryLockedDuringRunRemovesReports(project, restoreModes, absence, mode):
  write(
    project,
    f"""
import os


def test_lock():
  \"\"\"TC-API-901\"\"\"
  print("{HOME}")
  os.chmod("out/assets", {mode})
""",
  )
  (project.path / "out").mkdir()
  restoreModes(project.path / "out", 0o755)
  try:
    result = run(project, *absence, *OUTPUTS)
  finally:
    (project.path / "out" / "assets").chmod(0o755)
  assert result.ret != pytest.ExitCode.OK
  assert not (project.path / "out" / "report.html").exists()
  assert not (project.path / "out" / "junit.xml").exists()


class ExitSuccessfully:
  """리포트를 쓴 뒤의 sessionfinish에서 성공 종료 코드로 중단한다."""

  @pytest.hookimpl(wrapper=True)
  def pytest_sessionfinish(self):
    yield
    raise pytest.exit.Exception("stop", returncode=0)


def test_successfulExitDoesNotHideFailedScrub(project, monkeypatch):
  monkeypatch.setattr(privacy.IdentityScrubber, "scrub", raiseError(OSError()))
  write(project, PASSING)
  result = project.runpytest_inprocess(
    "-p", "no:cacheprovider", *OUTPUTS, "--self-contained-html", plugins=[ExitSuccessfully()]
  )
  assert result.ret == pytest.ExitCode.TESTS_FAILED
  assert reportFiles(project.path / "out") == []


# 같은 이름의 다른 plugin

CONFIGURATIONS = {"conftest": (), **WITHOUT_CONFTEST}


@pytest.mark.parametrize("source", ["commandLine", "environment", "ini"])
@pytest.mark.parametrize("configuration", CONFIGURATIONS)
def test_impostorPrivacyPluginIsRefused(project, monkeypatch, configuration, source):
  write(project, PASSING)
  (project.path / "reportPrivacy.py").write_text("", "utf-8")
  project.syspathinsert()
  options = list(CONFIGURATIONS[configuration])
  if source == "commandLine":
    options.extend(("-p", "reportPrivacy"))
  elif source == "environment":
    monkeypatch.setenv("PYTEST_ADDOPTS", "-p reportPrivacy")
  else:
    options.extend(("-o", "addopts=--import-mode=importlib -p network_guard -p reportPrivacy"))
  result = run(project, *options, *OUTPUTS, "--self-contained-html", "tests/api")
  assert result.ret == pytest.ExitCode.USAGE_ERROR
  assert "이름을 사용해" in result.stderr.str() + result.stdout.str()
  assert not (project.path / "out" / "report.html").exists()
  assert not (project.path / "out" / "junit.xml").exists()


def test_impostorPluginWithoutReportIsAllowed(project):
  write(project, PASSING)
  (project.path / "reportPrivacy.py").write_text("", "utf-8")
  project.syspathinsert()
  run(project, "-p", "reportPrivacy").assert_outcomes(passed=1)


# 실행 환경의 실제 값


def test_realIdentityIsNotLeftInReports(nestedProject):
  """실행 시점에 조회한 값이 남지 않는지 확인한다. 실패 출력에는 건수만 남긴다."""
  nestedProject.makeini((AUTOMATION_DIR / "pytest.ini").read_text(encoding="utf-8"))
  write(
    nestedProject,
    """
import getpass
import os
import platform
import sys


def test_real(record_property, tmp_path):
  \"\"\"TC-API-901\"\"\"
  home = os.path.dirname(os.path.dirname(sys.prefix))
  values = f"{home} {tmp_path} {platform.node()} USER={getpass.getuser()} {sys.executable}"
  print(values)
  record_property("where", values)
  assert values == ""
""",
  )
  identity = privacy.collectIdentity()
  run(nestedProject, *OUTPUTS, "--self-contained-html", "-o", "junit_logging=all")
  files = reportFiles(nestedProject.path / "out")
  assert len(files) == 2
  scrubber = privacy.IdentityScrubber(identity)
  texts = [path.read_text("utf-8") for path in files]
  values = [
    *identity.homes,
    *identity.hosts,
    *(name for name in identity.accounts if len(name) >= privacy.DISTINCT_LENGTH
      and name.lower() not in privacy.GENERIC_NAMES),
  ]
  counts = [
    sum(len(re.findall(re.escape(value) + r"(?![A-Za-z0-9_])", expand(text))) for text in texts)
    for value in values
    if value.lower() not in privacy.GENERIC_NAMES
  ]
  remaining = [scrubber.countRemaining(text) for text in texts]
  assert (sum(counts), sum(remaining)) == (0, 0)
