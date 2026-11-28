"""환경변수·Secrets에서 읽은 비밀값의 등록과 치환(AUTOMATION_GUIDE 12, 14.1절).

값을 읽은 곳에서 사용하기 전에 registerSecret()으로 등록하면 support.masking.maskText를 거치는
모든 출력(로그, 리포트, 터미널에 쓰이는 실패 내용)에서 치환한다. 환경변수·Secret 이름은 알지
못한다.

처리 범위
- 원문과 앞뒤 공백을 제거한 값
- URL percent 인코딩, base64(표준·URL-safe, 앞에 다른 문자열이 붙어 정렬이 달라진 경우 포함),
  hex, HTML escape, JSON escape(2중까지), Python repr·bytes repr·unicode_escape
- 위 형태의 연속 8자(MIN_SECRET_LENGTH) 이상인 조각. 출력이 잘리거나 중간이 생략돼도 가린다.

처리하지 못하는 형태
- 연속 8자 미만의 조각, 대소문자 변경, 뒤집기·구분자 삽입, 압축·해시·암호화, UTF-16 등 다른
  문자 인코딩, 2중 base64처럼 위에 없는 조합
- 등록하기 전에 이미 출력한 내용

조각 단위로 가리므로 값에 흔한 문자열(예: URL의 'https://')이 있으면 같은 문자열도 함께 가려진다.
"""

import base64
import html
import json
import re
from collections.abc import Callable
from urllib.parse import quote, quote_plus

# 등록할 수 있는 최소 길이이며 조각을 알아보는 길이다.
MIN_SECRET_LENGTH = 8

# base64에서 앞에 offset 바이트가 붙었을 때 그 바이트의 영향을 받는 글자 수
_BASE64_SKIP = {0: 0, 1: 2, 2: 3}
_PERCENT_ESCAPE = re.compile(r"%[0-9A-F]{2}")


class SecretRegistrationError(ValueError):
  """비밀값을 등록할 수 없다. 메시지에 값을 넣지 않는다."""


def buildVariants(secret: str) -> set[str]:
  """비밀값이 출력에 나타날 수 있는 형태(처리 범위)를 만든다."""
  variants = set()
  for value in {secret, secret.strip()}:
    data = value.encode("utf-8", errors="surrogatepass")
    percentForms = (quote(value, safe=""), quote(value), quote_plus(value))
    jsonForms = [json.dumps(value, ensure_ascii=flag)[1:-1] for flag in (True, False)]
    variants.add(value)
    variants.update(percentForms)
    variants.update(
      _PERCENT_ESCAPE.sub(lambda match: match.group(0).lower(), form) for form in percentForms
    )
    variants.update(jsonForms)
    variants.update(json.dumps(form)[1:-1] for form in jsonForms)
    variants.update((html.escape(value), html.escape(value, quote=False)))
    variants.update((repr(value)[1:-1], repr(data)[2:-1]))
    variants.add(value.encode("unicode_escape").decode("ascii"))
    variants.update((data.hex(), data.hex().upper()))
    for offset, skip in _BASE64_SKIP.items():
      end = (offset + len(data)) * 8 // 6
      for encode in (base64.b64encode, base64.urlsafe_b64encode):
        variants.add(encode(b"\0" * offset + data).decode("ascii")[skip:end])
  return {variant for variant in variants if len(variant) >= MIN_SECRET_LENGTH}


def _buildFragments(secret: str) -> set[str]:
  """각 형태의 최소 길이 조각. 공백만 있는 조각은 들여쓰기를 가리므로 제외한다."""
  return {
    fragment
    for variant in buildVariants(secret)
    for index in range(len(variant) - MIN_SECRET_LENGTH + 1)
    if not (fragment := variant[index : index + MIN_SECRET_LENGTH]).isspace()
  }


class SecretRegistry:
  """등록한 비밀값의 조각을 보관하고 문자열에서 치환한다."""

  def __init__(self) -> None:
    self._secrets: tuple[str, ...] = ()
    self._fragments: frozenset[str] = frozenset()

  def register(self, value: str | bytes) -> Callable[[], None]:
    """값을 등록하고 그 등록을 해제하는 함수를 반환한다.

    등록할 수 없는 값은 조용히 넘기지 않고 SecretRegistrationError를 발생시킨다.
    """
    __tracebackhide__ = True
    if isinstance(value, bytes):
      try:
        value = value.decode("utf-8")
      except UnicodeDecodeError:
        raise SecretRegistrationError("UTF-8이 아닌 bytes는 등록할 수 없습니다.") from None
    if not isinstance(value, str):
      raise SecretRegistrationError(
        f"비밀값은 문자열이나 bytes여야 합니다(받은 타입: {type(value).__name__})."
      )
    if len(value.strip()) < MIN_SECRET_LENGTH:
      raise SecretRegistrationError(
        f"공백을 제외하고 {MIN_SECRET_LENGTH}자 미만인 값은 등록할 수 없습니다. "
        "값이 비어 있지 않은지 확인하세요."
      )
    self._replace((*self._secrets, value))
    isRegistered = True

    def unregister() -> None:
      nonlocal isRegistered
      if not isRegistered or value not in self._secrets:
        return
      isRegistered = False
      remaining = list(self._secrets)
      remaining.remove(value)
      self._replace(tuple(remaining))

    return unregister

  def snapshot(self) -> tuple[str, ...]:
    return self._secrets

  def restore(self, snapshot: tuple[str, ...]) -> None:
    """snapshot() 시점의 등록 상태로 되돌린다."""
    self._replace(snapshot)

  def mask(self, text: str, replacement: str) -> str:
    """등록한 값의 조각이 있는 구간을 replacement로 바꾼다."""
    fragments = self._fragments
    if not fragments:
      return text
    spans: list[list[int]] = []
    for start in range(len(text) - MIN_SECRET_LENGTH + 1):
      end = start + MIN_SECRET_LENGTH
      if text[start:end] not in fragments:
        continue
      if spans and start <= spans[-1][1]:
        spans[-1][1] = end
      else:
        spans.append([start, end])
    if not spans:
      return text
    parts = []
    copiedUntil = 0
    for start, end in spans:
      parts.extend((text[copiedUntil:start], replacement))
      copiedUntil = end
    parts.append(text[copiedUntil:])
    return "".join(parts)

  def contains(self, text: str) -> bool:
    return self.mask(text, "") != text

  def _replace(self, secrets: tuple[str, ...]) -> None:
    fragments: set[str] = set()
    for secret in secrets:
      fragments.update(_buildFragments(secret))
    self._secrets = secrets
    self._fragments = frozenset(fragments)

  def __repr__(self) -> str:
    return f"<SecretRegistry 등록 {len(self._secrets)}건>"


SECRETS = SecretRegistry()
registerSecret = SECRETS.register
