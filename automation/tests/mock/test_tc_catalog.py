"""TC 카탈로그와 승인 문서의 일치 검증(AUTOMATION_GUIDE 5.4절). 승인 문서는 읽기만 한다."""

import ast
import re
from pathlib import Path

import pytest

from config.tc_catalog import TC_CATALOG
from support.result_recorder import extractTcId

API_TEST_DIR = Path(__file__).resolve().parents[1] / "api"
DOCS_DIR = Path(__file__).resolve().parents[3] / "docs"
TC_DOCUMENT = DOCS_DIR / "tc" / "api-tc.md"
SCOPE_DOCUMENT = DOCS_DIR / "automation" / "automation-scope.md"


def splitRow(line: str) -> list[str]:
  return [cell.strip() for cell in line.strip().strip("|").split("|")]


def readTcTable(path: Path, requiredColumns: set[str]) -> dict[str, dict[str, str]]:
  """첫 열이 'ID' 또는 'TC ID'이고 필요한 열을 모두 가진 표의 행을 TC ID별로 반환한다."""
  rows: dict[str, dict[str, str]] = {}
  header = None
  for line in path.read_text(encoding="utf-8").splitlines():
    if not line.startswith("|"):
      header = None
      continue
    cells = splitRow(line)
    if header is None:
      header = cells if cells[0] in ("ID", "TC ID") and requiredColumns <= set(cells) else []
    elif header and re.fullmatch(r"TC-API-[0-9]{3}", cells[0]):
      assert len(cells) == len(header), f"{path.name} 열 수 불일치: {cells[0]}"
      assert cells[0] not in rows, f"{path.name} TC 행 중복: {cells[0]}"
      rows[cells[0]] = dict(zip(header, cells))
  return rows


def splitIds(text: str) -> tuple[str, ...]:
  return tuple(item.strip() for item in text.split(",") if item.strip())


@pytest.fixture(scope="module")
def tcRows():
  return readTcTable(TC_DOCUMENT, {"API ID", "Risk ID"})


@pytest.fixture(scope="module")
def scopeRows():
  return readTcTable(SCOPE_DOCUMENT, {"API ID", "Risk ID", "분류", "CI 구분"})


def test_documentTablesAreRead(tcRows, scopeRows):
  # 문서의 TC 36건을 모두 읽지 못하면 대조가 비어 통과할 수 있다.
  assert len(tcRows) == len(scopeRows) == 36


def test_catalogIsNotEmptyAndKeyedByTcId():
  assert TC_CATALOG
  assert all(tcId == entry.tcId for tcId, entry in TC_CATALOG.items())


def test_catalogContainsExactlyImplementedTcs():
  implemented = sorted(
    extractTcId(ast.get_docstring(node, clean=False))
    for path in API_TEST_DIR.rglob("test_*.py")
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
    if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
  )
  assert implemented == sorted(TC_CATALOG)


@pytest.mark.parametrize("tcId", sorted(TC_CATALOG))
def test_catalogMatchesTcDocument(tcRows, tcId):
  entry, row = TC_CATALOG[tcId], tcRows[tcId]
  assert entry.apiIds == splitIds(row["API ID"])
  assert entry.riskIds == splitIds(row["Risk ID"])


@pytest.mark.parametrize("tcId", sorted(TC_CATALOG))
def test_catalogMatchesScopeDocument(scopeRows, tcId):
  entry, row = TC_CATALOG[tcId], scopeRows[tcId]
  assert entry.apiIds == splitIds(row["API ID"])
  assert entry.riskIds == splitIds(row["Risk ID"])
  assert (entry.classification, entry.ciGroup) == (row["분류"], row["CI 구분"])
