"""TC-API-016~022의 실제 테스트 코드 판정 경로 검증(AUTOMATION_GUIDE 8.3, 8.5, 8.7, 20.1절).

tests/api의 TC 코드를 가짜 전송으로 실행해 통제한 입력의 의도한 판정과 실제 판정을 대조한다. 여기의
Pass·Fail·Blocked는 코드 검증용이며 실제 서비스의 결과가 아니다. 모든 입력은 합성 데이터와 합성
ID이며, 오류 응답은 처리 경로를 확인하기 위한 것이고 실제 서비스 동작이나 새로운 기대결과가 아니다.

아래의 필드 표는 TC 문서의 기대결과를 TC 코드와 따로 옮긴 것이다.

미검증: '확인된 환경 문제' Blocked 경로. 판별 방법이 [미확정]이라 구현하지 않았다.
"""

import copy
import json

import pytest
from urllib3.exceptions import ConnectTimeoutError, NewConnectionError, ReadTimeoutError

TARGET_FILE = "tests/api/test_job_detail_structure.py"
GROUP_PATH = "/api/chaos/recruit/v1/positions/recommended-group"
GROUP_ID = "synthetic-group-01"
POSITIONS_PATH = f"{GROUP_PATH}/{GROUP_ID}/positions"
POSITION_ID = 987650001
DETAIL_PATH = f"/api/chaos/jobs/v5/{POSITION_ID}/details"

# TC ID 끝 3자리별 테스트 함수 이름
TCS = {
  "016": "test_jobDetailResponse",
  "017": "test_jobDetailTopLevelStructure",
  "018": "test_jobDetailJobFields",
  "019": "test_jobDetailDetailStructure",
  "020": "test_jobDetailCompanyStructure",
  "021": "test_jobDetailAddressStructure",
  "022": "test_jobDetailRewardStructure",
}
# data.job이 필요한 TC
JOB_TCS = ("018", "019", "020", "021", "022")

# (pytest 결과, 판정 상태, QA Result, 원인)
PASS = ("passed", "판정", "Pass", "")
FAIL = ("failure", "판정", "Fail", "Assertion 실패")
FAIL_UNKNOWN = ("failure", "판정", "Fail", "미확인")
BLOCKED = ("skipped", "판정", "Blocked", "미확인")
PREREQUISITE = ("skipped", "판정", "Blocked", "선행 API 실패")
DECLARED = ("failure", "미판정", "", "미확인")
SETUP_ERROR = ("error", "미판정", "", "미확인")

REMOVE = object()
# API-002가 HTTP 500을 돌려주는 선행 조건 시나리오
STATUS_FAILURE = object()
NUMBER, STRING, BOOLEAN = "Number", "String", "Boolean"
OBJECT, ARRAY, EXISTS = "Object", "Array", "exists"


def paths(parent: str, names: str) -> list[str]:
  return [f"{parent}.{name}" for name in names.split()]


JOB = "data.job"
COMPANY = "data.job.company"
STATS = "data.job.company.application_response_stats"
ADDRESS = "data.job.address"
GEO = "data.job.address.geo_location"

# TC별 하위 필드의 기대 타입(객체 자체는 OBJECT_OWNERS에서 확인한다)
LEAF_FIELDS = {
  "018": {
    NUMBER: paths(JOB, "id annual_from annual_to apply_count"),
    STRING: paths(JOB, "status employment_type"),
    BOOLEAN: paths(
      JOB,
      "is_bookmark is_company_follow hidden is_private is_newbie is_extension_enabled",
    ),
    ARRAY: paths(JOB, "attraction_tags skill_tags title_images"),
    EXISTS: paths(
      JOB, "due_time name wanted_pick out_link employment_note visa_information"
    ),
  },
  "019": {
    NUMBER: paths("data.job.detail", "id"),
    STRING: paths(
      "data.job.detail",
      "position intro main_tasks requirements preferred_points benefits hire_rounds",
    ),
  },
  "020": {
    NUMBER: [
      *paths(COMPANY, "id position_count"),
      *paths(STATS, "id avg_rate target_count remain_count_to_next company_id"),
    ],
    STRING: [
      *paths(COMPANY, "name country_code"),
      *paths(f"{COMPANY}.logo_img", "origin thumb"),
      *paths(STATS, "level reply_type"),
    ],
    BOOLEAN: paths(COMPANY, "is_managed_company has_transfer_consent"),
    ARRAY: paths(COMPANY, "company_tags highlight_tags"),
    EXISTS: [f"{COMPANY}.industry_name", f"{STATS}.avg_day"],
  },
  "021": {
    NUMBER: [
      *paths(ADDRESS, "id company_id"),
      *paths(f"{GEO}.location", "lat lng"),
      *paths(f"{GEO}.n_location", "lat lng"),
      *paths(f"{GEO}.viewport.northeast", "lat lng"),
      *paths(f"{GEO}.viewport.southwest", "lat lng"),
    ],
    STRING: [
      *paths(
        ADDRESS,
        "country country_code location district i18n_country i18n_location i18n_district "
        "full_location",
      ),
      f"{GEO}.location_type",
      f"{GEO}.n_location.road_address",
    ],
    EXISTS: [f"{GEO}.bounds"],
  },
  "022": {
    NUMBER: [
      *paths("data.job.reward", "id wd_id reward_recommender reward_recommendee"),
      *paths("data.job.wpoint_reward", "wpoint_reward_recommender wpoint_reward_recommendee"),
    ],
    STRING: paths(
      "data.job.reward",
      "country user_country reward_recommender_unit reward_recommendee_unit formatted_total "
      "formatted_recommender formatted_recommendee",
    ),
  },
}
# data.job 아래 객체를 기대결과로 갖는 TC
OBJECT_OWNERS = {
  "data.job.detail": ("018", "019"),
  COMPANY: ("018", "020"),
  ADDRESS: ("018", "021"),
  "data.job.reward": ("018", "022"),
  "data.job.wpoint_reward": ("018", "022"),
  "data.job.category_tag": ("018",),
  f"{COMPANY}.logo_img": ("020",),
  STATS: ("020",),
  GEO: ("021",),
  f"{GEO}.location": ("021",),
  f"{GEO}.viewport": ("021",),
  f"{GEO}.n_location": ("021",),
  f"{GEO}.viewport.northeast": ("021",),
  f"{GEO}.viewport.southwest": ("021",),
}
SYNTHETIC_VALUES = {
  NUMBER: 1,
  STRING: "synthetic",
  BOOLEAN: False,
  OBJECT: {},
  ARRAY: [],
  EXISTS: None,
}
# 타입별로 헷갈리기 쉬운 위반 값
WRONG_VALUES = {NUMBER: True, STRING: 1, BOOLEAN: 0, ARRAY: {}}
ALL_VALUES = {
  "null": None, NUMBER: 1.5, STRING: "1", BOOLEAN: True, OBJECT: {}, ARRAY: [],
}


def setPath(body: dict, path: str, value) -> None:
  *parents, name = path.split(".")
  target = body
  for parent in parents:
    target = target.setdefault(parent, {})
  if value is REMOVE:
    del target[name]
  else:
    target[name] = copy.deepcopy(value)


def makeBody() -> dict:
  """TC-API-016~022의 기대결과를 모두 충족하는 합성 상세 응답."""
  body = {
    "error_code": None,
    "message": "synthetic-message",
    "data": {"application": None, "job": {}},
  }
  for path in OBJECT_OWNERS:
    parent = body
    for name in path.split("."):
      parent = parent.setdefault(name, {})
  for fields in LEAF_FIELDS.values():
    for jsonType, fieldPaths in fields.items():
      for path in fieldPaths:
        setPath(body, path, SYNTHETIC_VALUES[jsonType])
  return body


def changed(changes: dict) -> dict:
  """경로에 값을 넣거나(REMOVE면 삭제) 바꾼 복사본."""
  body = makeBody()
  for path, value in changes.items():
    setPath(body, path, value)
  return body


def replyJson(transport, value, status: int = 200, contentType: str | None = "application/json"):
  body = value if isinstance(value, bytes) else json.dumps(value).encode("utf-8")
  headers = {} if contentType is None else {"Content-Type": contentType}
  transport.reply(status, body, headers)


def replyPrerequisites(transport, positions=None):
  replyJson(transport, {"data": {"id": GROUP_ID}})
  data = [{"id": POSITION_ID}, {"id": 987650002}] if positions is None else positions
  replyJson(transport, {"data": data})


def replyAll(transport, body=None, **kwargs):
  replyPrerequisites(transport)
  replyJson(transport, makeBody() if body is None else body, **kwargs)


def judgements(run) -> dict:
  actual = {}
  for tcId, (outcome, properties, _) in run.cases.items():
    values = [properties[name] for name in ("judgementStatus", "qaResult", "cause")]
    assert all(len(value) == 1 for value in values), tcId
    actual[tcId.removeprefix("TC-API-")] = (outcome, *(value[0] for value in values))
  return actual


def expectAll(default, **overrides) -> dict:
  """모든 TC의 기대 판정. overrides는 tc016=FAIL 형식이다."""
  expected = dict.fromkeys(TCS, default)
  for name, value in overrides.items():
    number = name.removeprefix("tc")
    assert number in expected
    expected[number] = value
  return expected


def failing(*numbers) -> dict:
  return {number: FAIL if number in numbers else PASS for number in TCS}


def runAll(runApiTests, *options, **kwargs):
  return runApiTests(*options, targets=(TARGET_FILE,), **kwargs)


def judge(runApiTests, fakeTransport, body):
  """합성 상세 본문 1건을 판정한 실행 결과를 반환한다."""
  replyAll(fakeTransport, body)
  run = runAll(runApiTests)
  assert len(fakeTransport.sent) == 3
  return run


def caseText(run, number: str) -> str:
  return run.cases[f"TC-API-{number}"][2]


def reasonOf(run, number: str) -> str:
  return run.cases[f"TC-API-{number}"][1]["reason"][0]


def sentPaths(transport) -> list[str]:
  return [sent.path.split("?")[0] for sent in transport.sent]


# 정상 응답과 호출


@pytest.mark.parametrize("injectsNumericKey", [True, False], ids=["key", "noKey"])
def test_validResponsePassesWithOneCallPerApi(runApiTests, fakeTransport, injectsNumericKey):
  replyAll(fakeTransport)
  run = runAll(runApiTests, injectsNumericKey=injectsNumericKey)
  assert judgements(run) == expectAll(PASS)
  assert sentPaths(fakeTransport) == [GROUP_PATH, POSITIONS_PATH, DETAIL_PATH]
  for number in TCS:
    properties = run.cases[f"TC-API-{number}"][1]
    assert properties["apiId"] == ["API-001", "API-002", "API-003"]
    assert properties["riskId"] == ["RI-API-011"]
    assert properties["runMode"] == ["Mock 검증"]


def test_firstValidPositionIdIsUsed(runApiTests, fakeTransport):
  replyPrerequisites(fakeTransport, [{"id": None}, "synthetic", {"id": POSITION_ID}])
  replyJson(fakeTransport, makeBody())
  assert judgements(runAll(runApiTests)) == expectAll(PASS)
  assert sentPaths(fakeTransport)[2] == DETAIL_PATH


@pytest.mark.parametrize("number", TCS)
def test_eachTcRunsAlone(runApiTests, fakeTransport, number):
  replyAll(fakeTransport)
  run = runApiTests(targets=(f"{TARGET_FILE}::{TCS[number]}",))
  assert judgements(run) == {number: PASS}
  assert len(fakeTransport.sent) == 3


@pytest.mark.parametrize("status", [200, 500])
def test_resultDoesNotDependOnOrder(runApiTests, fakeTransport, status):
  replyAll(fakeTransport, status=status)
  targets = tuple(f"{TARGET_FILE}::{name}" for name in reversed(TCS.values()))
  run = runApiTests(targets=targets)
  assert list(judgements(run)) == list(reversed(TCS))
  expected = expectAll(PASS) if status == 200 else expectAll(BLOCKED, tc016=FAIL_UNKNOWN)
  assert judgements(run) == expected
  assert len(fakeTransport.sent) == 3


# 선행 조건


@pytest.mark.parametrize(
  "positions", [[], [{}], [{"id": None}, {"id": "987650001"}, {"id": True}], STATUS_FAILURE],
  ids=["empty", "missingId", "invalidIds", "positionsStatus"],
)
def test_missingPositionIdBlocksAll(runApiTests, fakeTransport, positions):
  if positions is STATUS_FAILURE:
    replyJson(fakeTransport, {"data": {"id": GROUP_ID}})
    replyJson(fakeTransport, {}, 500)
  else:
    replyPrerequisites(fakeTransport, positions)
  fakeTransport.reply()
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(PREREQUISITE)
  assert sentPaths(fakeTransport) == [GROUP_PATH, POSITIONS_PATH]


def test_groupFailureBlocksAll(runApiTests, fakeTransport):
  replyJson(fakeTransport, {}, 500)
  fakeTransport.reply()
  assert judgements(runAll(runApiTests)) == expectAll(PREREQUISITE)
  assert sentPaths(fakeTransport) == [GROUP_PATH]


def test_blockedDetailRequestIsNotJudged(runApiTests, fakeTransport):
  replyPrerequisites(fakeTransport)
  fakeTransport.redirect("https://other.invalid/")
  fakeTransport.reply()
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(SETUP_ERROR)
  assert (len(fakeTransport.sent), len(fakeTransport.outcomes)) == (3, 1)


# API-003 응답 확보 상황


@pytest.mark.parametrize("body", ["valid", "errorObject", "html"])
@pytest.mark.parametrize("status", [201, 204, 302, 400, 401, 403, 404, 429, 500, 503])
def test_nonOkStatusFailsResponseTcAndBlocksOthers(runApiTests, fakeTransport, status, body):
  content, contentType = {
    "valid": (makeBody(), "application/json"),
    "errorObject": ({"error_code": 1, "message": "synthetic"}, "application/json"),
    "html": (b"<html></html>", "text/html"),
  }[body]
  if status == 204:
    content = b""
  replyAll(fakeTransport, content, status=status, contentType=contentType)
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(BLOCKED, tc016=FAIL_UNKNOWN)
  assert "statusCode" in caseText(run, "016")
  assert f"Status Code {status}" in reasonOf(run, "017")


@pytest.mark.parametrize(
  "body", [b"", b"not json", b'{"data": ', b"<html></html>"],
  ids=["empty", "text", "truncated", "html"],
)
@pytest.mark.parametrize(
  "contentType, first", [("application/json", PASS), ("text/html", FAIL)],
  ids=["jsonType", "htmlType"],
)
def test_unparsableBodyBlocksStructureTcs(runApiTests, fakeTransport, body, contentType, first):
  replyAll(fakeTransport, body, contentType=contentType)
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(BLOCKED, tc016=first)
  assert "JSON 해석 실패" in reasonOf(run, "017")


@pytest.mark.parametrize(
  "errorFactory",
  [
    pytest.param(lambda pool, conn, url: ReadTimeoutError(pool, url, "timed out"), id="read"),
    pytest.param(lambda pool, conn, url: ConnectTimeoutError(conn, "timed out"), id="connect"),
    pytest.param(lambda pool, conn, url: NewConnectionError(conn, "refused"), id="refused"),
    pytest.param(lambda pool, conn, url: ConnectionResetError("reset"), id="reset"),
  ],
)
def test_noResponseIsNotJudgedOnlyForResponseTc(runApiTests, fakeTransport, errorFactory):
  replyPrerequisites(fakeTransport)
  fakeTransport.fail(errorFactory)
  fakeTransport.reply()
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(BLOCKED, tc016=DECLARED)
  assert (len(fakeTransport.sent), len(fakeTransport.outcomes)) == (3, 1)


def test_redirectLimitIsNotJudged(runApiTests, fakeTransport):
  replyPrerequisites(fakeTransport)
  for _ in range(31):
    fakeTransport.redirect(DETAIL_PATH)
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(DECLARED)
  assert "tooManyRedirects" in reasonOf(run, "022")
  assert (len(fakeTransport.sent), fakeTransport.outcomes) == (33, [])


def test_otherRequestErrorIsNotJudged(runApiTests, fakeTransport):
  replyPrerequisites(fakeTransport)
  fakeTransport.reply(200, b"not gzip", {"Content-Encoding": "gzip"})
  assert judgements(runAll(runApiTests)) == expectAll(DECLARED)
  assert len(fakeTransport.sent) == 3


@pytest.mark.parametrize(
  "contentType", [None, "text/html", "text/json", "application/problem+json", ""]
)
def test_contentTypeViolationFailsOnlyResponseTc(runApiTests, fakeTransport, contentType):
  replyAll(fakeTransport, contentType=contentType)
  run = runAll(runApiTests)
  assert judgements(run) == expectAll(PASS, tc016=FAIL)
  assert "headers.Content-Type" in caseText(run, "016")


def test_contentTypeParameterAndCaseAreAllowed(runApiTests, fakeTransport):
  replyAll(fakeTransport, contentType="Application/JSON; charset=utf-8")
  assert judgements(runAll(runApiTests)) == expectAll(PASS)


# 최상위·data·data.job 구조(8.7절)


def assertStructureBlocked(run, path: str):
  assert judgements(run) == expectAll(BLOCKED, tc016=PASS, tc017=FAIL)
  assert f"path='{path}'" in caseText(run, "017")
  for number in JOB_TCS:
    assert "data.job 도달 불가" in reasonOf(run, number), number


@pytest.mark.parametrize(
  "body", [[], [{"data": {}}], "synthetic", 1, True, None],
  ids=["emptyArray", "array", "string", "number", "boolean", "null"],
)
def test_topLevelNotObject(runApiTests, fakeTransport, body):
  # None은 '본문 지정 없음'과 겹치므로 직접 응답을 준비한다.
  replyPrerequisites(fakeTransport)
  replyJson(fakeTransport, body)
  assertStructureBlocked(runAll(runApiTests), "(최상위)")


@pytest.mark.parametrize("path", ["data", "data.job"])
@pytest.mark.parametrize(
  "value", [REMOVE, None, [], [{}], "synthetic", 1, False],
  ids=["missing", "null", "emptyArray", "array", "string", "number", "boolean"],
)
def test_dataOrJobNotObject(runApiTests, fakeTransport, path, value):
  assertStructureBlocked(judge(runApiTests, fakeTransport, changed({path: value})), path)


def test_emptyTopLevelObject(runApiTests, fakeTransport):
  run = judge(runApiTests, fakeTransport, {})
  assert judgements(run) == expectAll(BLOCKED, tc016=PASS, tc017=FAIL)
  for path in ("error_code", "message", "data"):
    assert f"path='{path}'" in caseText(run, "017")


def test_emptyDataObject(runApiTests, fakeTransport):
  run = judge(runApiTests, fakeTransport, changed({"data": {}}))
  assert judgements(run) == expectAll(BLOCKED, tc016=PASS, tc017=FAIL)
  for path in ("data.application", "data.job"):
    assert f"path='{path}'" in caseText(run, "017")


def test_emptyJobObjectFailsTcsBelowJob(runApiTests, fakeTransport):
  run = judge(runApiTests, fakeTransport, changed({"data.job": {}}))
  assert judgements(run) == failing(*JOB_TCS)


@pytest.mark.parametrize(
  "path, value",
  [
    ("error_code", REMOVE), ("error_code", ""), ("error_code", 0), ("error_code", False),
    ("error_code", {}),
    ("message", REMOVE), ("message", None), ("message", 1), ("message", []),
    ("data.application", REMOVE),
  ],
  ids=lambda value: "missing" if value is REMOVE else repr(value),
)
def test_topFieldViolationFailsOnly017(runApiTests, fakeTransport, path, value):
  run = judge(runApiTests, fakeTransport, changed({path: value}))
  assert judgements(run) == failing("017")
  assert f"path='{path}'" in caseText(run, "017")


# data.job 아래 객체와 필드


@pytest.mark.parametrize("path", OBJECT_OWNERS)
@pytest.mark.parametrize(
  "value", [REMOVE, None, [], "synthetic"], ids=["missing", "null", "array", "string"]
)
def test_objectViolationFailsOwnerTcs(runApiTests, fakeTransport, path, value):
  run = judge(runApiTests, fakeTransport, changed({path: value}))
  assert judgements(run) == failing(*OBJECT_OWNERS[path])
  for number in OBJECT_OWNERS[path]:
    assert f"path='{path}'" in caseText(run, number), number


LEAF_CASES = [
  (number, jsonType, path)
  for number, fields in LEAF_FIELDS.items()
  for jsonType, fieldPaths in fields.items()
  for path in fieldPaths
]


@pytest.mark.parametrize("number, jsonType, path", LEAF_CASES)
def test_missingFieldFailsOwnerTc(runApiTests, fakeTransport, number, jsonType, path):
  run = judge(runApiTests, fakeTransport, changed({path: REMOVE}))
  assert judgements(run) == failing(number)
  assert f"path='{path}'" in caseText(run, number)


@pytest.mark.parametrize(
  "number, jsonType, path", [case for case in LEAF_CASES if case[1] != EXISTS]
)
def test_wrongTypeFieldFailsOwnerTc(runApiTests, fakeTransport, number, jsonType, path):
  run = judge(runApiTests, fakeTransport, changed({path: WRONG_VALUES[jsonType]}))
  assert judgements(run) == failing(number)
  assert f"path='{path}'" in caseText(run, number)


@pytest.mark.parametrize(
  "jsonType, path",
  [
    (NUMBER, "data.job.annual_from"),
    (STRING, "data.job.detail.intro"),
    (BOOLEAN, "data.job.company.has_transfer_consent"),
    (ARRAY, "data.job.skill_tags"),
  ],
)
@pytest.mark.parametrize("kind", ALL_VALUES)
def test_onlyExpectedTypeIsAllowed(runApiTests, fakeTransport, jsonType, path, kind):
  run = judge(runApiTests, fakeTransport, changed({path: ALL_VALUES[kind]}))
  numbers = [number for number, _, leaf in LEAF_CASES if leaf == path]
  assert judgements(run) == (failing() if kind == jsonType else failing(*numbers))


@pytest.mark.parametrize("kind", ALL_VALUES)
def test_existenceOnlyFieldsAllowAnyType(runApiTests, fakeTransport, kind):
  changes = {
    path: ALL_VALUES[kind] for _, jsonType, path in LEAF_CASES if jsonType == EXISTS
  }
  changes["data.application"] = ALL_VALUES[kind]
  assert judgements(judge(runApiTests, fakeTransport, changed(changes))) == expectAll(PASS)


def test_noExtraExpectationIsApplied(runApiTests, fakeTransport):
  """기대결과에 없는 조건(정수 제한, 빈 String, Array 요소, ID 일치, 추가 필드)은 위반이 아니다."""
  changes = {path: 1.5 for _, jsonType, path in LEAF_CASES if jsonType == NUMBER}
  changes.update({path: "" for _, jsonType, path in LEAF_CASES if jsonType == STRING})
  changes.update({path: [None, 1] for _, jsonType, path in LEAF_CASES if jsonType == ARRAY})
  changes.update({
    "message": "", "data.job.id": -1, "data.job.category_tag.extra": None, "data.extra": 1,
    "extra": 1,
  })
  assert judgements(judge(runApiTests, fakeTransport, changed(changes))) == expectAll(PASS)


def test_allViolationsAreReportedTogether(runApiTests, fakeTransport):
  changes = {"data.job.detail.id": None, "data.job.detail.hire_rounds": REMOVE}
  run = judge(runApiTests, fakeTransport, changed(changes))
  assert judgements(run) == failing("019")
  for path in changes:
    assert f"path='{path}'" in caseText(run, "019")


def test_responseValuesAreNotInReasonsOrMessages(runApiTests, fakeTransport):
  marker = "probe-response-value-5521"
  changes = {
    "error_code": marker,
    "data.job.annual_from": marker,
    "data.job.detail.id": marker,
    "data.job.company.logo_img": marker,
    "data.job.address.geo_location.location.lat": marker,
    "data.job.reward.wd_id": marker,
  }
  run = judge(runApiTests, fakeTransport, changed(changes))
  assert judgements(run) == failing("017", "018", "019", "020", "021", "022")
  for number in TCS:
    text = caseText(run, number) + "".join(run.cases[f"TC-API-{number}"][1].get("reason", []))
    for value in (marker, str(POSITION_ID), GROUP_ID):
      assert value not in text, (number, value)
