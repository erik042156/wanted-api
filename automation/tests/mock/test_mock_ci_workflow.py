"""Mock CI Workflow와 검증 버전 고정 파일의 구조 검증(AUTOMATION_GUIDE 14, 16.4절).

파일을 읽어 필수 구성과 금지 항목, 설치 버전을 확인한다. GitHub에서의 동작, Action의 입력 해석, SHA와
태그의 대응은 확인하지 못한다.
"""

import re
import shlex
from collections.abc import Iterator
from importlib import metadata
from pathlib import Path

import pytest
import yaml
from packaging.markers import default_environment
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT_DIR = Path(__file__).resolve().parents[3]
WORKFLOW_DIR = ROOT_DIR / ".github" / "workflows"
WORKFLOW_PATH = WORKFLOW_DIR / "mock-ci.yml"
REQUIREMENTS_PATH = ROOT_DIR / "requirements.txt"
CONSTRAINTS_PATH = ROOT_DIR / "constraints-ci.txt"

# 2026-11-28에 확인해 전달받은 Action의 커밋 SHA와 태그
CHECKOUT = ("actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1", "v7.0.1")
SETUP_PYTHON = ("actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0", "v7.1.0")
UPLOAD = ("actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9", "v7.0.2")

NOT_CANCELLED = "${{ !cancelled() }}"
REPORT_ENV = {
  "PYTEST_EXIT_CODE": "${{ steps.pytest.outputs.exit_code }}",
  "REPORT_RUN_ID": "${{ steps.prepare.outputs.run_id }}",
}
PREPARE_SCRIPT = 'python -m reporting.run_marker >> "${GITHUB_OUTPUT}"'
# pytest 프로세스에 전달하지 않는 환경변수
WITHHELD_VARIABLES = (
  "GITHUB_OUTPUT", "GITHUB_ENV", "GITHUB_PATH", "GITHUB_STEP_SUMMARY", "GITHUB_STATE",
)
UPLOAD_PATHS = ["automation/reports/mock/report.html", "automation/reports/mock/junit.xml"]
PYTEST_SCRIPT = (
  "set +e\n"
  'output_file="${GITHUB_OUTPUT}"\n'
  "env -u GITHUB_OUTPUT -u GITHUB_ENV -u GITHUB_PATH -u GITHUB_STEP_SUMMARY -u GITHUB_STATE \\\n"
  "  python -m pytest --report\n"
  "code=$?\n"
  'echo "exit_code=${code}" > "${output_file}"\n'
  'exit "${code}"\n'
)


def _reportingCommand(module: str, option: str = "") -> str:
  command = (
    f'python -m reporting.{module} --pytest-exit-code "${{PYTEST_EXIT_CODE}}" '
    '--run-id "${REPORT_RUN_ID}"'
  )
  return f"{command} --check {option}" if option else command


# 이름(name)을 뺀 단계의 전체 구성. 순서가 같아야 한다.
EXPECTED_STEPS = [
  {"uses": CHECKOUT[0], "with": {"persist-credentials": False}},
  {"uses": SETUP_PYTHON[0], "with": {"python-version": "3.12"}},
  {
    "run": "python -m pip install --disable-pip-version-check --only-binary=:all: "
    "-r requirements.txt -c constraints-ci.txt"
  },
  {"id": "prepare", "working-directory": "automation", "run": PREPARE_SCRIPT},
  {"id": "pytest", "timeout-minutes": 15, "working-directory": "automation", "run": PYTEST_SCRIPT},
  {
    "id": "gate",
    "if": NOT_CANCELLED,
    "working-directory": "automation",
    "env": REPORT_ENV,
    "run": _reportingCommand("report_gate", "upload"),
  },
  {
    "if": "${{ !cancelled() && steps.gate.outcome == 'success' }}",
    "uses": UPLOAD[0],
    "with": {
      "name": "mock-report",
      "path": "".join(f"{path}\n" for path in UPLOAD_PATHS),
      "if-no-files-found": "error",
      "retention-days": 7,
    },
  },
  {
    "if": NOT_CANCELLED,
    "working-directory": "automation",
    "env": REPORT_ENV,
    "run": _reportingCommand("slack_message"),
  },
  {
    "if": NOT_CANCELLED,
    "working-directory": "automation",
    "env": REPORT_ENV,
    "run": _reportingCommand("report_gate", "success"),
  },
]

# 키와 값 어디에도 있으면 안 되는 문자열(소문자로 비교)
FORBIDDEN_TEXTS = (
  "secrets",
  "--live",
  "--capture",
  "--debug",
  "--noconftest",
  "--confcutdir",
  "pytest_addopts",
  "pytest_debug",
  "webhook",
  "slack_sender",
  "continue-on-error",
)
# -s, -vs처럼 s가 들어간 짧은 옵션 묶음
_SHORT_S = re.compile(r"-[A-Za-z]*s[A-Za-z]*")
_USES_LINE = re.compile(r"^\s*(?:-\s+)?uses:\s*(\S+)(?:\s+#\s*(\S+))?\s*$", re.MULTILINE)
_PINNED = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}")


def _walkTexts(node: object) -> Iterator[str]:
  if isinstance(node, dict):
    for key, value in node.items():
      yield str(key)
      yield from _walkTexts(value)
  elif isinstance(node, list):
    for item in node:
      yield from _walkTexts(item)
  else:
    yield str(node)


def loadWorkflow(text: str) -> dict:
  """YAML 1.1은 따옴표 없는 on 키를 True로 읽으므로 'on'으로 되돌린다."""
  data = yaml.safe_load(text)
  if True in data:
    if "on" in data:
      raise ValueError("on 키가 중복됨")
    data["on"] = data.pop(True)
  return data


def _findScriptViolations(script: str) -> list[str]:
  violations = []
  if "${{" in script:
    violations.append("run에 표현식 삽입")
  tokens = shlex.split(script.replace("\n", " ; "))
  if any(_SHORT_S.fullmatch(token) for token in tokens):
    violations.append("금지: -s")
  for index, token in enumerate(tokens):
    following = tokens[index + 1] if index + 1 < len(tokens) else ""
    if token.startswith("-pno:") or (token == "-p" and following.startswith("no:")):
      violations.append("금지: -p no:")
  return violations


def findWorkflowViolations(text: str) -> list[str]:
  """승인된 구성과 다른 점을 반환한다. 비어 있으면 일치한다."""
  data = loadWorkflow(text)
  violations = []
  if set(data) != {"name", "on", "permissions", "concurrency", "jobs"}:
    violations.append("최상위 항목")
  if data.get("on") != {"push": None, "pull_request": None, "workflow_dispatch": None}:
    violations.append("트리거")
  if data.get("permissions") != {"contents": "read"}:
    violations.append("permissions")
  if data.get("concurrency") != {
    "group": "${{ github.workflow }}-${{ github.ref }}",
    "cancel-in-progress": True,
  }:
    violations.append("concurrency")
  everything = "\n".join(_walkTexts(data)).lower()
  violations.extend(f"금지: {word}" for word in FORBIDDEN_TEXTS if word in everything)

  jobs = data.get("jobs") or {}
  if set(jobs) != {"mock"}:
    violations.append("job 목록")
  for job in jobs.values():
    if set(job) != {"if", "runs-on", "timeout-minutes", "defaults", "steps"}:
      violations.append("job 항목")
    if job.get("if") != "${{ vars.MOCK_CI_ENABLED == 'true' }}":
      violations.append("활성화 조건")
    if job.get("runs-on") != "ubuntu-24.04":
      violations.append("러너")
    if job.get("timeout-minutes") != 25:
      violations.append("job timeout")
    if job.get("defaults") != {"run": {"shell": "bash"}}:
      violations.append("shell")
    steps = job.get("steps") or []
    for step in steps:
      if "uses" in step and not _PINNED.fullmatch(step["uses"]):
        violations.append("SHA 고정")
      if "run" in step:
        violations.extend(_findScriptViolations(step["run"]))
    # folded scalar의 끝 개행 유무는 구성의 차이가 아니다. 여러 줄 스크립트와 업로드 경로는 그대로 비교한다.
    actual = [{key: value for key, value in step.items() if key != "name"} for step in steps]
    if actual != EXPECTED_STEPS:
      violations.append("단계 구성")
  if _USES_LINE.findall(text) != [CHECKOUT, SETUP_PYTHON, UPLOAD]:
    violations.append("Action 태그 주석")
  return violations


@pytest.fixture(scope="module")
def workflowText() -> str:
  return WORKFLOW_PATH.read_text(encoding="utf-8")


def test_workflowMatchesApprovedStructure(workflowText):
  assert findWorkflowViolations(workflowText) == []


def test_mockWorkflowIsTheOnlyWorkflow():
  assert sorted(path.name for path in WORKFLOW_DIR.iterdir()) == [
    "mock-ci.yml", "slack-verify.yml",
  ]


def test_uploadListsOnlyTwoReportFiles(workflowText):
  steps = loadWorkflow(workflowText)["jobs"]["mock"]["steps"]
  uploads = [step for step in steps if step.get("uses", "").startswith("actions/upload-artifact@")]
  assert len(uploads) == 1
  assert uploads[0]["with"]["path"].splitlines() == UPLOAD_PATHS


def test_stepsRunInGateUploadPreviewResultOrder(workflowText):
  steps = loadWorkflow(workflowText)["jobs"]["mock"]["steps"]
  marks = (
    "reporting.run_marker",
    "python -m pytest --report",
    "--check upload",
    "actions/upload-artifact@",
    "reporting.slack_message",
    "--check success",
  )
  positions = [
    [i for i, step in enumerate(steps) if mark in step.get("run", step.get("uses", ""))]
    for mark in marks
  ]
  assert positions == [[3], [4], [5], [6], [7], [8]]
  assert len(steps) == 9


@pytest.mark.parametrize("variable", WITHHELD_VARIABLES)
def test_pytestProcessDoesNotReceiveStepFileVariable(workflowText, variable):
  script = loadWorkflow(workflowText)["jobs"]["mock"]["steps"][4]["run"]
  commands = shlex.split(script.replace("\\\n", " ").replace("\n", " ; "))
  pytestAt = commands.index("pytest")
  options = commands[commands.index("env"):pytestAt]
  assert ["-u", variable] in [options[index:index + 2] for index in range(len(options))]
  changed = workflowText.replace(f"-u {variable} ", "", 1)
  assert changed != workflowText
  assert "단계 구성" in findWorkflowViolations(changed)


UPLOAD_PATH_LINE = "            automation/reports/mock/junit.xml\n"
PREPARE_LINE = "        run: python -m reporting.run_marker >> \"${GITHUB_OUTPUT}\"\n"
PYTEST_LINE = "python -m pytest --report"


@pytest.mark.parametrize(
  "old, new, expected",
  [
    ("  push:\n", "  push:\n  schedule:\n    - cron: '0 23 * * *'\n", "트리거"),
    ("  pull_request:\n", "  pull_request_target:\n", "트리거"),
    ("  push:\n", "  push:\n  workflow_run:\n    workflows: [x]\n", "트리거"),
    ("  contents: read\n", "  contents: write\n", "permissions"),
    ("    runs-on:", "    permissions: write-all\n    runs-on:", "job 항목"),
    ("vars.MOCK_CI_ENABLED == 'true'", "vars.MOCK_CI_ENABLED != 'false'", "활성화 조건"),
    ("ubuntu-24.04", "ubuntu-latest", "러너"),
    ("    timeout-minutes: 25\n", "", "job timeout"),
    ("persist-credentials: false", "persist-credentials: true", "단계 구성"),
    (CHECKOUT[0], "actions/checkout@v7", "SHA 고정"),
    ("# v7.0.1", "# v7", "Action 태그 주석"),
    (PYTEST_LINE, f"{PYTEST_LINE} --live", "금지: --live"),
    (PYTEST_LINE, f"{PYTEST_LINE} -s", "금지: -s"),
    (PYTEST_LINE, f"{PYTEST_LINE} -vs", "금지: -s"),
    (PYTEST_LINE, f"{PYTEST_LINE} --capture=sys", "금지: --capture"),
    (PYTEST_LINE, f"{PYTEST_LINE} --debug", "금지: --debug"),
    (PYTEST_LINE, f"{PYTEST_LINE} --noconftest", "금지: --noconftest"),
    (PYTEST_LINE, f"{PYTEST_LINE} --confcutdir=.", "금지: --confcutdir"),
    (PYTEST_LINE, f"{PYTEST_LINE} -p no:reportPrivacy", "금지: -p no:"),
    (PYTEST_LINE, f"{PYTEST_LINE} -pno:reportPrivacy", "금지: -p no:"),
    (PYTEST_LINE, f"PYTEST_ADDOPTS=-q {PYTEST_LINE}", "금지: pytest_addopts"),
    (PYTEST_LINE, f"PYTEST_DEBUG=1 {PYTEST_LINE}", "금지: pytest_debug"),
    (PYTEST_LINE, 'echo "${{ github.head_ref }}"', "run에 표현식 삽입"),
    ("steps.pytest.outputs.exit_code }}", "secrets.TOKEN }}", "금지: secrets"),
    ("set +e\n", "set -e\n", "단계 구성"),
    ('exit "${code}"', "exit 0", "단계 구성"),
    ("--check success", "--check success || true", "단계 구성"),
    (PREPARE_LINE, "        run: 'true'\n", "단계 구성"),
    ("        id: prepare\n", "        id: prepare\n        if: ${{ false }}\n", "단계 구성"),
    ('--run-id "${REPORT_RUN_ID}" --check upload', "--check upload", "단계 구성"),
    ("steps.prepare.outputs.run_id", "steps.pytest.outputs.run_id", "단계 구성"),
    ('> "${output_file}"', '>> "${output_file}"', "단계 구성"),
    ('> "${output_file}"', '> "${GITHUB_OUTPUT}"', "단계 구성"),
    ("steps.gate.outcome == 'success'", "steps.gate.outcome != 'skipped'", "단계 구성"),
    ("if: ${{ !cancelled() }}", "if: ${{ always() }}", "단계 구성"),
    ("        id: gate\n", "        id: gate\n        continue-on-error: true\n",
     "금지: continue-on-error"),
    (UPLOAD_PATH_LINE, f"{UPLOAD_PATH_LINE}            automation/reports/\n", "단계 구성"),
    ("retention-days: 7", "retention-days: 90", "단계 구성"),
    ("if-no-files-found: error", "if-no-files-found: warn", "단계 구성"),
    ("    steps:\n", "    steps:\n      - uses: other/action@" + "0" * 40 + "\n", "단계 구성"),
  ],
)
def test_forbiddenChangeIsDetected(workflowText, old, new, expected):
  assert old in workflowText
  assert expected in findWorkflowViolations(workflowText.replace(old, new, 1))


def test_quotedOnKeyIsReadAsTriggers(workflowText):
  quoted = workflowText.replace("\non:\n", '\n"on":\n', 1)
  assert quoted != workflowText
  assert findWorkflowViolations(quoted) == []


def _readLines(path: Path) -> list[str]:
  lines = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
  return [line for line in lines if line and not line.startswith("#")]


def readPins() -> dict[str, str]:
  pins: dict[str, str] = {}
  for line in _readLines(CONSTRAINTS_PATH):
    match = re.fullmatch(r"([A-Za-z0-9_.-]+)==([0-9][A-Za-z0-9.+!]*)", line)
    assert match, f"고정 파일은 '이름==버전'만 허용: {line}"
    name = canonicalize_name(match[1])
    assert name not in pins, f"고정 파일에 중복: {name}"
    pins[name] = match[2]
  return pins


def _dependencyClosure(environment: dict[str, str]) -> set[str]:
  """requirements.txt에서 출발한 의존성 전체. 설치된 패키지의 metadata를 따라간다."""
  pending = [Requirement(line) for line in _readLines(REQUIREMENTS_PATH)]
  found: set[str] = set()
  while pending:
    requirement = pending.pop()
    assert not requirement.extras, "extras를 쓰면 이 검사를 함께 갱신한다"
    name = canonicalize_name(requirement.name)
    if name in found:
      continue
    found.add(name)
    for text in metadata.requires(name) or []:
      child = Requirement(text)
      if child.marker is None or child.marker.evaluate({**environment, "extra": ""}):
        pending.append(child)
  return found


def test_installedVersionsMatchPins():
  pins = readPins()
  assert {name: metadata.version(name) for name in pins} == pins


def test_requirementsAreSatisfiedByPins():
  pins = readPins()
  requirements = [Requirement(line) for line in _readLines(REQUIREMENTS_PATH)]
  unsatisfied = [
    str(item)
    for item in requirements
    if pins.get(canonicalize_name(item.name)) is None
    or not item.specifier.contains(pins[canonicalize_name(item.name)])
  ]
  assert unsatisfied == []
  assert f"PyYAML=={pins['pyyaml']}" in _readLines(REQUIREMENTS_PATH)


@pytest.mark.parametrize(
  "overrides",
  [
    {},
    {
      "os_name": "posix",
      "sys_platform": "linux",
      "platform_system": "Linux",
      "platform_machine": "x86_64",
    },
  ],
  ids=["current", "linux"],
)
def test_pinsCoverExactlyTheDependencyClosure(overrides):
  # linux 항목은 설치된 패키지의 환경 표시를 Linux 값으로 평가한다. Linux에서의 설치 확인은 아니다.
  assert _dependencyClosure({**default_environment(), **overrides}) == set(readPins())
