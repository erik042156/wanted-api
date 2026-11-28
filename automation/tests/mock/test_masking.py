"""공통 마스킹 함수의 Mock 검증. 모든 비밀값은 가짜 시험 값이다."""

import base64
import copy
import dataclasses
import json
import time
from pathlib import Path

import pytest
import requests

from support.masking import MASK, isSensitiveKey, maskData, maskText, truncateText

SECRET = "FakeSecret0123456789"  # 시험 비밀값
FAKE_JWT = "eyJmYWtl.eyJmYWtlIjoxfQ.ZmFrZXNpZ25hdHVyZQ"
FAKE_EMAIL = "fake.user@example.invalid"


@pytest.mark.parametrize(
  "name",
  [
    "Authorization",
    "Proxy-Authorization",
    "Cookie",
    "Set-Cookie",
    "X-Auth-Token",
    "access_token",
    "refreshToken",
    "client_secret",
    "password",
    "api_key",
    "X-API-KEY",
    "sessionid",
    "SLACK_WEBHOOK_URL",
    "email",
    "auth",
    "jwt",
  ],
)
def test_sensitiveHeaderAndKeyValuesAreMasked(name):
  assert isSensitiveKey(name)
  assert maskData({name: SECRET}) == {name: MASK}


@pytest.mark.parametrize(
  "name", ["group_id", "position_id", "limit", "author", "title", "Content-Type", "id", 1]
)
def test_ordinaryKeysAreKept(name):
  assert not isSensitiveKey(name)
  assert maskData({name: "value"}) == {name: "value"}


def test_requestHeadersAreMasked():
  headers = requests.structures.CaseInsensitiveDict(
    {"authorization": f"Bearer {SECRET}", "Cookie": f"a={SECRET}", "Accept": "application/json"}
  )
  assert maskData(headers) == {
    "authorization": MASK,
    "Cookie": MASK,
    "Accept": "application/json",
  }


def test_nestedStructureIsMaskedWithoutChangingOriginal():
  original = {
    "request": {
      "headers": [("Set-Cookie", f"sid={SECRET}"), ("Accept", "*/*")],
      "pairs": [{"name": "Cookie", "value": SECRET}, {"name": "limit", "value": "100"}],
      "cookies": {"session": SECRET},
    },
    "items": ({"token": SECRET, "id": 7}, [f"Authorization: Bearer {SECRET}"]),
    "flags": {True, False},
  }
  before = copy.deepcopy(original)

  masked = maskData(original)

  assert original == before
  assert SECRET not in repr(masked)
  assert masked["request"]["headers"] == [["Set-Cookie", MASK], ["Accept", "*/*"]]
  assert masked["request"]["pairs"] == [
    {"name": "Cookie", "value": MASK},
    {"name": "limit", "value": "100"},
  ]
  assert masked["request"]["cookies"] == MASK
  assert masked["items"][0] == {"token": MASK, "id": 7}
  assert masked["items"][1] == [f"Authorization: {MASK}"]


def test_resultIsIndependentCopy():
  original = {"data": [{"id": 1}]}
  masked = maskData(original)
  masked["data"][0]["id"] = 2
  assert original == {"data": [{"id": 1}]}


def test_dataStatesArePreserved():
  source = {"nullValue": None, "emptyList": [], "emptyObject": {}, "flag": False, "zero": 0}
  assert maskData(source) == source
  assert maskData({"token": None}) == {"token": None}


def test_sessionCookieJarAndResponseObjectsAreNotDumped():
  with requests.Session() as session:
    session.headers["Authorization"] = f"Bearer {SECRET}"
    session.cookies.set("sid", SECRET)
    masked = maskData({"jar": session.cookies, "client": session, "response": requests.Response()})
  assert masked == {"jar": MASK, "client": "<Session 객체>", "response": "<Response 객체>"}


def test_dataclassBytesExceptionAndPath():
  @dataclasses.dataclass
  class SampleResult:
    apiId: str
    headers: dict

  masked = maskData([
    SampleResult("API-000", {"Set-Cookie": SECRET}),
    f"token={SECRET}".encode(),
    ValueError(f"password={SECRET}"),
    Path("docs/sample"),
  ])
  assert masked[0] == {"apiId": "API-000", "headers": {"Set-Cookie": MASK}}
  assert masked[1] == f"<bytes {len(f'token={SECRET}')}개>"
  assert masked[2] == f"ValueError: password={MASK}"
  assert masked[3] == "docs/sample"


TEXT_CASES = {
  "authorizationLine": f"Authorization: Bearer {SECRET}",
  "authorizationOtherScheme": f"authorization=Custom {SECRET}",
  "cookieLine": f"Cookie: a=1; b={SECRET}",
  "setCookieLine": f"Set-Cookie: sid={SECRET}; Path=/; HttpOnly",
  "bearer": f"요청 실패 bearer {SECRET}",
  "basic": f"scheme Basic {SECRET}==",
  "jwt": f"만료된 값 {FAKE_JWT} 확인",
  "queryToken": f"/path?limit=100&access_token={SECRET}&offset=0",
  "colonForm": f"client_secret: {SECRET}",
  "dictRepr": f"headers={{'Authorization': '{SECRET}', 'Accept': '*/*'}}",
  "cookieDictRepr": f"{{'Cookie': 'a=1; b={SECRET}'}}",
  "bytesRepr": f"{{b'x': 1, 'token': b'{SECRET}'}}",
  "tupleRepr": f"[('Set-Cookie', '{SECRET}')]",
  "nestedDictRepr": f"{{'token': {{'inner': '{SECRET}'}}}}",
  "nestedListRepr": f"cookies=['{SECRET}']",
  "sourceAssignment": f'  password = "{SECRET}"',
  "brokenJson": f'{{"token": "{SECRET}", ',
  "jsonString": json.dumps({"outer": {"token": {"nested": SECRET}}}),
  "slackWebhook": f"POST https://hooks.slack.com/services/T000/B000/{SECRET} 실패",
  "otherWebhook": f"https://example.invalid/api/webhooks/1/{SECRET}",
  "webhookPathOnly": f'"POST /services/T000/B000/{SECRET} HTTP/1.1" 200',
  "urlUserInfo": f"proxy http://user:{SECRET}@proxy.invalid:8080",
  "email": f"계정 {SECRET}@example.invalid 확인",
}


@pytest.mark.parametrize("caseName", TEXT_CASES)
def test_secretPatternsInTextAreMasked(caseName):
  masked = maskText(TEXT_CASES[caseName])
  assert SECRET not in masked
  assert FAKE_JWT not in masked
  assert MASK in masked


def test_cookieObjectTextIsMasked():
  """문자열로 바뀐 Cookie 저장소와 Cookie 객체는 이름과 관계없이 값을 가린다."""
  jar = requests.cookies.RequestsCookieJar()
  jar.set("arbitraryName", SECRET, domain="example.invalid", path="/")
  for text in (str(jar), repr(next(iter(jar)))):
    assert SECRET in text
    masked = maskText(text)
    assert SECRET not in masked
    assert MASK in masked


def test_surroundingTextIsKept():
  assert maskText(TEXT_CASES["queryToken"]) == (
    f"/path?limit=100&access_token={MASK}&offset=0"
  )
  assert maskText(f"first\nCookie: {SECRET}\nlast") == f"first\nCookie: {MASK}\nlast"
  assert maskText(f"user {FAKE_EMAIL} end") == f"user {MASK} end"


@pytest.mark.parametrize(
  "text",
  [
    "GET /api/items/123/details?1700000000000= status=200",
    "https://www.example.invalid/path?limit=100",
    "Basic information about the author: 홍길동",
    "필드 data[0].id 기대 Number, 실제 null",
    "누락된 변수: SLACK_WEBHOOK_URL",
    "",
  ],
)
def test_ordinaryTextIsUnchanged(text):
  assert maskText(text) == text


def test_maskingIsRepeatable():
  for text in TEXT_CASES.values():
    once = maskText(text, maxLength=None)
    assert maskText(once, maxLength=None) == once


def test_longValueIsTruncatedWithOriginalLength():
  masked = maskData({"title": "가" * 1000}, maxLength=10)
  assert masked["title"] == "가" * 10 + "...(총 1000자 중 일부)"
  assert truncateText("abcdef", 2, keepEnd=True) == "(총 6자 중 일부)...ef"
  assert truncateText("abcdef", 6) == "abcdef"
  assert truncateText("abcdef", None) == "abcdef"
  with pytest.raises(ValueError):
    truncateText("abcdef", 0)


@pytest.mark.parametrize("maxLength", range(1, 60))
def test_secretIsNotPartiallyExposedByTruncation(maxLength):
  """먼저 마스킹하고 자르므로 어느 위치에서 잘라도 비밀값 조각이 남지 않는다."""
  text = f"prefix token={SECRET} suffix"
  assert SECRET[:4] not in maskText(text, maxLength=maxLength)
  assert SECRET[-4:] not in maskText(text, maxLength=maxLength, keepEnd=True)


def test_longCollectionIsLimited():
  masked = maskData({"data": list(range(30))}, maxItems=3)
  assert masked["data"] == [0, 1, 2, "...(27개 생략)"]
  manyKeys = maskData({f"k{index}": index for index in range(5)}, maxItems=2)
  assert manyKeys == {"k0": 0, "k1": 1, "...": "(3개 생략)"}


def test_cycleAndDepthAreBounded():
  cyclic: dict = {"token": SECRET}
  cyclic["self"] = cyclic
  assert maskData(cyclic) == {"token": MASK, "self": "<순환 참조>"}

  deep: dict = {"token": SECRET}
  for _ in range(50):
    deep = {"child": deep}
  masked = repr(maskData(deep))
  assert "<깊이 제한 초과>" in masked
  assert SECRET not in masked


def test_sharedObjectIsNotTreatedAsCycle():
  shared = {"id": 1}
  assert maskData([shared, shared]) == [{"id": 1}, {"id": 1}]


def test_secretInKeyIsMaskedWithoutLosingItems():
  masked = maskData({f"{FAKE_EMAIL}": 1, "other.user@example.invalid": 2})
  assert sorted(masked.values()) == [1, 2]
  assert "example.invalid" not in repr(masked)


@pytest.mark.parametrize("unit", ["a", "a.", "token ", "\\", "'a", "http://"])
def test_largeTextIsHandledQuickly(unit):
  started = time.monotonic()
  maskText(unit * (100_000 // len(unit)))
  # 정규식의 급격한 지연만 찾기 위한 넉넉한 상한(성능 기준 아님)
  assert time.monotonic() - started < 5


# 보강한 패턴: bytes 이름, name/value 표기, 추가 인증 Header 이름, escape·줄바꿈·base64


@pytest.mark.parametrize(
  "name",
  [
    "X-Auth", "X-Auth-Key", "Authentication", "X-Authentication", "X-Access-Key", "access_key",
    "X-Session", b"Authorization", b"x-auth",
  ],
)
def test_additionalNamesAreSensitive(name):
  assert isSensitiveKey(name)
  assert list(maskData({name: SECRET}).values()) == [MASK]


@pytest.mark.parametrize(
  "header",
  [
    "X-Auth", "X-Auth-Key", "X-Auth-Token", "Authentication", "X-Authentication", "X-API-Key",
    "X-Access-Key", "X-Session", "X-Session-Id", "X-Session-Key",
  ],
)
def test_additionalHeaderLinesAreMaskedToEnd(header):
  assert maskText(f"{header}: Custom {SECRET}\nnext") == f"{header}: {MASK}\nnext"


ADDED_TEXT_CASES = {
  "bytesKey": f"assert {{b'Authorization': b'{SECRET}'}} == {{}}",
  "bytesPair": f"[(b'x-auth', b'{SECRET}')]",
  "nameValue": f"[{{'name': 'Cookie', 'value': '{SECRET}'}}]",
  "valueBeforeName": f"{{'value': '{SECRET}', 'domain': 'a', 'name': 'Authorization'}}",
  "keyValue": f'{{"key": "X-Auth", "enabled": true, "value": "{SECRET}"}} 뒤',
  "bytesNameValue": f"{{b'name': b'Cookie', b'value': b'{SECRET}'}}",
  "objectRepr": f"Header(name='Set-Cookie', value='{SECRET}')",
  "pairList": f"[('name', 'Cookie'), ('value', '{SECRET}')]",
  "difference": f"E       +         'name': 'Cookie',\nE       +         'value': '{SECRET}',",
  "diffPairLines": f"E       +     'Authorization',\nE       +     '{SECRET}',",
  "repeatedValue": (
    f"assert ['Authorization', '{SECRET}'] == []\nLeft contains one more item: '{SECRET}'"
  ),
  "nextLine": f"ValueError: token:\n{SECRET}",
  "nextTraceLine": f"E       ValueError: password=\nE       {SECRET}",
  "escapedJson": 'ValueError: {"body": ' + json.dumps(json.dumps({"token": SECRET})) + "}",
  "twiceEscapedJson": "x " + json.dumps(json.dumps(json.dumps({"api_key": SECRET}))),
  "truncatedEscapedJson": f'x {{\\"token\\": \\"{SECRET}',
  "whereAttribute": (
    f"assert '{SECRET}' is None\n +  where '{SECRET}' = <probe.Holder object at 0x1>.token"
  ),
  "whereItem": f"assert not '{SECRET}'\n +  where '{SECRET}' = headers['Authorization']",
  "whereGet": f"assert not b'{SECRET}'\n +  and   b'{SECRET}' = headers.get(b'Cookie')",
  "base64Pair": base64.b64encode(f"token={SECRET}".encode()).decode(),
  "base64Header": "받은 값 " + base64.b64encode(f"Cookie: sid={SECRET}".encode()).decode(),
  "base64Json": base64.urlsafe_b64encode(json.dumps({"password": SECRET}).encode()).decode(),
}


@pytest.mark.parametrize("caseName", ADDED_TEXT_CASES)
def test_addedPatternsAreMasked(caseName):
  text = ADDED_TEXT_CASES[caseName]
  masked = maskText(text, maxLength=None)
  assert SECRET not in masked
  assert base64.b64encode(SECRET.encode()).decode()[:12] not in masked
  assert MASK in masked
  assert maskText(masked, maxLength=None) == masked


@pytest.mark.parametrize(
  "key", ["name", "Name", "KEY", b"name"],
)
def test_nameValueStructureIsMasked(key):
  valueKey = b"value" if isinstance(key, bytes) else "Value"
  masked = maskData([{key: "Cookie", valueKey: SECRET}])
  assert SECRET not in repr(masked)


@pytest.mark.parametrize(
  "text",
  [
    "{'name': 'limit', 'value': '100'}",
    "{'name': 'Cookie'} {'value': 'ordinary-value-1'}",
    "assert 'ordinary-value' is None\n +  where 'ordinary-value' = item.title",
    "author: 홍길동",
    "경로 /api/chaos/recruit/v1/positions/recommended-group/positions",
    base64.b64encode("제목과 설명만 있는 문장".encode()).decode(),
    "AAAAAAAAAAAAAAAAAAAAAAAA",
  ],
)
def test_addedPatternsKeepOrdinaryText(text):
  assert maskText(text) == text


@pytest.mark.parametrize(
  "unit",
  ["\\", "\\\"", "token:\n", "{'name': 'token', ", "where 'a' = x.token ", "QUJD", "E   "],
  # 테스트 ID는 마스킹되지 않으므로 값 대신 형식의 이름을 쓴다.
  ids=[
    "backslash", "escapedQuote", "nameOnly", "nameValue", "introspection", "base64Like",
    "errorPrefix",
  ],
)
def test_addedPatternsHandleLargeText(unit):
  started = time.monotonic()
  maskText(unit * (100_000 // len(unit)))
  # 정규식의 급격한 지연만 찾기 위한 넉넉한 상한(성능 기준 아님)
  assert time.monotonic() - started < 5
