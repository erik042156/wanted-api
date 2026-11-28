"""Mock 검증 전용 fixture."""

import io
import itertools
import logging
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple
from xml.etree import ElementTree

import pytest
from urllib3.connectionpool import HTTPConnectionPool
from urllib3.response import HTTPResponse

from support.logging_setup import MaskingRecordFactory
from support.response_store import ResponseStore

AUTOMATION_DIR = Path(__file__).resolve().parents[2]


@pytest.fixture
def responseStore() -> ResponseStore:
  """Mock 시나리오의 응답이 섞이지 않도록 세션 fixture를 테스트마다 새 저장소로 대신한다."""
  return ResponseStore()


@pytest.fixture
def unmaskedFactory():
  """바깥 실행의 마스킹을 잠시 걷어 내 설치와 복원을 처음 상태에서 확인할 수 있게 한다."""
  outer = logging.getLogRecordFactory()
  base = outer.baseFactory if isinstance(outer, MaskingRecordFactory) else outer
  logging.setLogRecordFactory(base)
  try:
    yield base
  finally:
    logging.setLogRecordFactory(outer)


class SentRequest(NamedTuple):
  """가짜 전송 지점에 도달한 요청."""

  scheme: str
  host: str
  port: int
  method: str
  path: str
  headers: dict
  connectTimeout: float
  readTimeout: float


class FakeTransport:
  """urllib3의 실제 송신 지점(_make_request)을 대신해 요청을 기록하고 정해 둔 결과를 돌려준다.

  Requests의 Session·리다이렉트·HTTPAdapter와 urllib3의 urlopen(재시도 판단 포함)은 실제 코드를
  거친다. 준비한 결과보다 많이 전송하면 실패한다.
  """

  def __init__(self) -> None:
    self.sent: list[SentRequest] = []
    self.outcomes: list = []

  def reply(self, status: int = 200, body: bytes = b"{}", headers: dict | None = None) -> None:
    self.outcomes.append((status, body, headers or {}))

  def redirect(self, location: str, status: int = 302) -> None:
    self.reply(status, b"", {"Location": location})

  def fail(self, errorFactory) -> None:
    """errorFactory(pool, conn, path)가 만든 urllib3·OS 예외를 송신 지점에서 발생시킨다."""
    self.outcomes.append(errorFactory)

  def makeRequest(self, pool, conn, method, url, **kwargs):
    timeout = kwargs["timeout"]
    self.sent.append(
      SentRequest(
        pool.scheme, pool.host, pool.port, method, url, dict(kwargs["headers"]),
        timeout.connect_timeout, timeout._read,
      )
    )
    if not self.outcomes:
      raise AssertionError(f"준비한 것보다 많은 전송: {pool.scheme}://{pool.host}:{pool.port}")
    outcome = self.outcomes.pop(0)
    if callable(outcome):
      raise outcome(pool, conn, url)
    status, body, headers = outcome
    return HTTPResponse(
      body=io.BytesIO(body), headers=headers, status=status,
      preload_content=False, decode_content=False,
    )


@pytest.fixture
def fakeTransport(monkeypatch) -> FakeTransport:
  """송신을 가짜로 바꾼다. 바깥의 외부 통신 차단 장치는 그대로 유지된다."""
  transport = FakeTransport()

  def makeRequest(pool, conn, method, url, **kwargs):
    return transport.makeRequest(pool, conn, method, url, **kwargs)

  monkeypatch.setattr(HTTPConnectionPool, "_make_request", makeRequest)
  return transport


class FakeTransportRun:
  """TC 코드를 가짜 전송으로 실행한다고 tests/api/conftest.py에 알리는 plugin 객체."""

  runsTcWithFakeTransport = True
  # Mock 검증용 시험 값(실행값 아님)
  timeoutSeconds = 1.0

  def __init__(
    self,
    injectsNumericKey: bool = True,
    compareTargetCount: int | None = 3,
    maxCallCount: int | None = 100,
    callIntervalSeconds: float | None = 0,
    allowsExtraCandidateCall: bool | None = True,
  ) -> None:
    # 호출 상한·간격과 추가 호출 허용의 시험 값(실행값 아님). None이면 지정하지 않은 상태다.
    self.maxCallCount = maxCallCount
    self.callIntervalSeconds = callIntervalSeconds
    self.allowsExtraCandidateCall = allowsExtraCandidateCall
    # 비교 대상 수의 시험 값(실행값 아님). None이면 지정하지 않은 상태다.
    self.compareTargetCount = compareTargetCount
    # 요청마다 다른 합성 숫자 Query Key. 실제 생성 방식이 아니며 None이면 Key를 보내지 않는다.
    keys = itertools.count(1_000_000_000_001)
    self.numericQueryKeyProvider = (lambda: str(next(keys))) if injectsNumericKey else None


class ApiRun(NamedTuple):
  """tests/api를 가짜 전송으로 실행한 결과."""

  result: pytest.RunResult
  # TC ID(없으면 테스트 이름)별 (pytest 결과, 속성 이름별 값 목록, 메시지)
  cases: dict
  reportDir: Path


def readJunitCases(path: Path) -> dict:
  cases: dict = {}
  for case in ElementTree.parse(path).getroot().iter("testcase"):
    properties: dict = {}
    for item in case.findall("properties/property"):
      properties.setdefault(item.get("name"), []).append(item.get("value"))
    children = {child.tag: child for child in case}
    outcome = next((tag for tag in ("error", "failure", "skipped") if tag in children), "passed")
    failed = children.get(outcome)
    message = "" if failed is None else f"{failed.get('message', '')}\n{failed.text or ''}"
    key = properties.get("tcId", [case.get("name")])[0]
    assert key not in cases, f"같은 테스트의 결과가 둘 이상: {key}"
    cases[key] = (outcome, properties, message)
  return cases


@pytest.fixture
def runApiTests(pytester: pytest.Pytester, fakeTransport: FakeTransport):
  """실제 automation 설정과 TC 코드를 같은 프로세스에서 가짜 전송으로 실행한다.

  응답은 fakeTransport에 준비한다. 실행마다 세션 fixture(응답 저장소, Client)가 새로 만들어진다.
  targets를 생략하면 tests/api 전체를 실행하며, projectDir는 임시 프로젝트를 실행할 때 지정한다.
  바깥의 외부 통신 차단 장치는 유지된다. injectsNumericKey가 거짓이면 API-002·003의 숫자 Query Key를
  주입하지 않는다. compareTargetCount는 비교 대상 수의 시험 값이며, limits는 FakeTransportRun의 호출
  상한·간격·추가 호출 허용 시험 값이다.
  """

  def run(
    *options,
    targets: tuple[str, ...] = ("tests/api",),
    projectDir=AUTOMATION_DIR,
    injectsNumericKey: bool = True,
    compareTargetCount: int | None = 3,
    **limits,
  ) -> ApiRun:
    reportDir = Path(tempfile.mkdtemp(dir=pytester.path))
    junitPath = reportDir / "junit.xml"
    result = pytester.runpytest_inprocess(
      "-c", str(projectDir / "pytest.ini"), "--rootdir", str(projectDir),
      "-p", "no:cacheprovider", f"--junitxml={junitPath}", *options,
      *(str(projectDir / target) for target in targets),
      plugins=[FakeTransportRun(injectsNumericKey, compareTargetCount, **limits)],
    )
    cases = readJunitCases(junitPath) if junitPath.exists() else {}
    return ApiRun(result, cases, reportDir)

  return run


def makeJunit(
  cases: list,
  targets: tuple[str, ...] | None = None,
  notExecuted: tuple[str, ...] | None = None,
  runMode: str | None = "Mock 검증",
  suiteAttributes: dict | None = None,
  hostname: str = "[HOST]",
  runId: str | None = None,
) -> bytes:
  """pytest의 xunit2 형식을 따르는 합성 JUnit XML.

  cases의 항목은 (classname, name, 결과 요소 이름들, (속성 이름, 값) 목록)이며 뒤의 둘은 생략할 수 있다.
  targets의 미실행 목록을 생략하면 testcase에 tcId가 없는 대상 전체다. suiteAttributes로 건수 속성을
  바꾸며 None인 값은 속성을 없앤다. runId를 지정하면 실행 식별값 속성을 넣는다.
  """
  root = ElementTree.Element("testsuites", name="pytest tests")
  suite = ElementTree.SubElement(root, "testsuite", name="pytest", hostname=hostname)
  entries = [] if runMode is None else [("runMode", runMode)]
  if runId is not None:
    entries.append(("reportRunId", runId))
  executed = set()
  elements = []
  tags = []
  for case in cases:
    classname, name, outcomes, properties = (*case, (), ())[:4]
    element = ElementTree.Element("testcase", classname=classname, name=name, time="0.001")
    if properties:
      holder = ElementTree.SubElement(element, "properties")
      for key, value in properties:
        ElementTree.SubElement(holder, "property", name=key, value=value)
        if key == "tcId":
          executed.add(value)
    for outcome in outcomes:
      ElementTree.SubElement(element, outcome, message="합성 실패 원문")
      tags.append(outcome)
    elements.append(element)
  if targets is not None:
    missing = [tcId for tcId in targets if tcId not in executed]
    entries.append(("targetTcIds", ",".join(targets)))
    entries.append(("notExecutedTcIds", ",".join(missing if notExecuted is None else notExecuted)))
  counts = {
    "tests": len(elements), "failures": tags.count("failure"), "errors": tags.count("error"),
    "skipped": tags.count("skipped"), **(suiteAttributes or {}),
  }
  for key, value in counts.items():
    if value is not None:
      suite.set(key, str(value))
  holder = ElementTree.SubElement(suite, "properties")
  for key, value in entries:
    ElementTree.SubElement(holder, "property", name=key, value=value)
  suite.extend(elements)
  return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)


@pytest.fixture
def buildJunit():
  return makeJunit


@pytest.fixture
def nestedProject(pytester: pytest.Pytester, monkeypatch) -> pytest.Pytester:
  """실제 automation/conftest.py를 복사한 임시 프로젝트. 같은 프로세스에서 실행한다.

  차단 장치는 실제 network_guard 모듈을 plugin으로 불러온다. 임시 프로젝트의 차단 장치가 동작하지
  않아도 바깥 실행의 차단 장치가 아래에 남아 있다.
  """
  # 바깥 실행이 읽은 tests/api 모듈이 남아 있으면 임시 프로젝트의 같은 이름 파일(conftest.py 등) 대신
  # 재사용되므로, 이 테스트 동안 걷어 낸다.
  for name in [name for name in sys.modules if f"{name}.".startswith("tests.api.")]:
    monkeypatch.delitem(sys.modules, name)
  source = (AUTOMATION_DIR / "conftest.py").read_text(encoding="utf-8")
  pytester.makeconftest(source)
  pytester.makeini(
    """
    [pytest]
    addopts = --import-mode=importlib -p network_guard
    enable_assertion_pass_hook = true
    """
  )
  (pytester.path / "tests" / "mock").mkdir(parents=True)
  (pytester.path / "tests" / "api").mkdir(parents=True)
  return pytester
