"""로그와 실패 증적이 함께 사용하는 공통 마스킹(AUTOMATION_GUIDE 12~14절).

원본 객체는 변경하지 않고 마스킹한 새 값을 반환한다. 값을 먼저 마스킹한 뒤 자르므로
자르는 위치 때문에 민감한 값의 일부가 남지 않는다.

가리는 대상은 세 가지다.
- registerIdentifierPath()로 등록한 경로 형식의 식별자 구간(길이와 관계없음). 등록한 형식의 경로 밖에
  단독으로 적힌 값, 다른 형식의 경로, 경로 전체를 인코딩한 문자열은 가리지 않는다.
- 등록한 비밀값(support.secret_registry의 처리 범위)
- 정의된 민감정보 패턴: 아래 이름 목록과 형식
  - 이름: SENSITIVE_KEYWORDS(포함), SENSITIVE_EXACT_NAMES(일치). str과 bytes 이름
  - '이름: 값', '이름=값', "'이름': 값", "('이름', 값)". bytes 표기(b'..'), escape된 따옴표,
    구분 기호 다음 줄의 값 포함
  - name/value 표기: name 또는 key 항목이 민감한 이름이면 같은 객체의 value 항목
  - 인증 Header 줄(_HEADER_NAMES), URL userinfo, Webhook URL·경로, Bearer, Basic, JWT, 이메일,
    Cookie 객체 문자열
  - pytest Assertion 설명의 "where 값 = 대상.민감한이름"
  - 위 패턴이 들어 있는 문자열의 base64(1회, 표준·URL-safe)
  한 문자열에서 이름으로 알아본 값(8자 이상의 따옴표 값 또는 숫자 포함 값)은 같은 문자열의 다른
  위치에서도 가린다.

등록하지 않았고 위 패턴에도 해당하지 않는 값은 알아볼 수 없으므로 민감한 값은 등록하고, 이름이
있는 구조(dict 등)로 전달한다.
"""

import base64
import dataclasses
import json
import os
import re
from collections.abc import Iterator, Mapping
from http.cookiejar import CookieJar
from typing import Any

from support.secret_registry import MIN_SECRET_LENGTH, SECRETS

MASK = "[MASKED]"
# 기록 분량 제한. 판정 기준이 아니며 호출 시 바꿀 수 있다.
DEFAULT_MAX_LENGTH = 500
DEFAULT_MAX_ITEMS = 20
MAX_DEPTH = 10

# 구분 기호를 제거한 소문자 이름에 포함되면 민감한 항목으로 본다.
SENSITIVE_KEYWORDS = (
  "authorization",
  "cookie",
  "token",
  "secret",
  "password",
  "passwd",
  "apikey",
  "privatekey",
  "credential",
  "sessionid",
  "sessionkey",
  "webhook",
  "email",
)
# 다른 단어에 흔히 포함되는 짧은 이름은 정확히 같을 때만 민감한 항목으로 본다.
# xauth 이후는 추가 인증 Header 이름이다.
SENSITIVE_EXACT_NAMES = frozenset(
  {
    "auth", "pwd", "jwt", "sid",
    "xauth", "xauthkey", "authentication", "xauthentication", "accesskey", "xaccesskey",
    "xsession",
  }
)
# 따옴표 없이 적히면 줄 끝까지 가리는 인증 Header
_HEADER_NAMES = (
  "proxy-authorization", "authorization", "set-cookie", "cookie", "x-authentication",
  "authentication", "x-auth-token", "x-auth-key", "x-auth", "x-api-key", "x-access-key",
  "x-session-id", "x-session-key", "x-session",
)

_URL_USERINFO = re.compile(r"(://)[^/\s@'\"?#]+@")
_URL = re.compile(r"https?://[^\s'\"<>]+", re.IGNORECASE)
_WEBHOOK_PATH = re.compile(r"/services/T[\w-]+/B[\w-]+/[\w-]+")
# 따옴표 없이 적힌 인증 Header는 줄 끝까지 가린다.
_HEADER_LINE = re.compile(
  r"(?<![\w.-])((?:" + "|".join(_HEADER_NAMES) + r")[ \t]*[:=][ \t]*)(?![ \t'\"])[^\r\n]+",
  re.IGNORECASE,
)
# Cookie 객체를 문자열로 만든 형식: 이름은 임의이므로 값 위치로 알아본다.
_COOKIE_REPR = re.compile(r"(<Cookie [^=\s]+=)[^\n]*?(?= for )")
_COOKIE_OBJECT_REPR = re.compile(
  r"(\bCookie\(version=[^)\n]*?\bvalue=)(['\"])(?:\\.|(?!\2)[^\\])*\2"
)
_BEARER = re.compile(r"\b(bearer[ \t]+)[\w.~+/=-]{8,}", re.IGNORECASE)
_BASIC = re.compile(r"\b((?i:basic)[ \t]+)(?=[A-Za-z+/]*[0-9=])[A-Za-z0-9+/=]{8,}")
_JWT = re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]*")
# 값 앞의 줄바꿈과 traceback·diff 줄 머리표
_LINE_BREAK = r"(?:[ \t]*\r?\n[ \t]*(?:(?:E|[+?>|-])[ \t]+){0,3})?[ \t]*"
# escape된 따옴표의 역슬래시는 16개까지 알아본다(긴 역슬래시 열에서의 지연 방지).
# bytes 표기의 b 접두어
_BYTES_PREFIX = r"(?:[bB](?=['\"\\]))?"
# '이름: 값', '이름=값', "'이름': '값'", "('이름', '값')" 형식의 이름 부분(escape된 따옴표 포함)
_NAMED_KEY = re.compile(
  r"(?<![\w.-])(?:" + _BYTES_PREFIX
  + r"(?P<escape>\\{0,16})(?P<mark>['\"])(?P<quoted>[\w.-]+)(?P=escape)(?P=mark)[ \t]*[:=,]"
  + r"|(?P<bare>[\w.-]+)[ \t]*[:=])" + _LINE_BREAK
)
_NAMED_VALUE = re.compile(
  _BYTES_PREFIX
  + r"(?:(?P<escape>\\{1,16})(?P<mark>['\"])"
  r"(?P<escaped>(?:(?!(?<!\\)(?P=escape)(?P=mark))[^\r\n])*)"
  r"|(?P<quote>['\"])(?P<inner>(?:\\.|(?!(?P=quote))[^\\])*)(?P=quote)"
  r"|(?P<plain>[^&\s;,'\"{}\[\]()<>]+))"
)
# name/value 표기: name(key) 항목의 값(이름)과 value 항목
_NAME_FIELD = re.compile(
  r"(?<![\w.-])" + _BYTES_PREFIX
  + r"\\{0,16}['\"]?(?:name|key)\\{0,16}['\"]?[ \t]*[:=,]" + _LINE_BREAK
  + _BYTES_PREFIX + r"\\{0,16}['\"]?(?P<header>[\w.-]+)",
  re.IGNORECASE,
)
_VALUE_FIELD = re.compile(
  r"(?<![\w.-])" + _BYTES_PREFIX + r"\\{0,16}['\"]?value\\{0,16}['\"]?[ \t]*[:=,]" + _LINE_BREAK,
  re.IGNORECASE,
)
# name 항목과 value 항목을 같은 객체로 보는 최대 거리
_FIELD_DISTANCE = 300
# pytest Assertion 설명: where '값' = 대상
_INTROSPECTION = re.compile(
  r"\b(?:where|and)[ \t]+[bB]?(?P<quote>['\"])(?P<value>(?:\\.|(?!(?P=quote))[^\\\r\n])+)"
  r"(?P=quote)[ \t]*=[ \t]*(?P<target>[^\r\n]+)"
)
# 대상 표현에서 값의 이름: .이름, ['이름'], .get('이름'
_TARGET_NAME = re.compile(
  r"\.([A-Za-z_]\w*)(?![\w(])|(?:\[|\.get\()[bB]?['\"]([\w.-]+)['\"]"
)
_BASE64_TOKEN = re.compile(r"(?<![A-Za-z0-9+/_-])[A-Za-z0-9+/_-]{16,}={0,2}")
_EMAIL = re.compile(r"(?<![\w.%+-])[\w.%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")


# 식별자 한 구간. 경로·Query 구분 기호, 공백, 따옴표 전까지다(식별자는 percent 인코딩된 형태다).
_PATH_SEGMENT = r"[^/\s?#'\"<>\\]+"
_identifierPaths: dict[str, re.Pattern] = {}


def registerIdentifierPath(template: str) -> None:
  """'{}' 자리의 경로 구간을 출력에서 가리도록 등록한다. 서비스의 경로는 호출자가 전달한다.

  '{}' 뒤에 문자열이 있으면 그 문자열이 이어지는 경우만 가린다. 같은 형식의 재등록은 무시한다.
  """
  head, mark, tail = template.partition("{}")
  if not (head.startswith("/") and head.endswith("/") and mark) or "{}" in tail:
    raise ValueError("template은 '/.../{}' 형식으로 식별자 자리를 하나 지정해야 합니다.")
  follow = f"(?={re.escape(tail)})" if tail else ""
  _identifierPaths[template] = re.compile(f"({re.escape(head)}){_PATH_SEGMENT}{follow}")


def isSensitiveKey(key: object) -> bool:
  """항목 이름이 인증 정보나 개인정보를 가리키는지 확인한다."""
  if isinstance(key, bytes):
    key = key.decode("utf-8", errors="replace")
  if not isinstance(key, str):
    return False
  normalized = re.sub(r"[^a-z0-9]", "", key.lower())
  return normalized in SENSITIVE_EXACT_NAMES or any(
    keyword in normalized for keyword in SENSITIVE_KEYWORDS
  )


def truncateText(text: str, maxLength: int | None, keepEnd: bool = False) -> str:
  """maxLength를 넘는 문자열을 자르고 원래 길이를 남긴다. None이면 자르지 않는다."""
  if maxLength is None or len(text) <= maxLength:
    return text
  if maxLength < 1:
    raise ValueError("maxLength는 1 이상이어야 합니다.")
  notice = f"(총 {len(text)}자 중 일부)"
  if keepEnd:
    return f"{notice}...{text[-maxLength:]}"
  return f"{text[:maxLength]}...{notice}"


def maskText(text: str, maxLength: int | None = DEFAULT_MAX_LENGTH, keepEnd: bool = False) -> str:
  """문자열에서 등록한 비밀값과 민감정보 패턴을 가린 뒤 긴 문자열을 자른다."""
  text = SECRETS.mask(text, MASK)
  jsonText = _maskJsonText(text)
  masked = _maskPatterns(text) if jsonText is None else jsonText
  return truncateText(masked, maxLength, keepEnd)


def maskData(
  value: Any,
  maxLength: int | None = DEFAULT_MAX_LENGTH,
  maxItems: int | None = DEFAULT_MAX_ITEMS,
) -> Any:
  """중첩 구조를 복사하며 마스킹한다. 알 수 없는 객체는 내용 대신 타입 이름만 남긴다."""
  return _maskValue(value, maxLength, maxItems, 0, set())


def _maskJsonText(text: str) -> str | None:
  """JSON Object·Array 문자열이면 구조 단위로 마스킹한다. 아니면 None을 반환한다."""
  stripped = text.strip()
  if not stripped.startswith(("{", "[")):
    return None
  try:
    parsed = json.loads(stripped)
    # 길이는 호출자가 전체 문자열 기준으로 자르므로 여기서는 값을 자르지 않는다.
    return json.dumps(maskData(parsed, maxLength=None, maxItems=None), ensure_ascii=False)
  except (ValueError, RecursionError):
    # JSON이 아니면 일반 문자열 형식 검사로 처리한다.
    return None


def _maskPatterns(text: str, decodesBase64: bool = True) -> str:
  for pattern in _identifierPaths.values():
    text = pattern.sub(rf"\1{MASK}", text)
  text = _URL_USERINFO.sub(rf"\1{MASK}@", text)
  text = _URL.sub(_maskWebhookUrl, text)
  text = _WEBHOOK_PATH.sub(MASK, text)
  text = _HEADER_LINE.sub(rf"\1{MASK}", text)
  text = _COOKIE_REPR.sub(rf"\1{MASK}", text)
  text = _COOKIE_OBJECT_REPR.sub(rf"\1\2{MASK}\2", text)
  text = _BEARER.sub(rf"\1{MASK}", text)
  text = _BASIC.sub(rf"\1{MASK}", text)
  text = _JWT.sub(MASK, text)
  if decodesBase64:
    text = _BASE64_TOKEN.sub(_maskEncodedToken, text)
  text = _maskRecognizedValues(text)
  return _EMAIL.sub(MASK, text)


def _maskWebhookUrl(match: re.Match) -> str:
  url = match.group(0)
  host = url.split("://", 1)[1].split("/", 1)[0].rsplit("@", 1)[-1].lower()
  if host.startswith("hooks.") or "webhook" in url.lower():
    return MASK
  return url


def _maskEncodedToken(match: re.Match) -> str:
  """base64를 한 번 풀어 민감정보 패턴이 있으면 인코딩된 문자열 전체를 가린다."""
  token = match.group(0)
  body = token.rstrip("=").replace("-", "+").replace("_", "/")
  try:
    decoded = base64.b64decode(body + "=" * (-len(body) % 4), validate=True).decode("utf-8")
  except ValueError:
    # base64나 UTF-8 문자열이 아니면 인코딩된 문장이 아니다.
    return token
  return token if _maskPatterns(decoded, decodesBase64=False) == decoded else MASK


def _maskRecognizedValues(text: str) -> str:
  """이름으로 알아본 값의 구간을 가리고, 같은 값이 다른 위치에 있으면 함께 가린다."""
  spans = sorted(
    [*_findNamedValues(text), *_findFieldValues(text), *_findIntrospectionValues(text)]
  )
  if not spans:
    return text
  merged: list[list[int]] = []
  for start, end in spans:
    if merged and start < merged[-1][1]:
      merged[-1][1] = max(merged[-1][1], end)
    else:
      merged.append([start, end])
  parts = []
  repeated = set()
  copiedUntil = 0
  for start, end in merged:
    value = text[start:end]
    isQuoted = start > 0 and text[start - 1] in "'\""
    # 짧거나 평범한 단어까지 전체에서 지우지 않도록 따옴표 값과 숫자가 있는 값만 반복해 찾는다.
    if len(value) >= MIN_SECRET_LENGTH and (isQuoted or any(c.isdigit() for c in value)):
      if "\n" not in value and MASK not in value:
        repeated.add(value)
    parts.extend((text[copiedUntil:start], MASK))
    copiedUntil = end
  parts.append(text[copiedUntil:])
  masked = "".join(parts)
  for value in sorted(repeated, key=len, reverse=True):
    masked = masked.replace(value, MASK)
  return masked


def _findNamedValues(text: str) -> Iterator[tuple[int, int]]:
  """민감한 이름 뒤에 오는 값의 구간."""
  for keyMatch in _NAMED_KEY.finditer(text):
    if not isSensitiveKey(keyMatch.group("quoted") or keyMatch.group("bare")):
      continue
    span = _findValueSpan(text, keyMatch.end())
    if span is not None:
      yield span


def _findFieldValues(text: str) -> Iterator[tuple[int, int]]:
  """name/value 표기에서 민감한 이름과 같은 객체에 있는 value 항목의 구간."""
  for nameMatch in _NAME_FIELD.finditer(text):
    if not isSensitiveKey(nameMatch.group("header")):
      continue
    # 객체 경계('{', '}')를 넘지 않는 앞뒤 구간에서 value 항목을 찾는다.
    before = max(0, nameMatch.start() - _FIELD_DISTANCE)
    before = max(
      before,
      text.rfind("{", before, nameMatch.start()) + 1,
      text.rfind("}", before, nameMatch.start()) + 1,
    )
    after = min(len(text), nameMatch.end() + _FIELD_DISTANCE)
    for mark in "{}":
      found = text.find(mark, nameMatch.end(), after)
      if found >= 0:
        after = found
    previous = list(_VALUE_FIELD.finditer(text, before, nameMatch.start()))
    following = _VALUE_FIELD.search(text, nameMatch.end(), after)
    for valueMatch in (*previous[-1:], following):
      if valueMatch is None:
        continue
      span = _findValueSpan(text, valueMatch.end())
      if span is not None:
        yield span


def _findIntrospectionValues(text: str) -> Iterator[tuple[int, int]]:
  """Assertion 설명에서 민감한 이름의 속성·항목으로 얻은 값의 구간."""
  for match in _INTROSPECTION.finditer(text):
    names = (first or second for first, second in _TARGET_NAME.findall(match.group("target")))
    if any(isSensitiveKey(name) for name in names):
      yield match.span("value")


def _findValueSpan(text: str, position: int) -> tuple[int, int] | None:
  """이름 뒤에서 가릴 값의 범위를 찾는다."""
  if text.startswith(MASK, position):
    return None
  # 중첩 구조는 끝 위치를 확정하기 어려우므로 줄 끝까지 가린다.
  if text.startswith(("{", "[", "("), position):
    lineEnd = text.find("\n", position)
    return position, len(text) if lineEnd < 0 else lineEnd
  valueMatch = _NAMED_VALUE.match(text, position)
  if valueMatch is None:
    return None
  for group in ("plain", "escaped", "inner"):
    if valueMatch.group(group) is not None:
      start, end = valueMatch.span(group)
      # 빈 값이나 이미 가린 값은 바꾸지 않는다.
      if start == end or text[start:end] == MASK:
        return None
      return start, end
  return None


def _maskValue(
  value: Any, maxLength: int | None, maxItems: int | None, depth: int, ancestors: set[int]
) -> Any:
  if value is None or isinstance(value, bool):
    return value
  if isinstance(value, (int, float)):
    return MASK if SECRETS.contains(str(value)) else value
  if isinstance(value, str):
    return maskText(value, maxLength)
  if isinstance(value, (bytes, bytearray, memoryview)):
    return f"<bytes {len(value)}개>"
  if isinstance(value, BaseException):
    return maskText(f"{type(value).__name__}: {value}", maxLength)
  if isinstance(value, os.PathLike):
    return maskText(str(os.fspath(value)), maxLength)
  # Cookie 저장소는 항목 전체가 인증 정보일 수 있다.
  if isinstance(value, CookieJar):
    return MASK

  isDataObject = dataclasses.is_dataclass(value) and not isinstance(value, type)
  if not isDataObject and not isinstance(value, (Mapping, list, tuple, set, frozenset)):
    # Session·Response 등의 객체는 그대로 기록하지 않는다.
    return f"<{type(value).__name__} 객체>"
  if depth >= MAX_DEPTH:
    return "<깊이 제한 초과>"
  if id(value) in ancestors:
    return "<순환 참조>"

  ancestors.add(id(value))
  try:
    def maskChild(child: Any) -> Any:
      return _maskValue(child, maxLength, maxItems, depth + 1, ancestors)

    if isDataObject:
      fieldValues = {
        field.name: getattr(value, field.name) for field in dataclasses.fields(value)
      }
      return _maskMapping(fieldValues, maskChild, maxItems=None)
    if isinstance(value, Mapping):
      return _maskMapping(value, maskChild, maxItems)
    # ('Authorization', '값') 형식의 Header 쌍
    if isinstance(value, (tuple, list)) and len(value) == 2 and isSensitiveKey(value[0]):
      return [maskChild(value[0]), None if value[1] is None else MASK]
    items = list(value)
    shown = items if maxItems is None else items[:maxItems]
    masked = [maskChild(item) for item in shown]
    if len(items) > len(shown):
      masked.append(f"...({len(items) - len(shown)}개 생략)")
    return masked
  finally:
    ancestors.discard(id(value))


def _getFieldName(key: object) -> str:
  """name/value 표기를 비교하기 위한 소문자 항목 이름."""
  if isinstance(key, bytes):
    key = key.decode("utf-8", errors="replace")
  return key.lower() if isinstance(key, str) else ""


def _maskMapping(value: Mapping, maskChild: Any, maxItems: int | None) -> dict:
  keys = list(value)
  # 민감한 항목은 생략 대상에 들어가도 값이 남지 않으므로 앞에서부터 자른다.
  shownKeys = keys if maxItems is None else keys[:maxItems]
  # {"name": "Cookie", "value": "..."} 형식
  namesSensitiveValue = any(
    _getFieldName(key) in ("name", "key") and isSensitiveKey(value[key]) for key in keys
  )
  masked: dict = {}
  for key in shownKeys:
    item = value[key]
    if isSensitiveKey(key) or (namesSensitiveValue and _getFieldName(key) == "value"):
      # null은 인증 정보가 아니므로 상태 구분을 위해 유지한다.
      maskedItem = None if item is None else MASK
    else:
      maskedItem = maskChild(item)
    if isinstance(key, (int, float)) and not SECRETS.contains(str(key)):
      maskedKey = key
    else:
      maskedKey = maskText(str(key), None)
    while maskedKey in masked:
      maskedKey = f"{maskedKey} (중복)"
    masked[maskedKey] = maskedItem
  if len(keys) > len(shownKeys):
    masked["..."] = f"({len(keys) - len(shownKeys)}개 생략)"
  return masked
