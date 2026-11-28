"""API-003 Client와 position_id 변환의 Mock 검증(AUTOMATION_GUIDE 6, 8.7절).

외부에 연결하지 않으며 합성 ID만 사용한다.
"""

import math

import pytest

from clients.base_client import BaseApiClient, CallLimiter
from clients.job_detail_client import (
  API_ID,
  JobDetailClient,
  buildJobDetailPath,
  formatPositionId,
  isUsablePositionId,
)

TEST_BASE_URL = "https://api.invalid"
POSITION_ID = 900001
PATH = f"/api/chaos/jobs/v5/{POSITION_ID}/details"


def makeLimiter() -> CallLimiter:
  # 활성 Client에 필요한 호출 제한의 시험 값(실행값 아님)
  return CallLimiter(100, 0)


def sendOnce(fakeTransport, positionId=POSITION_ID, **clientOptions):
  fakeTransport.reply()
  with BaseApiClient(TEST_BASE_URL, 3.0, True, callLimiter=makeLimiter()) as baseClient:
    client = JobDetailClient(baseClient, **clientOptions)
    result = client.getJobDetail(positionId, client.buildQuery())
    defaultHeaders = dict(baseClient.session.headers)
  [sent] = fakeTransport.sent
  return result, sent, defaultHeaders


@pytest.mark.parametrize(
  "headers", [None, {"Referer": "https://api.invalid/probe"}], ids=["default", "injected"]
)
def test_requestIsComposedAsApproved(fakeTransport, headers):
  result, sent, defaultHeaders = sendOnce(fakeTransport, headers=headers)
  # 숫자 Query Key와 Referer는 지정하지 않으면 보내지 않는다.
  assert (sent.method, sent.path) == ("GET", PATH)
  assert (sent.connectTimeout, sent.readTimeout) == (3.0, 3.0)
  assert sent.headers == {**defaultHeaders, **(headers or {})}
  assert (result.apiId, API_ID) == ("API-003", "API-003")


def test_injectedNumericKeyIsSentWithEmptyValue(fakeTransport):
  _, sent, _ = sendOnce(fakeTransport, numericKeyProvider=lambda: "1234567890123")
  assert sent.path == f"{PATH}?1234567890123="


@pytest.mark.parametrize("key", ["", "abc", "12a", "-1", 1234, None])
def test_nonNumericKeyIsRejectedBeforeSending(fakeTransport, key):
  with BaseApiClient(TEST_BASE_URL, 1.0, True, callLimiter=makeLimiter()) as baseClient:
    client = JobDetailClient(baseClient, numericKeyProvider=lambda: key)
    with pytest.raises(ValueError):
      client.buildQuery()
  assert fakeTransport.sent == []


@pytest.mark.parametrize(
  "value, formatted",
  [
    (900001, "900001"),
    (0, "0"),
    (-7, "-7"),
    (1.0, "1"),
    (-0.0, "0"),
    (900001.0, "900001"),
    (1.5, "1.5"),
    (900001.125, "900001.125"),
    (0.1 + 0.2, "0.30000000000000004"),
    (1e-07, "0.0000001"),
    (-2.5e-05, "-0.000025"),
    (1e22, "1" + "0" * 22),
    (10**30 + 1, "1" + "0" * 29 + "1"),
    (10**400, "1" + "0" * 400),
  ],
  ids=repr,
)
def test_usableIdIsFormattedWithoutRounding(value, formatted):
  assert isUsablePositionId(value) is True
  assert formatPositionId(value) == formatted
  assert buildJobDetailPath(value) == f"/api/chaos/jobs/v5/{formatted}/details"


@pytest.mark.parametrize(
  "value",
  [True, False, None, "1", "", [], {}, math.nan, math.inf, -math.inf],
  ids=repr,
)
def test_unusableIdIsRejected(value):
  assert isUsablePositionId(value) is False
  with pytest.raises(ValueError):
    buildJobDetailPath(value)
