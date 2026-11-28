#!/usr/bin/env python3
"""Google Sheets 연동 CLI (api-spec-generator Agent용).

서비스 계정으로 Google Sheets API에 접근한다.
- 읽기: 모든 시트 허용
- 쓰기: SHEETS_WRITE_PREFIX 로 시작하는 시트만 허용 (원본 시트 보호)

사용 예:
  python scripts/sheets/sheets_cli.py check
  python scripts/sheets/sheets_cli.py read --sheet "수집 데이터"
  python scripts/sheets/sheets_cli.py create-sheet --title "API 명세서"
  python scripts/sheets/sheets_cli.py write --sheet "API 명세서" --input rows.json
  python scripts/sheets/sheets_cli.py format --sheet "API 명세서" --header-rows 3 --category-col 8 --review-col 12
  python scripts/sheets/sheets_cli.py update-cells --sheet "API 명세서" --input changes.json
  python scripts/sheets/sheets_cli.py update-cells --sheet "API 명세서" --input changes.json --apply --approval-ref "승인 근거"

종료 코드와 명령별 안전장치의 정의는 docs/google-sheets-setup.md를 따른다.
"""
import argparse
import json
import os
import re
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

# Python 3.9 EOL 등 라이브러리 경고가 JSON 출력을 오염시키지 않도록 억제
warnings.filterwarnings("ignore")

import gspread
from google.oauth2.service_account import Credentials
from gspread.utils import ValueInputOption, ValueRenderOption

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
DEFAULT_WRITE_PREFIX = "API 명세서"
CATEGORY_VALUES = ["관찰", "추정", "미확인"]
REVIEW_VALUES = ["미검토", "승인", "보류", "수정필요"]

# update-cells 안전장치 (API 명세서 시트 배치 기준: 1~3행 메타·헤더, 4행부터 데이터, A~K열)
MAX_UPDATE_CELLS = 200
DATA_START_ROW = 4
DATA_MAX_COL = 11
CATEGORY_COL = 8  # H열: 분류(관찰/추정/미확인)
MAX_CELL_TEXT_LENGTH = 50000  # Google Sheets 셀 문자 수 제한
MAX_APPROVAL_REF_LENGTH = 200
DEFAULT_LOG_DIR = Path("logs") / "sheets"
CELL_PATTERN = re.compile(r"^([A-Z])([1-9][0-9]*)$")

# 종료 코드
PROJECT_ROOT = Path(__file__).resolve().parents[2]

EXIT_OK = 0
EXIT_CONFIG = 2  # 설정/인증 정보 누락
EXIT_ACCESS = 3  # 외부 접근 실패 (권한, 네트워크, 시트 없음)
EXIT_POLICY = 4  # 정책 위반 (원본 시트 쓰기 시도 등)
EXIT_INPUT = 5  # 입력 오류 (입력 파일·인자 형식 오류, 변경 요청 형식 오류)
EXIT_VERIFY = 6  # 반영 후 재조회 결과 불일치 (성공으로 처리하지 않음, 시트 상태 확인 필요)


class CliError(Exception):
  """사용자에게 그대로 안내할 오류."""

  def __init__(self, message, code):
    super().__init__(message)
    self.code = code


def loadEnvFile(path):
  """간단한 .env 로더. 이미 설정된 환경변수는 덮어쓰지 않는다."""
  if not path.is_file():
    return
  for line in path.read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
      continue
    key, value = line.split("=", 1)
    key = key.strip()
    value = value.strip().strip('"').strip("'")
    if key and key not in os.environ:
      os.environ[key] = value


def extractSpreadsheetId(value):
  """URL 또는 ID 문자열에서 스프레드시트 ID를 추출한다."""
  match = re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]+)", value)
  return match.group(1) if match else value.strip()


def buildCredentials():
  """환경변수에서 서비스 계정 인증 정보를 만든다. 인증 값은 출력하지 않는다."""
  rawJson = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
  keyPath = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
  try:
    if rawJson:
      return Credentials.from_service_account_info(json.loads(rawJson), scopes=SCOPES)
    if keyPath:
      keyPath = str((PROJECT_ROOT / keyPath) if not Path(keyPath).is_absolute() else keyPath)
      if not Path(keyPath).is_file():
        raise CliError(
          "서비스 계정 키 파일을 찾을 수 없습니다. GOOGLE_APPLICATION_CREDENTIALS 경로를 확인하세요.",
          EXIT_CONFIG,
        )
      return Credentials.from_service_account_file(keyPath, scopes=SCOPES)
  except CliError:
    raise
  except (ValueError, KeyError) as error:
    raise CliError(f"서비스 계정 인증 정보 형식이 올바르지 않습니다: {type(error).__name__}", EXIT_CONFIG)
  raise CliError(
    "인증 정보가 없습니다. GOOGLE_APPLICATION_CREDENTIALS 또는 GOOGLE_SERVICE_ACCOUNT_JSON을 설정하세요.",
    EXIT_CONFIG,
  )


def openSpreadsheet(spreadsheetArg):
  """스프레드시트를 열고 접근 실패 시 사유를 구분하여 안내한다."""
  rawId = spreadsheetArg or os.environ.get("SPREADSHEET_ID")
  if not rawId:
    raise CliError("스프레드시트가 지정되지 않았습니다. --spreadsheet 또는 SPREADSHEET_ID를 설정하세요.", EXIT_CONFIG)
  credentials = buildCredentials()
  try:
    client = gspread.authorize(credentials)
    return client.open_by_key(extractSpreadsheetId(rawId))
  except gspread.exceptions.SpreadsheetNotFound:
    raise CliError(
      "스프레드시트를 찾을 수 없습니다. ID를 확인하고, 서비스 계정 이메일에 문서를 공유(편집자)했는지 확인하세요.",
      EXIT_ACCESS,
    )
  except PermissionError:
    raise CliError(
      "접근 권한이 없습니다(403). 해당 문서를 서비스 계정 이메일에 편집자로 공유했는지, Google Sheets API가 사용 설정되어 있는지 확인하세요.",
      EXIT_ACCESS,
    )
  except gspread.exceptions.APIError as error:
    status = getattr(error.response, "status_code", "unknown")
    raise CliError(f"Google Sheets API 오류 (HTTP {status}). API 활성화와 공유 권한을 확인하세요.", EXIT_ACCESS)
  except Exception as error:  # 네트워크 등 예기치 않은 오류
    raise CliError(f"Google Sheets 접근에 실패했습니다: {type(error).__name__}", EXIT_ACCESS)


def getWorksheet(spreadsheet, title):
  try:
    return spreadsheet.worksheet(title)
  except gspread.exceptions.WorksheetNotFound:
    raise CliError(f"시트를 찾을 수 없습니다: {title}", EXIT_ACCESS)


def fetchRawValues(worksheet):
  """수식을 계산 결과가 아닌 수식 문자열로 조회한다.

  기본 조회(FORMATTED_VALUE)는 결과가 빈 문자열인 수식을 빈 셀로 보여 주므로,
  덮어쓰기 보호와 변경 전 값 대조에는 FORMULA 방식으로 조회한 값을 사용한다.
  """
  try:
    return worksheet.get_all_values(value_render_option=ValueRenderOption.formula)
  except gspread.exceptions.APIError as error:
    raise CliError(f"시트 읽기에 실패했습니다 (HTTP {getattr(error.response, 'status_code', 'unknown')})", EXIT_ACCESS)


def isWorksheetEmpty(values):
  """모든 셀이 비어 있으면 True. gspread는 빈 시트에 []가 아니라 [[]]를 돌려줄 수 있다.

  빈 셀은 None 또는 빈 문자열("")뿐이다. 공백 문자, 숫자 0, Boolean False, 수식은 내용으로 본다.
  """
  for row in values or []:
    for cell in row or []:
      if cell is not None and cell != "":
        return False
  return True


def cellText(values, row, col):
  """1부터 시작하는 행·열의 값을 문자열로 돌려준다. 범위 밖이면 빈 문자열."""
  if row > len(values) or col > len(values[row - 1]):
    return ""
  cell = values[row - 1][col - 1]
  return "" if cell is None else str(cell)


def lastDataRow(values):
  """값이 있는 마지막 행 번호(1부터). 값이 없으면 0."""
  for index in range(len(values), 0, -1):
    if not isWorksheetEmpty([values[index - 1]]):
      return index
  return 0


def assertWritable(title):
  """쓰기 허용 접두사로 시작하는 시트만 쓰기를 허용한다."""
  prefix = os.environ.get("SHEETS_WRITE_PREFIX", DEFAULT_WRITE_PREFIX)
  if not title.startswith(prefix):
    raise CliError(
      f"쓰기가 허용되지 않은 시트입니다: {title} (허용 접두사: {prefix}). 원본 시트는 읽기 전용입니다.",
      EXIT_POLICY,
    )


def nextAvailableTitle(spreadsheet, title):
  """동일 이름이 있으면 _v2, _v3 ... 형태의 사용 가능한 이름을 돌려준다."""
  existing = {ws.title for ws in spreadsheet.worksheets()}
  if title not in existing:
    return title
  version = 2
  while f"{title}_v{version}" in existing:
    version += 1
  return f"{title}_v{version}"


def cmdCheck(args):
  spreadsheet = openSpreadsheet(args.spreadsheet)
  print(json.dumps(
    {"status": "ok", "spreadsheetTitle": spreadsheet.title, "sheets": [ws.title for ws in spreadsheet.worksheets()]},
    ensure_ascii=False,
  ))


def cmdRead(args):
  spreadsheet = openSpreadsheet(args.spreadsheet)
  worksheet = getWorksheet(spreadsheet, args.sheet)
  try:
    values = worksheet.get(args.range) if args.range else worksheet.get_all_values()
  except gspread.exceptions.APIError as error:
    raise CliError(f"시트 읽기에 실패했습니다 (HTTP {getattr(error.response, 'status_code', 'unknown')})", EXIT_ACCESS)
  print(json.dumps({"sheet": args.sheet, "rowCount": len(values), "values": values}, ensure_ascii=False))


def cmdCreateSheet(args):
  assertWritable(args.title)
  spreadsheet = openSpreadsheet(args.spreadsheet)
  finalTitle = nextAvailableTitle(spreadsheet, args.title)
  assertWritable(finalTitle)
  try:
    spreadsheet.add_worksheet(title=finalTitle, rows=args.rows, cols=args.cols)
  except gspread.exceptions.APIError as error:
    raise CliError(f"시트 생성에 실패했습니다 (HTTP {getattr(error.response, 'status_code', 'unknown')})", EXIT_ACCESS)
  print(json.dumps(
    {"status": "created", "requestedTitle": args.title, "title": finalTitle, "renamed": finalTitle != args.title},
    ensure_ascii=False,
  ))


def loadRows(path):
  try:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
  except FileNotFoundError:
    raise CliError(f"입력 파일을 찾을 수 없습니다: {path}", EXIT_INPUT)
  except json.JSONDecodeError:
    raise CliError("입력 파일이 올바른 JSON이 아닙니다.", EXIT_INPUT)
  if not isinstance(data, list) or not all(isinstance(row, list) for row in data):
    raise CliError("입력은 2차원 배열(행 목록의 목록) JSON이어야 합니다.", EXIT_INPUT)
  return [["" if cell is None else cell for cell in row] for row in data]


def cmdWrite(args):
  assertWritable(args.sheet)
  rows = loadRows(args.input)
  spreadsheet = openSpreadsheet(args.spreadsheet)
  worksheet = getWorksheet(spreadsheet, args.sheet)
  # 기존 내용이 있는 시트는 덮어쓰지 않는다. (빈 시트 판정: isWorksheetEmpty)
  if not args.append and not isWorksheetEmpty(fetchRawValues(worksheet)):
    raise CliError("대상 시트에 이미 내용이 있습니다. 덮어쓰지 않습니다. 새 시트를 만들거나 --append를 사용하세요.", EXIT_POLICY)
  try:
    if args.append:
      worksheet.append_rows(rows, value_input_option="RAW")
    else:
      worksheet.update(range_name="A1", values=rows, value_input_option="RAW")
  except gspread.exceptions.APIError as error:
    raise CliError(f"시트 쓰기에 실패했습니다 (HTTP {getattr(error.response, 'status_code', 'unknown')})", EXIT_ACCESS)
  print(json.dumps({"status": "written", "sheet": args.sheet, "rowsWritten": len(rows)}, ensure_ascii=False))


def loadChangeRequest(path):
  try:
    return json.loads(Path(path).read_text(encoding="utf-8"))
  except FileNotFoundError:
    raise CliError(f"입력 파일을 찾을 수 없습니다: {path}", EXIT_INPUT)
  except (json.JSONDecodeError, UnicodeDecodeError):
    raise CliError("입력 파일이 올바른 JSON이 아닙니다.", EXIT_INPUT)


def parseChangeRequest(data):
  """변경 요청을 시트 접근 없이 검증하고 [{cell,row,col,expected,value}]로 정규화한다.

  하나라도 문제가 있으면 모든 문제를 모아 예외로 알리며, 어떤 셀도 반영하지 않는다.
  형식 오류는 EXIT_INPUT, 형식은 맞지만 허용되지 않는 요청(보호 영역, 상한 초과 등)은 EXIT_POLICY.
  """
  if not isinstance(data, list) or not data:
    raise CliError("변경 요청은 비어 있지 않은 배열이어야 합니다.", EXIT_INPUT)
  if len(data) > MAX_UPDATE_CELLS:
    raise CliError(f"한 번에 수정할 수 있는 셀은 최대 {MAX_UPDATE_CELLS}개입니다. (요청 {len(data)}개)", EXIT_POLICY)

  formatErrors = []
  policyErrors = []
  changes = []
  seen = set()
  for index, item in enumerate(data, start=1):
    label = f"{index}번째 항목"
    if not isinstance(item, dict) or set(item.keys()) != {"cell", "expected", "value"}:
      formatErrors.append(f"{label}: cell, expected, value 키만 가진 객체여야 합니다.")
      continue
    cell, expected, value = item["cell"], item["expected"], item["value"]
    match = CELL_PATTERN.match(cell) if isinstance(cell, str) else None
    if not match:
      formatErrors.append(f"{label}: cell은 대문자 열+행 번호의 단일 셀(예: G42)이어야 합니다.")
      continue
    if not isinstance(expected, str) or not isinstance(value, str):
      formatErrors.append(f"{label}({cell}): expected와 value는 문자열이어야 합니다. (셀을 비우려면 빈 문자열)")
      continue
    if cell in seen:
      formatErrors.append(f"{label}({cell}): 같은 셀이 중복 지정되었습니다.")
      continue
    seen.add(cell)
    col = ord(match.group(1)) - ord("A") + 1
    row = int(match.group(2))
    if row < DATA_START_ROW or col > DATA_MAX_COL:
      policyErrors.append(f"{label}({cell}): 수정 가능 영역은 {DATA_START_ROW}행 이후, A~K열입니다.")
      continue
    if len(value) > MAX_CELL_TEXT_LENGTH:
      policyErrors.append(f"{label}({cell}): value가 셀 문자 수 제한({MAX_CELL_TEXT_LENGTH})을 넘습니다.")
      continue
    if col == CATEGORY_COL and value not in CATEGORY_VALUES:
      policyErrors.append(f"{label}({cell}): 분류 열 값은 {'/'.join(CATEGORY_VALUES)} 중 하나여야 합니다.")
      continue
    changes.append({"cell": cell, "row": row, "col": col, "expected": expected, "value": value})

  if formatErrors:
    raise CliError("변경 요청 형식 오류: " + " | ".join(formatErrors + policyErrors), EXIT_INPUT)
  if policyErrors:
    raise CliError("허용되지 않는 변경 요청: " + " | ".join(policyErrors), EXIT_POLICY)
  return changes


def checkAgainstSheet(changes, values):
  """현재 시트 값과 대조한다. 기존 데이터 행이 아니거나 expected가 다르면 예외."""
  dataLast = lastDataRow(values)
  outOfData = [c["cell"] for c in changes if c["row"] > dataLast]
  if outOfData:
    raise CliError(
      f"기존 데이터 행이 아닌 셀입니다(데이터 마지막 행: {dataLast}): {', '.join(outOfData)}. 행 추가는 update-cells로 할 수 없습니다.",
      EXIT_POLICY,
    )
  conflicts = [c for c in changes if cellText(values, c["row"], c["col"]) != c["expected"]]
  if conflicts:
    detail = " | ".join(
      f"{c['cell']}: expected={c['expected']!r}, 현재={cellText(values, c['row'], c['col'])!r}" for c in conflicts
    )
    raise CliError(f"변경 전 값(expected)이 현재 값과 다릅니다. 시트가 바뀌었을 수 있어 중단합니다. {detail}", EXIT_POLICY)


def buildPlan(changes, values):
  return [{"cell": c["cell"], "before": cellText(values, c["row"], c["col"]), "after": c["value"]} for c in changes]


def writeChangeLog(logPath, record):
  logPath.parent.mkdir(parents=True, exist_ok=True)
  logPath.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")


def cmdUpdateCells(args):
  """기존 셀 값을 수정한다. 기본은 dry-run이며 --apply와 --approval-ref가 있어야 반영한다."""
  if args.apply and args.dry_run:
    raise CliError("--dry-run과 --apply는 함께 사용할 수 없습니다.", EXIT_INPUT)
  assertWritable(args.sheet)
  approvalRef = (args.approval_ref or "").strip()
  if args.apply:
    if not approvalRef:
      raise CliError("--apply에는 --approval-ref(사용자 승인 근거)가 필요합니다.", EXIT_POLICY)
    if len(approvalRef) > MAX_APPROVAL_REF_LENGTH:
      raise CliError(f"--approval-ref는 {MAX_APPROVAL_REF_LENGTH}자 이하여야 합니다.", EXIT_INPUT)

  changes = parseChangeRequest(loadChangeRequest(args.input))
  spreadsheet = openSpreadsheet(args.spreadsheet)
  worksheet = getWorksheet(spreadsheet, args.sheet)

  # apply도 dry-run 결과를 재사용하지 않고 실행 시점의 값을 다시 읽어 대조한다.
  values = fetchRawValues(worksheet)
  logDir = Path(args.log_dir) if args.log_dir else PROJECT_ROOT / DEFAULT_LOG_DIR
  timestamp = datetime.now(timezone.utc)
  sheetSlug = re.sub(r"[^\w-]+", "_", args.sheet)
  logPath = logDir / f"update-cells_{timestamp.strftime('%Y%m%dT%H%M%S%fZ')}_{sheetSlug}.json"
  record = {
    "executedAt": timestamp.isoformat(),
    "sheet": args.sheet,
    "approvalRef": approvalRef,
    "cellCount": len(changes),
    "changes": [],
    "status": "started",
  }

  def finish(status, message=None):
    record["status"] = status
    if message:
      record["message"] = message
    writeChangeLog(logPath, record)

  try:
    checkAgainstSheet(changes, values)
  except CliError as error:
    if args.apply:
      try:
        record["changes"] = [{"cell": c["cell"], "expected": c["expected"], "after": c["value"]} for c in changes]
        finish("rejected", message=str(error))
      except OSError:
        pass  # 거부 사유는 이미 오류로 전달된다.
    raise

  plan = buildPlan(changes, values)
  record["changes"] = plan
  if not args.apply:
    print(json.dumps({"status": "dry-run", "sheet": args.sheet, "cellCount": len(plan), "changes": plan}, ensure_ascii=False))
    return

  # 로그를 쓸 수 없으면 반영하지 않는다.
  try:
    finish("started")
  except OSError as error:
    raise CliError(f"변경 로그를 기록할 수 없어 반영하지 않았습니다: {type(error).__name__}", EXIT_CONFIG)

  try:
    worksheet.batch_update(
      [{"range": c["cell"], "values": [[c["value"]]]} for c in changes],
      value_input_option=ValueInputOption.raw,
    )
  except gspread.exceptions.APIError as error:
    message = f"시트 쓰기에 실패했습니다 (HTTP {getattr(error.response, 'status_code', 'unknown')}). 시트 상태를 확인하세요."
    finish("write_failed", message=message)
    raise CliError(message, EXIT_ACCESS)

  after = fetchRawValues(worksheet)
  mismatched = [c["cell"] for c in changes if cellText(after, c["row"], c["col"]) != c["value"]]
  if mismatched:
    message = f"반영 후 재조회 값이 요청과 다릅니다: {', '.join(mismatched)}. 성공으로 처리하지 않습니다. 시트 상태를 확인하세요."
    finish("verify_failed", message=message)
    raise CliError(message, EXIT_VERIFY)

  finish("applied")
  print(json.dumps(
    {"status": "applied", "sheet": args.sheet, "cellCount": len(plan), "approvalRef": approvalRef, "log": str(logPath)},
    ensure_ascii=False,
  ))


def buildDropdownRequest(sheetId, startRowIndex, col, values):
  """지정한 열(1부터)의 데이터 행에 목록 밖 값을 거부하는 드롭다운 설정 요청을 만든다."""
  return {
    "setDataValidation": {
      "range": {
        "sheetId": sheetId,
        "startRowIndex": startRowIndex,
        "startColumnIndex": col - 1,
        "endColumnIndex": col,
      },
      "rule": {
        "condition": {"type": "ONE_OF_LIST", "values": [{"userEnteredValue": value} for value in values]},
        "strict": True,
        "showCustomUi": True,
      },
    }
  }


def cmdFormat(args):
  """헤더 행 고정, 필터 설정, 분류 열·검토 상태 열의 값 목록 제한을 적용한다.

  --header-rows는 컬럼 헤더 행 번호이자 고정할 행 수다. (헤더가 마지막 고정 행)
  필터는 헤더 행부터, 값 제한은 헤더 다음 행부터 적용한다. 헤더 위의 행(메타 정보 등)은 제외된다.
  """
  assertWritable(args.sheet)
  if args.header_rows < 1:
    raise CliError("--header-rows는 1 이상의 정수여야 합니다.", EXIT_INPUT)
  spreadsheet = openSpreadsheet(args.spreadsheet)
  worksheet = getWorksheet(spreadsheet, args.sheet)
  if args.header_rows >= worksheet.row_count:
    raise CliError(f"--header-rows({args.header_rows})가 시트 행 수({worksheet.row_count})보다 작아야 합니다.", EXIT_INPUT)
  try:
    worksheet.freeze(rows=args.header_rows)
    worksheet.set_basic_filter(
      f"A{args.header_rows}:" + gspread.utils.rowcol_to_a1(worksheet.row_count, worksheet.col_count)
    )
    dropdowns = [(args.category_col, CATEGORY_VALUES), (args.review_col, REVIEW_VALUES)]
    requests = [
      buildDropdownRequest(worksheet.id, args.header_rows, col, values) for col, values in dropdowns if col
    ]
    if requests:
      spreadsheet.batch_update({"requests": requests})
  except gspread.exceptions.APIError as error:
    raise CliError(f"시트 서식 적용에 실패했습니다 (HTTP {getattr(error.response, 'status_code', 'unknown')})", EXIT_ACCESS)
  print(json.dumps({"status": "formatted", "sheet": args.sheet}, ensure_ascii=False))


def buildParser():
  parser = argparse.ArgumentParser(description="Google Sheets 연동 CLI")
  parser.add_argument("--spreadsheet", help="스프레드시트 ID 또는 URL (기본: SPREADSHEET_ID)")
  sub = parser.add_subparsers(dest="command", required=True)

  sub.add_parser("check", help="인증 및 접근 확인, 시트 목록 출력").set_defaults(func=cmdCheck)

  read = sub.add_parser("read", help="시트 읽기 (읽기 전용)")
  read.add_argument("--sheet", required=True)
  read.add_argument("--range", help="A1 표기 범위 (생략 시 전체)")
  read.set_defaults(func=cmdRead)

  create = sub.add_parser("create-sheet", help="새 시트 생성 (이름 충돌 시 버전 접미사 부여)")
  create.add_argument("--title", required=True)
  create.add_argument("--rows", type=int, default=1000)
  create.add_argument("--cols", type=int, default=12)
  create.set_defaults(func=cmdCreateSheet)

  write = sub.add_parser("write", help="허용된 시트에 2차원 배열 JSON 쓰기")
  write.add_argument("--sheet", required=True)
  write.add_argument("--input", required=True, help="2차원 배열 JSON 파일 경로")
  write.add_argument("--append", action="store_true", help="기존 내용 뒤에 추가")
  write.set_defaults(func=cmdWrite)

  update = sub.add_parser("update-cells", help="기존 셀 값 수정 (기본 dry-run, 반영은 --apply와 --approval-ref 필요)")
  update.add_argument("--sheet", required=True)
  update.add_argument("--input", required=True, help='[{"cell":"G42","expected":"변경 전 값","value":"새 값"}] 형식 JSON 파일')
  update.add_argument("--dry-run", action="store_true", help="변경 내용만 출력 (기본 동작, --apply와 함께 사용 불가)")
  update.add_argument("--apply", action="store_true", help="실제로 반영 (--approval-ref 필수)")
  update.add_argument("--approval-ref", help="사용자 승인 근거 (예: 승인 일시와 요청 요약). 로그에 기록됨")
  update.add_argument("--log-dir", help="변경 로그 디렉터리 (기본: 프로젝트 logs/sheets)")
  update.set_defaults(func=cmdUpdateCells)

  fmt = sub.add_parser("format", help="헤더 고정, 필터, 분류·검토 상태 열 값 목록 제한")
  fmt.add_argument("--sheet", required=True)
  fmt.add_argument("--header-rows", type=int, default=1, help="컬럼 헤더 행 번호이자 고정할 행 수 (기본 1)")
  fmt.add_argument("--category-col", type=int, help="분류(관찰/추정/미확인) 열 번호(1부터)")
  fmt.add_argument("--review-col", type=int, help="검토 상태(미검토/승인/보류/수정필요) 열 번호(1부터)")
  fmt.set_defaults(func=cmdFormat)
  return parser


def main():
  loadEnvFile(PROJECT_ROOT / ".env")
  args = buildParser().parse_args()
  try:
    args.func(args)
  except CliError as error:
    print(json.dumps({"status": "error", "message": str(error)}, ensure_ascii=False), file=sys.stderr)
    return error.code
  return EXIT_OK


if __name__ == "__main__":
  sys.exit(main())
