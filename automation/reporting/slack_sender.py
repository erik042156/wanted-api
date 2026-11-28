"""Slack Webhook 발송 코드. 기본은 비활성이다(AUTOMATION_GUIDE 12, 16.4절).

- SEND_ENABLED는 False이며 환경변수, 명령행, 설정 파일로 켜는 방법이 없다. 전송 객체와 발송 함수의 명시적
  허용 인자 allowSend(기본 False)가 정확히 True(bool)일 때만 보낸다. True는 전용 발송 도구(notify/)만
  전달한다(16.4절 7A-S). 전송 객체와 발송 함수는 허용을 각각 확인한다.
- 이 모듈은 환경과 인자를 읽지 않으며 호출자가 URL과 Timeout을 전달한다.
- 대상은 https://hooks.slack.com/services/<3구간>만 허용한다. userinfo, port, query, fragment, 다른
  Host·경로는 거부한다.
- 리다이렉트를 따라가지 않고 재시도하지 않는다. trust_env=False로 환경의 Proxy, netrc, CA 설정을 사용하지
  않는다.
- URL은 받은 즉시 비밀값으로 등록한다. 전송 중의 예외는 타입 이름만 남기고 밖으로 전달하지 않으며,
  전송하는 동안 공통 로그 마스킹(urllib3 요청 대상 가림 포함)을 설치한다.

한계
- Timeout은 연결과 수신 대기 각각의 제한이며 전체 소요 시간의 상한이 아니다.
- http.client의 debuglevel을 켠 실행은 요청을 표준 출력에 직접 쓰며 이 모듈이 막지 못한다.
- SEND_ENABLED를 실행 중에 코드로 바꾸거나 다른 코드가 allowSend=True를 전달하는 것은 막지 못한다(코드
  리뷰와 Mock 검증의 소스 확인).
"""

import logging
import math
import re
from dataclasses import dataclass
from enum import Enum
from typing import Final, Protocol

import requests
from requests.adapters import HTTPAdapter

from reporting.slack_message import SlackMessage
from support.logging_setup import configureLogging
from support.secret_registry import registerSecret

LOGGER = logging.getLogger(__name__)

# 전역 스위치는 끈 상태를 유지한다(16.4절). 환경이나 인자에서 읽지 않는다.
SEND_ENABLED: Final[bool] = False
SUCCESS_STATUS = 200

_WEBHOOK_URL = re.compile(
  r"https://hooks\.slack\.com/services/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+"
)


class SendStatus(Enum):
  DISABLED = "비활성"
  REJECTED = "거부"
  SENT = "발송"
  FAILED = "실패"


@dataclass(frozen=True)
class SendResult:
  """발송 시도의 결과. detail에는 고정 문구, Status Code, 예외 타입 이름만 넣는다."""

  status: SendStatus
  detail: str


class SlackSendBlockedError(RuntimeError):
  """전송할 수 없는 상태에서 전송 객체를 직접 호출했다. 메시지에 URL을 넣지 않는다."""


class SlackTransport(Protocol):
  def post(self, url: str, payload: dict, timeoutSeconds: float) -> int:
    """한 번 전송하고 Status Code를 반환한다."""
    ...


def isAllowedWebhookUrl(url: object) -> bool:
  return isinstance(url, str) and _WEBHOOK_URL.fullmatch(url) is not None


def _isSendingAllowed(allowSend: object) -> bool:
  """정확히 True(bool)만 허용으로 본다."""
  return SEND_ENABLED is True or allowSend is True


class RequestsSlackTransport:
  """Requests로 한 번 보낸다. 직접 호출해도 비활성 상태와 대상 제한을 확인한다."""

  def __init__(self, *, allowSend: bool = False) -> None:
    self._allowSend = allowSend

  def post(self, url: str, payload: dict, timeoutSeconds: float) -> int:
    __tracebackhide__ = True
    if not _isSendingAllowed(self._allowSend):
      raise SlackSendBlockedError("Slack 발송이 비활성 상태입니다.")
    if not isAllowedWebhookUrl(url):
      raise SlackSendBlockedError("허용하지 않은 Webhook 대상입니다.")
    with requests.Session() as session:
      session.trust_env = False
      session.mount("https://", HTTPAdapter(max_retries=0))
      with session.post(
        url, json=payload, timeout=timeoutSeconds, allow_redirects=False, stream=True
      ) as response:
        return response.status_code


def sendSlackMessage(
  message: SlackMessage,
  webhookUrl: str,
  *,
  transport: SlackTransport,
  timeoutSeconds: float,
  allowSend: bool = False,
) -> SendResult:
  """메시지를 한 번 보낸다. 비활성 상태에서는 전송 객체를 호출하지 않는다."""
  __tracebackhide__ = True
  _registerWebhook(webhookUrl)
  if not _isSendingAllowed(allowSend):
    LOGGER.info("Slack 발송 비활성: 보내지 않음")
    return SendResult(SendStatus.DISABLED, "발송 비활성(코드 상수)")
  reason = _findRejection(message, webhookUrl, timeoutSeconds)
  if reason is not None:
    LOGGER.error("Slack 발송 거부: %s", reason)
    return SendResult(SendStatus.REJECTED, reason)
  restoreLogging = configureLogging()
  statusCode, errorName = None, ""
  try:
    statusCode = transport.post(webhookUrl, {"text": message.text}, timeoutSeconds)
  except Exception as error:
    # 예외의 메시지와 연결된 객체에 URL이 담기므로 종류와 관계없이 타입 이름만 남긴다.
    errorName = type(error).__name__
  finally:
    restoreLogging()
  if errorName:
    LOGGER.error("Slack 발송 실패(%s)", errorName)
    return SendResult(SendStatus.FAILED, f"전송 오류({errorName})")
  if type(statusCode) is not int:
    LOGGER.error("Slack 발송 실패: Status Code 확인 불가")
    return SendResult(SendStatus.FAILED, "Status Code 확인 불가")
  if statusCode != SUCCESS_STATUS:
    LOGGER.error("Slack 발송 실패: Status %d", statusCode)
    return SendResult(SendStatus.FAILED, f"Status {statusCode}")
  return SendResult(SendStatus.SENT, f"Status {statusCode}")


def _registerWebhook(webhookUrl: object) -> None:
  __tracebackhide__ = True
  try:
    registerSecret(webhookUrl)
  except ValueError as error:
    # 비었거나 짧은 값 등은 등록할 수 없다. 허용 대상이 아니므로 활성 상태에서는 거부된다.
    LOGGER.warning("Webhook 값을 비밀값으로 등록하지 못함(%s)", type(error).__name__)


def _findRejection(message: object, webhookUrl: object, timeoutSeconds: object) -> str | None:
  """보내지 않는 사유. 값은 사유에 넣지 않는다."""
  if not isinstance(message, SlackMessage):
    return "조립한 메시지가 아님"
  if not isAllowedWebhookUrl(webhookUrl):
    return "허용하지 않은 Webhook 대상"
  isNumber = type(timeoutSeconds) in (int, float)
  if not (isNumber and math.isfinite(timeoutSeconds) and timeoutSeconds > 0):
    return "Timeout이 0보다 큰 유한한 수가 아님"
  return None
