"""공통 HTTP 요청 처리(AUTOMATION_GUIDE 2, 4, 6, 7, 12, 13, 15절).

서비스 규칙을 알지 못하며 대상(scheme·host·port), Timeout, 인증 주입 함수는 호출자가 전달한다.

- 실행은 기본 비활성이며, 비활성 상태에서는 전송 전에 중단한다.
- 설정한 대상 외의 요청과 리다이렉트는 전송 전에 차단한다. 차단은 RequestBlockedError로 알리며
  네트워크 오류(요청 결과 객체의 실패 원인)와 구분한다.
- 호출 상한과 호출 간격은 CallLimiter로 리다이렉트를 포함한 모든 전송에 적용한다. 값은
  호출자가 전달하며 기본값이 없다. 상한 초과는 전송 전에 RequestBlockedError 계열로 중단한다.
  실행이 활성인데 CallLimiter가 없으면 생성 시점과 전송 시점 모두 구성 오류로 중단한다. 비활성
  상태에서는 없어도 된다.
- 요청 예외의 메시지에는 요청·리다이렉트의 URL이 담기므로 결과 객체와 로그에는 예외 타입만 남긴다.
- 4xx·5xx는 예외가 아닌 응답이다. 판정, Assertion, 자동 재시도는 하지 않는다.

제한은 요청 URL, Host Header, Proxy 설정까지 확인한다. DNS가 가리키는 주소, 그 밖의 라우팅용
Header, 이 클래스를 거치지 않는 전송은 확인하지 않는다.
"""

import logging
import math
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, NamedTuple
from urllib.parse import urlsplit

import requests
from requests.structures import CaseInsensitiveDict
from requests.utils import resolve_proxies, select_proxy
from urllib3.exceptions import LocationParseError
from urllib3.util import parse_url

from support.masking import maskData, maskText

LOGGER = logging.getLogger(__name__)

DEFAULT_PORTS = {"http": 80, "https": 443}
# 기록할 원인 예외의 최대 단계. 판정 기준이 아니다.
MAX_CAUSE_DEPTH = 5
LIMITER_REQUIRED_MESSAGE = "실행이 활성인 Client에는 callLimiter를 지정해야 합니다."

# 인증 정보를 주입하는 지점. 인증 방식은 [미확정]이므로 전송 직전의 요청 객체만 전달한다.
AuthInjector = Callable[[requests.PreparedRequest], None]


class ClientConfigurationError(ValueError):
  """Client 생성에 필요한 설정이 없거나 형식이 맞지 않는다."""


class RequestBlockedError(RuntimeError):
  """Client가 요청을 전송 전에 중단했다.

  RequestException·OSError 계열이 아니므로 네트워크 오류로 흡수되지 않는다.
  """


class ExecutionDisabledError(RequestBlockedError):
  """실행이 비활성 상태에서 전송을 시도했다."""


class TargetBlockedError(RequestBlockedError):
  """설정한 대상 외의 곳으로 향하는 요청을 차단했다.

  target에는 scheme·host·port만 담고 path, Query, userinfo는 담지 않는다.
  isRedirect는 리다이렉트를 처리하는 중에 차단했는지를 나타낸다.
  """

  def __init__(self, reason: str, target: str) -> None:
    super().__init__(reason, target)
    self.reason = reason
    self.target = target
    self.isRedirect = False

  def __str__(self) -> str:
    # 조사까지 포함해 표기한다.
    stage = "리다이렉트를" if self.isRedirect else "요청을"
    return f"{stage} 전송 전에 차단했습니다: {self.reason} (대상: {self.target})"


class CallLimitExceededError(RequestBlockedError):
  """호출 상한에 도달해 전송하지 않았다."""


class CallLimiter:
  """실행 1회의 전송 횟수 상한과 전송 간격. 같은 인스턴스를 공유하는 전송을 함께 센다.

  간격은 직전 전송의 응답 완료(실패는 실패 확정)부터 다음 전송을 시작하는 시각까지다(20.5절). 전송
  직전에 acquire, 응답을 받았거나 실패가 확정되면 complete를 호출한다. 리다이렉트 단계는 앞 응답을 받은
  뒤 complete 없이 다음 acquire가 오므로, 그 시점을 앞 응답의 완료로 본다. 대상 제한 등으로 전송 전에
  차단한 요청은 세지 않으며, 전송을 시작한 요청은 실패해도 센다. clock과 sleep은 시험에서 바꾼다.
  """

  def __init__(
    self,
    maxCallCount: int,
    intervalSeconds: float,
    clock: Callable[[], float] | None = None,
    sleep: Callable[[float], None] | None = None,
  ) -> None:
    _requireCallLimit(maxCallCount, intervalSeconds)
    self.maxCallCount = maxCallCount
    self.intervalSeconds = intervalSeconds
    self.sentCount = 0
    self.waitedSeconds = 0.0
    self._clock = clock or time.monotonic
    self._sleep = sleep or time.sleep
    self._isSending = False
    self._lastCompletedAt: float | None = None

  def acquire(self) -> None:
    """전송 직전에 호출한다. 상한을 확인하고 남은 간격만큼 기다린 뒤 1회를 센다."""
    if self.sentCount >= self.maxCallCount:
      raise CallLimitExceededError(
        f"호출 상한({self.maxCallCount}회)에 도달해 요청을 전송하지 않았습니다."
      )
    self.complete()
    if self._lastCompletedAt is not None:
      remaining = self._lastCompletedAt + self.intervalSeconds - self._clock()
      if remaining > 0:
        self._sleep(remaining)
        self.waitedSeconds += remaining
    self._isSending = True
    self.sentCount += 1

  def complete(self) -> None:
    """진행 중인 전송의 완료 시각을 기록한다. 진행 중인 전송이 없으면 아무것도 하지 않는다."""
    if self._isSending:
      self._lastCompletedAt = self._clock()
      self._isSending = False


class RequestOrigin(NamedTuple):
  """요청 대상. host는 소문자, port는 기본값까지 채운 값이다."""

  scheme: str
  host: str
  port: int

  def __str__(self) -> str:
    host = f"[{self.host}]" if ":" in self.host else self.host
    return f"{self.scheme}://{host}:{self.port}"


def parseOrigin(url: object) -> RequestOrigin | None:
  """URL의 대상을 반환한다. 대상을 확실히 알 수 없으면 None을 반환한다.

  Requests는 urllib.parse로 연결 대상을 정하고 urllib3는 다른 해석기를 쓰므로, 두 해석 결과가
  다르거나 해석이 갈릴 수 있는 문자(공백, 제어 문자, 역슬래시, 비ASCII, userinfo)가 있으면
  알 수 없는 것으로 본다.
  """
  if not isinstance(url, str) or not url.isascii():
    return None
  if "\\" in url or any(character <= " " or character == "\x7f" for character in url):
    return None
  try:
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    host = parts.hostname
    port = parts.port
    other = parse_url(url)
  except (ValueError, LocationParseError):
    return None
  if scheme not in DEFAULT_PORTS or not host or "@" in parts.netloc:
    return None
  if (
    (other.scheme or "").lower() != scheme
    or (other.host or "").lower().strip("[]") != host
    or other.port != port
    or other.auth is not None
  ):
    return None
  return RequestOrigin(scheme, host, DEFAULT_PORTS[scheme] if port is None else port)


def describeTarget(url: object) -> str:
  """차단 사유에 남길 대상 표기. path, Query, userinfo는 포함하지 않는다."""
  try:
    parts = urlsplit(str(url))
    host = parts.hostname
    port = parts.port
  except ValueError:
    return "(해석할 수 없는 대상)"
  if not host:
    return "(해석할 수 없는 대상)"
  portText = "" if port is None else f":{port}"
  return maskText(f"{parts.scheme}://{host}{portText}")


class GuardedSession(requests.Session):
  """모든 전송(리다이렉트 포함)이 거치는 send에서 실행 여부, 대상, 호출 제한을 확인하는 Session.

  환경의 Proxy, netrc 인증, CA 설정은 대상 제한과 인증 주입 지점을 벗어날 수 있으므로
  사용하지 않는다(trust_env=False).
  """

  def __init__(
    self,
    allowedOrigin: RequestOrigin,
    timeoutSeconds: float,
    isExecutionEnabled: bool = False,
    authInjector: AuthInjector | None = None,
    callLimiter: CallLimiter | None = None,
  ) -> None:
    super().__init__()
    self.trust_env = False
    self.allowedOrigin = allowedOrigin
    self.timeoutSeconds = timeoutSeconds
    # True 객체만 활성으로 본다. 문자열 "false" 같은 값이 실행을 켜지 않게 한다.
    self.isExecutionEnabled = isExecutionEnabled is True
    self.authInjector = authInjector
    # 제한 없이 전송하는 구성을 허용하지 않는다. 대신 쓸 기본값은 두지 않는다.
    if self.isExecutionEnabled and callLimiter is None:
      raise ClientConfigurationError(LIMITER_REQUIRED_MESSAGE)
    self.callLimiter = callLimiter

  def send(self, request: requests.PreparedRequest, **kwargs: Any) -> requests.Response:
    if not self.isExecutionEnabled:
      raise ExecutionDisabledError("실행이 비활성 상태이므로 요청을 전송하지 않았습니다.")
    # 생성 뒤에 상태가 바뀌었을 수 있으므로 전송 시점에도 확인하고, 확인한 제한기를 이 전송에 쓴다.
    limiter = self.callLimiter
    if limiter is None:
      raise ClientConfigurationError(LIMITER_REQUIRED_MESSAGE)
    self._requireAllowedRequest(request)
    proxies = kwargs.get("proxies")
    if proxies is None:
      proxies = resolve_proxies(request, self.proxies, self.trust_env)
    if select_proxy(request.url, proxies):
      raise TargetBlockedError("Proxy를 거치는 요청", describeTarget(request.url))
    kwargs["proxies"] = proxies
    kwargs["timeout"] = self.timeoutSeconds
    # 본문까지 받은 시점이 응답 완료가 되도록 나눠 받기를 사용하지 않는다.
    kwargs["stream"] = False

    # 호출자의 요청 객체는 바꾸지 않고, 대상을 확인한 복사본에만 인증을 주입한다.
    outgoing = request.copy()
    if self.authInjector is not None:
      self.authInjector(outgoing)
      # 주입 과정에서 URL이나 Host Header가 바뀌었을 수 있으므로 다시 확인한다.
      self._requireAllowedRequest(outgoing)
    # 다른 확인을 모두 통과해 실제로 전송하기 직전에 센다.
    limiter.acquire()
    try:
      return super().send(outgoing, **kwargs)
    finally:
      limiter.complete()

  def resolve_redirects(
    self, resp: requests.Response, req: requests.PreparedRequest, *args: Any, **kwargs: Any
  ) -> Iterator[Any]:
    """Requests의 리다이렉트 처리는 그대로 두고 차단 사실에 단계 정보를 더한다."""
    try:
      yield from super().resolve_redirects(resp, req, *args, **kwargs)
    except TargetBlockedError as error:
      error.isRedirect = True
      raise
    except (requests.exceptions.RequestException, ClientConfigurationError):
      # ClientConfigurationError는 ValueError이지만 Location 해석 실패가 아니다.
      raise
    except ValueError:
      # Location을 해석하지 못하면 대상을 확인할 수 없으므로 차단으로 알린다.
      # 원본 예외 메시지에는 Location 값이 포함될 수 있어 연결하지 않는다.
      error = TargetBlockedError("Location을 해석할 수 없음", "(해석할 수 없는 대상)")
      error.isRedirect = True
      raise error from None

  def _requireAllowedRequest(self, request: requests.PreparedRequest) -> None:
    origin = parseOrigin(request.url)
    if origin != self.allowedOrigin:
      reason = "대상을 확인할 수 없는 URL" if origin is None else "설정한 대상과 다른 URL"
      raise TargetBlockedError(reason, describeTarget(request.url))
    for name, value in request.headers.items():
      if _toText(name).strip().lower() != "host":
        continue
      # Host Header는 연결 대상과 같은 값만 허용한다.
      if parseOrigin(f"{origin.scheme}://{_toText(value)}") != origin or any(
        mark in _toText(value) for mark in "/?#"
      ):
        raise TargetBlockedError("설정한 대상과 다른 Host Header", str(origin))


def _toText(value: object) -> str:
  return value.decode("latin-1") if isinstance(value, bytes) else str(value)


class JsonParseStatus(Enum):
  """응답 본문의 JSON 해석 상태."""

  PARSED = "parsed"
  FAILED = "failed"
  NOT_ATTEMPTED = "notAttempted"


class RequestFailureCause(Enum):
  """요청 예외의 종류. QA Result나 발생 원인 판정이 아니다."""

  TIMEOUT = "timeout"
  CONNECTION_ERROR = "connectionError"
  TOO_MANY_REDIRECTS = "tooManyRedirects"
  REQUEST_ERROR = "requestError"


class _NoData:
  """JSON 데이터가 없음을 나타낸다. JSON null(None)과 구분한다."""

  def __repr__(self) -> str:
    return "NO_DATA"

  def __bool__(self) -> bool:
    raise TypeError("NO_DATA는 참·거짓으로 판단하지 않습니다. parseStatus를 확인하세요.")


NO_DATA = _NoData()


@dataclass(frozen=True)
class ApiResult:
  """요청 결과(AUTOMATION_GUIDE 2절). QA Result를 담거나 결정하지 않는다.

  헤더, 본문, 데이터에는 민감정보가 있을 수 있어 repr에 포함하지 않는다.
  elapsedSeconds는 기록용이며 판정 기준이 아니다. 리다이렉트와 본문 수신 시간을 포함하고 호출 간격의
  대기 시간은 제외한다.
  requestPath는 응답을 확보한 경우 처음 전송한 요청의 인코딩된 Path(Query 제외)다. 선행 값이 담길 수
  있어 repr에 포함하지 않는다.
  """

  apiId: str
  elapsedSeconds: float
  statusCode: int | None = None
  headers: Mapping[str, str] | None = field(default=None, repr=False)
  body: bytes | None = field(default=None, repr=False)
  data: Any = field(default=NO_DATA, repr=False)
  parseStatus: JsonParseStatus = JsonParseStatus.NOT_ATTEMPTED
  failureCause: RequestFailureCause | None = None
  errorType: str | None = None
  errorMessage: str | None = None
  redirectCount: int = 0
  requestPath: str | None = field(default=None, repr=False)

  @property
  def hasResponse(self) -> bool:
    """HTTP 응답을 확보했는지 여부."""
    return self.statusCode is not None


class BaseApiClient:
  """설정한 대상 하나에 GET 요청을 보내고 ApiResult를 반환한다.

  데이터를 변경하는 요청은 대상이 아니므로 GET만 제공한다(AUTOMATION_GUIDE 11.4절).
  """

  def __init__(
    self,
    baseUrl: str,
    timeoutSeconds: float,
    isExecutionEnabled: bool = False,
    authInjector: AuthInjector | None = None,
    callLimiter: CallLimiter | None = None,
  ) -> None:
    self.origin = _requireBaseOrigin(baseUrl)
    self.baseUrl = baseUrl.rstrip("/")
    _requireTimeout(timeoutSeconds)
    self.session = GuardedSession(
      self.origin, timeoutSeconds, isExecutionEnabled, authInjector, callLimiter
    )

  def __enter__(self) -> "BaseApiClient":
    return self

  def __exit__(self, *args: Any) -> None:
    self.close()

  def close(self) -> None:
    self.session.close()

  def get(
    self,
    apiId: str,
    path: str,
    params: Any = None,
    headers: Mapping[str, str] | None = None,
  ) -> ApiResult:
    """대상 기준의 상대 path('/'로 시작)로 GET 요청을 1회 시작한다.

    같은 대상 안의 리다이렉트는 Requests 기본 동작대로 따라가므로 전송 횟수는 늘 수 있다.
    """
    self._requireRelativePath(apiId, path)
    # 요청 구성 오류(잘못된 Header 등)는 자동화 코드의 오류이므로 결과 객체로 바꾸지 않는다.
    prepared = self.session.prepare_request(
      requests.Request("GET", f"{self.baseUrl}{path}", params=params, headers=headers)
    )
    sendSettings = self.session.merge_environment_settings(prepared.url, {}, None, None, None)

    LOGGER.info("API 호출 %s GET path=%s", apiId, maskText(path))
    LOGGER.debug(
      "요청 구성 %s params=%s headers=%s", apiId, maskData(params), maskData(headers)
    )
    startedAt = time.perf_counter()
    waitedBefore = self._waitedSeconds()
    try:
      try:
        response = self.session.send(prepared, allow_redirects=True, **sendSettings)
      finally:
        # 호출 간격의 대기 시간은 응답 소요 시간에서 제외한다.
        startedAt += self._waitedSeconds() - waitedBefore
    except RequestBlockedError as error:
      LOGGER.error("요청 차단 %s %s", apiId, error)
      raise
    # ConnectTimeout은 ConnectionError이기도 하므로 Timeout을 먼저 처리한다.
    except requests.exceptions.Timeout as error:
      return self._buildFailure(apiId, startedAt, RequestFailureCause.TIMEOUT, error)
    except requests.exceptions.ConnectionError as error:
      return self._buildFailure(apiId, startedAt, RequestFailureCause.CONNECTION_ERROR, error)
    except requests.exceptions.TooManyRedirects as error:
      return self._buildFailure(apiId, startedAt, RequestFailureCause.TOO_MANY_REDIRECTS, error)
    except requests.exceptions.RequestException as error:
      return self._buildFailure(apiId, startedAt, RequestFailureCause.REQUEST_ERROR, error)
    return self._buildResponse(apiId, startedAt, response)

  def _waitedSeconds(self) -> float:
    limiter = self.session.callLimiter
    return 0.0 if limiter is None else limiter.waitedSeconds

  def _requireRelativePath(self, apiId: str, path: str) -> None:
    """절대 URL, scheme 상대 URL, '/'로 시작하지 않는 path는 대상을 바꿀 수 있어 차단한다."""
    if isinstance(path, str) and path.startswith("/") and not path.startswith(("//", "/\\")):
      return
    error = TargetBlockedError(
      "path는 '/' 하나로 시작하는 상대 경로여야 함", describeTarget(path)
    )
    LOGGER.error("요청 차단 %s %s", apiId, error)
    raise error

  def _buildResponse(
    self, apiId: str, startedAt: float, response: requests.Response
  ) -> ApiResult:
    elapsedSeconds = time.perf_counter() - startedAt
    try:
      data = response.json()
      parseStatus = JsonParseStatus.PARSED
    except ValueError as error:
      # 해석 실패를 빈 값 같은 기본값으로 대체하지 않는다. 본문은 기록하지 않는다.
      data = NO_DATA
      parseStatus = JsonParseStatus.FAILED
      LOGGER.error(
        "응답 JSON 해석 실패 %s status=%d 오류=%s",
        apiId, response.status_code, type(error).__name__,
      )
    LOGGER.info(
      "API 응답 %s status=%d redirects=%d elapsed=%.3f초",
      apiId, response.status_code, len(response.history), elapsedSeconds,
    )
    # 리다이렉트를 따라간 경우에도 처음 전송한 요청을 기준으로 한다.
    firstRequest = (response.history[0] if response.history else response).request
    return ApiResult(
      apiId=apiId,
      elapsedSeconds=elapsedSeconds,
      statusCode=response.status_code,
      headers=CaseInsensitiveDict(response.headers),
      body=response.content,
      data=data,
      parseStatus=parseStatus,
      redirectCount=len(response.history),
      requestPath=urlsplit(firstRequest.url).path,
    )

  def _buildFailure(
    self,
    apiId: str,
    startedAt: float,
    cause: RequestFailureCause,
    error: requests.exceptions.RequestException,
  ) -> ApiResult:
    errorType = type(error).__name__
    # str(error)에는 요청·리다이렉트의 URL이 형식과 관계없이 담길 수 있어 사용하지 않는다.
    errorMessage = f"예외 타입: {_describeErrorTypes(error)}"
    LOGGER.error(
      "API 요청 실패 %s 원인=%s 오류=%s: %s", apiId, cause.value, errorType, errorMessage
    )
    return ApiResult(
      apiId=apiId,
      elapsedSeconds=time.perf_counter() - startedAt,
      failureCause=cause,
      errorType=errorType,
      errorMessage=errorMessage,
    )


def _describeErrorTypes(error: BaseException) -> str:
  """예외와 그 원인의 타입 이름만 이어 반환한다. 메시지와 속성의 값은 읽지 않는다."""
  names: list[str] = []
  current: BaseException | None = error
  while current is not None and len(names) < MAX_CAUSE_DEPTH:
    names.append(type(current).__name__)
    candidates = (
      getattr(current, "reason", None),
      current.args[0] if current.args else None,
      current.__cause__,
      current.__context__,
    )
    current = next((item for item in candidates if isinstance(item, BaseException)), None)
  return " > ".join(names)


def _requireBaseOrigin(baseUrl: str) -> RequestOrigin:
  """대상 설정은 scheme://host[:port] 형식만 허용한다. 값은 메시지에 넣지 않는다."""
  origin = parseOrigin(baseUrl)
  if origin is not None:
    parts = urlsplit(baseUrl)
    if parts.path in ("", "/") and "?" not in baseUrl and "#" not in baseUrl:
      return origin
  raise ClientConfigurationError("baseUrl은 'http(s)://host[:port]' 형식이어야 합니다.")


def _requireCallLimit(maxCallCount: int, intervalSeconds: float) -> None:
  # bool은 int의 하위 타입이므로 별도로 제외한다.
  if isinstance(maxCallCount, bool) or not isinstance(maxCallCount, int) or maxCallCount < 1:
    raise ClientConfigurationError("maxCallCount는 1 이상의 정수로 지정해야 합니다.")
  if (
    isinstance(intervalSeconds, bool)
    or not isinstance(intervalSeconds, (int, float))
    or not math.isfinite(intervalSeconds)
    or intervalSeconds < 0
  ):
    raise ClientConfigurationError("intervalSeconds는 0 이상의 숫자로 지정해야 합니다.")


def _requireTimeout(timeoutSeconds: float) -> None:
  # bool은 int의 하위 타입이므로 별도로 제외한다.
  if (
    isinstance(timeoutSeconds, bool)
    or not isinstance(timeoutSeconds, (int, float))
    or not math.isfinite(timeoutSeconds)
    or timeoutSeconds <= 0
  ):
    raise ClientConfigurationError("timeoutSeconds는 0보다 큰 숫자로 지정해야 합니다.")
