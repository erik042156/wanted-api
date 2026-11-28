"""JSON 데이터의 구조와 타입 검증(AUTOMATION_GUIDE 4, 5.3절).

필드 미존재, null, 빈 Array, 빈 Object를 구분하며 Boolean은 Number로 보지 않는다. NaN·Infinity(-Infinity
포함)는 JSON 타입이 아닌 값이므로 Number를 기대하면 타입 위반이다(8절, 20.5절). 존재만 확인하는 경로는
값과 관계없이 존재로 본다. 위반 내역만
반환하고 판정하지 않는다. 위반 내역에는 실제 값을 담지 않고 데이터 상태와 타입만 담는다.

필드 경로 형식
- "data.company.id": Object의 필드를 순서대로 따라간다.
- "data[].id": data Array의 모든 요소를 확인한다. "[]"는 최상위 Array의 모든 요소다.
- "": 전달한 값 자체.
'.', '[', ']'가 들어간 필드 이름은 경로로 표현할 수 없다.
"""

import math
import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Any

ROOT_PATH = "(최상위)"
# 유한하지 않은 숫자의 '실제' 표기
NON_FINITE = "NaN·Infinity(Number 아님)"
_SEGMENT = re.compile(r"(?P<name>[^.\[\]]*)(?P<each>(?:\[\])*)")


class JsonType(Enum):
  OBJECT = "Object"
  ARRAY = "Array"
  STRING = "String"
  NUMBER = "Number"
  BOOLEAN = "Boolean"
  NULL = "null"


class DataState(Enum):
  """값의 데이터 상태. VALUE는 나머지 네 상태가 아닌 모든 값이다."""

  MISSING = "필드 미존재"
  NULL = "null"
  EMPTY_ARRAY = "빈 Array"
  EMPTY_OBJECT = "빈 Object"
  VALUE = "값"


class _Missing:
  """Object에 필드가 없음을 나타낸다. null(None)과 구분한다."""

  def __repr__(self) -> str:
    return "MISSING"

  def __bool__(self) -> bool:
    raise TypeError("MISSING은 참·거짓으로 판단하지 않습니다.")


MISSING = _Missing()


@dataclass(frozen=True)
class Violation:
  """위반 1건: 실제 위치, 기대, 실제."""

  path: str
  expected: str
  actual: str


@dataclass(frozen=True)
class FieldCheck:
  """필드 경로 1개의 확인 결과.

  위반이 없어도 확인한 대상이 없을 수 있으므로 checkedCount를 함께 확인해야 한다.
  - checkedCount: 경로 끝까지 도달해 확인한 위치의 수(마지막 필드가 없는 위치 포함)
  - emptyArrayPaths: 요소가 없어 하위를 확인하지 못한 빈 Array의 위치
  중간 경로를 따라갈 수 없는 위치는 violations에 남기고 checkedCount에 넣지 않는다.
  """

  violations: tuple[Violation, ...]
  checkedCount: int
  emptyArrayPaths: tuple[str, ...]


def getJsonType(value: Any) -> JsonType | None:
  """값의 JSON 타입. MISSING 등 JSON 값이 아니면 None을 반환한다."""
  if value is None:
    return JsonType.NULL
  # bool은 int의 하위 타입이므로 Number보다 먼저 확인한다.
  if isinstance(value, bool):
    return JsonType.BOOLEAN
  if isinstance(value, int):
    return JsonType.NUMBER
  if isinstance(value, float):
    return JsonType.NUMBER if math.isfinite(value) else None
  if isinstance(value, str):
    return JsonType.STRING
  if isinstance(value, Mapping):
    return JsonType.OBJECT
  if isinstance(value, (list, tuple)):
    return JsonType.ARRAY
  return None


def readField(container: Mapping, name: str) -> Any:
  """Object의 필드 값을 반환한다. 필드가 없으면 MISSING을 반환한다."""
  if not isinstance(container, Mapping):
    raise TypeError(f"Object에서만 필드를 읽을 수 있습니다: {type(container).__name__}")
  return container[name] if name in container else MISSING


def getDataState(value: Any) -> DataState:
  if value is MISSING:
    return DataState.MISSING
  if value is None:
    return DataState.NULL
  jsonType = getJsonType(value)
  if jsonType is JsonType.ARRAY and len(value) == 0:
    return DataState.EMPTY_ARRAY
  if jsonType is JsonType.OBJECT and len(value) == 0:
    return DataState.EMPTY_OBJECT
  return DataState.VALUE


def describeValue(value: Any) -> str:
  """위반 내역의 '실제'에 쓰는 표기. 값 자체는 포함하지 않는다."""
  state = getDataState(value)
  if state is not DataState.VALUE:
    return state.value
  jsonType = getJsonType(value)
  if jsonType:
    return jsonType.value
  if isinstance(value, float):
    return NON_FINITE
  return f"JSON 타입 아님({type(value).__name__})"


def findFieldViolations(
  data: Any,
  fieldPath: str,
  allowedTypes: JsonType | Collection[JsonType] | None = None,
) -> FieldCheck:
  """경로가 가리키는 모든 위치의 존재와 타입을 확인한다.

  allowedTypes를 생략하면 존재만 확인한다(null도 존재). 여러 타입을 주면 그중 하나를 허용한다.
  경로나 타입 지정이 잘못되면 위반이 아니라 ValueError(자동화 코드 오류)를 발생시킨다.
  """
  allowed = _normalizeTypes(allowedTypes)
  steps = _parsePath(fieldPath)
  violations: list[Violation] = []
  emptyArrayPaths: list[str] = []
  checkedCount = 0

  def visit(value: Any, path: str, position: int) -> None:
    nonlocal checkedCount
    if position == len(steps):
      checkedCount += 1
      if value is MISSING or (allowed is not None and getJsonType(value) not in allowed):
        violations.append(
          Violation(path or ROOT_PATH, _describeExpected(allowed), describeValue(value))
        )
      return
    name = steps[position]
    requiredType = JsonType.ARRAY if name is None else JsonType.OBJECT
    if getJsonType(value) is not requiredType:
      violations.append(
        Violation(path or ROOT_PATH, requiredType.value, describeValue(value))
      )
      return
    if name is None:
      if len(value) == 0:
        emptyArrayPaths.append(path or ROOT_PATH)
      for index, item in enumerate(value):
        visit(item, f"{path}[{index}]", position + 1)
      return
    visit(readField(value, name), f"{path}.{name}" if path else name, position + 1)

  visit(data, "", 0)
  return FieldCheck(tuple(violations), checkedCount, tuple(emptyArrayPaths))


def _parsePath(fieldPath: str) -> list[str | None]:
  """경로를 단계 목록으로 바꾼다. 문자열은 필드 이름, None은 Array의 모든 요소다."""
  if not isinstance(fieldPath, str):
    raise ValueError("fieldPath는 문자열이어야 합니다.")
  if fieldPath == "":
    return []
  steps: list[str | None] = []
  for index, segment in enumerate(fieldPath.split(".")):
    match = _SEGMENT.fullmatch(segment)
    # 이름 없는 단계는 최상위 Array("[]...")인 첫 단계에서만 허용한다.
    if match is None or (not match["name"] and (index > 0 or not match["each"])):
      raise ValueError(f"필드 경로 형식이 잘못되었습니다: {fieldPath!r}")
    if match["name"]:
      steps.append(match["name"])
    steps.extend([None] * (len(match["each"]) // 2))
  return steps


def _normalizeTypes(
  allowedTypes: JsonType | Collection[JsonType] | None,
) -> tuple[JsonType, ...] | None:
  if allowedTypes is None:
    return None
  if isinstance(allowedTypes, JsonType):
    return (allowedTypes,)
  if isinstance(allowedTypes, Collection) and allowedTypes:
    if all(isinstance(item, JsonType) for item in allowedTypes):
      # 집합을 전달해도 표기 순서가 일정하도록 JsonType 정의 순서를 사용한다.
      return tuple(item for item in JsonType if item in allowedTypes)
  raise ValueError("allowedTypes는 JsonType 또는 비어 있지 않은 JsonType 모음이어야 합니다.")


def _describeExpected(allowed: tuple[JsonType, ...] | None) -> str:
  if allowed is None:
    return "필드 존재"
  return " 또는 ".join(item.value for item in allowed)
