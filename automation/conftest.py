"""automation 테스트 공통 설정: 실행 모드, 실행 거부, 리포트와 판정 기록.

- 실제 API 실행은 기본 비활성이며 pytest 옵션 --live로만 켠다(환경변수 활성화 없음).
- --live는 사용자의 실행 승인(AUTOMATION_GUIDE 0.2절)을 대체하지 않는다.
- 외부 네트워크와 Slack 전송은 pytest.ini의 -p로 불러오는 network_guard.py가 기본으로 차단한다.
  --live의 실행 조건을 확인한 실행에서만 tests/api 테스트의 setup·call 단계를 허용하도록 알린다.
  tests/mock, 수집 단계, teardown 단계는 항상 차단한다. 장치가 없으면 실행을 거부한다.
- 패키지 설치와 승인된 Google Sheets 조회는 이 테스트 실행과 분리해 수행한다.
- 로깅 마스킹은 실행 초기에 설치해 별도 호출 없이 적용하고, 실행이 끝나면 되돌린다(13절).

리포트와 판정 기록(8.3, 14절)
- tests/api의 테스트는 docstring 첫 줄에 TC ID가 있어야 하며, 누락·중복이면 실행하지 않는다.
- TC별 실행 상태, 판정 상태, QA Result, 원인을 user_properties, HTML 컬럼, 요약에 남긴다.
- 카탈로그(config/tc_catalog.py)에 있는 TC는 API ID와 Risk ID를 함께 남긴다.
- Pass는 expectedResult() 블록의 assert 통과를 확인한 경우만이다(pytest_assertion_pass hook).
- 리포트는 --report로 reports/mock 또는 reports/live에 만들며 두 위치를 섞지 않는다.
- Mock의 --report 실행은 준비 단계(reporting/run_marker.py)의 표식이 있으면 한 번만 가져가 HTML과 JUnit
  XML에 실행 식별값을 기록한다. 판정과 실행 여부에는 영향이 없다.
- 생성이 끝난 모든 HTML·JUnit XML(--report, --html, --junitxml)에서 로컬 계정명, 홈 경로, 호스트명을
  치환한다. 치환에 실패하면 리포트를 삭제하고 실행을 실패로 끝낸다(support/report_privacy.py의 범위와
  한계를 따른다). conftest를 읽지 않거나 늦게 읽는 실행은 network_guard.py가 연결한다.
- 리포트에 쓰이는 실패 내용과 캡처 출력은 공통 마스킹을 적용한다(support/report_masking.py의
  범위와 한계를 따른다). --showlocals는 사용할 수 없다.

실행 거부(14.1절)
- capture를 끄거나 그대로 흘려보내는 설정(-s, --capture=no, --capture=tee-sys, -p no:capture.
  환경변수·ini 지정 포함)
- live logging과 로그 파일 출력은 conftest를 읽지 않거나 늦게 읽는 실행에도 적용되도록 network_guard.py가
  거부한다.
- 실행 출력을 외부로 보내는 --pastebin(network_guard.py도 같은 조건으로 거부)
- 외부 통신 차단 장치(network_guard)가 불러와지지 않은 실행
- 호출 상한 부족 등 --live의 실행 설정 위반
- record_xml_attribute 사용, tests/api의 TC 함수 parametrize, 등록한 비밀값이 들어간 테스트 ID
"""

import inspect
import logging
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from types import FrameType
from xml.etree import ElementTree

import pluggy
import pytest

from config import settings
from config.tc_catalog import TC_CATALOG
from network_guard import (
  requireActiveGuard,
  requireNoLiveLogging,
  requireNoLogFile,
  requireNoPastebin,
)
from reporting import run_marker
from support import result_recorder as recording
from support.logging_setup import MAX_MESSAGE_LENGTH, configureLogging
from support.masking import maskData, maskText
from support.report_masking import (
  ReportMaskingPlugin,
  keepSecretsForImportError,
  maskConftestImportError,
  maskDisabledCapture,
  maskProperty,
  maskReport,
)
from support.report_privacy import installReportPrivacy
from support.response_store import ResponseStore
from support.secret_registry import SECRETS

LOGGER = logging.getLogger(__name__)

LIVE_OPTION = "--live"
LIVE_TEST_DIR = Path(__file__).parent / "tests" / "api"
REPORT_OPTION = "--report"
REPORT_DIR = Path(__file__).parent / "reports"
RUN_MODE_LABELS = {"mock": "Mock 검증", "live": "실제 API(--live)"}
# 리포트를 쓰는 pytest plugin 이름
REPORT_PLUGINS = ("html", "junitxml")
# 테스트 출력을 모아 리포트에서 마스킹할 수 있는 capture 방식
ALLOWED_CAPTURE_METHODS = ("fd", "sys")
# 리포트 객체를 거치지 않고 JUnit XML에 값을 쓰는 fixture
REFUSED_XML_FIXTURE = "record_xml_attribute"
XML_FIXTURE_REFUSAL = (
  f"{REFUSED_XML_FIXTURE}는 마스킹할 수 없어 사용할 수 없습니다. record_property를 사용하세요."
)
DETECTION_DISABLED_MESSAGE = (
  "assert 통과 감지가 꺼져 있어 TC를 Pass로 판정할 수 없습니다"
  "(--assert=plain 또는 enable_assertion_pass_hook 해제)."
)
# 통과한 assert를 알리는 pytest·pluggy 코드의 위치. 그 바깥의 첫 frame이 assert를 실행한 frame이다.
ASSERT_NOTIFIER_PREFIXES = tuple(
  os.path.dirname(path) + os.sep
  for path in (inspect.getfile(pytest.Item), pluggy.__file__)
)


# 로깅 마스킹을 되돌리는 함수를 pytest_configure까지 실행별로 보관한다.
_loggingRestores: dict[pytest.PytestPluginManager, Callable[[], None]] = {}


def checkLivePreconditions(config: pytest.Config) -> None:
  """--live의 지정 경로와 실행 설정을 확인한다. 충족하지 않으면 실행을 시작하지 않는다."""
  if LIVE_OPTION not in config.invocation_params.args:
    message = (
      f"{LIVE_OPTION}는 명령행에서 직접 지정해야 합니다. "
      "환경변수(PYTEST_ADDOPTS)나 ini 설정으로는 켤 수 없습니다."
    )
    LOGGER.critical(message)
    raise pytest.UsageError(message)
  try:
    settings.requireLiveSettings(settings.RUN_SETTINGS)
  except settings.ConfigurationError as error:
    LOGGER.critical("%s", error)
    raise pytest.UsageError(str(error)) from error


def requireCapture(pluginmanager: pytest.PytestPluginManager) -> None:
  """출력 capture가 꺼진 실행을 거부한다.

  지정 방법(명령행, PYTEST_ADDOPTS, ini)과 관계없이 실제로 적용된 방식을 확인한다. 방식을 확인할 수
  없어도 거부한다.
  """
  captureManager = pluginmanager.getplugin("capturemanager")
  method = getattr(captureManager, "_method", None)
  if method not in ALLOWED_CAPTURE_METHODS:
    message = (
      "출력 capture를 끄거나 그대로 흘려보내는 설정(-s, --capture=no, --capture=tee-sys, "
      "-p no:capture)은 민감정보가 마스킹 없이 출력될 수 있어 사용할 수 없습니다."
    )
    LOGGER.critical(message)
    raise pytest.UsageError(message)


def pytest_addoption(parser: pytest.Parser, pluginmanager: pytest.PytestPluginManager) -> None:
  # 하위 conftest의 출력이 나오기 전에 거부한다. 아무것도 설치하기 전에 확인한다.
  requireCapture(pluginmanager)
  # 이 시점의 hook은 config를 받지 않아 pytest가 등록한 'pytestconfig' plugin으로 얻는다.
  config = pluginmanager.get_plugin("pytestconfig")
  guard = requireActiveGuard(config)
  secretSnapshot = SECRETS.snapshot()
  restoreImportError = maskConftestImportError()
  # 중첩 실행은 하위 conftest의 import 오류처럼 pytest_configure에 도달하지 못하고 끝나도 비밀값 등록
  # 상태와 import 오류 출력 교체를 바깥 상태로 되돌려야 하므로 설치 직후에 복원을 등록한다.
  if guard.isNested:
    config.add_cleanup(restoreImportError)
    config.add_cleanup(lambda: restoreSecrets(secretSnapshot))
  # 하위 conftest와 테스트 모듈이 import 중에 남기는 로그도 마스킹되도록 같은 시점에 설치한다.
  # 이미 설치돼 있으면(중첩 실행) 새로 설치하지 않으며, 복원 함수도 바깥 설정을 바꾸지 않는다.
  _loggingRestores[pluginmanager] = configureLogging()
  parser.addoption(
    LIVE_OPTION,
    action="store_true",
    default=False,
    help="tests/api의 실제 API 실행을 켠다(기본 꺼짐). 사용자의 실행 승인을 대체하지 않는다.",
  )
  parser.addoption(
    REPORT_OPTION,
    action="store_true",
    default=False,
    help="HTML·JUnit XML을 reports/mock 또는 reports/live(--live)에 만든다.",
  )


def pytest_configure(config: pytest.Config) -> None:
  config.add_cleanup(_loggingRestores.pop(config.pluginmanager))
  installOutputMasking(config)
  # 같은 확인을 network_guard도 하지만, 리포트 plugin이 출력 위치를 만들기 전에 거부하도록 먼저 한다.
  requireNoLiveLogging(config)
  requireNoLogFile(config)
  requireNoPastebin(config)
  if config.getoption(LIVE_OPTION):
    checkLivePreconditions(config)
    # 실행 조건을 모두 확인한 뒤에만 tests/api의 통신을 허용할 수 있게 한다.
    requireActiveGuard(config).permitLive(LIVE_TEST_DIR)
  # pytest-html과 JUnit 플러그인이 경로를 읽기 전에 설정한다.
  configureReports(config)
  rememberJunitPath(config)
  installReportPrivacy(config)
  # 실행을 거부하는 확인을 모두 지난 뒤에 표식을 가져간다.
  claimReportRunId(config)
  if isAssertionDetectionDisabled(config):
    LOGGER.warning("%s", DETECTION_DISABLED_MESSAGE)


def restoreSecrets(snapshot: tuple[str, ...]) -> None:
  """중첩 실행의 비밀값 등록 상태를 바깥 상태로 되돌린다.

  conftest import 오류는 이 정리 뒤에 출력되므로, 되돌리기 전의 등록값을 그 오류의 마스킹에 넘긴다.
  """
  keepSecretsForImportError(sys.exc_info()[1], SECRETS.snapshot())
  SECRETS.restore(snapshot)


def installOutputMasking(config: pytest.Config) -> None:
  """리포트 객체를 거치지 않는 출력의 마스킹과 Assertion 값 표기 설정을 적용한다."""
  config.pluginmanager.register(ReportMaskingPlugin(config), "reportMasking")
  config.add_cleanup(maskDisabledCapture(config.pluginmanager.getplugin("capturemanager")))
  # Assertion 값 표기가 중간 생략되면 항목 이름이 잘려 값을 알아볼 수 없다. -o로 낮춰도 생략을 끈다.
  if str(config.getini("verbosity_assertions")) != "2":
    LOGGER.warning("민감정보 마스킹을 위해 verbosity_assertions를 2로 적용합니다.")
    # pytest에는 실행 중에 ini 값을 바꾸는 공개 API가 없어 조회 캐시에 지정한다.
    config._inicache["verbosity_assertions"] = "2"


def pytest_report_header(config: pytest.Config) -> list[str]:
  if config.getoption(LIVE_OPTION):
    lines = [
      "실행 모드: --live (tests/api만 통신 허용, 그 외 차단). "
      "--live는 사용자의 실행 승인을 대체하지 않음"
    ]
  else:
    lines = ["실행 모드: Mock (외부 네트워크·Slack 전송 차단)"]
  if isAssertionDetectionDisabled(config):
    lines.append(DETECTION_DISABLED_MESSAGE)
  return lines


@pytest.fixture(scope="session")
def responseStore() -> ResponseStore:
  """실행 세션에서 확보한 API 응답의 저장소(9절). 판정하지 않는다."""
  return ResponseStore()


# 리포트 구성


def getRunMode(config: pytest.Config) -> str:
  return "live" if config.getoption(LIVE_OPTION) else "mock"


def configureReports(config: pytest.Config) -> None:
  """지역 변수 출력을 막고, 리포트 경로가 실행 모드의 위치를 벗어나지 않게 한다."""
  if config.getoption("showlocals"):
    message = "--showlocals는 민감정보가 출력될 수 있어 사용할 수 없습니다."
    LOGGER.critical(message)
    raise pytest.UsageError(message)
  modeDir = REPORT_DIR / getRunMode(config)
  htmlPath = getattr(config.option, "htmlpath", None)
  xmlPath = getattr(config.option, "xmlpath", None)
  if config.getoption(REPORT_OPTION):
    if htmlPath or xmlPath:
      message = f"{REPORT_OPTION}는 --html, --junitxml과 함께 사용할 수 없습니다."
      LOGGER.critical(message)
      raise pytest.UsageError(message)
    config.option.htmlpath = str(modeDir / "report.html")
    config.option.self_contained_html = True
    config.option.xmlpath = str(modeDir / "junit.xml")
    return
  for reportPath in filter(None, (htmlPath, xmlPath)):
    resolved = Path(os.path.expandvars(reportPath)).expanduser().resolve()
    if resolved.is_relative_to(REPORT_DIR.resolve()) and not resolved.is_relative_to(
      modeDir.resolve()
    ):
      message = (
        f"이 실행 모드의 리포트는 reports/{modeDir.name}/ 아래에만 만들 수 있습니다"
        "(Mock과 실제 API 리포트 분리)."
      )
      LOGGER.critical(message)
      raise pytest.UsageError(message)


def claimReportRunId(config: pytest.Config) -> None:
  """Mock의 --report 실행이면 준비 단계의 식별값을 가져온다. 없으면 리포트에 기록하지 않는다."""
  mode = getRunMode(config)
  if not config.getoption(REPORT_OPTION) or mode != run_marker.MOCK_MODE:
    return
  # 두 리포트를 모두 쓰는 실행만 기록한다. 리포트 plugin이 꺼지면 이전 파일에 식별값이 붙을 수 있다.
  if any(config.pluginmanager.is_blocked(name) for name in REPORT_PLUGINS):
    return
  runId = run_marker.claimRunId(REPORT_DIR / mode)
  if runId is not None:
    config.stash[RUN_ID_KEY] = runId


def rememberJunitPath(config: pytest.Config) -> None:
  """JUnit 플러그인과 같은 방식·시점의 작업 디렉터리 기준으로 XML 경로를 확정한다."""
  xmlPath = getattr(config.option, "xmlpath", None)
  if xmlPath:
    expanded = os.path.expanduser(os.path.expandvars(xmlPath))
    config.stash[JUNIT_PATH_KEY] = Path(os.path.abspath(expanded))


@pytest.hookimpl(optionalhook=True)
def pytest_metadata(metadata: dict) -> None:
  """리포트 환경 정보(CI 환경변수, --metadata)를 마스킹한다."""
  masked = maskData(dict(metadata), maxItems=None)
  metadata.clear()
  metadata.update(masked)


@pytest.fixture(scope="session")
def record_testsuite_property(record_testsuite_property):
  """JUnit 전역 속성은 리포트 객체를 거치지 않으므로 기록 전에 마스킹한다."""

  def record(name: str, value: object) -> None:
    __tracebackhide__ = True
    if isinstance(name, str):
      name, value = maskProperty(name, value)
    record_testsuite_property(name, value)

  return record


@pytest.fixture
def record_xml_attribute() -> None:
  """수집 단계에서 확인되지 않은 동적 요청(getfixturevalue)도 실행을 중단한다."""
  LOGGER.critical(XML_FIXTURE_REFUSAL)
  pytest.exit(XML_FIXTURE_REFUSAL, returncode=pytest.ExitCode.USAGE_ERROR)


# TC ID와 판정 기록


@dataclass
class TcState:
  """실행 중인 TC의 판정 상태."""

  tcId: str
  recorder: recording.ResultRecorder
  judgement: recording.Judgement
  executionErrors: list[str] = field(default_factory=list)


TC_ID_KEY = pytest.StashKey[str]()
TC_STATE_KEY = pytest.StashKey[TcState]()
RECORDER_KEY = pytest.StashKey[recording.ResultRecorder]()
TARGETS_KEY = pytest.StashKey[set]()
RECORDS_KEY = pytest.StashKey[dict]()
JUNIT_PATH_KEY = pytest.StashKey[Path]()
RUN_ID_KEY = pytest.StashKey[str]()


def isTcTest(path: Path) -> bool:
  """TC 테스트의 위치(tests/api)인지 확인한다."""
  return path.absolute().is_relative_to(LIVE_TEST_DIR.absolute())


def describeItem(item: pytest.Item) -> str:
  """parametrize 값이 드러나지 않는 테스트 표기."""
  return item.nodeid.split("[", 1)[0]


def findRefusals(items: list[pytest.Item]) -> list[str]:
  """실행을 거부해야 하는 사용을 찾는다. 사유에 parametrize 값과 테스트 ID의 값은 넣지 않는다."""
  refusals = []
  for item in items:
    if SECRETS.contains(item.nodeid):
      refusals.append(
        f"등록한 비밀값이 테스트 ID에 있습니다(parametrize에 비밀값 금지): "
        f"{item.nodeid.split('::', 1)[0]}"
      )
    if REFUSED_XML_FIXTURE in getattr(item, "fixturenames", ()):
      refusals.append(f"{XML_FIXTURE_REFUSAL} ({describeItem(item)})")
    isParametrized = hasattr(item, "callspec") or item.get_closest_marker("parametrize")
    if isTcTest(item.path) and isParametrized:
      refusals.append(
        f"tests/api의 TC 함수에는 parametrize를 사용할 수 없습니다: {describeItem(item)}"
      )
  # 같은 함수의 여러 parametrize 항목은 한 번만 알린다.
  return list(dict.fromkeys(refusals))


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
  """실행 거부 대상을 확인하고 TC ID를 추출한다.

  선택 해제 전의 목록을 실행 대상으로 남겨 미실행을 구분한다.
  """
  owners: dict[str, list[str]] = {}
  problems = findRefusals(items)
  for item in items:
    if not isTcTest(item.path):
      continue
    tcId = recording.extractTcId(getattr(getattr(item, "obj", None), "__doc__", None))
    if tcId is None:
      problems.append(f"TC ID 누락: {describeItem(item)}")
      continue
    item.stash[TC_ID_KEY] = tcId
    owners.setdefault(tcId, []).append(describeItem(item))
  problems.extend(
    f"TC ID 중복: {tcId} ({', '.join(nodeIds)})"
    for tcId, nodeIds in owners.items()
    if len(nodeIds) > 1
  )
  if problems:
    message = maskText(
      "실행 조건을 충족하지 않아 실행하지 않습니다(TC ID는 docstring 첫 줄). "
      + " / ".join(dict.fromkeys(problems)),
      MAX_MESSAGE_LENGTH,
    )
    LOGGER.error("%s", message)
    raise pytest.UsageError(message)
  config.stash[TARGETS_KEY] = set(owners)


def getRecorder(item: pytest.Item) -> recording.ResultRecorder:
  if RECORDER_KEY not in item.stash:
    # 테스트 함수 실행 중에만 기록을 허용한다.
    item.stash[RECORDER_KEY] = recording.ResultRecorder(item.user_properties, isOpen=False)
  return item.stash[RECORDER_KEY]


@pytest.fixture
def resultRecorder(request: pytest.FixtureRequest) -> recording.ResultRecorder:
  """현재 테스트의 Result 기록기."""
  return getRecorder(request.node)


# 기대결과 검증의 수행 확인


def isAssertionDetectionDisabled(config: pytest.Config) -> bool:
  """assert 통과 감지가 설정으로 꺼진 실행인지 확인한다. 이 경우 TC는 Pass가 되지 않고 미판정이다."""
  return config.getoption("assertmode") != "rewrite" or not config.getini(
    "enable_assertion_pass_hook"
  )


def findAssertingFrame(frame: FrameType | None) -> FrameType | None:
  """pytest·pluggy의 알림 코드를 건너뛴 첫 frame(assert를 실행한 곳)을 반환한다."""
  while frame is not None and frame.f_code.co_filename.startswith(ASSERT_NOTIFIER_PREFIXES):
    frame = frame.f_back
  return frame


def pytest_assertion_pass(item: pytest.Item) -> None:
  """통과한 assert를 기록기에 알린다. 비교 값과 설명(orig, expl)은 받지 않고 남기지 않는다."""
  recorder = item.stash.get(RECORDER_KEY, None)
  if recorder is None or not recorder.hasOpenExpectation:
    return
  recorder.noteAssertionPass(findAssertingFrame(inspect.currentframe().f_back))


# pytest는 pytest_로 시작하는 함수만 hook으로 등록하므로 같은 hook의 추가 구현도 접두어를 둔다.
@pytest.hookimpl(wrapper=True, specname="pytest_runtest_call")
def pytest_runtest_call_recording(item: pytest.Item):
  recorder = getRecorder(item)
  recorder.isOpen = True
  try:
    return (yield)
  finally:
    recorder.isOpen = False


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):
  """판정 상태를 속성에 남기고, 출력에 쓰이기 전에 리포트를 마스킹한다."""
  report = yield
  try:
    if TC_ID_KEY in item.stash:
      applyJudgement(item, call, report)
  finally:
    maskReport(report)
  return report


def applyJudgement(item: pytest.Item, call: pytest.CallInfo, report: pytest.TestReport) -> None:
  """단계별 결과를 판정 상태에 반영한다. teardown 오류는 기록한 QA Result를 바꾸지 않는다."""
  if TC_STATE_KEY not in item.stash:
    item.stash[TC_STATE_KEY] = TcState(
      item.stash[TC_ID_KEY],
      getRecorder(item),
      recording.notJudged(recording.Cause.UNKNOWN, "테스트 함수의 결과가 없음"),
    )
  state = item.stash[TC_STATE_KEY]
  error = call.excinfo.value if call.excinfo else None
  errorName = type(error).__name__ if error is not None else ""
  if report.when == "setup":
    if report.failed:
      state.judgement = recording.notJudged(recording.Cause.UNKNOWN, f"setup ERROR: {errorName}")
    elif report.skipped:
      state.judgement = recording.notJudged(
        recording.Cause.UNKNOWN, "Result 기록이 없는 SKIPPED(setup)"
      )
  elif report.when == "call":
    # strict xpass는 wasxfail 없이 실패로 보고되므로 보고 내용으로 구분한다.
    isStrictXpass = error is None and str(report.longrepr).startswith("[XPASS")
    state.judgement = recording.judgeCall(
      state.recorder, report.outcome, error, hasattr(report, "wasxfail") or isStrictXpass
    )
  elif report.failed:
    state.executionErrors.append(f"teardown ERROR: {errorName}")
  records = item.config.stash.setdefault(RECORDS_KEY, {})
  records[state.tcId] = recording.TcRecord(state.judgement, tuple(state.executionErrors))
  report.user_properties = buildProperties(
    state, getRunMode(item.config), report.user_properties
  )


def buildProperties(state: TcState, runMode: str, userProperties: list) -> list:
  """예약 이름의 값은 판정 상태로만 채운다. 테스트가 남긴 다른 속성은 유지한다."""
  judgement = state.judgement
  entry = TC_CATALOG.get(state.tcId)
  traceIds = [] if entry is None else [
    *((recording.API_ID, apiId) for apiId in entry.apiIds),
    *((recording.RISK_ID, riskId) for riskId in entry.riskIds),
  ]
  properties = [
    (recording.TC_ID, state.tcId),
    *traceIds,
    (recording.RUN_MODE, RUN_MODE_LABELS[runMode]),
    (recording.EXECUTION_STATUS, recording.ExecutionStatus.EXECUTED.value),
    (recording.JUDGEMENT_STATUS, judgement.judgementStatus.value),
    (recording.QA_RESULT, judgement.qaResult.value if judgement.qaResult else ""),
    (recording.CAUSE, judgement.cause.value if judgement.cause else ""),
    (recording.REASON, judgement.reason),
  ]
  properties.extend((recording.UNVERIFIED, item) for item in state.recorder.unverifiedItems)
  properties.extend((recording.EXECUTION_ERROR, item) for item in state.executionErrors)
  properties.extend(
    (name, value)
    for name, value in userProperties
    if name not in recording.RESERVED_PROPERTY_NAMES
  )
  return properties


# 요약


def getSummary(config: pytest.Config) -> recording.ResultSummary | None:
  """TC 대상이 없으면 None을 반환한다."""
  targets = config.stash.get(TARGETS_KEY, set())
  if not targets:
    return None
  return recording.summarizeResults(targets, config.stash.get(RECORDS_KEY, {}))


def getSummaryTitle(config: pytest.Config) -> str:
  runMode = getRunMode(config)
  title = f"TC 결과 요약 - {RUN_MODE_LABELS[runMode]}"
  if runMode == "mock":
    return f"{title} (코드 검증용이며 QA Result 집계에 포함하지 않음)"
  return title


def pytest_terminal_summary(terminalreporter, config: pytest.Config) -> None:
  summary = getSummary(config)
  if summary is None:
    return
  terminalreporter.write_sep("=", getSummaryTitle(config))
  for line in recording.formatSummary(summary):
    terminalreporter.write_line(line)


@pytest.hookimpl(wrapper=True, specname="pytest_sessionfinish")
def pytest_sessionfinish_recording(session: pytest.Session):
  """JUnit 플러그인이 XML을 쓴 뒤 실행 모드, 대상 TC, 미실행 TC를 더한다."""
  result = yield
  addJunitSummary(session.config)
  return result


def addJunitSummary(config: pytest.Config) -> None:
  """testsuite 전역 속성을 추가한다. 값은 실행 모드, TC ID, 실행 식별값뿐이다."""
  path = config.stash.get(JUNIT_PATH_KEY, None)
  if path is None:
    return
  entries = [(recording.RUN_MODE, RUN_MODE_LABELS[getRunMode(config)])]
  summary = getSummary(config)
  if summary is not None:
    entries.append(("targetTcIds", ",".join(summary.targetTcIds)))
    entries.append(("notExecutedTcIds", ",".join(summary.notExecutedTcIds)))
  if RUN_ID_KEY in config.stash:
    entries.append((run_marker.RUN_ID_PROPERTY, config.stash[RUN_ID_KEY]))
  try:
    tree = ElementTree.parse(path)
    suite = tree.getroot().find("testsuite")
    properties = suite.find("properties")
    if properties is None:
      properties = ElementTree.Element("properties")
      suite.insert(0, properties)
    for name, value in entries:
      ElementTree.SubElement(properties, "property", name=name, value=value)
    tree.write(path, encoding="utf-8", xml_declaration=True)
  except (OSError, ElementTree.ParseError) as error:
    # 요약이 빠진 리포트를 정상 결과로 취급하지 않도록 실패를 알린다.
    LOGGER.error("JUnit XML에 실행 요약을 추가하지 못함 오류=%s", type(error).__name__)
    raise


@pytest.hookimpl(optionalhook=True)
def pytest_html_report_title(report) -> None:
  report.title = f"{report.title} - API 자동화 결과"


@pytest.hookimpl(optionalhook=True)
def pytest_html_results_summary(prefix: list, session: pytest.Session) -> None:
  lines = [f"실행 모드: {RUN_MODE_LABELS[getRunMode(session.config)]}"]
  summary = getSummary(session.config)
  if summary is not None:
    lines = [getSummaryTitle(session.config), *recording.formatSummary(summary)]
  prefix.extend(f"<p>{escape(line)}</p>" for line in lines)
  runId = session.config.stash.get(RUN_ID_KEY, None)
  if runId is not None:
    mode = getRunMode(session.config)
    prefix.append(run_marker.formatHtmlMarker(mode, runId, RUN_MODE_LABELS[mode]))


HTML_COLUMNS = (
  ("tcId", "TC ID"),
  ("qaResult", "QA Result"),
  ("judgementStatus", "판정 상태"),
  ("reason", "원인 / 사유"),
  ("apiId", "API ID"),
  ("riskId", "Risk ID"),
)


@pytest.hookimpl(optionalhook=True)
def pytest_html_results_table_header(cells: list) -> None:
  cells[2:2] = [f"<th>{title}</th>" for _, title in HTML_COLUMNS]


@pytest.hookimpl(optionalhook=True)
def pytest_html_results_table_row(report, cells: list) -> None:
  values: dict[str, list[str]] = {}
  for name, value in getattr(report, "user_properties", []):
    if name in recording.RESERVED_PROPERTY_NAMES and value:
      values.setdefault(name, []).append(str(value))
  # TC 테스트가 아닌 행의 속성은 판정 값으로 표시하지 않는다.
  if recording.TC_ID not in values or recording.EXECUTION_STATUS not in values:
    values = {}
  detail = [
    *values.get(recording.CAUSE, []),
    *values.get(recording.REASON, []),
    *(f"미검증 {item}" for item in values.get(recording.UNVERIFIED, [])),
    *(f"실행 오류 {item}" for item in values.get(recording.EXECUTION_ERROR, [])),
  ]
  values["reason"] = [" / ".join(detail)] if detail else []
  cells[2:2] = [
    f'<td class="col-{name}">{escape(" ".join(values.get(name, [])) or "-")}</td>'
    for name, _ in HTML_COLUMNS
  ]
