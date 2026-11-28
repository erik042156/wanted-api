"""구현한 TC의 추적 정보 카탈로그(AUTOMATION_GUIDE 5.4절).

API ID, Risk ID, 분류, CI 구분은 이 파일 한 곳에만 표현하며 구현한 TC만 등록한다. 값의 원본은
docs/tc/api-tc.md와 docs/automation/automation-scope.md(2절)이고, 일치 여부는 Mock 검증으로 확인한다.
CI 구분은 편입 방향이며 실행 승인이 아니다.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class TcEntry:
  """TC 1건의 추적 정보. apiIds와 riskIds는 승인 문서의 표기 순서를 유지한다."""

  tcId: str
  apiIds: tuple[str, ...]
  riskIds: tuple[str, ...]
  classification: str
  ciGroup: str


_ENTRIES = (
  TcEntry("TC-API-001", ("API-001",), ("RI-API-001",), "선정", "기본"),
  TcEntry("TC-API-002", ("API-001",), ("RI-API-001",), "선정", "기본"),
  TcEntry("TC-API-003", ("API-001",), ("RI-API-002", "RI-API-004"), "조건부", "핵심"),
  TcEntry(
    "TC-API-007", ("API-001", "API-002"), ("RI-API-005", "RI-API-010"), "선정", "기본"
  ),
  TcEntry("TC-API-008", ("API-001", "API-002"), ("RI-API-005",), "선정", "기본"),
  TcEntry("TC-API-009", ("API-001", "API-002"), ("RI-API-005",), "선정", "기본"),
  TcEntry("TC-API-010", ("API-001", "API-002"), ("RI-API-006",), "선정", "기본"),
  TcEntry("TC-API-011", ("API-001", "API-002"), ("RI-API-007",), "조건부", "검토"),
  TcEntry("TC-API-012", ("API-001", "API-002"), ("RI-API-008",), "선정", "기본"),
  TcEntry("TC-API-013", ("API-001", "API-002"), ("RI-API-008",), "조건부", "검토"),
  TcEntry("TC-API-014", ("API-001", "API-002"), ("RI-API-008",), "선정", "기본"),
  TcEntry("TC-API-015", ("API-001", "API-002"), ("RI-API-008",), "조건부", "검토"),
  TcEntry(
    "TC-API-016", ("API-001", "API-002", "API-003"), ("RI-API-011",), "선정", "기본"
  ),
  TcEntry(
    "TC-API-017", ("API-001", "API-002", "API-003"), ("RI-API-011",), "선정", "기본"
  ),
  TcEntry(
    "TC-API-018", ("API-001", "API-002", "API-003"), ("RI-API-011",), "선정", "기본"
  ),
  TcEntry(
    "TC-API-019", ("API-001", "API-002", "API-003"), ("RI-API-011",), "선정", "기본"
  ),
  TcEntry(
    "TC-API-020", ("API-001", "API-002", "API-003"), ("RI-API-011",), "선정", "기본"
  ),
  TcEntry(
    "TC-API-021", ("API-001", "API-002", "API-003"), ("RI-API-011",), "선정", "기본"
  ),
  TcEntry(
    "TC-API-022", ("API-001", "API-002", "API-003"), ("RI-API-011",), "선정", "기본"
  ),
  TcEntry("TC-API-023", ("API-001", "API-002", "API-003"), ("RI-API-012",), "선정", "기본"),
  TcEntry("TC-API-024", ("API-001", "API-002", "API-003"), ("RI-API-012",), "선정", "기본"),
  TcEntry("TC-API-025", ("API-001", "API-002", "API-003"), ("RI-API-013",), "선정", "기본"),
  TcEntry(
    "TC-API-026", ("API-001", "API-002", "API-003"), ("RI-API-013",), "조건부", "검토"
  ),
  TcEntry("TC-API-027", ("API-001", "API-002", "API-003"), ("RI-API-013",), "선정", "기본"),
  TcEntry(
    "TC-API-028", ("API-001", "API-002", "API-003"), ("RI-API-013",), "조건부", "검토"
  ),
  TcEntry("TC-API-030", ("API-001", "API-002"), ("RI-API-015",), "선정", "기본"),
  TcEntry(
    "TC-API-031", ("API-001", "API-002", "API-003"), ("RI-API-016", "RI-API-012"), "조건부", "핵심"
  ),
  TcEntry(
    "TC-API-032", ("API-001", "API-002", "API-003"), ("RI-API-017",), "조건부", "핵심"
  ),
  TcEntry(
    "TC-API-033", ("API-001", "API-002", "API-003"), ("RI-API-017",), "조건부", "핵심"
  ),
  TcEntry("TC-API-034", ("API-001", "API-002"), ("RI-API-007",), "선정", "기본"),
  TcEntry("TC-API-035", ("API-001", "API-002", "API-003"), ("RI-API-011",), "선정", "기본"),
  TcEntry("TC-API-036", ("API-001", "API-002", "API-003"), ("RI-API-011",), "조건부", "검토"),
  TcEntry("TC-API-037", ("API-001", "API-002", "API-003"), ("RI-API-011",), "조건부", "검토"),
  TcEntry(
    "TC-API-038", ("API-001", "API-002", "API-003"), ("RI-API-017",), "조건부", "핵심"
  ),
  TcEntry(
    "TC-API-039", ("API-001", "API-002", "API-003"), ("RI-API-017",), "조건부", "핵심"
  ),
  TcEntry(
    "TC-API-040", ("API-001", "API-002", "API-003"), ("RI-API-017",), "조건부", "핵심"
  ),
)

TC_CATALOG = {entry.tcId: entry for entry in _ENTRIES}
