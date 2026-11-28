"""표준 logging에 공통 마스킹을 적용한다(AUTOMATION_GUIDE 13절).

Handler마다 필터를 붙이면 pytest의 로그 수집처럼 나중에 추가되는 Handler가 원문을 받으므로
LogRecord가 만들어지는 시점에 마스킹한다.

urllib3의 로그에는 요청·리다이렉트의 URL이 형식과 관계없이 담기므로, 경로·Query로 보이는 인자와 예외
메시지는 남기지 않는다. Host, Method, Status는 남는다.

로그 저장 경로·포맷·보관 방식은 [미확정]이므로 Handler, 파일, 출력 형식을 만들지 않는다.
LogRecord 생성 뒤에 추가되는 extra 값은 마스킹하지 않으므로 extra에 민감한 값을 넣지 않는다.
"""

import logging
import re
import traceback
from collections.abc import Callable, Mapping
from typing import Any

from support.masking import MASK, maskData, maskText

# 기록 분량 제한. 판정 기준이 아니다.
MAX_MESSAGE_LENGTH = 2000
MAX_TRACEBACK_LENGTH = 4000
# 요청 대상이 로그에 담기는 라이브러리의 logger
_URL_LOGGER = "urllib3"
# 경로·Query·절대 URL에 쓰이는 문자
_URL_CHARACTERS = frozenset("/?#%&=;")
_HTTP_VERSION = re.compile(r"HTTP/[\d.?]+")


def maskLogRecord(record: logging.LogRecord) -> None:
  """메시지, 인자, 예외 정보, 호출 스택을 마스킹한 문자열로 바꾼다."""
  try:
    if record.name.partition(".")[0] == _URL_LOGGER:
      _hideRequestTargets(record)
    record.msg = _buildMessage(record.msg, record.args)
    record.args = ()
    if record.exc_info and record.exc_info[0] is not None:
      record.exc_text = maskText(
        "".join(traceback.format_exception(*record.exc_info)).rstrip("\n"),
        MAX_TRACEBACK_LENGTH,
        keepEnd=True,
      )
    elif record.exc_text:
      record.exc_text = maskText(record.exc_text, MAX_TRACEBACK_LENGTH, keepEnd=True)
    # 원본 예외 객체가 다른 Handler에서 다시 출력되지 않게 한다.
    record.exc_info = None
    if record.stack_info:
      record.stack_info = maskText(record.stack_info, MAX_TRACEBACK_LENGTH, keepEnd=True)
  except Exception as error:
    # 어떤 오류든 원문이 기록되면 안 되므로 넓게 처리하고, 실패 사실과 오류 타입을 남긴다.
    record.msg = f"{MASK} 로그 마스킹 실패로 원문을 기록하지 않음({type(error).__name__})"
    record.args = ()
    record.exc_info = None
    record.exc_text = None
    record.stack_info = None


def _hideRequestTargets(record: logging.LogRecord) -> None:
  """인자의 URL·path·query와 예외 메시지를 가린다. 예외는 타입 이름만 남긴다."""
  if isinstance(record.args, Mapping):
    record.args = {name: _hideTarget(value) for name, value in record.args.items()}
  elif record.args:
    record.args = tuple(_hideTarget(value) for value in record.args)
  if record.exc_info and record.exc_info[0] is not None:
    record.exc_text = record.exc_info[0].__name__
    record.exc_info = None
  elif record.exc_text:
    record.exc_text = MASK


def _hideTarget(value: Any) -> Any:
  if isinstance(value, BaseException):
    return type(value).__name__
  if isinstance(value, str) and not _HTTP_VERSION.fullmatch(value):
    if _URL_CHARACTERS.intersection(value):
      return MASK
  return value


def _buildMessage(message: Any, args: Any) -> str:
  """인자를 구조 단위로 먼저 마스킹한 뒤 조합하고, 결과 문자열을 다시 마스킹한다."""
  template = message if isinstance(message, str) else str(maskData(message))
  if args:
    if isinstance(args, Mapping):
      maskedArgs: Any = maskData(args, maxItems=None)
    else:
      maskedArgs = tuple(maskData(arg) for arg in args)
    try:
      template = template % maskedArgs
    except (TypeError, ValueError, KeyError) as error:
      template = (
        f"로그 메시지 구성 실패({type(error).__name__}): {template} 인자={maskedArgs}"
      )
  return maskText(template, MAX_MESSAGE_LENGTH)


class MaskingRecordFactory:
  """기존 LogRecord 생성 함수의 결과를 마스킹한다."""

  def __init__(self, baseFactory: Callable[..., logging.LogRecord]) -> None:
    self.baseFactory = baseFactory

  def __call__(self, *args: Any, **kwargs: Any) -> logging.LogRecord:
    record = self.baseFactory(*args, **kwargs)
    maskLogRecord(record)
    return record


def configureLogging(level: int | str | None = None) -> Callable[[], None]:
  """모든 logger에 마스킹을 적용하고 설정을 되돌리는 함수를 반환한다.

  여러 번 호출해도 마스킹은 한 번만 설치한다. level을 지정하면 root logger의 레벨을 바꾼다.
  """
  rootLogger = logging.getLogger()
  previousLevel = rootLogger.level
  # 레벨 값이 잘못되면 아무것도 바꾸지 않고 예외를 전달한다.
  if level is not None:
    rootLogger.setLevel(level)
  previousFactory = logging.getLogRecordFactory()
  installed = None
  if not isinstance(previousFactory, MaskingRecordFactory):
    installed = MaskingRecordFactory(previousFactory)
    logging.setLogRecordFactory(installed)

  def restore() -> None:
    if installed is not None and logging.getLogRecordFactory() is installed:
      logging.setLogRecordFactory(previousFactory)
    if level is not None:
      rootLogger.setLevel(previousLevel)

  return restore
