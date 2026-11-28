"""API-001 합성 Fixture(fixtures/api001)의 구성 확인(AUTOMATION_GUIDE 11.3절).

원본 Sample JSON 없이 실행한다. 여기의 구조는 Fixture를 만들 때 원본과 대조한 관찰 구조이며 API 명세나
새로운 기대결과가 아니다.
"""

import json
import re
from pathlib import Path

import pytest

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "api001"
SAMPLE_IDS = ("SAMPLE-001", "SAMPLE-002", "SAMPLE-003")
FILE_NAMES = ("response_body.json", "response_headers.json")
HEADER_NAMES = {
  "Cache-Control", "Content-Length", "Content-Type", "X-Cache", "X-Process-Time",
  "X-Wanted-Simsmode",
}


def load(sampleId: str, name: str) -> dict:
  return json.loads((FIXTURE_ROOT / sampleId / name).read_text(encoding="utf-8"))


def test_fixtureFilesAreExactlyListed():
  entries = list(FIXTURE_ROOT.rglob("*"))
  assert not FIXTURE_ROOT.is_symlink() and not any(path.is_symlink() for path in entries)
  files = {path.relative_to(FIXTURE_ROOT).as_posix() for path in entries if path.is_file()}
  # Finder가 만드는 .DS_Store는 Git 제외 대상이다.
  files = {name for name in files if Path(name).name != ".DS_Store"}
  assert files == {f"{sampleId}/{name}" for sampleId in SAMPLE_IDS for name in FILE_NAMES}


@pytest.mark.parametrize("sampleId", SAMPLE_IDS)
def test_fixtureKeepsStructureAndIsSynthetic(sampleId):
  body = load(sampleId, "response_body.json")
  assert set(body) == {"error_code", "message", "data"}
  assert body["error_code"] is None
  assert type(body["message"]) is str and body["message"]
  data = body["data"]
  assert type(data) is dict and set(data) == {"id", "title", "description"}
  # 식별값의 문자 종류(소문자와 _)를 유지하며 합성 값임이 드러나야 한다.
  assert re.fullmatch(r"zzfake_[a-z_]+", data["id"])
  for name in ("title", "description"):
    assert type(data[name]) is str and data[name].startswith("가상")
  headers = load(sampleId, "response_headers.json")
  assert set(headers) == HEADER_NAMES
  assert all(type(value) is str and value for value in headers.values())
  assert headers["Content-Type"] == "application/json"


def test_fixtureIdentifiersAreDistinct():
  identifiers = [load(sampleId, "response_body.json")["data"]["id"] for sampleId in SAMPLE_IDS]
  assert len(set(identifiers)) == len(SAMPLE_IDS)
