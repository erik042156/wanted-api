"""pytest 실패 출력과 리포트의 민감정보 노출 검증(AUTOMATION_GUIDE 13, 14.1절).

실제 conftest.py를 쓰는 임시 프로젝트에서 시험 테스트를 같은 프로세스로 실행하고, 터미널 출력과
생성된 모든 파일(HTML, JUnit XML, asset)을 원문과 복원한 형태(HTML escape, data-jsonblob의 JSON,
base64, URL 인코딩)에서 검색한다. 비밀값의 연속 8자 이상이 보이면 노출로 본다.

모든 비밀값은 실행 시점에 만드는 가짜 값이며 시험 소스에는 값이 나타나지 않는다.

검증은 두 묶음이다.
- 가려지는 형식: 이름이나 형식으로 알아볼 수 있는 값. 노출이 없어야 한다.
- 기존에 확인한 노출 사례 22건의 재검증: 해결(노출 0건), 실행 거부로 차단, 잔여 위험(단서가 없는
  미등록 값. 노출된다는 사실을 그대로 확인한다)으로 나눈다. 잔여 위험 검증의 통과는 안전하다는 뜻이
  아니다.
"""

import base64
import hashlib
import html
import json
import re
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote

import pytest

from support.secret_registry import SECRETS

# 이 파일 전체가 민감정보 노출 검증 대상이다(AUTOMATION_GUIDE 20.4절).
pytestmark = pytest.mark.exposure

WINDOW = 8
AUTOMATION_DIR = Path(__file__).resolve().parents[2]


def makeSecret(label: str) -> str:
  return hashlib.sha256(f"probe-{label}".encode()).hexdigest()[:32]


PROBE_HEADER = """
import base64
import hashlib
import json
import logging
import reprlib
import sys
import unittest
import warnings
from unittest import mock

import pytest
import pytest_html
import requests
from requests.structures import CaseInsensitiveDict

from support.result_recorder import Cause

LOGGER = logging.getLogger("probe")


def fake(label):
  return hashlib.sha256(f"probe-{label}".encode()).hexdigest()[:32]
"""


# 검색


def walkStrings(value):
  if isinstance(value, str):
    yield value
  elif isinstance(value, dict):
    for key, item in value.items():
      yield from walkStrings(key)
      yield from walkStrings(item)
  elif isinstance(value, list):
    for item in value:
      yield from walkStrings(item)


def decodeBase64(text: str):
  for token in re.findall(r"[A-Za-z0-9+/]{12,}={0,2}", text):
    try:
      yield base64.b64decode(token + "=" * (-len(token) % 4), validate=True).decode(
        "utf-8", errors="replace"
      )
    except ValueError:
      continue


def expandText(text: str) -> list[str]:
  """원문과, 인코딩돼 들어간 내용을 복원한 문자열 목록."""
  found = [text]
  for blob in re.findall(r'data-jsonblob="([^"]*)"', text):
    found.extend(walkStrings(json.loads(html.unescape(blob))))
  expanded = []
  for item in found:
    unescaped = html.unescape(html.unescape(item))
    expanded.extend((item, unescaped, unquote(unescaped)))
    expanded.extend(decodeBase64(unescaped))
  return expanded


def isExposed(texts: list[str], secret: str) -> bool:
  pieces = [secret[index : index + WINDOW] for index in range(len(secret) - WINDOW + 1)]
  # 비밀값에는 줄바꿈이 없으므로 이어 붙여 검색해도 결과가 같다.
  joined = "\n".join(texts)
  return any(piece in joined for piece in pieces)


class RunOutput:
  def __init__(self, result: pytest.RunResult, root: Path) -> None:
    self.result = result
    self.sources = {"terminal": expandText(result.stdout.str() + "\n" + result.stderr.str())}
    for path in sorted((root / "out").rglob("*")):
      if path.is_file():
        name = path.relative_to(root / "out").as_posix()
        self.sources[name] = expandText(path.read_text(encoding="utf-8", errors="replace"))

  def findExposures(self, labels) -> list[tuple[str, str]]:
    return [
      (label, name)
      for label in labels
      for name, texts in self.sources.items()
      if isExposed(texts, makeSecret(label))
    ]


@pytest.fixture(autouse=True)
def isolatedSecrets():
  """설정 단계에서 끝난 중첩 실행의 등록도 다른 테스트에 남지 않게 한다."""
  snapshot = SECRETS.snapshot()
  yield
  SECRETS.restore(snapshot)


@pytest.fixture(autouse=True)
def realIni(nestedProject):
  """리포트 출력에 영향을 주는 실제 pytest.ini를 임시 프로젝트에도 적용한다."""
  nestedProject.makeini((AUTOMATION_DIR / "pytest.ini").read_text(encoding="utf-8"))


def runProbe(
  project: pytest.Pytester, body: str, *options: str, selfContained: bool = True
) -> RunOutput:
  (project.path / "tests" / "api" / "test_probe.py").write_text(
    PROBE_HEADER + body, encoding="utf-8"
  )
  arguments = ["-p", "no:cacheprovider", "--html=out/report.html", "--junitxml=out/junit.xml"]
  if selfContained:
    arguments.append("--self-contained-html")
  result = project.runpytest_inprocess(*arguments, "-o", "junit_logging=all", *options)
  return RunOutput(result, project.path)


# 검색 방법 자체의 확인


@pytest.mark.parametrize(
  "encode",
  [
    lambda s: s,
    lambda s: s[3:12],
    lambda s: html.escape(json.dumps({"log": s})),
    lambda s: f'<div data-jsonblob="{html.escape(json.dumps({"log": html.escape(s)}))}"></div>',
    lambda s: "data:text/plain;base64," + base64.b64encode(f"x={s}".encode()).decode(),
    lambda s: "".join(f"%{ord(c):02x}" for c in s),
  ],
)
def test_searchFindsEncodedSecret(encode):
  secret = makeSecret("control")
  assert isExposed(expandText(encode(secret)), secret)
  assert not isExposed(expandText(encode(secret)), makeSecret("other"))


# 가려지는 형식

MASKED_PROBE = """
def test_assertDict():
  \"\"\"TC-API-901\"\"\"
  assert {"Authorization": fake("assertDict")} == {}


def test_assertMessage():
  \"\"\"TC-API-902\"\"\"
  assert False, f"token={fake('assertMessage')}"


def test_exception():
  \"\"\"TC-API-903\"\"\"
  raise ValueError(f"password={fake('exception')}")


def test_chainedException():
  \"\"\"TC-API-904\"\"\"
  try:
    raise KeyError(f"api_key={fake('chainCause')}")
  except KeyError as error:
    raise RuntimeError(f"secret: {fake('chainOuter')}") from error


@pytest.fixture
def brokenSetup():
  raise RuntimeError(f"Cookie: session={fake('setupError')}")


def test_setupError(brokenSetup):
  \"\"\"TC-API-905\"\"\"


@pytest.fixture
def brokenTeardown():
  yield
  print(f"token={fake('teardownOutput')}")
  raise RuntimeError(f"Set-Cookie: sid={fake('teardownError')}")


def test_teardownError(brokenTeardown):
  \"\"\"TC-API-906\"\"\"


def test_capturedOutput():
  \"\"\"TC-API-907\"\"\"
  print(f"token={fake('stdout')}")
  print(f"Authorization: Bearer {fake('stderr')}", file=sys.stderr)
  LOGGER.error("headers=%s", {"Cookie": fake("logDict")})
  LOGGER.error("password=%s", fake("logArgument"))
  assert False


def test_capturedOutputOfPass():
  \"\"\"TC-API-908\"\"\"
  print(f"token={fake('passOutput')}")
  LOGGER.warning("token=%s", fake("passLog"))


def test_blockedReason(resultRecorder):
  \"\"\"TC-API-909\"\"\"
  resultRecorder.blocked(f"token={fake('blockedReason')}", Cause.UNKNOWN)


def test_notApplicableReason(resultRecorder):
  \"\"\"TC-API-910\"\"\"
  resultRecorder.unverified(
    f"token={fake('unverifiedItem')}", f"password={fake('unverifiedReason')}"
  )
  resultRecorder.notApplicable(f"secret={fake('notApplicableReason')}")


def test_properties(record_property, record_testsuite_property):
  \"\"\"TC-API-911\"\"\"
  record_property("authToken", fake("propertyByName"))
  record_property("note", f"api_key={fake('propertyValue')}")
  record_property("detail", {"password": fake("propertyDict")})
  record_property("reason", f"token={fake('reservedProperty')}")
  record_testsuite_property("token", fake("suitePropertyByName"))
  record_testsuite_property("note", f"secret={fake('suitePropertyValue')}")


@pytest.mark.xfail(reason="token=" + fake("xfailReason"))
def test_expectedFailure():
  \"\"\"TC-API-912\"\"\"
  assert False, f"token={fake('xfailBody')}"


def test_plainSkip():
  \"\"\"TC-API-913\"\"\"
  pytest.skip(f"token={fake('plainSkip')}")


def test_pytestFail():
  \"\"\"TC-API-914\"\"\"
  pytest.fail(f"Authorization: {fake('pytestFail')}", pytrace=False)


@pytest.fixture
def authToken():
  return fake("namedArgument")


@pytest.fixture
def opaqueValue():
  return fake("unnamedArgument")


def test_argumentValues(authToken, opaqueValue):
  \"\"\"TC-API-915\"\"\"
  localValue = fake("localValue")
  raise RuntimeError("의도한 실패")


def test_jsonMessage():
  \"\"\"TC-API-916\"\"\"
  assert False, json.dumps({"token": fake("jsonMessage")})


def test_urlMessage():
  \"\"\"TC-API-917\"\"\"
  raise ValueError(
    f"https://user:{fake('urlUser')}@host.invalid/p?access_token={fake('urlQuery')}"
  )


def test_warning():
  \"\"\"TC-API-918\"\"\"
  warnings.warn(f"token={fake('warningMessage')}")


def test_longAssertion():
  \"\"\"TC-API-919\"\"\"
  assert {"a": "y" * 300, "Authorization": fake("longAssertion"), "z": "w" * 300} == {}


def test_longMessage():
  \"\"\"TC-API-920\"\"\"
  parts = [" token=" + fake("longMessage") + " " + "q" * size for size in (0, 1960, 3960)]
  assert False, "p" * 1980 + "".join(parts)


def test_exceptionGroup():
  \"\"\"TC-API-921\"\"\"
  raise ExceptionGroup("묶음", [ValueError(f"token={fake('exceptionGroup')}")])


def test_extras(extras):
  \"\"\"TC-API-922\"\"\"
  extras.append(pytest_html.extras.text(f"token={fake('extraText')}", name="text"))
  extras.append(pytest_html.extras.json({"token": fake("extraJson")}))
  extras.append(pytest_html.extras.html(f"<p>token={fake('extraHtml')}</p>"))
  extras.append(pytest_html.extras.url(f"https://host.invalid/?token={fake('extraUrl')}"))


def test_dictAndStringDifference():
  \"\"\"TC-API-923\"\"\"
  assert {"data": {"token": fake("nestedDict"), "x": "y" * 200}} == {"data": {}}


def test_stringDifference():
  \"\"\"TC-API-924\"\"\"
  assert f"token={fake('stringDifference')}" == "token=other"


def test_requestObjects():
  \"\"\"TC-API-925\"\"\"
  jar = requests.cookies.RequestsCookieJar()
  jar.set("sess", fake("cookieJar"))
  prepared = requests.Request(
    "GET", "https://host.invalid", headers={"Authorization": fake("preparedHeader")}
  ).prepare()
  headers = CaseInsensitiveDict({"Set-Cookie": "a=" + fake("caseInsensitiveHeader")})
  assert (jar, prepared.headers, headers) == ()


def test_raisesMatch():
  \"\"\"TC-API-926\"\"\"
  with pytest.raises(ValueError, match="x"):
    raise ValueError(f"token={fake('raisesMatch')}")


def test_mockCallDifference():
  \"\"\"TC-API-927\"\"\"
  sender = mock.Mock()
  sender(headers={"Authorization": fake("mockCall")})
  sender.assert_called_once_with(headers={})


def test_otherShortening():
  \"\"\"TC-API-928\"\"\"
  value = {"Authorization": fake("unittestEqual"), "a": "y" * 200}
  try:
    unittest.TestCase().assertEqual(value, {})
  except AssertionError:
    raise ValueError(reprlib.repr({"Authorization": fake("reprlib")}))
"""

MASKED_LABELS = (
  "assertDict", "assertMessage", "exception", "chainCause", "chainOuter", "setupError",
  "teardownOutput", "teardownError", "stdout", "stderr", "logDict", "logArgument", "passOutput",
  "passLog", "blockedReason", "unverifiedItem", "unverifiedReason", "notApplicableReason",
  "propertyByName", "propertyValue", "propertyDict", "reservedProperty", "suitePropertyByName",
  "suitePropertyValue", "xfailReason", "xfailBody", "plainSkip", "pytestFail", "namedArgument",
  "unnamedArgument", "localValue", "jsonMessage", "urlUser", "urlQuery", "warningMessage",
  "longAssertion", "longMessage", "exceptionGroup", "extraText", "extraJson", "extraHtml",
  "extraUrl", "nestedDict", "stringDifference", "cookieJar", "preparedHeader",
  "caseInsensitiveHeader", "raisesMatch", "mockCall", "unittestEqual", "reprlib",
)


@pytest.mark.parametrize(
  "options",
  [
    (),
    ("-vv", "-rA"),
    ("--tb=short", "-rA"),
    ("--tb=long", "-rA"),
    ("--tb=line", "-rA"),
    ("--tb=native", "-rA"),
    ("--tb=no", "-rA"),
    ("--full-trace",),
  ],
  ids=lambda options: " ".join(options) or "default",
)
def test_recognizableSecretsAreNotExposed(nestedProject, options):
  output = runProbe(nestedProject, MASKED_PROBE, *options)
  output.result.assert_outcomes(
    passed=5, failed=18, errors=2, skipped=3, xfailed=1, warnings=None
  )
  assert {"terminal", "report.html", "junit.xml"} <= set(output.sources)
  assert output.findExposures(MASKED_LABELS) == []
  # 검색 대상이 비어 있어 통과한 것이 아닌지 확인한다.
  for name in ("report.html", "junit.xml"):
    assert any("[MASKED]" in text for text in output.sources[name])
    assert any("TC-API-928" in text for text in output.sources[name])


@pytest.mark.parametrize(
  "options",
  [("--log-cli-level=DEBUG",), ("--log-cli-level=WARNING",), ("-o", "log_cli=true")],
  ids=" ".join,
)
def test_liveLoggingIsRefusedBeforeAnyOutput(nestedProject, options):
  """live logging은 리포트 마스킹을 거치지 않으므로 테스트를 실행하기 전에 거부한다."""
  (nestedProject.path / "tests" / "api" / "test_probe.py").write_text(
    PROBE_HEADER + MASKED_PROBE, encoding="utf-8"
  )
  result = nestedProject.runpytest_inprocess(
    "-p", "no:cacheprovider", "--html=out/report.html", "--junitxml=out/junit.xml", *options
  )
  assert result.ret == pytest.ExitCode.USAGE_ERROR
  output = RunOutput(result, nestedProject.path)
  assert "live logging" in result.stdout.str() + result.stderr.str()
  assert not (nestedProject.path / "out").exists()
  assert output.findExposures(MASKED_LABELS) == []


def test_separateAssetFilesAreMasked(nestedProject):
  output = runProbe(nestedProject, MASKED_PROBE, selfContained=False)
  assert any(name.startswith("assets/") for name in output.sources)
  assert output.findExposures(MASKED_LABELS) == []


def test_environmentInformationIsMasked(nestedProject, monkeypatch):
  monkeypatch.setenv("BUILD_URL", f"https://ci.invalid/1?token={makeSecret('ciVariable')}")
  output = runProbe(
    nestedProject,
    'def test_ok():\n  """TC-API-901"""\n',
    "-v",
    "--metadata", "token", makeSecret("metadataByName"),
    "--metadata", "note", f"password={makeSecret('metadataValue')}",
  )
  output.result.assert_outcomes(passed=1)
  assert any("BUILD_URL" in text for text in output.sources["report.html"])
  assert any("BUILD_URL" in text for text in output.sources["terminal"])
  assert output.findExposures(("ciVariable", "metadataByName", "metadataValue")) == []


@pytest.mark.parametrize(
  "source",
  [
    'raise RuntimeError(f"token={fake(\'collection\')}")\n',
    'pytest.skip(f"token={fake(\'collection\')}", allow_module_level=True)\n',
    'warnings.warn(f"token={fake(\'collection\')}")\n',
  ],
  ids=["error", "skip", "warning"],
)
def test_collectionOutputIsMasked(nestedProject, source):
  output = runProbe(nestedProject, "\n" + source, "-rA")
  assert output.findExposures(("collection",)) == []
  assert any("[MASKED]" in text for text in output.sources["terminal"])


def test_maskingFailureDoesNotPrintOriginal(nestedProject, monkeypatch):
  import support.report_masking

  def broken(*args, **kwargs):
    raise RuntimeError("시험용 마스킹 실패")

  monkeypatch.setattr(support.report_masking, "maskText", broken)
  monkeypatch.setattr(support.report_masking, "maskData", broken)
  output = runProbe(
    nestedProject,
    'def test_fail(record_property):\n  """TC-API-901"""\n'
    '  record_property("note", fake("onFailureProperty"))\n'
    '  print(fake("onFailureOutput"))\n'
    '  raise ValueError(fake("onFailureMessage"))\n',
  )
  output.result.assert_outcomes(failed=1)
  labels = ("onFailureProperty", "onFailureOutput", "onFailureMessage")
  assert output.findExposures(labels) == []


def test_showlocalsIsRejected(nestedProject):
  for option in ("--showlocals", "-l"):
    result = nestedProject.runpytest_inprocess(option)
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines(["*--showlocals*사용할 수 없습니다*"])


# 기존에 확인한 노출 사례 22건의 재검증

ALL_OUTPUTS = ("terminal", "report.html", "junit.xml")


def probeTest(body: str, arguments: str = "") -> str:
  lines = "".join(f"  {line}\n" for line in body.split("\n"))
  return f'\ndef test_probe({arguments}):\n  """TC-API-901"""\n{lines}'


def failing(statement: str) -> tuple:
  """한 문장의 실패가 모든 출력에 남는 경우."""
  return (probeTest(statement), (), ALL_OUTPUTS, "")


# label: (시험 테스트, 추가 실행 옵션, 보완 전에 비밀값이 남았던 출력, tests/api/conftest.py 내용)
KNOWN_CASES = {
  # 이름이나 형식의 단서가 없는 값
  "unnamedAssertion": failing('assert fake("unnamedAssertion") == ""'),
  "unnamedException": failing('raise ValueError(fake("unnamedException"))'),
  "unnamedOutput": failing('print(fake("unnamedOutput"))\nassert False'),
  "unnamedMembership": failing(
    'assert fake("unnamedMembership") not in [fake("unnamedMembership")]'
  ),
  "unnamedReason": (
    probeTest(
      'resultRecorder.blocked(fake("unnamedReason"), Cause.UNKNOWN)', "resultRecorder"
    ),
    ("-rs",), ALL_OUTPUTS, "",
  ),
  "unnamedProperty": (
    probeTest('record_property("note", fake("unnamedProperty"))', "record_property"),
    (), ("junit.xml",), "",
  ),
  # 항목 이름이 있어도 알아보지 못하는 형식
  "introspectionOfNamedValue": failing(
    'class Holder:\n  token = fake("introspectionOfNamedValue")\n'
    'holder = Holder()\nassert holder.token == ""'
  ),
  "pairInDifference": failing('assert ["Authorization", fake("pairInDifference")] == []'),
  "nameValueStructure": failing(
    'assert [{"name": "Cookie", "value": fake("nameValueStructure")}] == []'
  ),
  "bytesName": failing('assert {b"Authorization": fake("bytesName").encode()} == {}'),
  "unlistedHeaderName": failing('assert {"X-Auth": fake("unlistedHeaderName")} == {}'),
  "nameOnOtherLine": failing('raise ValueError("token:\\n" + fake("nameOnOtherLine"))'),
  "nestedEscapedJson": failing(
    'inner = json.dumps({"token": fake("nestedEscapedJson")})\n'
    'raise ValueError(json.dumps({"body": inner}))'
  ),
  "encodedPair": failing(
    'pair = f"token={fake(\'encodedPair\')}"\n'
    "raise ValueError(base64.b64encode(pair.encode()).decode())"
  ),
  # 리포트 객체를 거치지 않거나 마스킹할 수 없는 경로
  "parameterId": (
    '\n@pytest.mark.parametrize("value", [fake("parameterId")])\n'
    'def test_probe(value):\n  """TC-API-901"""\n',
    ("-v",), ALL_OUTPUTS, "",
  ),
  "captureDisabledByOption": (
    probeTest('print(f"token={fake(\'captureDisabledByOption\')}")'),
    ("-s",), ("terminal",), "",
  ),
  "captureDisabledByFixture": (
    probeTest(
      'with capsys.disabled():\n  print(f"token={fake(\'captureDisabledByFixture\')}")', "capsys"
    ),
    (), ("terminal",), "",
  ),
  "exitReason": (
    probeTest('pytest.exit(f"token={fake(\'exitReason\')}")'), (), ("terminal",), "",
  ),
  "xmlAttribute": (
    probeTest(
      'record_xml_attribute("name", f"token={fake(\'xmlAttribute\')}")', "record_xml_attribute"
    ),
    (), ("junit.xml",), "",
  ),
  "internalError": (
    probeTest("pass"), (), ("terminal", "junit.xml"),
    'def pytest_runtest_logfinish():\n  raise RuntimeError(f"token={fake(\'internalError\')}")\n',
  ),
  "conftestImportError": (
    probeTest("pass"), (), ALL_OUTPUTS,
    'raise RuntimeError(f"token={fake(\'conftestImportError\')}")\n',
  ),
  # 설정을 바꾸면 보호가 해제되는 경우
  "verbosityOverride": (
    probeTest('assert {"Authorization": fake("verbosityOverride")} == {}'),
    ("-o", "verbosity_assertions=0"), ALL_OUTPUTS, "",
  ),
}


# 이름·형식의 단서가 없는 값. 등록하지 않으면 보완 전과 같은 출력에 남는다(잔여 위험).
RESIDUAL_WHEN_UNREGISTERED = (
  "unnamedAssertion", "unnamedException", "unnamedOutput", "unnamedMembership", "unnamedReason",
  "unnamedProperty",
  # 이름이 소스 표현에만 있고 출력의 Assertion 설명에는 값만 남는다.
  "introspectionOfNamedValue",
)
# 등록하지 않아도 해결: 정의된 패턴 보강과 출력 경로의 마스킹
RESOLVED_WITHOUT_REGISTRATION = (
  "pairInDifference", "nameValueStructure", "bytesName", "unlistedHeaderName", "nameOnOtherLine",
  "nestedEscapedJson", "encodedPair", "captureDisabledByFixture", "exitReason", "internalError",
  "conftestImportError", "verbosityOverride",
)
REFUSED = ("parameterId", "captureDisabledByOption", "xmlAttribute")


def runCase(project: pytest.Pytester, case: tuple, registeredLabel: str = "") -> RunOutput:
  """registeredLabel을 지정하면 그 가짜 값을 tests/api/conftest.py에서 먼저 등록한다."""
  body, options, _, conftestSource = case
  if registeredLabel:
    conftestSource = (
      "from support.secret_registry import registerSecret\n"
      f'registerSecret(fake("{registeredLabel}"))\n' + conftestSource
    )
  if conftestSource:
    (project.path / "tests" / "api" / "conftest.py").write_text(
      PROBE_HEADER + conftestSource, encoding="utf-8"
    )
  return runProbe(project, body, *options)


def assertHidden(output: RunOutput, label: str, maskedOutputs: tuple) -> None:
  assert output.findExposures((label,)) == []
  # 검색 대상이 비어 있어 통과한 것이 아닌지 확인한다.
  for name in maskedOutputs:
    assert any("[MASKED]" in text for text in output.sources[name]), name


def test_everyKnownCaseIsClassified():
  classified = (*RESIDUAL_WHEN_UNREGISTERED, *RESOLVED_WITHOUT_REGISTRATION, *REFUSED)
  assert len(KNOWN_CASES) == 22
  assert sorted(classified) == sorted(KNOWN_CASES)


@pytest.mark.parametrize("label", RESIDUAL_WHEN_UNREGISTERED)
def test_unregisteredValueWithoutClueRemains(nestedProject, label):
  """잔여 위험을 기록한다. 통과는 해당 출력에 비밀값이 남는다는 뜻이다."""
  case = KNOWN_CASES[label]
  output = runCase(nestedProject, case)
  assert {name for _, name in output.findExposures((label,))} == set(case[2])


@pytest.mark.parametrize("label", RESOLVED_WITHOUT_REGISTRATION)
def test_resolvedCaseIsNotExposed(nestedProject, label):
  case = KNOWN_CASES[label]
  assertHidden(runCase(nestedProject, case), label, case[2])


@pytest.mark.parametrize("label", [*RESIDUAL_WHEN_UNREGISTERED, *RESOLVED_WITHOUT_REGISTRATION])
def test_registeredValueIsNotExposed(nestedProject, label):
  case = KNOWN_CASES[label]
  assertHidden(runCase(nestedProject, case, label), label, case[2])


@pytest.mark.parametrize("isRegistered", [False, True], ids=["unregistered", "registered"])
@pytest.mark.parametrize("label", REFUSED)
def test_refusedCaseDoesNotRun(nestedProject, label, isRegistered):
  output = runCase(nestedProject, KNOWN_CASES[label], label if isRegistered else "")
  assert output.result.ret == pytest.ExitCode.USAGE_ERROR
  assert output.findExposures((label,)) == []
  terminal = output.result.stdout.str()
  assert "passed" not in terminal and "failed" not in terminal


# 리포트 객체를 거치지 않는 경로: 단서가 없는 값도 등록하면 가린다.

BARE_PATH_CASES = {
  "disabledCapsys": (
    probeTest('with capsys.disabled():\n  print(fake("disabledCapsys"))', "capsys"),
    (), ("terminal",), "",
  ),
  "disabledCapfd": (
    probeTest(
      'with capfd.disabled():\n  sys.stderr.write(fake("disabledCapfd"))\n'
      '  sys.stdout.buffer.write(fake("disabledCapfd").encode())', "capfd"
    ),
    (), ("terminal",), "",
  ),
  "exitInTest": (probeTest('pytest.exit(fake("exitInTest"))'), (), ("terminal",), ""),
  "exitWithFullTrace": (
    probeTest(
      'def leave(value):\n  pytest.exit(f"KeyboardInterrupt {value}")\n'
      'leave(fake("exitWithFullTrace"))'
    ),
    ("--full-trace",), ("terminal",), "",
  ),
  "exitInSessionStart": (
    probeTest("pass"), (), (),
    'def pytest_collection_modifyitems():\n  pytest.exit(fake("exitInSessionStart"))\n',
  ),
  "exitInSessionFinish": (
    probeTest("pass"), (), ("terminal",),
    'def pytest_sessionfinish():\n  pytest.exit(fake("exitInSessionFinish"))\n',
  ),
  "bareInternalError": (
    probeTest("pass"), (), ("terminal", "junit.xml"),
    'def pytest_runtest_logfinish():\n  raise RuntimeError(fake("bareInternalError"))\n',
  ),
  "bareImportError": (
    probeTest("pass"), (), ALL_OUTPUTS, 'raise RuntimeError(fake("bareImportError"))\n',
  ),
  "bareImportErrorOfPathArgument": (
    probeTest("pass"), ("tests/api",), ("terminal",),
    'raise RuntimeError(fake("bareImportErrorOfPathArgument"))\n',
  ),
  "bareTruncatedAssertion": (
    probeTest('assert {"x": fake("bareTruncatedAssertion"), "y": "y" * 500} == {}'),
    ("-o", "verbosity_assertions=0"), ALL_OUTPUTS, "",
  ),
  "slicedValue": (
    probeTest('raise ValueError(f"{fake(\'slicedValue\')[3:19]} 일부")'), (), ALL_OUTPUTS, "",
  ),
  "imageExtra": (
    probeTest('extras.append(pytest_html.extras.png(fake("imageExtra")))', "extras"),
    (), (), "",
  ),
  "suiteProperty": (
    probeTest('record_testsuite_property("note", fake("suiteProperty"))',
      "record_testsuite_property"),
    (), ("junit.xml",), "",
  ),
}


@pytest.mark.parametrize("label", BARE_PATH_CASES)
def test_registeredValueIsHiddenOnEveryPath(nestedProject, label):
  case = BARE_PATH_CASES[label]
  assertHidden(runCase(nestedProject, case, label), label, case[2])


def test_secretRegisteredByTestModuleIsHidden(nestedProject):
  output = runProbe(
    nestedProject,
    "\nfrom support.secret_registry import registerSecret\n"
    'registerSecret(fake("moduleLevel"))\n'
    'def test_probe():\n  """TC-API-901"""\n  print(fake("moduleLevel"))\n'
    '  assert fake("moduleLevel") == ""\n',
  )
  output.result.assert_outcomes(failed=1)
  assertHidden(output, "moduleLevel", ALL_OUTPUTS)


def test_disabledCaptureKeepsOrdinaryOutput(nestedProject):
  output = runProbe(
    nestedProject,
    probeTest(
      'with capsys.disabled():\n  print("token:", fake("splitWrite"))\n  print("보통 출력")',
      "capsys",
    ),
  )
  output.result.assert_outcomes(passed=1)
  assert output.findExposures(("splitWrite",)) == []
  assert "보통 출력" in output.result.stdout.str()
  assert "token: [MASKED]" in output.result.stdout.str()


@pytest.mark.parametrize("errorType", [pytest.exit.Exception, KeyboardInterrupt])
def test_interruptReasonIsMaskedBeforeOtherPlugins(request, errorType):
  """비공개 속성에 의존하는 출력 마스킹과 별도로, 예외의 사유를 먼저 마스킹한다."""
  from support.report_masking import ReportMaskingPlugin

  error = errorType(f"token={makeSecret('interruptReason')}")
  ReportMaskingPlugin(request.config).pytest_keyboard_interrupt(SimpleNamespace(value=error))
  texts = [str(error), repr(error.args), getattr(error, "msg", "")]
  assert not isExposed(texts, makeSecret("interruptReason"))
  assert "[MASKED]" in str(error)


def test_nestedRunRestoresOutputGuards(nestedProject, request):
  """중첩 실행이 끝나면 등록한 값, 출력 함수, capture 제어를 되돌린다."""
  from _pytest import config as pytestConfig

  captureManager = request.config.pluginmanager.getplugin("capturemanager")
  before = (
    SECRETS.snapshot(),
    pytestConfig._print_import_error,
    captureManager.global_and_fixture_disabled,
  )
  case = KNOWN_CASES["unnamedAssertion"]
  runCase(nestedProject, case, "unnamedAssertion").result.assert_outcomes(failed=1)
  assert before == (
    SECRETS.snapshot(),
    pytestConfig._print_import_error,
    captureManager.global_and_fixture_disabled,
  )


# assert 통과 감지(pytest_assertion_pass)가 출력에 미치는 영향

PASSING_ASSERT_PROBE = """
class CountingValue(str):
  def __repr__(self):
    return "token=" + fake("passingRepr")


def test_passing(resultRecorder):
  \"\"\"TC-API-901\"\"\"
  SECRETS.register(fake("passingRegistered"))
  with resultRecorder.expectedResult():
    assert {"Authorization": fake("passingDict")}, f"token={fake('passingMessage')}"
    assert fake("passingRegistered") == fake("passingRegistered")
    assert f"password={fake('passingCompare')}" in [f"password={fake('passingCompare')}"]
    assert CountingValue("x") == "x"


def test_failingAfterPassing(resultRecorder):
  \"\"\"TC-API-902\"\"\"
  with resultRecorder.expectedResult():
    assert {"Cookie": fake("beforeFailure")}
    assert {"Cookie": fake("failingDict")} == {}
"""

PASSING_ASSERT_LABELS = (
  "passingRepr", "passingRegistered", "passingDict", "passingMessage", "passingCompare",
  "beforeFailure", "failingDict",
)


@pytest.mark.parametrize(
  "options",
  [(), ("-vv", "-rA", "--tb=long"), ("--log-level=DEBUG", "-rA")],
  ids=["default", "verbose", "debugLog"],
)
def test_assertionPassDetectionDoesNotExposeValues(nestedProject, options):
  """통과한 assert의 값은 어떤 출력에도 추가되지 않고, 실패 출력의 마스킹은 유지된다."""
  body = "from support.secret_registry import SECRETS\n" + PASSING_ASSERT_PROBE
  run = runProbe(nestedProject, body, *options)
  run.result.assert_outcomes(passed=1, failed=1)
  run.result.stdout.fnmatch_lines(["*Pass 1 | Fail 1*미판정 0*"])
  assert run.findExposures(PASSING_ASSERT_LABELS) == []
