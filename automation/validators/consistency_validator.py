"""필드 값 일치 검증: 한 응답 안의 비교와 목록 요소·상세 응답의 비교(AUTOMATION_GUIDE 4절).

위반 내역만 반환하고 판정하지 않는다. 위반 내역에는 값을 담지 않고 위치만 담는다.
"""

from dataclasses import replace
from typing import Any

from validators.type_validator import JsonType, Violation, findFieldViolations

# 타입은 맞지만 값이 다른 위반의 '실제' 표기
MISMATCH = "불일치"


def findNumberConsistencyViolations(
  data: Any, referencePath: str, comparedPaths: tuple[str, ...]
) -> tuple[Violation, ...]:
  """모든 경로가 Number인지 확인하고, 비교 경로의 값이 기준 경로의 값과 같은지 확인한다.

  필드 미존재·null·Number가 아닌 값(Boolean 포함)은 타입 위반이며 일치로 보지 않는다. 비교는 기준과
  비교 대상이 모두 Number인 쌍에만 하므로, 한 경로의 위반이 있어도 나머지 쌍의 불일치를 함께 모은다.
  값이 같으면 정수와 소수 표기(1과 1.0)는 일치다. 경로는 Object 필드를 '.'로 이은 것이다.
  """
  if not comparedPaths or "[]" in "".join((referencePath, *comparedPaths)):
    # 비교 대상이 없거나 여러 위치를 가리키면 비교할 수 없다(자동화 코드 오류).
    raise ValueError("비교 경로는 값 하나를 가리키는 경로를 1개 이상 지정해야 합니다.")
  checks = {
    path: findFieldViolations(data, path, JsonType.NUMBER).violations
    for path in (referencePath, *comparedPaths)
  }
  # 같은 상위 위치의 위반은 한 번만 남긴다.
  violations = list(dict.fromkeys(item for found in checks.values() for item in found))
  if not checks[referencePath]:
    referenceValue = _readPath(data, referencePath)
    violations.extend(
      Violation(path, f"{referencePath}와 일치", MISMATCH)
      for path in comparedPaths
      if not checks[path] and _readPath(data, path) != referenceValue
    )
  return tuple(violations)


def isMismatch(violation: Violation) -> bool:
  """필드 누락·타입 위반이 아닌 값 불일치인지 확인한다."""
  return violation.actual == MISMATCH


def findListViolations(
  listItem: Any, listPath: str, fields: tuple[tuple[str, str, JsonType], ...]
) -> tuple[Violation, ...]:
  """목록 요소의 비교 필드가 존재하고 지정한 타입인지 확인한다.

  fields는 (목록 요소의 필드 경로, 상세 응답의 필드 경로, 타입)이며 listPath는 위반 위치의 앞에 붙인다.
  """
  return tuple(
    dict.fromkeys(
      replace(item, path=f"{listPath}.{item.path}")
      for listField, _, jsonType in fields
      for item in findFieldViolations(listItem, listField, jsonType).violations
    )
  )


def findListDetailViolations(
  listItem: Any,
  listPath: str,
  detailData: Any,
  fields: tuple[tuple[str, str, JsonType], ...],
) -> tuple[Violation, ...]:
  """목록 요소와 상세 응답의 비교 필드가 모두 지정한 타입이며 값이 같은지 확인한다.

  필드 미존재·null·타입 위반은 일치로 보지 않는다(양쪽이 모두 null이어도 위반이다). 값은 양쪽의 타입이
  맞는 항목만 비교하며, 문자열은 그대로, 숫자는 값으로 비교한다(1과 1.0은 일치).
  """
  if not fields or any("[]" in listField + detailPath for listField, detailPath, _ in fields):
    # 비교 항목이 없거나 여러 위치를 가리키면 비교할 수 없다(자동화 코드 오류).
    raise ValueError("비교 항목은 값 하나를 가리키는 경로로 1개 이상 지정해야 합니다.")
  violations = list(findListViolations(listItem, listPath, fields))
  mismatches = []
  for listField, detailPath, jsonType in fields:
    detailViolations = findFieldViolations(detailData, detailPath, jsonType).violations
    violations.extend(detailViolations)
    if detailViolations or findFieldViolations(listItem, listField, jsonType).violations:
      continue
    if _readPath(listItem, listField) != _readPath(detailData, detailPath):
      mismatches.append(Violation(detailPath, f"{listPath}.{listField}와 일치", MISMATCH))
  # 같은 상위 위치의 위반은 한 번만 남긴다.
  return tuple(dict.fromkeys((*violations, *mismatches)))


def _readPath(data: Any, fieldPath: str) -> Any:
  """존재와 타입을 확인한 Object 필드 경로의 값을 읽는다."""
  value = data
  for name in fieldPath.split("."):
    value = value[name]
  return value
