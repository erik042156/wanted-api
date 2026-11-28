"""automation 코드의 격리 규칙을 소스 분석으로 확인한다.

차단 장치는 하위 프로세스와 저수준 _socket 직접 사용에 닿지 않으므로 사용 자체를 금지한다.
동적 import처럼 소스에 이름이 드러나지 않는 사용은 이 검사로 찾을 수 없다.
"""

import ast
import configparser
from pathlib import Path

import pytest

AUTOMATION_DIR = Path(__file__).resolve().parents[2]
EXCLUDED_DIRS = {"reports", "__pycache__", ".pytest_cache"}

# 하위 프로세스, 차단 우회, Mock 실행과 분리해야 하는 모듈, 금지된 import 경로
FORBIDDEN_MODULES = {
  "subprocess",
  "multiprocessing",
  "pty",
  "_socket",
  "_posixsubprocess",
  "gspread",
  "google",
  "sheets_cli",
  "pip",
  "automation",
}
FORBIDDEN_OS_PREFIXES = ("system", "popen", "exec", "spawn", "fork", "posix_spawn")
FORBIDDEN_ATTRIBUTES = {
  "ProcessPoolExecutor",
  "create_subprocess_exec",
  "create_subprocess_shell",
  "subprocess_exec",
  "subprocess_shell",
  "runpytest_subprocess",
  "runpython",
  "popen",
}


def findViolations(source: str) -> list[str]:
  """금지된 import와 호출 이름을 'line: 이름' 형식으로 반환한다."""
  violations = []
  for node in ast.walk(ast.parse(source)):
    names = []
    if isinstance(node, ast.Import):
      names = [alias.name for alias in node.names if alias.name.split(".")[0] in FORBIDDEN_MODULES]
    elif isinstance(node, ast.ImportFrom):
      moduleName = node.module or ""
      if moduleName.split(".")[0] in FORBIDDEN_MODULES:
        names = [moduleName]
      else:
        names = [
          f"{moduleName}.{alias.name}"
          for alias in node.names
          if alias.name in FORBIDDEN_ATTRIBUTES
          or (moduleName == "os" and alias.name.startswith(FORBIDDEN_OS_PREFIXES))
        ]
    elif isinstance(node, ast.Attribute):
      ownerName = node.value.id if isinstance(node.value, ast.Name) else ""
      if (
        node.attr in FORBIDDEN_ATTRIBUTES
        or (ownerName == "os" and node.attr.startswith(FORBIDDEN_OS_PREFIXES))
        or (ownerName == "pytester" and node.attr == "run")
      ):
        names = [node.attr]
    violations.extend(f"{node.lineno}: {name}" for name in names)
  return violations


def listSourceFiles() -> list[Path]:
  return sorted(
    path
    for path in AUTOMATION_DIR.rglob("*.py")
    if not EXCLUDED_DIRS.intersection(path.relative_to(AUTOMATION_DIR).parts)
  )


def test_scanTargetsAreNotEmpty():
  relativePaths = {path.relative_to(AUTOMATION_DIR).as_posix() for path in listSourceFiles()}
  assert {
    "conftest.py", "network_guard.py", "config/settings.py", "tests/mock/conftest.py",
  } <= relativePaths


def test_automationCodeFollowsIsolationRules():
  violations = {
    path.relative_to(AUTOMATION_DIR).as_posix(): found
    for path in listSourceFiles()
    if (found := findViolations(path.read_text(encoding="utf-8")))
  }
  assert violations == {}


@pytest.mark.parametrize(
  "source",
  [
    "import subprocess",
    "from subprocess import run",
    "import multiprocessing.pool",
    "import os\nos.system('x')",
    "import os\nos.execv('x', [])",
    "from os import popen",
    "import os\nos.posix_spawn('x', [], {})",
    "from concurrent.futures import ProcessPoolExecutor",
    "import asyncio\nasyncio.create_subprocess_exec('x')",
    "def f(pytester):\n  pytester.runpytest_subprocess()",
    "def f(pytester):\n  pytester.run('x')",
    "import _socket",
    "import gspread",
    "from google.oauth2 import service_account",
    "from automation.config import settings",
  ],
)
def test_scannerDetectsForbiddenUse(source):
  assert findViolations(source)


@pytest.mark.parametrize(
  "source",
  [
    "import socket\nfrom config import settings",
    "import os\nos.path.join('a', 'b')",
    "def f(pytester):\n  pytester.runpytest_inprocess()",
    "text = 'import subprocess'",
  ],
)
def test_scannerAllowsPermittedUse(source):
  assert findViolations(source) == []


def test_pytestIniDoesNotEnableLive():
  parser = configparser.ConfigParser()
  assert parser.read(AUTOMATION_DIR / "pytest.ini", encoding="utf-8")
  assert "--live" not in parser["pytest"]["addopts"].split()
  assert parser["pytest"]["pythonpath"] == "."
