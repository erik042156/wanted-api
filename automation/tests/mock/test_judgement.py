"""판정 기준의 Mock 검증(AUTOMATION_GUIDE 8.3절).

Pass(기대결과 검증 수행·통과), 검증 미수행의 미판정, Fail(기대결과 불충족 선언), 자동화 코드 오류의
미판정, 요청 차단, xfail·xpass를 실제 conftest.py를 쓰는
임시 프로젝트에서 확인한다. TC-API-9xx는 시험용 ID이며 승인된 TC가 아니다.
"""

import importlib.util
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path

import pytest

from support.result_recorder import ResultRecordError, ResultRecorder

# Test Layer가 아닌 파일의 코드
HELPER = """
def checkInside(value):
  assert value == 1, "헬퍼 내부의 assert"


def declareExpectation(recorder, value):
  with recorder.expectedResult():
    assert value == 1, "TC 기대: 1"
"""

PROBE_HEADER = """
from unittest import mock

import pytest

from clients.base_client import BaseApiClient, RequestBlockedError
from helper import checkInside, declareExpectation
from support.result_recorder import Cause


def localHelper(value):
  assert value == 1, "같은 파일 헬퍼의 assert"


def sendBlocked():
  with BaseApiClient("https://api.invalid", 1.0) as client:
    client.get("API-000", "/items")
"""

PASS = ("판정", "Pass", "")
FAIL = ("판정", "Fail", "Assertion 실패")
AUTOMATION = ("미판정", "", "자동화 코드")
UNKNOWN = ("미판정", "", "미확인")

# 이름: (함수 인자, 본문, 앞의 데코레이터, (판정 상태, QA Result, 원인))
SCENARIOS = {
  "declaredInTest": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  assert 1 == 2", "", FAIL,
  ),
  "declaredInOtherFile": ("resultRecorder", "declareExpectation(resultRecorder, 2)", "", FAIL),
  "declaredComprehension": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  assert not [i for i in (1, 2) if i]", "", FAIL,
  ),
  "declaredAfterPassedBlock": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  assert True\n"
    "with resultRecorder.expectedResult():\n  assert False", "", FAIL,
  ),
  "declaredThenUnverified": (
    "resultRecorder",
    "resultRecorder.unverified('항목', '사유')\n"
    "with resultRecorder.expectedResult():\n  assert False", "", FAIL,
  ),
  "plainAssert": ("", "assert 1 == 2", "", AUTOMATION),
  "assertAfterBlock": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  assert True\nassert False", "", AUTOMATION,
  ),
  "helperInBlock": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  localHelper(2)", "", AUTOMATION,
  ),
  "otherFileHelperInBlock": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  checkInside(2)", "", AUTOMATION,
  ),
  "helperAsAssertArgument": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  assert localHelper(2) is None", "", AUTOMATION,
  ),
  "mockAssertInBlock": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  mock.Mock().assert_called_once()", "", AUTOMATION,
  ),
  "typeErrorInBlock": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  assert len(None) == 0", "", AUTOMATION,
  ),
  "reraisedHelperAssert": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  try:\n    localHelper(2)\n"
    "  except AssertionError:\n    raise", "", AUTOMATION,
  ),
  "swallowedExpectation": (
    "resultRecorder",
    "try:\n  with resultRecorder.expectedResult():\n    assert False\n"
    "except AssertionError:\n  pass", "", AUTOMATION,
  ),
  "replacedExpectation": (
    "resultRecorder",
    "try:\n  with resultRecorder.expectedResult():\n    assert False\n"
    "except AssertionError:\n  raise ValueError('다른 오류')", "", AUTOMATION,
  ),
  "blockedAfterSwallow": (
    "resultRecorder",
    "try:\n  with resultRecorder.expectedResult():\n    assert False\n"
    "except AssertionError:\n  resultRecorder.blocked('사유', Cause.UNKNOWN)", "", AUTOMATION,
  ),
  "blockedByPrerequisite": (
    "resultRecorder",
    "try:\n  sendBlocked()\nexcept RequestBlockedError:\n"
    "  resultRecorder.blocked('선행 조건 불충족', Cause.PREREQUISITE)", "",
    ("판정", "Blocked", "선행 API 실패"),
  ),
  "blockedByEnvironment": (
    "resultRecorder",
    "try:\n  sendBlocked()\nexcept RequestBlockedError:\n"
    "  resultRecorder.blocked('확인된 환경 문제', Cause.NETWORK)", "",
    ("판정", "Blocked", "네트워크 오류"),
  ),
  "unhandledRequestBlock": ("", "sendBlocked()", "", UNKNOWN),
  "unhandledRequestBlockInBlock": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  sendBlocked()", "", UNKNOWN,
  ),
  "xfailFailure": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  assert False", "@pytest.mark.xfail", UNKNOWN,
  ),
  "xfailStrictFailure": ("", "assert False", "@pytest.mark.xfail(strict=True)", UNKNOWN),
  "xfailImperative": ("", "pytest.xfail('사유')", "", UNKNOWN),
  "xpass": ("", "pass", "@pytest.mark.xfail", UNKNOWN),
  "xpassStrict": ("", "pass", "@pytest.mark.xfail(strict=True, reason='사유')", UNKNOWN),
  "xfailRaisesMismatch": (
    "", "raise ValueError('x')", "@pytest.mark.xfail(raises=KeyError)", AUTOMATION,
  ),
  "xfailConditionFalse": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  assert True",
    "@pytest.mark.xfail(False, reason='사유')", PASS,
  ),
  # Pass: 블록의 기대결과 assert가 실제로 실행되어 통과
  "verified": (
    "resultRecorder", "with resultRecorder.expectedResult():\n  assert 1 == 1", "", PASS,
  ),
  "verifiedMultiline": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  assert (\n    [1, 2]\n    == [1, 2]\n  ), (\n"
    "    '메시지'\n  )", "", PASS,
  ),
  "verifiedInLoop": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  for value in (1, 2):\n    assert value", "", PASS,
  ),
  "verifiedBlockPerItem": (
    "resultRecorder",
    "for value in (1, 2):\n  with resultRecorder.expectedResult():\n    assert value", "", PASS,
  ),
  "verifiedNestedBlocks": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  with resultRecorder.expectedResult():\n"
    "    assert True", "", PASS,
  ),
  "verifiedReusedBlock": (
    "resultRecorder",
    "block = resultRecorder.expectedResult()\nfor value in (1, 2):\n  with block:\n"
    "    assert value", "", PASS,
  ),
  # 미판정: 블록 누락 또는 기대결과 검증 미수행
  "noBlock": ("", "pass", "", AUTOMATION),
  "noBlockWithPassingAssert": ("", "assert True", "", AUTOMATION),
  "recorderWithoutBlock": ("resultRecorder", "assert resultRecorder", "", AUTOMATION),
  "blockNeverEntered": (
    "resultRecorder",
    "for value in []:\n  with resultRecorder.expectedResult():\n    assert value", "", AUTOMATION,
  ),
  "blockCreatedOnly": ("resultRecorder", "resultRecorder.expectedResult()", "", AUTOMATION),
  "emptyBlock": (
    "resultRecorder", "with resultRecorder.expectedResult():\n  pass", "", AUTOMATION,
  ),
  "emptyLoopInBlock": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  for value in []:\n    assert value", "", AUTOMATION,
  ),
  "falseConditionInBlock": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  if not resultRecorder:\n    assert False",
    "", AUTOMATION,
  ),
  "nonAssertCodeInBlock": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  all(value == 1 for value in (2,))", "", AUTOMATION,
  ),
  "assertOnlyBeforeBlock": (
    "resultRecorder",
    "assert True\nwith resultRecorder.expectedResult():\n  pass", "", AUTOMATION,
  ),
  "assertOnlyAfterBlock": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  pass\nassert True", "", AUTOMATION,
  ),
  "oneVerifiedOneEmpty": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  assert True\n"
    "with resultRecorder.expectedResult():\n  pass", "", AUTOMATION,
  ),
  "oneItemBlockWithoutAssert": (
    "resultRecorder",
    "for value in (1, 0):\n  with resultRecorder.expectedResult():\n    if value:\n"
    "      assert value", "", AUTOMATION,
  ),
  "passingHelperOnly": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  localHelper(1)", "", AUTOMATION,
  ),
  "passingOtherFileHelperOnly": (
    "resultRecorder",
    "with resultRecorder.expectedResult():\n  checkInside(1)", "", AUTOMATION,
  ),
  "passingNestedFunctionOnly": (
    "resultRecorder",
    "def inner():\n  assert True\nwith resultRecorder.expectedResult():\n  inner()",
    "", AUTOMATION,
  ),
  # helper.py는 assert 재작성 대상이 아니므로 통과를 확인할 수 없다.
  "passingBlockInNotRewrittenModule": (
    "resultRecorder", "declareExpectation(resultRecorder, 1)", "", AUTOMATION,
  ),
  "blockEndedByException": (
    "resultRecorder",
    "try:\n  with resultRecorder.expectedResult():\n    assert True\n    {}['missing']\n"
    "except KeyError:\n  pass", "", AUTOMATION,
  ),
  "blockNotClosed": (
    "resultRecorder",
    "resultRecorder.expectedResult().__enter__()\nassert True", "", AUTOMATION,
  ),
  "unverifiedOnly": (
    "resultRecorder", "resultRecorder.unverified('항목', '사유')", "", AUTOMATION,
  ),
}


def buildProbe() -> tuple[str, dict]:
  parts = [PROBE_HEADER]
  expected = {}
  for number, (name, (arguments, body, decorator, result)) in enumerate(SCENARIOS.items(), 901):
    lines = "".join(f"  {line}\n" for line in body.split("\n"))
    parts.append(
      f"\n\n{decorator}\ndef test_{name}({arguments}):\n  \"\"\"TC-API-{number}\"\"\"\n{lines}"
    )
    expected[f"TC-API-{number}"] = (name, result)
  return "".join(parts), expected


def test_judgementFollowsDeclaredExpectation(nestedProject):
  source, expected = buildProbe()
  (nestedProject.path / "tests" / "api" / "test_probe.py").write_text(source, encoding="utf-8")
  (nestedProject.path / "helper.py").write_text(HELPER, encoding="utf-8")
  nestedProject.syspathinsert()
  nestedProject.runpytest_inprocess("-p", "no:cacheprovider", "--junitxml=out/junit.xml")
  root = ElementTree.parse(nestedProject.path / "out" / "junit.xml").getroot()
  actual = {}
  for case in root.iter("testcase"):
    values = {item.get("name"): item.get("value") for item in case.iter("property")}
    actual[values["tcId"]] = (values["judgementStatus"], values["qaResult"], values["cause"])
  assert {name: actual.get(tcId) for tcId, (name, _) in expected.items()} == {
    name: result for name, result in expected.values()
  }


DETECTION_PROBE = """
def test_verified(resultRecorder):
  \"\"\"TC-API-901\"\"\"
  with resultRecorder.expectedResult():
    assert 1 == 1


def test_unmet(resultRecorder):
  \"\"\"TC-API-902\"\"\"
  with resultRecorder.expectedResult():
    assert 1 == 2
"""


def readJudgements(path) -> dict:
  judgements = {}
  for case in ElementTree.parse(path).getroot().iter("testcase"):
    values = {item.get("name"): item.get("value") for item in case.iter("property")}
    judgements[values["tcId"]] = (values["judgementStatus"], values["qaResult"], values["cause"])
  return judgements


@pytest.mark.parametrize(
  "options, expectedVerified",
  [
    ([], PASS),
    (["--assert=plain"], AUTOMATION),
    (["-o", "enable_assertion_pass_hook=false"], AUTOMATION),
  ],
  ids=["enabled", "plainAssert", "hookDisabled"],
)
def test_disabledDetectionIsNeverPass(nestedProject, monkeypatch, options, expectedVerified):
  """감지가 꺼지면 검증한 TC도 Pass가 아니며, 기대결과 불충족의 Fail 기준은 그대로다."""
  if "--assert=plain" in options:
    # 같은 프로세스 실행에는 바깥 실행의 assert 재작성 장치가 남으므로 최상위 plain 실행처럼 걷어 낸다.
    finders = [
      finder for finder in sys.meta_path if type(finder).__name__ != "AssertionRewritingHook"
    ]
    monkeypatch.setattr(sys, "meta_path", finders)
  (nestedProject.path / "tests" / "api" / "test_probe.py").write_text(
    DETECTION_PROBE, encoding="utf-8"
  )
  result = nestedProject.runpytest_inprocess(
    "-p", "no:cacheprovider", "--junitxml=out/junit.xml", *options
  )
  result.assert_outcomes(passed=1, failed=1)
  assert readJudgements(nestedProject.path / "out" / "junit.xml") == {
    "TC-API-901": expectedVerified, "TC-API-902": FAIL,
  }
  isWarned = "assert 통과 감지가 꺼져" in result.stdout.str()
  assert isWarned == (expectedVerified != PASS)


def test_missingDetectionSettingIsNotPass(nestedProject):
  nestedProject.makeini("[pytest]\naddopts = --import-mode=importlib -p network_guard\n")
  (nestedProject.path / "tests" / "api" / "test_probe.py").write_text(
    DETECTION_PROBE, encoding="utf-8"
  )
  nestedProject.runpytest_inprocess("-p", "no:cacheprovider", "--junitxml=out/junit.xml")
  judgements = readJudgements(nestedProject.path / "out" / "junit.xml")
  assert judgements["TC-API-901"] == AUTOMATION


def test_staleCacheWithoutDetectionIsNotPass(nestedProject, monkeypatch):
  """감지 설정 없이 만든 pyc 캐시를 다시 쓰면 Pass가 되지 않는다."""
  monkeypatch.setattr(sys, "dont_write_bytecode", False)
  probe = nestedProject.path / "tests" / "api" / "test_probe.py"
  probe.write_text(DETECTION_PROBE, encoding="utf-8")
  options = ["-p", "no:cacheprovider", "--junitxml=out/junit.xml"]
  nestedProject.runpytest_inprocess(*options, "-o", "enable_assertion_pass_hook=false")
  # PYTHONPYCACHEPREFIX를 지정한 실행에서도 캐시 위치를 찾는다.
  cacheDir = Path(importlib.util.cache_from_source(str(probe))).parent
  assert list(cacheDir.glob("test_probe*pytest*.pyc"))
  nestedProject.runpytest_inprocess(*options)
  judgements = readJudgements(nestedProject.path / "out" / "junit.xml")
  assert judgements == {"TC-API-901": AUTOMATION, "TC-API-902": FAIL}


def test_unperformedReasonIsReported(nestedProject):
  (nestedProject.path / "tests" / "api" / "test_probe.py").write_text(
    'def test_noBlock():\n  """TC-API-901"""\n\n'
    'def test_emptyBlock(resultRecorder):\n  """TC-API-902"""\n'
    "  with resultRecorder.expectedResult():\n    pass\n",
    encoding="utf-8",
  )
  result = nestedProject.runpytest_inprocess("-p", "no:cacheprovider", "--junitxml=out/junit.xml")
  result.assert_outcomes(passed=2)
  result.stdout.fnmatch_lines(["대상 TC 2 | Pass 0 *미판정 2 | 미실행 0*"])
  text = (nestedProject.path / "out" / "junit.xml").read_text(encoding="utf-8")
  assert "기대결과 검증 미수행: expectedResult() 블록이 없음" in text
  assert "expectedResult() 블록 1/1개" in text


def test_externalBlockIsNotJudged(nestedProject):
  """차단 장치의 예외는 미판정·원인 미확인이며, 차단 시도는 실행 오류로도 남는다."""
  (nestedProject.path / "tests" / "api" / "test_probe.py").write_text(
    "import socket\n\ndef test_a():\n  \"\"\"TC-API-901\"\"\"\n"
    "  socket.getaddrinfo('host.invalid', 443)\n",
    encoding="utf-8",
  )
  nestedProject.runpytest_inprocess("-p", "no:cacheprovider", "--junitxml=out/junit.xml")
  root = ElementTree.parse(nestedProject.path / "out" / "junit.xml").getroot()
  values = {item.get("name"): item.get("value") for item in next(root.iter("testcase")).iter(
    "property"
  )}
  assert (values["judgementStatus"], values["qaResult"], values["cause"]) == UNKNOWN


def test_expectationOutsideTestCallIsRejected():
  recorder = ResultRecorder([], isOpen=False)
  with pytest.raises(ResultRecordError):
    recorder.expectedResult()


def test_expectedResultBlockDoesNotSwallowErrors():
  recorder = ResultRecorder([])
  with pytest.raises(AssertionError) as info:
    with recorder.expectedResult():
      assert False
  assert recorder.unmetExpectation is info.value
  other = ResultRecorder([])
  with pytest.raises(KeyError):
    with other.expectedResult():
      raise KeyError("x")
  assert other.unmetExpectation is None
