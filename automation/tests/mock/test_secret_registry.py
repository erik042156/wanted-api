"""비밀값 등록과 치환의 Mock 검증. 모든 비밀값은 가짜 시험 값이다."""

import base64
import html
import io
import json
import logging
import re
from urllib.parse import quote, quote_plus

import pytest

from support.logging_setup import configureLogging
from support.masking import MASK, maskData, maskText
from support.secret_registry import (
  MIN_SECRET_LENGTH,
  SECRETS,
  SecretRegistrationError,
  SecretRegistry,
  registerSecret,
)

# 인코딩에 따라 모양이 달라지도록 특수 문자를 포함한 가짜 값
SECRET = "Zq7/Lm+0 \"x\"&<k>\\9=값Pw"
PLAIN = "Zk3vQ9pLm7Xw2RtY"


@pytest.fixture(autouse=True)
def isolatedSecrets():
  snapshot = SECRETS.snapshot()
  yield
  SECRETS.restore(snapshot)


ENCODINGS = {
  "raw": lambda s: s,
  "percentAll": lambda s: quote(s, safe=""),
  "percentPath": lambda s: quote(s),
  "percentPlus": lambda s: quote_plus(s),
  "percentLower": lambda s: re.sub(
    "%[0-9A-F]{2}", lambda match: match.group(0).lower(), quote(s, safe="")
  ),
  "base64": lambda s: base64.b64encode(s.encode()).decode(),
  "base64Offset1": lambda s: base64.b64encode(f"a{s}".encode()).decode(),
  "base64Offset2": lambda s: base64.b64encode(f"ab{s}tail".encode()).decode(),
  "base64UrlSafe": lambda s: base64.urlsafe_b64encode(f"id:{s}".encode()).decode(),
  "hex": lambda s: s.encode().hex(),
  "hexUpper": lambda s: s.encode().hex().upper(),
  "htmlEscape": html.escape,
  "htmlNoQuote": lambda s: html.escape(s, quote=False),
  "json": lambda s: json.dumps(s),
  "jsonUnicode": lambda s: json.dumps(s, ensure_ascii=False),
  "jsonTwice": lambda s: json.dumps(json.dumps({"v": s})),
  "repr": repr,
  "bytesRepr": lambda s: repr(s.encode()),
  "unicodeEscape": lambda s: s.encode("unicode_escape").decode(),
}


@pytest.mark.parametrize("encoding", ENCODINGS)
def test_encodedFormIsMasked(encoding):
  text = f"앞 {ENCODINGS[encoding](PLAIN)} 뒤"
  special = f"앞 {ENCODINGS[encoding](SECRET)} 뒤"
  registerSecret(PLAIN)
  registerSecret(SECRET)
  for encoded in (text, special):
    masked = SECRETS.mask(encoded, MASK)
    assert MASK in masked
    assert masked.startswith("앞 ") and masked.endswith(" 뒤")
  assert PLAIN not in maskText(text)
  assert SECRET not in maskText(special)


@pytest.mark.parametrize("start", [0, 3, len(PLAIN) - MIN_SECRET_LENGTH])
def test_fragmentOfMinimumLengthIsMasked(start):
  registerSecret(PLAIN)
  fragment = PLAIN[start : start + MIN_SECRET_LENGTH]
  assert maskText(f"[{fragment}]") == f"[{MASK}]"
  # 최소 길이 미만의 조각은 처리 범위 밖이다.
  assert maskText(f"[{fragment[:-1]}]") == f"[{fragment[:-1]}]"


def test_shortenedOutputIsMasked():
  registerSecret(PLAIN * 4)
  shortened = f"'{(PLAIN * 4)[:20]}...{(PLAIN * 4)[-20:]}'"
  assert maskText(shortened) == f"'{MASK}...{MASK}'"


@pytest.mark.parametrize("maxLength", range(1, 40))
def test_registeredValueIsMaskedBeforeTruncation(maxLength):
  registerSecret(PLAIN)
  text = f"prefix {PLAIN} suffix"
  for keepEnd in (False, True):
    masked = maskText(text, maxLength=maxLength, keepEnd=keepEnd)
    assert PLAIN[:4] not in masked and PLAIN[-4:] not in masked


def test_structuresAreMasked():
  registerSecret(PLAIN)
  registerSecret("8231457790")
  original = {
    "note": PLAIN,
    PLAIN: [8231457790, ("x", PLAIN)],
    8231457790: ValueError(PLAIN),
    "json": json.dumps({"v": 8231457790}),
    "other": 12345678,
    "flag": True,
  }
  masked = maskData(original)
  assert PLAIN not in repr(masked) and "8231457790" not in repr(masked)
  assert (masked["other"], masked["flag"]) == (12345678, True)
  assert original["note"] == PLAIN


def test_unregisteredTextIsUnchanged():
  registerSecret(PLAIN)
  assert maskText("data[0].id 기대 Number, 실제 null") == "data[0].id 기대 Number, 실제 null"


@pytest.mark.parametrize(
  "value", ["", "   ", "short12", "  ab  cd ", None, 12345678, b"\xff" * 10, ["listvalue1"]]
)
def test_unregistrableValueIsRejected(value):
  before = SECRETS.snapshot()
  with pytest.raises(SecretRegistrationError) as info:
    registerSecret(value)
  assert SECRETS.snapshot() == before
  if isinstance(value, str) and value.strip():
    assert value.strip() not in str(info.value)


def test_minimumLengthAndBytesAreAccepted():
  registerSecret("abcd1234")
  registerSecret(b"bytes-secret-77")
  assert maskText("abcd1234 / bytes-secret-77") == f"{MASK} / {MASK}"


def test_surroundingSpaceIsIgnored():
  registerSecret(f"  {PLAIN}\n")
  assert maskText(f"값={PLAIN};") == f"값={MASK};"


def test_unregisterAffectsOnlyOwnRegistration():
  registry = SecretRegistry()
  first = registry.register(PLAIN)
  second = registry.register(PLAIN)
  first()
  first()
  assert registry.contains(PLAIN)
  second()
  assert not registry.contains(PLAIN)
  assert PLAIN not in repr(registry)


def test_registeredValueDoesNotReachLogs(unmaskedFactory, caplog):
  registerSecret(PLAIN)
  restore = configureLogging()
  stream = io.StringIO()
  handler = logging.StreamHandler(stream)
  logger = logging.getLogger("tests.mock.registry")
  logger.addHandler(handler)
  try:
    logger.error("값 %s %s", PLAIN, {"x": [PLAIN]})
    try:
      raise RuntimeError(PLAIN)
    except RuntimeError:
      logger.exception("실패 %s", PLAIN)
  finally:
    logger.removeHandler(handler)
    restore()
  assert PLAIN not in caplog.text + stream.getvalue()
  assert MASK in stream.getvalue()
