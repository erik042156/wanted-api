"""Slack 발송 시험 Workflow(slack-verify.yml)의 구조 검증(AUTOMATION_GUIDE 16.4절 7A-S).

파일을 읽어 트리거, 실행 조건, Secret 위치, 금지 항목을 확인한다. 발송 외의 단계는 test_mock_ci_workflow가
확인하는 mock-ci.yml의 단계와 같아야 한다. GitHub의 표현식 평가, 저장소 변수, concurrency와 Secret 전달의
실제 동작은 확인하지 못한다.
"""

import re
import shlex
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml

ROOT_DIR = Path(__file__).resolve().parents[3]
WORKFLOW_DIR = ROOT_DIR / ".github" / "workflows"
WORKFLOW_PATH = WORKFLOW_DIR / "slack-verify.yml"
MOCK_WORKFLOW_PATH = WORKFLOW_DIR / "mock-ci.yml"

JOB_CONDITION = (
  "${{ github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main' "
  "&& vars.SLACK_VERIFY_RUN == format('{0}', github.run_number) && github.run_attempt == 1 }}"
)
SECRET_EXPRESSION = "${{ secrets.SLACK_WEBHOOK_URL }}"
SEND_STEP = {
  "if": "${{ success() }}",
  "timeout-minutes": 2,
  "working-directory": "automation",
  "env": {
    "SLACK_WEBHOOK_URL": SECRET_EXPRESSION,
    "PYTEST_EXIT_CODE": "${{ steps.pytest.outputs.exit_code }}",
    "REPORT_RUN_ID": "${{ steps.prepare.outputs.run_id }}",
  },
  "run": 'python -m notify.send_slack --pytest-exit-code "${PYTEST_EXIT_CODE}" '
  '--run-id "${REPORT_RUN_ID}"',
}
# 발송 단계는 알림 미리보기 뒤, 성공 판정 앞이다.
SEND_INDEX = 8
ACTIONS = [
  ("actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1", "v7.0.1"),
  ("actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0", "v7.1.0"),
  ("actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9", "v7.0.2"),
]
FORBIDDEN_TEXTS = (
  "--live", "--capture", "--debug", "--noconftest", "--confcutdir", "pytest_addopts",
  "pytest_debug", "continue-on-error", "toJSON(".lower(), "github.token",
)
# set -x, set -eux, set -o xtrace, bash -x
_TRACE = re.compile(r"(\bset\s+-[A-Za-z]*x)|(\bxtrace\b)|(\bbash\s+-[A-Za-z]*x)")
_SHORT_S = re.compile(r"-[A-Za-z]*s[A-Za-z]*")
_USES_LINE = re.compile(r"^\s*(?:-\s+)?uses:\s*(\S+)(?:\s+#\s*(\S+))?\s*$", re.MULTILINE)


def loadWorkflow(text: str) -> dict:
  """YAML 1.1은 따옴표 없는 on 키를 True로 읽으므로 'on'으로 되돌린다."""
  data = yaml.safe_load(text)
  if True in data:
    if "on" in data:
      raise ValueError("on 키가 중복됨")
    data["on"] = data.pop(True)
  return data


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


def _withoutNames(steps: list[dict]) -> list[dict]:
  return [{key: value for key, value in step.items() if key != "name"} for step in steps]


def _expectedSteps() -> list[dict]:
  shared = _withoutNames(
    loadWorkflow(MOCK_WORKFLOW_PATH.read_text(encoding="utf-8"))["jobs"]["mock"]["steps"]
  )
  return [*shared[:SEND_INDEX], SEND_STEP, *shared[SEND_INDEX:]]


def _strip(step: dict) -> dict:
  """folded scalar의 끝 개행 유무는 발송 단계 구성의 차이가 아니다."""
  return {**step, "run": step["run"].strip()} if "run" in step else step


def findWorkflowViolations(text: str) -> list[str]:
  """승인된 구성과 다른 점을 반환한다. 비어 있으면 일치한다."""
  data = loadWorkflow(text)
  violations = []
  if set(data) != {"name", "on", "permissions", "concurrency", "jobs"}:
    violations.append("최상위 항목")
  if data.get("on") != {"workflow_dispatch": None}:
    violations.append("트리거")
  if data.get("permissions") != {"contents": "read"}:
    violations.append("permissions")
  if data.get("concurrency") != {"group": "slack-verify", "cancel-in-progress": False}:
    violations.append("concurrency")
  everything = "\n".join(_walkTexts(data)).lower()
  violations.extend(f"금지: {word}" for word in FORBIDDEN_TEXTS if word in everything)
  # Secret 참조는 파일 전체에서 발송 단계의 한 번뿐이다.
  if everything.count("secrets") != 1:
    violations.append("Secret 참조 수")

  jobs = data.get("jobs") or {}
  if set(jobs) != {"verify"}:
    violations.append("job 목록")
  for job in jobs.values():
    if set(job) != {"if", "runs-on", "timeout-minutes", "defaults", "steps"}:
      violations.append("job 항목")
    if str(job.get("if", "")).strip() != JOB_CONDITION:
      violations.append("실행 조건")
    if job.get("runs-on") != "ubuntu-24.04":
      violations.append("러너")
    if job.get("timeout-minutes") != 25:
      violations.append("job timeout")
    if job.get("defaults") != {"run": {"shell": "bash"}}:
      violations.append("shell")
    steps = job.get("steps") or []
    for index, step in enumerate(steps):
      if SECRET_EXPRESSION in "\n".join(_walkTexts(step)) and index != SEND_INDEX:
        violations.append("Secret 위치")
      script = step.get("run", "")
      if "${{" in script:
        violations.append("run에 표현식 삽입")
      if _TRACE.search(script):
        violations.append("금지: 명령 추적")
      if any(_SHORT_S.fullmatch(token) for token in shlex.split(script.replace("\n", " ; "))):
        violations.append("금지: -s")
    actual = _withoutNames(steps)
    expected = _expectedSteps()
    if len(actual) != len(expected):
      violations.append("단계 구성")
      continue
    if _strip(actual[SEND_INDEX]) != SEND_STEP:
      violations.append("발송 단계")
    if actual[:SEND_INDEX] != expected[:SEND_INDEX] or (
      actual[SEND_INDEX + 1:] != expected[SEND_INDEX + 1:]
    ):
      violations.append("단계 구성")
  if _USES_LINE.findall(text) != ACTIONS:
    violations.append("Action SHA·태그")
  return violations


@pytest.fixture(scope="module")
def workflowText() -> str:
  return WORKFLOW_PATH.read_text(encoding="utf-8")


def test_workflowMatchesApprovedStructure(workflowText):
  assert findWorkflowViolations(workflowText) == []


def test_onlyManualTrigger(workflowText):
  assert loadWorkflow(workflowText)["on"] == {"workflow_dispatch": None}


def test_stepsRunInPreviewSendResultOrder(workflowText):
  steps = loadWorkflow(workflowText)["jobs"]["verify"]["steps"]
  marks = (
    "reporting.run_marker",
    "python -m pytest --report",
    "--check upload",
    "actions/upload-artifact@",
    "reporting.slack_message",
    "notify.send_slack",
    "--check success",
  )
  positions = [
    [i for i, step in enumerate(steps) if mark in step.get("run", step.get("uses", ""))]
    for mark in marks
  ]
  assert positions == [[3], [4], [5], [6], [7], [8], [9]]
  assert len(steps) == 10


def test_secretIsPassedOnlyToSendStep(workflowText):
  data = loadWorkflow(workflowText)
  job = data["jobs"]["verify"]
  assert "env" not in data and "env" not in job
  holders = [
    index for index, step in enumerate(job["steps"]) if "SLACK_WEBHOOK_URL" in step.get("env", {})
  ]
  assert holders == [SEND_INDEX]
  assert "notify.send_slack" in job["steps"][SEND_INDEX]["run"]


def test_mockWorkflowHasNoSecretOrSendStep():
  text = MOCK_WORKFLOW_PATH.read_text(encoding="utf-8")
  everything = "\n".join(_walkTexts(loadWorkflow(text))).lower()
  for word in ("secrets", "webhook", "notify", "send_slack", "slack_sender"):
    assert word not in everything


PYTEST_LINE = "python -m pytest --report"
SEND_NAME = "      - name: Slack 발송 시험(결과 1건, 모의 실패 1건)\n"
SECRET_LINE = f"          SLACK_WEBHOOK_URL: {SECRET_EXPRESSION}\n"


@pytest.mark.parametrize(
  "old, new, expected",
  [
    ("  workflow_dispatch:\n", "  workflow_dispatch:\n  push:\n", "트리거"),
    ("  workflow_dispatch:\n", "  workflow_dispatch:\n  pull_request:\n", "트리거"),
    ("  workflow_dispatch:\n", "  schedule:\n    - cron: '0 23 * * *'\n", "트리거"),
    ("  workflow_dispatch:\n", "  workflow_dispatch:\n    inputs:\n      x: {}\n", "트리거"),
    ("  contents: read\n", "  contents: write\n", "permissions"),
    ("    runs-on:", "    permissions: write-all\n    runs-on:", "job 항목"),
    ("    runs-on:", "    environment: x\n    runs-on:", "job 항목"),
    ("cancel-in-progress: false", "cancel-in-progress: true", "concurrency"),
    ("  group: slack-verify\n", "  group: ${{ github.run_id }}\n", "concurrency"),
    ("github.event_name == 'workflow_dispatch' && ", "", "실행 조건"),
    (" && github.ref == 'refs/heads/main'", "", "실행 조건"),
    ("&& vars.SLACK_VERIFY_RUN == format('{0}', github.run_number) ", "", "실행 조건"),
    (" && github.run_attempt == 1", "", "실행 조건"),
    ("github.run_attempt == 1", "github.run_attempt >= 1", "실행 조건"),
    ("&& vars.SLACK", "|| vars.SLACK", "실행 조건"),
    ("ubuntu-24.04", "ubuntu-latest", "러너"),
    ("    timeout-minutes: 25\n", "", "job timeout"),
    ("jobs:\n", f"env:\n  X: {SECRET_EXPRESSION}\n\njobs:\n", "Secret 참조 수"),
    ("    steps:\n", f"    env:\n      X: {SECRET_EXPRESSION}\n    steps:\n", "job 항목"),
    (
      "          REPORT_RUN_ID: ${{ steps.prepare.outputs.run_id }}\n        run: >-\n"
      "          python -m reporting.slack_message",
      f"{SECRET_LINE}        run: >-\n          python -m reporting.slack_message",
      "Secret 위치",
    ),
    ("secrets.SLACK_WEBHOOK_URL", "secrets.OTHER", "발송 단계"),
    ("if: ${{ success() }}", "if: ${{ always() }}", "발송 단계"),
    ("if: ${{ success() }}", "if: ${{ !cancelled() }}", "발송 단계"),
    ("        timeout-minutes: 2\n", "", "발송 단계"),
    ('--run-id "${REPORT_RUN_ID}"\n\n      - name: Mock CI', '--run-id x\n\n      - name: Mock CI',
     "발송 단계"),
    (SEND_NAME, f"{SEND_NAME}        continue-on-error: true\n", "금지: continue-on-error"),
    ("python -m notify.send_slack", "set -x; python -m notify.send_slack", "금지: 명령 추적"),
    ("set +e\n", "set -eux\n", "금지: 명령 추적"),
    ("set +e\n", "set -o xtrace\n", "금지: 명령 추적"),
    (PYTEST_LINE, 'echo "${{ github.head_ref }}"', "run에 표현식 삽입"),
    (PYTEST_LINE, f"{PYTEST_LINE} --live", "금지: --live"),
    (PYTEST_LINE, f"{PYTEST_LINE} -s", "금지: -s"),
    (PYTEST_LINE, f"{PYTEST_LINE} --debug", "금지: --debug"),
    ("persist-credentials: false", "persist-credentials: true", "단계 구성"),
    ("env -u GITHUB_OUTPUT -u GITHUB_ENV", "env -u GITHUB_OUTPUT", "단계 구성"),
    ("--check success", "--check success || true", "단계 구성"),
    ("retention-days: 7", "retention-days: 90", "단계 구성"),
    ("    steps:\n", "    steps:\n      - uses: other/action@" + "0" * 40 + "\n", "단계 구성"),
    (ACTIONS[0][0], "actions/checkout@v7", "Action SHA·태그"),
    ("# v7.1.0", "# v7", "Action SHA·태그"),
  ],
)
def test_forbiddenChangeIsDetected(workflowText, old, new, expected):
  assert old in workflowText
  assert expected in findWorkflowViolations(workflowText.replace(old, new, 1))
