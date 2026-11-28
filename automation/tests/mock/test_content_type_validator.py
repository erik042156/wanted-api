"""Content-Type 미디어 타입 검증의 Mock 검증(AUTOMATION_GUIDE 8.5절)."""

import pytest
from requests.structures import CaseInsensitiveDict

from validators.content_type_validator import findContentTypeViolations
from validators.type_validator import Violation

EXPECTED = "application/json"
PATH = "headers.Content-Type"


@pytest.mark.parametrize(
  "value",
  [
    "application/json",
    "Application/JSON",
    "application/json; charset=utf-8",
    "application/json;charset=UTF-8; profile=x",
    "  application/json  ; charset=utf-8",
  ],
)
@pytest.mark.parametrize("name", ["Content-Type", "content-type", "CONTENT-TYPE"])
def test_matchingMediaTypeHasNoViolation(name, value):
  assert findContentTypeViolations({name: value}, EXPECTED) == ()
  assert findContentTypeViolations(CaseInsensitiveDict({name: value}), EXPECTED) == ()


@pytest.mark.parametrize(
  "value, actual",
  [
    ("text/html", "text/html"),
    ("text/json", "text/json"),
    ("application/problem+json", "application/problem+json"),
    ("application/json-seq", "application/json-seq"),
    ("application/jsonx; charset=utf-8", "application/jsonx"),
    ("text/html; type=application/json", "text/html"),
    ("application/json, text/html", "application/json, text/html"),
    ("", "빈 값"),
    ("; charset=utf-8", "빈 값"),
  ],
)
def test_otherMediaTypeIsViolation(value, actual):
  assert findContentTypeViolations({"Content-Type": value}, EXPECTED) == (
    Violation(PATH, EXPECTED, actual),
  )


@pytest.mark.parametrize("headers", [None, {}, {"Content-Length": "2"}])
def test_missingHeaderIsViolation(headers):
  assert findContentTypeViolations(headers, EXPECTED) == (
    Violation(PATH, EXPECTED, "필드 미존재"),
  )


def test_longActualValueIsTruncated():
  [violation] = findContentTypeViolations({"Content-Type": "x/" + "y" * 500}, EXPECTED)
  assert len(violation.actual) == 100
