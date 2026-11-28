"""sheets_cli.py 오프라인 단위·회귀 테스트.

실제 Google Sheets에 접근하지 않는다. 시트 접근 함수(openSpreadsheet, getWorksheet)를 가짜 객체로 교체한다.
실행: .venv/bin/python -W ignore -m unittest discover -s tests -v
"""
import argparse
import contextlib
import copy
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "sheets"))

import gspread  # noqa: E402
import sheets_cli as cli  # noqa: E402


class FakeResponse:
  status_code = 500
  text = "error"

  def json(self):
    return {"error": {"code": 500, "message": "fail", "status": "INTERNAL"}}


def makeApiError():
  return gspread.exceptions.APIError(FakeResponse())


def colToLetter(col):
  return chr(ord("A") + col - 1)


class FakeWorksheet:
  """gspread.Worksheet 중 CLI가 쓰는 부분만 흉내 낸다.

  셀이 "="로 시작하면 수식이다. FORMULA 조회는 수식 문자열을, 그 외 조회는 계산 결과(빈 문자열)를 돌려준다.
  """

  def __init__(self, values, title="API 명세서"):
    self.title = title
    self.values = copy.deepcopy(values)
    self.batchCalls = []
    self.updateCalls = []
    self.appendCalls = []
    self.corruptWrite = False
    self.failWrite = False
    self.renderOptions = []

  def get_all_values(self, value_render_option=None, **kwargs):
    self.renderOptions.append(value_render_option)
    rows = []
    for row in self.values:
      out = []
      for cell in row:
        if isinstance(cell, str) and cell.startswith("=") and value_render_option != cli.ValueRenderOption.formula:
          out.append("")
        else:
          out.append(cell)
      rows.append(out)
    # gspread 6.x는 값이 하나도 없는 시트에 []가 아니라 [[]]를 돌려준다.
    if not any(cell != "" for row in rows for cell in row):
      return [[]]
    width = max(len(row) for row in rows)
    return [row + [""] * (width - len(row)) for row in rows]

  def batch_update(self, data, value_input_option=None, **kwargs):
    self.batchCalls.append({"data": copy.deepcopy(data), "option": value_input_option})
    if self.failWrite:
      raise makeApiError()
    for item in data:
      match = re.match(r"^([A-Z])(\d+)$", item["range"])
      col, row = ord(match.group(1)) - ord("A"), int(match.group(2)) - 1
      while len(self.values) <= row:
        self.values.append([])
      while len(self.values[row]) <= col:
        self.values[row].append("")
      value = item["values"][0][0]
      self.values[row][col] = value + "?" if self.corruptWrite else value

  def update(self, range_name=None, values=None, value_input_option=None, **kwargs):
    self.updateCalls.append({"range": range_name, "values": values, "option": value_input_option})

  def append_rows(self, rows, value_input_option=None, **kwargs):
    self.appendCalls.append({"rows": rows, "option": value_input_option})


class FakeSpreadsheet:
  def __init__(self, worksheets):
    self.sheets = {ws.title: ws for ws in worksheets}

  def worksheets(self):
    return list(self.sheets.values())


def makeSpecSheet():
  """메타 2행 + 헤더 + 데이터 3행(분류는 H열). 5행은 데이터 행 중간의 빈 행."""
  def row(*cells):
    return list(cells) + [""] * (11 - len(cells))
  return [
    row("API ID", "메타"),
    row("API-001", "값"),
    row("API ID", "항목 구분", "항목명", "타입", "필수", "특성", "설명", "분류", "관찰 근거", "관련 근거", "확인"),
    row("API-001", "Response", "data.id", "int", "미확인", "동적", "설명A", "관찰", "근거A", "위치A", ""),
    row("API-001", "Response", "data.title", "str", "미확인", "미확인", "설명B", "추정", "근거B", "위치B", ""),
    row(),
    row("API-002", "Response", "data.total", "int", "미확인", "미확인", "설명C", "미확인", "근거C", "위치C", ""),
  ]


class CliTestCase(unittest.TestCase):
  def setUp(self):
    envPatch = mock.patch.dict(os.environ, {}, clear=False)
    envPatch.start()
    os.environ.pop("SHEETS_WRITE_PREFIX", None)
    self.addCleanup(envPatch.stop)
    self.tmp = tempfile.TemporaryDirectory()
    self.addCleanup(self.tmp.cleanup)
    self.tmpDir = Path(self.tmp.name)
    self.logDir = self.tmpDir / "logs"
    self.opened = []

  def useWorksheet(self, worksheet):
    spreadsheet = FakeSpreadsheet([worksheet])

    def fakeOpen(arg):
      self.opened.append(arg)
      return spreadsheet

    def fakeGet(sheet, title):
      return spreadsheet.sheets[title]

    patches = [
      mock.patch.object(cli, "openSpreadsheet", fakeOpen),
      mock.patch.object(cli, "getWorksheet", fakeGet),
    ]
    for patch in patches:
      patch.start()
      self.addCleanup(patch.stop)
    return worksheet

  def forbidNetwork(self):
    def fail(*args, **kwargs):
      raise AssertionError("시트에 접근하면 안 되는 경로입니다.")
    for name in ("openSpreadsheet", "getWorksheet"):
      patch = mock.patch.object(cli, name, fail)
      patch.start()
      self.addCleanup(patch.stop)

  def writeInput(self, data, name="input.json"):
    path = self.tmpDir / name
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return str(path)

  def updateArgs(self, inputPath, sheet="API 명세서", apply=False, dryRun=False, approvalRef=None, logDir=None):
    return argparse.Namespace(
      spreadsheet=None, sheet=sheet, input=inputPath, apply=apply, dry_run=dryRun,
      approval_ref=approvalRef, log_dir=str(logDir or self.logDir),
    )

  def runUpdate(self, args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
      cli.cmdUpdateCells(args)
    return json.loads(out.getvalue())

  def assertExit(self, code, func, *args):
    with self.assertRaises(cli.CliError) as ctx:
      func(*args)
    self.assertEqual(ctx.exception.code, code, str(ctx.exception))
    return str(ctx.exception)

  def logs(self):
    return sorted(self.logDir.glob("*.json")) if self.logDir.exists() else []


class IsWorksheetEmptyTest(CliTestCase):
  def test_빈_시트로_판정하는_경우(self):
    for values in ([], [[]], [[], []], [["", ""], [""]], [[None]], None):
      with self.subTest(values=values):
        self.assertTrue(cli.isWorksheetEmpty(values))

  def test_내용이_있는_것으로_판정하는_경우(self):
    for cell in (" ", "a", 0, False, "0", "=IF(A1=1,\"\",\"\")", "=A1", 0.0):
      with self.subTest(cell=cell):
        self.assertFalse(cli.isWorksheetEmpty([[cell]]))

  def test_빈_행_뒤의_값도_감지(self):
    self.assertFalse(cli.isWorksheetEmpty([[""], [""], ["", "x"]]))


class WriteCommandTest(CliTestCase):
  def writeArgs(self, rows, sheet="API 명세서", append=False):
    return argparse.Namespace(spreadsheet=None, sheet=sheet, input=self.writeInput(rows), append=append)

  def runWrite(self, args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
      cli.cmdWrite(args)
    return json.loads(out.getvalue())

  def test_빈_시트는_append_없이_쓸_수_있다(self):
    ws = self.useWorksheet(FakeWorksheet([]))
    result = self.runWrite(self.writeArgs([["a", "b"]]))
    self.assertEqual(result["status"], "written")
    self.assertEqual(len(ws.updateCalls), 1)
    self.assertEqual(ws.updateCalls[0]["option"], "RAW")

  def test_값이_있는_시트는_거부한다(self):
    ws = self.useWorksheet(FakeWorksheet([["x"]]))
    self.assertExit(cli.EXIT_POLICY, cli.cmdWrite, self.writeArgs([["a"]]))
    self.assertEqual(ws.updateCalls, [])

  def test_공백_0_False_셀만_있어도_거부한다(self):
    for cell in (" ", 0, False):
      with self.subTest(cell=cell):
        ws = self.useWorksheet(FakeWorksheet([[cell]]))
        self.assertExit(cli.EXIT_POLICY, cli.cmdWrite, self.writeArgs([["a"]]))
        self.assertEqual(ws.updateCalls, [])

  def test_결과가_빈_문자열인_수식도_보호한다(self):
    ws = self.useWorksheet(FakeWorksheet([["=IF(1=1,\"\",\"x\")"]]))
    self.assertExit(cli.EXIT_POLICY, cli.cmdWrite, self.writeArgs([["a"]]))
    self.assertEqual(ws.updateCalls, [])
    self.assertIn(cli.ValueRenderOption.formula, ws.renderOptions)

  def test_append는_값이_있는_시트와_빈_시트_모두_허용(self):
    for values in ([["x"]], []):
      with self.subTest(values=values):
        ws = self.useWorksheet(FakeWorksheet(values))
        self.runWrite(self.writeArgs([["a"]], append=True))
        self.assertEqual(len(ws.appendCalls), 1)
        self.assertEqual(ws.updateCalls, [])

  def test_쓰기_허용_접두사_밖의_시트는_접근_전에_거부(self):
    self.forbidNetwork()
    self.assertExit(cli.EXIT_POLICY, cli.cmdWrite, self.writeArgs([["a"]], sheet="API 목록"))

  def test_입력_파일_오류는_코드5(self):
    self.useWorksheet(FakeWorksheet([]))
    bad = argparse.Namespace(spreadsheet=None, sheet="API 명세서", input=self.writeInput({"a": 1}), append=False)
    self.assertExit(cli.EXIT_INPUT, cli.cmdWrite, bad)


class ParseChangeRequestTest(CliTestCase):
  def change(self, cell="G42", expected="a", value="b"):
    return {"cell": cell, "expected": expected, "value": value}

  def test_정상_요청(self):
    changes = cli.parseChangeRequest([self.change("G4"), self.change("K100")])
    self.assertEqual([c["cell"] for c in changes], ["G4", "K100"])
    self.assertEqual((changes[0]["row"], changes[0]["col"]), (4, 7))

  def test_경계값_4행_A열_K열_허용(self):
    cli.parseChangeRequest([self.change("A4"), self.change("K4")])

  def test_200개는_허용_201개는_거부(self):
    ok = [self.change(f"A{row}") for row in range(4, 204)]
    self.assertEqual(len(cli.parseChangeRequest(ok)), 200)
    tooMany = ok + [self.change("A204")]
    self.assertExit(cli.EXIT_POLICY, cli.parseChangeRequest, tooMany)

  def test_배열이_아니거나_비어_있으면_코드5(self):
    for data in ({}, [], "x", None):
      with self.subTest(data=data):
        self.assertExit(cli.EXIT_INPUT, cli.parseChangeRequest, data)

  def test_형식_오류는_코드5(self):
    cases = [
      [{"cell": "G42", "expected": "a"}],
      [{"cell": "G42", "expected": "a", "value": "b", "extra": 1}],
      ["G42"],
      [self.change(cell="g42")],
      [self.change(cell="G42:G43")],
      [self.change(cell="G0")],
      [self.change(cell="42")],
      [self.change(cell=42)],
      [self.change(expected=None)],
      [self.change(value=5)],
      [self.change(value=None)],
      [self.change("G42"), self.change("G42")],
    ]
    for data in cases:
      with self.subTest(data=data):
        self.assertExit(cli.EXIT_INPUT, cli.parseChangeRequest, data)

  def test_보호_영역은_코드4(self):
    for cell in ("G1", "G2", "G3", "L4", "Z10", "AA5"):
      with self.subTest(cell=cell):
        code = cli.EXIT_POLICY if cell != "AA5" else cli.EXIT_INPUT
        self.assertExit(code, cli.parseChangeRequest, [self.change(cell=cell)])

  def test_분류_열은_허용_값만(self):
    for value in cli.CATEGORY_VALUES:
      cli.parseChangeRequest([self.change("H10", value=value)])
    self.assertExit(cli.EXIT_POLICY, cli.parseChangeRequest, [self.change("H10", value="동적")])
    self.assertExit(cli.EXIT_POLICY, cli.parseChangeRequest, [self.change("H10", value="")])

  def test_셀_문자_수_경계(self):
    cli.parseChangeRequest([self.change(value="가" * cli.MAX_CELL_TEXT_LENGTH)])
    self.assertExit(cli.EXIT_POLICY, cli.parseChangeRequest, [self.change(value="가" * (cli.MAX_CELL_TEXT_LENGTH + 1))])

  def test_하나라도_잘못되면_전체_거부하고_모든_문제를_알린다(self):
    message = self.assertExit(cli.EXIT_INPUT, cli.parseChangeRequest, [
      self.change("G5"), self.change("g6"), self.change("G1"),
    ])
    self.assertIn("2번째", message)
    self.assertIn("3번째", message)

  def test_빈_문자열로_셀_비우기는_허용(self):
    self.assertEqual(cli.parseChangeRequest([self.change(value="")])[0]["value"], "")


class CheckAgainstSheetTest(CliTestCase):
  def test_일치하면_통과(self):
    changes = cli.parseChangeRequest([{"cell": "G4", "expected": "설명A", "value": "새 설명"}])
    cli.checkAgainstSheet(changes, makeSpecSheet())

  def test_expected_불일치는_코드4(self):
    changes = cli.parseChangeRequest([{"cell": "G4", "expected": "다른 값", "value": "x"}])
    self.assertExit(cli.EXIT_POLICY, cli.checkAgainstSheet, changes, makeSpecSheet())

  def test_데이터_마지막_행_이후는_코드4(self):
    changes = cli.parseChangeRequest([{"cell": "A8", "expected": "", "value": "x"}])
    self.assertExit(cli.EXIT_POLICY, cli.checkAgainstSheet, changes, makeSpecSheet())

  def test_데이터_마지막_행은_허용_중간_빈_행도_허용(self):
    cli.checkAgainstSheet(cli.parseChangeRequest([{"cell": "G7", "expected": "설명C", "value": "x"}]), makeSpecSheet())
    cli.checkAgainstSheet(cli.parseChangeRequest([{"cell": "B6", "expected": "", "value": "x"}]), makeSpecSheet())

  def test_행_길이가_짧아도_빈_값으로_대조(self):
    values = [["a"], [], [], ["x"]]
    changes = cli.parseChangeRequest([{"cell": "G4", "expected": "", "value": "v"}])
    cli.checkAgainstSheet(changes, values)

  def test_수식_셀은_수식_문자열로_대조(self):
    values = makeSpecSheet()
    values[3][6] = "=A4&B4"
    cli.checkAgainstSheet(cli.parseChangeRequest([{"cell": "G4", "expected": "=A4&B4", "value": "x"}]), values)
    self.assertExit(cli.EXIT_POLICY, cli.checkAgainstSheet,
                    cli.parseChangeRequest([{"cell": "G4", "expected": "", "value": "x"}]), values)

  def test_lastDataRow(self):
    self.assertEqual(cli.lastDataRow([[]]), 0)
    self.assertEqual(cli.lastDataRow(makeSpecSheet()), 7)
    self.assertEqual(cli.lastDataRow([["a"], ["", ""], []]), 1)


class UpdateCellsCommandTest(CliTestCase):
  def setUp(self):
    super().setUp()
    self.ws = self.useWorksheet(FakeWorksheet(makeSpecSheet()))
    self.good = [
      {"cell": "G4", "expected": "설명A", "value": "새 설명A"},
      {"cell": "C5", "expected": "data.title", "value": "data.name"},
    ]

  def test_기본_동작은_dry_run이며_쓰지_않고_로그도_남기지_않는다(self):
    result = self.runUpdate(self.updateArgs(self.writeInput(self.good)))
    self.assertEqual(result["status"], "dry-run")
    self.assertEqual(result["changes"][0], {"cell": "G4", "before": "설명A", "after": "새 설명A"})
    self.assertEqual(self.ws.batchCalls, [])
    self.assertEqual(self.logs(), [])

  def test_명시적_dry_run도_동일(self):
    result = self.runUpdate(self.updateArgs(self.writeInput(self.good), dryRun=True))
    self.assertEqual(result["status"], "dry-run")
    self.assertEqual(self.ws.batchCalls, [])

  def test_dry_run과_apply_동시_사용은_시트_접근_전에_코드5(self):
    self.forbidNetwork()
    args = self.updateArgs(self.writeInput(self.good), apply=True, dryRun=True, approvalRef="승인")
    self.assertExit(cli.EXIT_INPUT, cli.cmdUpdateCells, args)

  def test_apply는_approval_ref가_없으면_시트_접근_전에_코드4(self):
    self.forbidNetwork()
    for ref in (None, "", "   "):
      with self.subTest(ref=ref):
        self.assertExit(cli.EXIT_POLICY, cli.cmdUpdateCells,
                        self.updateArgs(self.writeInput(self.good), apply=True, approvalRef=ref))

  def test_approval_ref_길이_초과는_코드5(self):
    self.forbidNetwork()
    ref = "가" * (cli.MAX_APPROVAL_REF_LENGTH + 1)
    self.assertExit(cli.EXIT_INPUT, cli.cmdUpdateCells,
                    self.updateArgs(self.writeInput(self.good), apply=True, approvalRef=ref))

  def test_쓰기_허용_접두사_밖의_시트는_코드4(self):
    self.forbidNetwork()
    self.assertExit(cli.EXIT_POLICY, cli.cmdUpdateCells,
                    self.updateArgs(self.writeInput(self.good), sheet="API Samples", apply=True, approvalRef="승인"))

  def test_apply_정상_반영과_로그(self):
    result = self.runUpdate(self.updateArgs(self.writeInput(self.good), apply=True, approvalRef="2026-11-25 사용자 승인"))
    self.assertEqual(result["status"], "applied")
    self.assertEqual(self.ws.values[3][6], "새 설명A")
    self.assertEqual(self.ws.values[4][2], "data.name")
    self.assertEqual(len(self.ws.batchCalls), 1, "한 번의 batch 호출로 원자적으로 반영해야 한다.")
    self.assertEqual(self.ws.batchCalls[0]["option"], cli.ValueInputOption.raw)
    logs = self.logs()
    self.assertEqual(len(logs), 1)
    record = json.loads(logs[0].read_text(encoding="utf-8"))
    self.assertEqual(record["status"], "applied")
    self.assertEqual(record["approvalRef"], "2026-11-25 사용자 승인")
    self.assertEqual(record["changes"][0], {"cell": "G4", "before": "설명A", "after": "새 설명A"})

  def test_수식처럼_보이는_값도_문자열_그대로_기록(self):
    data = [{"cell": "G4", "expected": "설명A", "value": "=HYPERLINK(\"x\")"}]
    self.runUpdate(self.updateArgs(self.writeInput(data), apply=True, approvalRef="승인"))
    self.assertEqual(self.ws.batchCalls[0]["option"], cli.ValueInputOption.raw)
    self.assertEqual(self.ws.batchCalls[0]["data"][0]["values"], [["=HYPERLINK(\"x\")"]])

  def test_셀_비우기(self):
    data = [{"cell": "G4", "expected": "설명A", "value": ""}]
    self.runUpdate(self.updateArgs(self.writeInput(data), apply=True, approvalRef="승인"))
    self.assertEqual(self.ws.values[3][6], "")

  def test_expected_불일치면_일부도_반영하지_않고_rejected_로그(self):
    bad = self.good + [{"cell": "G7", "expected": "틀린 값", "value": "x"}]
    before = copy.deepcopy(self.ws.values)
    self.assertExit(cli.EXIT_POLICY, cli.cmdUpdateCells,
                    self.updateArgs(self.writeInput(bad), apply=True, approvalRef="승인"))
    self.assertEqual(self.ws.batchCalls, [])
    self.assertEqual(self.ws.values, before)
    record = json.loads(self.logs()[0].read_text(encoding="utf-8"))
    self.assertEqual(record["status"], "rejected")
    self.assertEqual(record["approvalRef"], "승인")

  def test_dry_run_이후_시트가_바뀌면_apply가_다시_대조해_거부(self):
    path = self.writeInput(self.good)
    self.assertEqual(self.runUpdate(self.updateArgs(path))["status"], "dry-run")
    self.ws.values[3][6] = "다른 사용자가 수정한 값"
    self.assertExit(cli.EXIT_POLICY, cli.cmdUpdateCells, self.updateArgs(path, apply=True, approvalRef="승인"))
    self.assertEqual(self.ws.batchCalls, [])
    self.assertEqual(self.ws.values[3][6], "다른 사용자가 수정한 값")

  def test_입력_일부가_잘못되면_유효한_셀도_반영하지_않는다(self):
    bad = self.good + [{"cell": "G2", "expected": "", "value": "메타 수정 시도"}]
    before = copy.deepcopy(self.ws.values)
    self.assertExit(cli.EXIT_POLICY, cli.cmdUpdateCells,
                    self.updateArgs(self.writeInput(bad), apply=True, approvalRef="승인"))
    self.assertEqual(self.ws.batchCalls, [])
    self.assertEqual(self.ws.values, before)

  def test_데이터_행_밖_셀은_거부(self):
    data = [{"cell": "A9", "expected": "", "value": "새 행 시도"}]
    self.assertExit(cli.EXIT_POLICY, cli.cmdUpdateCells,
                    self.updateArgs(self.writeInput(data), apply=True, approvalRef="승인"))
    self.assertEqual(self.ws.batchCalls, [])

  def test_분류_열에_허용_밖_값은_거부(self):
    data = [{"cell": "H4", "expected": "관찰", "value": "동적"}]
    self.assertExit(cli.EXIT_POLICY, cli.cmdUpdateCells,
                    self.updateArgs(self.writeInput(data), apply=True, approvalRef="승인"))

  def test_반영_후_재조회가_다르면_성공이_아니다(self):
    self.ws.corruptWrite = True
    self.assertExit(cli.EXIT_VERIFY, cli.cmdUpdateCells,
                    self.updateArgs(self.writeInput(self.good), apply=True, approvalRef="승인"))
    record = json.loads(self.logs()[0].read_text(encoding="utf-8"))
    self.assertEqual(record["status"], "verify_failed")

  def test_쓰기_API_오류는_코드3과_write_failed_로그(self):
    self.ws.failWrite = True
    self.assertExit(cli.EXIT_ACCESS, cli.cmdUpdateCells,
                    self.updateArgs(self.writeInput(self.good), apply=True, approvalRef="승인"))
    record = json.loads(self.logs()[0].read_text(encoding="utf-8"))
    self.assertEqual(record["status"], "write_failed")

  def test_로그를_쓸_수_없으면_반영하지_않는다(self):
    blocker = self.tmpDir / "not-a-dir"
    blocker.write_text("x", encoding="utf-8")
    self.assertExit(cli.EXIT_CONFIG, cli.cmdUpdateCells,
                    self.updateArgs(self.writeInput(self.good), apply=True, approvalRef="승인", logDir=blocker / "sub"))
    self.assertEqual(self.ws.batchCalls, [])

  def test_입력_파일이_없거나_JSON이_아니면_코드5(self):
    self.assertExit(cli.EXIT_INPUT, cli.cmdUpdateCells, self.updateArgs(str(self.tmpDir / "none.json")))
    broken = self.tmpDir / "broken.json"
    broken.write_text("{", encoding="utf-8")
    self.assertExit(cli.EXIT_INPUT, cli.cmdUpdateCells, self.updateArgs(str(broken)))

  def test_수식_셀을_expected로_대조해_수정(self):
    self.ws.values[3][6] = "=A4&B4"
    data = [{"cell": "G4", "expected": "=A4&B4", "value": "고정 값"}]
    self.runUpdate(self.updateArgs(self.writeInput(data), apply=True, approvalRef="승인"))
    self.assertEqual(self.ws.values[3][6], "고정 값")
    self.assertIn(cli.ValueRenderOption.formula, self.ws.renderOptions)

  def test_변경_로그_파일명이_충돌하지_않는다(self):
    for index in range(3):
      data = [{"cell": "G4", "expected": self.ws.values[3][6], "value": f"v{index}"}]
      self.runUpdate(self.updateArgs(self.writeInput(data), apply=True, approvalRef=f"승인{index}"))
    self.assertEqual(len(self.logs()), 3)


class FormatCommandTest(CliTestCase):
  def runFormat(self, categoryCol=None, reviewCol=None):
    ws = mock.Mock(id=7, row_count=1000, col_count=13)
    spreadsheet = mock.Mock()
    args = argparse.Namespace(spreadsheet=None, sheet="API 명세서", header_rows=3,
                              category_col=categoryCol, review_col=reviewCol)
    with mock.patch.object(cli, "openSpreadsheet", lambda arg: spreadsheet), \
         mock.patch.object(cli, "getWorksheet", lambda sheet, title: ws), \
         contextlib.redirect_stdout(io.StringIO()):
      cli.cmdFormat(args)
    return spreadsheet

  def test_분류_열과_검토_상태_열에_드롭다운_설정(self):
    spreadsheet = self.runFormat(categoryCol=8, reviewCol=12)
    spreadsheet.batch_update.assert_called_once()
    rules = [r["setDataValidation"] for r in spreadsheet.batch_update.call_args[0][0]["requests"]]
    self.assertEqual([r["range"]["startColumnIndex"] for r in rules], [7, 11])
    self.assertEqual([r["range"]["endColumnIndex"] for r in rules], [8, 12])
    self.assertEqual([r["range"]["startRowIndex"] for r in rules], [3, 3])
    values = [[v["userEnteredValue"] for v in r["rule"]["condition"]["values"]] for r in rules]
    self.assertEqual(values, [["관찰", "추정", "미확인"], ["미검토", "승인", "보류", "수정필요"]])
    self.assertTrue(all(r["rule"]["strict"] and r["rule"]["showCustomUi"] for r in rules))

  def test_열을_지정하지_않으면_드롭다운을_설정하지_않는다(self):
    self.runFormat().batch_update.assert_not_called()


class RegressionTest(CliTestCase):
  def test_기존_명령과_옵션이_유지된다(self):
    parser = cli.buildParser()
    self.assertEqual(parser.parse_args(["check"]).command, "check")
    self.assertEqual(parser.parse_args(["read", "--sheet", "S", "--range", "A1:B2"]).range, "A1:B2")
    self.assertEqual(parser.parse_args(["create-sheet", "--title", "T"]).rows, 1000)
    self.assertTrue(parser.parse_args(["write", "--sheet", "S", "--input", "f", "--append"]).append)
    fmt = parser.parse_args(["format", "--sheet", "S", "--header-rows", "3", "--category-col", "8", "--review-col", "12"])
    self.assertEqual((fmt.header_rows, fmt.category_col, fmt.review_col), (3, 8, 12))
    update = parser.parse_args(["update-cells", "--sheet", "S", "--input", "f"])
    self.assertFalse(update.apply)
    self.assertFalse(update.dry_run)

  def test_delete_sheet_명령은_없다(self):
    with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
      cli.buildParser().parse_args(["delete-sheet", "--sheet", "S"])

  def test_종료_코드_값(self):
    self.assertEqual(
      (cli.EXIT_OK, cli.EXIT_CONFIG, cli.EXIT_ACCESS, cli.EXIT_POLICY, cli.EXIT_INPUT, cli.EXIT_VERIFY),
      (0, 2, 3, 4, 5, 6),
    )

  def test_assertWritable_정책(self):
    cli.assertWritable("API 명세서")
    cli.assertWritable("API 명세서_v2")
    for title in ("API 목록", "API Samples", "명세서"):
      with self.subTest(title=title):
        self.assertExit(cli.EXIT_POLICY, cli.assertWritable, title)

  def test_환경변수_접두사_변경이_반영된다(self):
    os.environ["SHEETS_WRITE_PREFIX"] = "초안"
    cli.assertWritable("초안 시트")
    self.assertExit(cli.EXIT_POLICY, cli.assertWritable, "API 명세서")

  def test_create_sheet는_원본_시트_이름이면_접근_전에_거부(self):
    self.forbidNetwork()
    args = argparse.Namespace(spreadsheet=None, title="API 목록", rows=10, cols=10)
    self.assertExit(cli.EXIT_POLICY, cli.cmdCreateSheet, args)

  def test_format은_원본_시트_거부와_header_rows_검증(self):
    self.forbidNetwork()
    self.assertExit(cli.EXIT_POLICY, cli.cmdFormat,
                    argparse.Namespace(spreadsheet=None, sheet="API 목록", header_rows=1, category_col=None, review_col=None))
    self.assertExit(cli.EXIT_INPUT, cli.cmdFormat,
                    argparse.Namespace(spreadsheet=None, sheet="API 명세서", header_rows=0, category_col=None, review_col=None))

  def test_nextAvailableTitle(self):
    ws = [FakeWorksheet([], "API 명세서"), FakeWorksheet([], "API 명세서_v2")]
    self.assertEqual(cli.nextAvailableTitle(FakeSpreadsheet(ws), "API 명세서"), "API 명세서_v3")
    self.assertEqual(cli.nextAvailableTitle(FakeSpreadsheet(ws), "새 시트"), "새 시트")

  def test_main은_CliError_코드를_종료_코드로_돌려준다(self):
    with mock.patch.object(sys, "argv", ["sheets_cli.py", "update-cells", "--sheet", "API 명세서", "--input", "x",
                                          "--apply", "--dry-run"]), \
         contextlib.redirect_stderr(io.StringIO()):
      self.assertEqual(cli.main(), cli.EXIT_INPUT)


if __name__ == "__main__":
  unittest.main()
