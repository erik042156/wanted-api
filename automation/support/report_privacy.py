"""생성이 끝난 HTML·JUnit XML 리포트에서 로컬 계정명, 홈 디렉터리 경로, 호스트명을 치환한다.

값은 실행 시점에 조회하며 코드에 두지 않는다. 리포트 파일 자체를 바꾸고(별도 사본 없음) 다시 읽어
남은 값과 문서 구조를 확인한다. 치환이나 확인에 실패하면 이 실행의 리포트를 삭제하고 실행을 실패로
끝낸다.

대상은 이 실행이 쓴 파일뿐이다. 설정 시점의 상태(링크 대상, inode, 수정·변경 시각, 크기)를 기록하고
그 뒤에 새로 생겼거나 바뀐 파일만 치환·삭제한다. 중단·거부로 끝나 쓰지 못한 경로의 기존 파일은
바꾸지 않는다.

conftest.py가 연결하며, conftest.py를 읽지 않거나 늦게 읽는 실행은 network_guard.py가 연결한다.

치환 범위
- 홈 디렉터리 경로: 절대·상대 표현, 퍼센트 인코딩, JSON·HTML escape 형태
- 계정명·호스트명: 5자 이상이고 일반적인 이름이 아니면 위치와 관계없이 치환하며, '...' 자르기 표시에
  붙은 4자 이상의 앞·뒤 조각도 치환한다. 3~4자는 단어 단위로, 일반적인 이름(runner, root 등)과 2자
  이하는 홈 경로, pytest-of-<계정>, USER=<계정>, @<호스트>처럼 문맥이 드러나는 위치만 치환한다.
- JUnit testsuite의 hostname 속성: 값과 관계없이 치환한다.
- self-contained HTML의 data URI(base64) 내용
- --self-contained-html 없는 --html이 옆의 assets/에 쓰는 파일. 파일 이름에 값이 있으면 실패로
  처리한다.

한계
- 차단 장치(network_guard)와 conftest.py를 모두 뺀 실행, 터미널 출력과 CI 로그, 리포트가 아닌 파일에는
  적용되지 않는다.
- 이 실행이 쓴 파일인지는 파일 상태로 판단한다. 실행 중에 다른 프로세스가 바꾼 파일도 대상이 된다.
- 실행 중에 읽거나 쓸 수 없게 된 위치(권한 변경 등)의 파일은 지우지 못할 수 있다. 특히 목록을 읽을 수
  없게 된 asset 디렉터리의 새 파일은 이름을 알 수 없어 남는다. 이 경우에도 실행은 실패한다.
- 프로세스가 강제 종료(SIGKILL, 처리하지 않은 SIGTERM)되면 치환 전 파일이 남을 수 있다.
- 짧거나 일반적인 이름은 문맥이 없는 위치에서 남는다. 계정의 실제 이름(gecos), 컴퓨터 표시 이름,
  위에 적지 않은 변형(압축, 2중 base64, 줄이 나뉜 값 등)은 찾지 않는다.
- pytest-html의 asset 위치(assets/)와 옵션 이름, ini 조회 캐시, 설정 정리(cleanup) 순서에 의존한다.
"""

import base64
import binascii
import getpass
import html
import json
import logging
import os
import platform
import re
import socket
import unicodedata
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote
from xml.etree import ElementTree

import pytest

try:
  import pwd
except ImportError:  # pragma: no cover - POSIX가 아닌 환경
  pwd = None

LOGGER = logging.getLogger(__name__)

HOME_MASK = "[HOME]"
ACCOUNT_MASK = "[USER]"
HOST_MASK = "[HOST]"
HTML_KIND = "html"
XML_KIND = "xml"
# 해석할 구조가 없는 부가 파일(css, 첨부 text·json·image)
ASSET_KIND = "asset"
# pytest-html이 HTML 옆에 asset 파일을 쓰는 디렉터리
ASSET_DIR_NAME = "assets"
PLUGIN_NAME = "reportPrivacy"

# 이 길이 이상이고 일반적인 이름이 아니면 위치와 관계없이 치환한다.
DISTINCT_LENGTH = 5
# 이 길이 이상이면 단어 단위로 치환한다. 더 짧으면 문맥이 드러나는 위치만 치환한다.
WORD_LENGTH = 3
# 자르기 표시에 붙은 조각을 치환하는 최소 길이
FRAGMENT_LENGTH = 4
# 다른 식별자와 겹치기 쉬운 계정·호스트 이름
GENERIC_NAMES = frozenset(
  """
  root runner user users admin administrator test tester ubuntu debian centos fedora ec2-user
  vagrant docker jenkins gitlab-runner github circleci build builder ci cd dev devel developer
  guest nobody daemon app apps service node python pytest home work worker agent host local mac
  macos macbook linux default owner system server computer automation api
  """.split()
)
# 특정 장치를 가리키지 않아 치환하지 않는 호스트명
IGNORED_HOSTS = frozenset({"localhost", "localhost.localdomain", "ip6-localhost"})

# 단어 시작. JSON·URL·XML의 escape 표기 뒤도 시작으로 본다.
_WORD_START = r"(?:(?<![A-Za-z0-9_])|(?<=\\[ntr])|(?<=%[0-9A-Fa-f]{2})|(?<=#x0[9ADad]))"
_WORD_END = r"(?![A-Za-z0-9_])"
_NAME_END = r"(?![A-Za-z0-9])"
# 항목 이름과 값 사이에 올 수 있는 구분자(따옴표와 그 escape 표기 포함)
_SEPARATOR = r"(?:\\*[\"']|&(?:amp;)*(?:#x?[0-9A-Fa-f]+|quot|apos);|[ \t:=])+"
_DATA_URI = re.compile(r"(data:[\w.+/-]*(?:;charset=[\w-]+)?;base64,)([A-Za-z0-9+/]+={0,2})")
_JUNIT_HOSTNAME = re.compile(r"(<testsuite\b[^<>]*?\shostname=\")([^\"]*)(\")")
_JSON_BLOB = re.compile(r"data-jsonblob=\"([^\"]*)\"")


class ReportPrivacyError(RuntimeError):
  """리포트의 치환이나 확인에 실패했다. 메시지에 경로와 값을 넣지 않는다."""


class LocalIdentity(NamedTuple):
  accounts: frozenset[str]
  homes: frozenset[str]
  hosts: frozenset[str]


def collectIdentity() -> LocalIdentity:
  """실행 환경의 계정명, 홈 경로, 호스트명을 조회한다.

  계정명이나 홈 경로를 하나도 얻지 못하면 확인할 수 없으므로 실패한다.
  """
  accounts: set[str] = set()
  homes: set[str] = set()
  hosts: set[str] = set()

  def attempt(label: str, read: Callable[[], None]) -> None:
    try:
      read()
    except (OSError, KeyError, RuntimeError, ImportError) as error:
      # 한 경로의 조회 실패는 다른 경로의 값으로 보완한다. 모두 실패하면 아래에서 거부한다.
      LOGGER.debug("로컬 정보 조회 실패 항목=%s 오류=%s", label, type(error).__name__)

  attempt("getuser", lambda: accounts.add(getpass.getuser()))
  for name in ("USER", "LOGNAME", "USERNAME"):
    accounts.add(os.environ.get(name, ""))
  if pwd is not None:
    def readPasswd() -> None:
      entry = pwd.getpwuid(os.getuid())
      accounts.add(entry.pw_name)
      homes.add(entry.pw_dir)

    attempt("passwd", readPasswd)
  homes.add(os.environ.get("HOME", ""))
  attempt("home", lambda: homes.add(str(Path.home())))
  homes.update([os.path.realpath(home) for home in homes if home])
  attempt("node", lambda: hosts.add(platform.node()))
  attempt("hostname", lambda: hosts.add(socket.gethostname()))
  hosts.update([label for host in hosts if (label := _shortHost(host))])

  identity = LocalIdentity(
    frozenset(filter(None, accounts)),
    frozenset(
      home.rstrip("/") for home in homes if os.path.isabs(home) and home.rstrip("/")
    ),
    frozenset(host for host in hosts if host and host.lower() not in IGNORED_HOSTS),
  )
  if not identity.accounts or not identity.homes:
    raise ReportPrivacyError("로컬 계정명 또는 홈 디렉터리를 확인할 수 없습니다.")
  return identity


def _shortHost(host: str) -> str:
  """도메인을 뺀 호스트명. IP 주소처럼 숫자로 시작하는 구간은 이름으로 쓰지 않는다."""
  label = host.split(".", 1)[0]
  return "" if label.isdigit() else label


def mergeIdentity(first: LocalIdentity, second: LocalIdentity) -> LocalIdentity:
  return LocalIdentity(*(left | right for left, right in zip(first, second)))


def _variants(value: str) -> list[str]:
  """리포트에 쓰일 수 있는 표기. 긴 것부터 반환한다."""
  forms: set[str] = set()
  for base in {value, unicodedata.normalize("NFC", value), unicodedata.normalize("NFD", value)}:
    once = json.dumps(base)[1:-1]
    forms.update(
      (base, once, json.dumps(once)[1:-1], html.escape(base), quote(base), quote(base, safe=""))
    )
  return sorted(forms, key=len, reverse=True)


class _Rule(NamedTuple):
  """pattern의 keep 그룹은 남기고 나머지를 mask로 바꾼다."""

  pattern: re.Pattern
  mask: str


def _rule(expression: str, mask: str) -> _Rule:
  return _Rule(re.compile(expression, re.IGNORECASE), mask)


def _replacement(rule: _Rule) -> Callable[[re.Match], str]:
  def replace(match: re.Match) -> str:
    keep = match.groupdict().get("keep")
    if keep is not None:
      return keep + rule.mask
    start = match.start()
    backslashes = 0
    while start > backslashes and match.string[start - backslashes - 1] == "\\":
      backslashes += 1
    first = match.group()[0]
    # 홀수 개의 역슬래시 뒤 첫 글자는 escape 표기의 일부이므로 남겨 문서 구조를 유지한다.
    if backslashes % 2 and first.isalnum():
      return first + rule.mask
    return rule.mask

  return replace


def _homeRules(home: str) -> Iterable[_Rule]:
  # '/root'처럼 한 단계인 경로는 다른 경로의 일부('/api/root')를 바꾸지 않도록 앞도 확인한다.
  start = r"(?<![A-Za-z0-9_-])" if home.count("/") < 2 else ""
  for form in _variants(home):
    yield _rule(f"{start}{re.escape(form)}{_WORD_END}", HOME_MASK)


def _isGeneric(name: str) -> bool:
  return name.lower() in GENERIC_NAMES


def _tierRules(name: str, mask: str, hasFragments: bool = True) -> Iterable[_Rule]:
  """이름의 길이와 일반성에 따른 규칙(문맥 규칙 제외)."""
  if _isGeneric(name) or len(name) < WORD_LENGTH:
    return
  forms = _variants(name)
  if len(name) < DISTINCT_LENGTH:
    for form in forms:
      # '-'로 이어진 이름은 다른 식별자로 본다.
      yield _rule(f"{_WORD_START}(?<!-){re.escape(form)}(?![A-Za-z0-9_-])", mask)
    return
  for form in forms:
    yield _rule(re.escape(form), mask)
  # 긴 출력이 잘리면 이름의 앞이나 뒤만 남는다.
  lengths = range(len(name) - 1, FRAGMENT_LENGTH - 1, -1)
  if hasFragments and lengths:
    suffixes = "|".join(re.escape(name[-length:]) for length in lengths)
    prefixes = "|".join(re.escape(name[:length]) for length in lengths)
    yield _rule(rf"(?P<keep>\.\.\.)(?:{suffixes}){_NAME_END}", mask)
    yield _rule(rf"(?<![A-Za-z0-9])(?:{prefixes})(?=\.\.\.)", mask)


def _accountRules(account: str) -> Iterable[_Rule]:
  for form in _variants(account):
    name = re.escape(form) + _NAME_END
    for context in (
      r"(?:Users|home)(?:/|\\+|%2F)",
      r"[-_]Users[-_]",
      r"pytest-of-",
      r"~",
      rf"(?<![A-Za-z0-9])(?:USER|LOGNAME|USERNAME){_SEPARATOR}",
    ):
      yield _rule(f"(?P<keep>{context}){name}", ACCOUNT_MASK)
    yield _rule(rf"{_WORD_START}{re.escape(form)}(?=@{re.escape(HOST_MASK)})", ACCOUNT_MASK)
  yield from _tierRules(account, ACCOUNT_MASK)


def _hostRules(host: str) -> Iterable[_Rule]:
  for form in _variants(host):
    for context in (r"@", rf"(?<![A-Za-z0-9])HOSTNAME{_SEPARATOR}"):
      yield _rule(f"(?P<keep>{context}){re.escape(form)}(?![A-Za-z0-9-])", HOST_MASK)
  # 도메인이 있는 이름의 조각('local' 등)은 일반 단어와 겹치며, 앞부분은 짧은 호스트명의 조각이 가린다.
  yield from _tierRules(host, HOST_MASK, hasFragments="." not in host)


class IdentityScrubber:
  """홈 경로, 호스트명, 계정명 순서로 긴 값부터 치환한다."""

  def __init__(self, identity: LocalIdentity) -> None:
    def longestFirst(values: frozenset[str]) -> list[str]:
      return sorted(values, key=lambda value: (-len(value), value))

    self.rules: list[_Rule] = [
      *(rule for home in longestFirst(identity.homes) for rule in _homeRules(home)),
      *(rule for host in longestFirst(identity.hosts) for rule in _hostRules(host)),
      *(rule for account in longestFirst(identity.accounts) for rule in _accountRules(account)),
    ]

  def scrub(self, text: str) -> str:
    """data URI의 base64 내용은 해석해서 치환하고, 나머지는 문자열 그대로 치환한다."""
    pieces = []
    end = 0
    for match in _DATA_URI.finditer(text):
      pieces.append(self._scrubText(text[end:match.start()]))
      pieces.append(match.group(1) + self._scrubPayload(match.group(2)))
      end = match.end()
    pieces.append(self._scrubText(text[end:]))
    return "".join(pieces)

  def countRemaining(self, text: str) -> int:
    count = 0
    end = 0
    for match in _DATA_URI.finditer(text):
      count += self._countText(text[end:match.start()])
      decoded = _decodePayload(match.group(2))
      if decoded is not None:
        count += self._countText(decoded.decode("utf-8", errors="replace"))
      end = match.end()
    return count + self._countText(text[end:])

  def _scrubText(self, text: str) -> str:
    for rule in self.rules:
      text = rule.pattern.sub(_replacement(rule), text)
    return text

  def _countText(self, text: str) -> int:
    return sum(1 for rule in self.rules for _ in rule.pattern.finditer(text))

  def _scrubPayload(self, payload: str) -> str:
    decoded = _decodePayload(payload)
    if decoded is None:
      return payload
    try:
      content = decoded.decode("utf-8")
    except UnicodeDecodeError:
      # binary는 바꾸지 않는다. 값이 들어 있으면 확인 단계에서 실패한다.
      return payload
    scrubbed = self._scrubText(content)
    if scrubbed == content:
      return payload
    return base64.b64encode(scrubbed.encode("utf-8")).decode("ascii")


def _decodePayload(payload: str) -> bytes | None:
  try:
    return base64.b64decode(payload, validate=True)
  except (binascii.Error, ValueError):
    return None


def _requireStructure(text: str, kind: str) -> None:
  """XML은 해석되어야 하고, HTML의 내장 JSON(data-jsonblob)은 해석되어야 한다."""
  if kind == XML_KIND:
    ElementTree.fromstring(text.encode("utf-8"))
  elif kind == HTML_KIND:
    for blob in _JSON_BLOB.findall(text):
      json.loads(html.unescape(blob))


def _requireRegularFile(target: Path) -> None:
  if not target.is_file():
    raise ReportPrivacyError("일반 파일이 아닌 리포트는 치환할 수 없습니다.")


def sanitizeReport(path: Path, kind: str, scrubber: IdentityScrubber) -> None:
  """리포트 파일을 치환한 내용으로 바꾸고 다시 읽어 확인한다. 만들어지지 않은 파일은 건너뛴다."""
  target = Path(os.path.realpath(path))
  if str(target) == os.devnull or not target.exists():
    return
  _requireRegularFile(target)
  original = target.read_bytes()
  try:
    text = original.decode("utf-8")
  except UnicodeDecodeError:
    if kind != ASSET_KIND:
      raise
    # binary 첨부는 바꾸지 않고, 값이 들어 있으면 실패로 처리한다.
    if scrubber.countRemaining(original.decode("utf-8", errors="replace")):
      raise ReportPrivacyError("binary 첨부에 로컬 정보가 있습니다.") from None
    return
  # 원래 깨진 파일(쓰기 중 중단 등)은 확인할 수 없으므로 실패로 처리한다.
  _requireStructure(text, kind)
  scrubbed = scrubber.scrub(text)
  if kind == XML_KIND:
    scrubbed = _JUNIT_HOSTNAME.sub(rf"\g<1>{HOST_MASK}\g<3>", scrubbed)
  target.write_bytes(scrubbed.encode("utf-8"))
  written = target.read_bytes().decode("utf-8")
  remaining = scrubber.countRemaining(written)
  if kind == XML_KIND:
    remaining += sum(
      match.group(2) != HOST_MASK for match in _JUNIT_HOSTNAME.finditer(written)
    )
  if remaining:
    raise ReportPrivacyError(f"치환 후에도 로컬 정보가 {remaining}건 남았습니다.")
  _requireStructure(written, kind)


class FileState(NamedTuple):
  """파일이 다시 쓰였는지 확인하는 정보. 내용이 같게 다시 써도 시각이 달라진다."""

  linkTarget: str | None
  device: int | None = None
  inode: int | None = None
  size: int | None = None
  modifiedNs: int | None = None
  changedNs: int | None = None


def readState(path: Path) -> FileState | None:
  """파일과 심볼릭 링크의 현재 상태. 없으면 None이다."""
  linkTarget = os.readlink(path) if path.is_symlink() else None
  try:
    status = path.stat()
  except (FileNotFoundError, NotADirectoryError):
    return None if linkTarget is None else FileState(linkTarget)
  return FileState(
    linkTarget, status.st_dev, status.st_ino, status.st_size,
    status.st_mtime_ns, status.st_ctime_ns,
  )


def isWritten(path: Path, before: FileState | None) -> bool:
  """기록한 상태 이후에 새로 생겼거나 바뀐 파일인지 확인한다. 예외를 전파하지 않는다."""
  try:
    state = readState(path)
  except Exception:
    # 확인할 수 없으면 원문이 남지 않도록 이 실행이 쓴 파일로 본다. 이어지는 치환이나 삭제의 실패가
    # 기록되므로 삭제 대상 계산 중에는 로그를 남기지 않는다.
    return True
  return state is not None and state != before


def _mayBeFile(path: Path) -> bool:
  """파일이거나 확인할 수 없는 항목이다."""
  try:
    return path.is_file()
  except OSError:
    return True


def listFiles(directory: Path) -> Iterator[Path]:
  """디렉터리 바로 아래의 파일. 디렉터리를 읽을 수 없으면 OSError가 발생한다."""
  if not directory.is_dir():
    return
  for path in directory.iterdir():
    if _mayBeFile(path):
      yield path


class ReportSnapshot(NamedTuple):
  """리포트를 쓰기 전의 상태. files는 리포트 경로, assets는 asset 디렉터리별 파일의 상태다."""

  files: dict[Path, FileState | None]
  assets: dict[Path, dict[Path, FileState | None]]


def takeSnapshot(reports: list[tuple[Path, str]]) -> ReportSnapshot:
  directories = [path.parent / ASSET_DIR_NAME for path, kind in reports if kind == HTML_KIND]
  return ReportSnapshot(
    {path: readState(path) for path, _ in reports},
    {
      directory: {path: readState(path) for path in listFiles(directory)}
      for directory in directories
    },
  )


SNAPSHOT_KEY = pytest.StashKey[ReportSnapshot]()


def _removeFile(target: Path) -> list[str]:
  """파일 하나를 삭제하고, 삭제할 수 없으면 내용을 비운다. 남긴 실패 내용을 반환한다."""
  try:
    if not (target.is_file() or target.is_symlink()):
      return []
  except Exception:
    # 종류를 확인할 수 없어도 삭제를 시도한다.
    pass
  try:
    target.unlink()
    return []
  except FileNotFoundError:
    return []
  except Exception as error:
    # 어떤 오류든 원문이 남지 않도록 내용 제거를 시도한다.
    failures = [f"삭제 실패({type(error).__name__})"]
  try:
    target.write_bytes(b"")
  except Exception as error:
    failures.append(f"내용 제거 실패({type(error).__name__}). 직접 삭제하세요")
  return failures


def removeReports(paths: Iterable[Path]) -> None:
  """리포트를 모두 삭제한다. 한 항목의 실패나 중단이 다른 항목의 삭제를 건너뛰지 않는다.

  실패는 삭제를 모두 시도한 뒤에 기록하고, 중단은 그 뒤에 다시 발생시킨다.
  """
  failures: list[str] = []
  interrupt: BaseException | None = None
  for path in paths:
    targets = [path]
    try:
      # 심볼릭 링크는 대상(원문)과 링크를 모두 없앤다.
      targets.insert(0, Path(os.path.realpath(path)))
    except Exception as error:
      failures.append(f"링크 대상 확인 실패({type(error).__name__})")
    for target in dict.fromkeys(targets):
      if str(target) == os.devnull:
        continue
      try:
        failures.extend(_removeFile(target))
      except BaseException as error:
        # 어떤 오류나 중단이든 남은 항목의 삭제를 계속한다.
        failures.append(f"삭제 중 오류({type(error).__name__})")
        if not isinstance(error, Exception):
          interrupt = error
  # 파일 이름에는 로컬 정보가 있을 수 있어 남기지 않는다.
  for failure in failures:
    LOGGER.critical("리포트 %s", failure)
  if interrupt is not None:
    raise interrupt


class ReportPrivacyPlugin:
  """리포트를 쓰는 모든 sessionfinish 뒤에 치환한다. 그 단계에 도달하지 못하면 설정 정리 때 한다."""

  def __init__(
    self,
    config: pytest.Config,
    identity: LocalIdentity,
    reports: list[tuple[Path, str]],
    snapshot: ReportSnapshot,
  ) -> None:
    self.config = config
    self.identity = identity
    self.reports = reports
    self.snapshot = snapshot
    self.isFinished = False
    self.hasFailed = False

  def findWrittenReports(self) -> list[tuple[Path, str]]:
    """이 실행에서 만들거나 바꾼 리포트 파일."""
    return [
      (path, kind) for path, kind in self.reports if isWritten(path, self.snapshot.files[path])
    ]

  def findWrittenAssets(self) -> tuple[list[tuple[Path, str]], bool]:
    """이 실행에서 만들거나 바꾼 asset 파일과, 모든 asset 디렉터리를 확인했는지 여부.

    디렉터리를 읽지 못해도 예외를 전파하지 않고, 이름을 아는 파일은 대상에 남긴다.
    """
    # self-contained HTML은 asset 파일을 쓰지 않는다.
    if getattr(self.config.option, "self_contained_html", False):
      return [], True
    written: list[tuple[Path, str]] = []
    isComplete = True
    for directory, before in self.snapshot.assets.items():
      candidates = dict.fromkeys(before)
      try:
        for path in listFiles(directory):
          candidates[path] = None
      except Exception:
        isComplete = False
      written.extend(
        (path, ASSET_KIND) for path in candidates if isWritten(path, before.get(path))
      )
    return written, isComplete

  def finalize(self) -> bool:
    """한 번만 치환한다. 실패하면 이 실행이 쓴 리포트를 모두 삭제하고 False를 반환한다."""
    if self.isFinished:
      return not self.hasFailed
    self.isFinished = True
    try:
      # 치환이 파일 상태를 바꾸므로 대상을 먼저 확정한다.
      reports = self.findWrittenReports()
      assets, isComplete = self.findWrittenAssets()
      if not isComplete:
        raise ReportPrivacyError(
          "asset 디렉터리를 확인할 수 없습니다. 남은 asset 파일은 직접 삭제하세요."
        )
      targets = [*reports, *assets]
      if not targets:
        return True
      scrubber = IdentityScrubber(mergeIdentity(self.identity, collectIdentity()))
      for path, kind in targets:
        if kind == ASSET_KIND and scrubber.countRemaining(path.name):
          raise ReportPrivacyError("asset 파일 이름에 로컬 정보가 있습니다.")
        sanitizeReport(path, kind, scrubber)
    except BaseException as error:
      # 어떤 오류나 중단이든 원문 리포트가 남으면 안 된다.
      self.hasFailed = True
      self._removeWritten()
      # 오류 내용에는 값이 있을 수 있어 타입만 남긴다.
      detail = str(error) if isinstance(error, ReportPrivacyError) else type(error).__name__
      LOGGER.critical("리포트의 로컬 정보 치환 실패로 리포트를 삭제함: %s", detail)
      if not isinstance(error, Exception):
        raise
    return not self.hasFailed

  def _removeWritten(self) -> None:
    """리포트 파일을 먼저 삭제한 뒤 asset을 확인해 삭제한다.

    치환한 파일도 기록한 상태와 다르므로 다시 찾으면 이 실행이 쓴 파일이 모두 포함된다.
    """
    try:
      removeReports([path for path, _ in self.findWrittenReports()])
    finally:
      removeReports([path for path, _ in self.findWrittenAssets()[0]])

  def _markFailed(self, session: pytest.Session) -> None:
    if session.exitstatus in (pytest.ExitCode.OK, pytest.ExitCode.NO_TESTS_COLLECTED):
      session.exitstatus = pytest.ExitCode.TESTS_FAILED
    reporter = self.config.pluginmanager.get_plugin("terminalreporter")
    if reporter:
      reporter.write_line("리포트의 로컬 정보 치환에 실패해 리포트를 삭제했습니다.", red=True)

  # tryfirst wrapper는 리포트를 쓰고 고치는 다른 sessionfinish 구현을 모두 감싼다.
  @pytest.hookimpl(wrapper=True, tryfirst=True)
  def pytest_sessionfinish(self, session: pytest.Session):
    try:
      result = yield
    except BaseException as error:
      if not self.finalize():
        self._markFailed(session)
        # pytest.exit의 종료 코드가 실패를 성공으로 덮지 않게 한다.
        if isinstance(error, pytest.exit.Exception) and error.returncode == pytest.ExitCode.OK:
          error.returncode = pytest.ExitCode.TESTS_FAILED
      raise
    if not self.finalize():
      self._markFailed(session)
    return result

  def cleanup(self) -> None:
    if not self.isFinished and not self.finalize():
      raise pytest.UsageError("리포트의 로컬 정보 치환에 실패해 리포트를 삭제했습니다.")


def getReportPaths(config: pytest.Config) -> list[tuple[Path, str]]:
  """pytest-html·JUnit 플러그인과 같은 방식·시점의 작업 디렉터리 기준으로 경로를 확정한다."""
  reports = []
  htmlPath = getattr(config.option, "htmlpath", None)
  if htmlPath:
    reports.append((Path.cwd() / Path(os.path.expandvars(htmlPath)).expanduser(), HTML_KIND))
  xmlPath = getattr(config.option, "xmlpath", None)
  if xmlPath:
    expanded = os.path.expanduser(os.path.expandvars(xmlPath))
    reports.append((Path(os.path.abspath(expanded)), XML_KIND))
  return reports


def _refuse(message: str) -> None:
  LOGGER.critical(message)
  raise pytest.UsageError(message)


def rememberReportState(config: pytest.Config) -> None:
  """리포트 플러그인이 파일을 쓰기 전의 상태를 남긴다. 연결 시점이 늦어도 이 상태를 기준으로 한다."""
  try:
    config.stash[SNAPSHOT_KEY] = takeSnapshot(getReportPaths(config))
  except OSError as error:
    _refuse(f"리포트 경로의 상태를 확인할 수 없습니다({type(error).__name__}).")


def installReportPrivacy(config: pytest.Config) -> None:
  """리포트를 만드는 실행에 치환을 한 번 연결한다. 보호할 수 없는 구성은 거부한다."""
  existing = config.pluginmanager.get_plugin(PLUGIN_NAME)
  if isinstance(existing, ReportPrivacyPlugin):
    return
  reports = getReportPaths(config)
  if not reports:
    return
  if config.pluginmanager.is_blocked(PLUGIN_NAME):
    _refuse(f"리포트의 로컬 정보 치환(-p no:{PLUGIN_NAME})은 해제할 수 없습니다.")
  if existing is not None:
    _refuse(
      f"다른 plugin이 {PLUGIN_NAME} 이름을 사용해 리포트의 로컬 정보 치환을 연결할 수 없습니다."
    )
  try:
    for path, _ in reports:
      if str(path) != os.devnull and path.exists() and not path.is_file():
        _refuse("리포트 경로는 일반 파일이어야 합니다(로컬 정보 치환 대상).")
    identity = collectIdentity()
    snapshot = takeSnapshot(reports)
  except ReportPrivacyError as error:
    _refuse(str(error))
  except OSError as error:
    _refuse(f"리포트 경로의 상태를 확인할 수 없습니다({type(error).__name__}).")
  early = config.stash.get(SNAPSHOT_KEY, None)
  if early is not None:
    # 파일을 쓰기 전의 상태가 있으면 우선한다.
    snapshot = ReportSnapshot(
      {**snapshot.files, **{p: s for p, s in early.files.items() if p in snapshot.files}},
      {**snapshot.assets, **{d: s for d, s in early.assets.items() if d in snapshot.assets}},
    )
  plugin = ReportPrivacyPlugin(config, identity, reports, snapshot)
  config.pluginmanager.register(plugin, PLUGIN_NAME)
  config.add_cleanup(plugin.cleanup)
  # 테스트마다 쓰는 설정은 실행 중에 치환 전 파일을 남기므로 끈다(공개 API가 없어 조회 캐시에 지정).
  hasHtml = any(kind == HTML_KIND for _, kind in reports)
  if hasHtml and config.getini("generate_report_on_test"):
    LOGGER.warning("로컬 정보 치환을 위해 generate_report_on_test를 끕니다.")
    config._inicache["generate_report_on_test"] = False
