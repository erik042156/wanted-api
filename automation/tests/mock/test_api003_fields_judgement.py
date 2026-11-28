"""API-003 정합성·필드·태그 TC의 실제 테스트 코드 판정 경로 검증(AUTOMATION_GUIDE 8.1, 8.5, 8.7, 20.1절).

tests/api의 TC 코드를 가짜 전송으로 실행해 통제한 입력의 의도한 판정과 실제 판정을 대조한다. 여기의
Pass·Fail·Blocked·N/A는 코드 검증용이며 실제 서비스의 결과가 아니다. 모든 입력은 합성 데이터와 합성
ID이며, 오류 응답은 처리 경로를 확인하기 위한 것이고 실제 서비스 동작이나 새로운 기대결과가 아니다.

미검증: '확인된 환경 문제' Blocked 경로. 판별 방법이 [미확정]이라 구현하지 않았다.
"""

import copy
import json

import pytest
from urllib3.exceptions import NewConnectionError, ReadTimeoutError

TARGET_FILE = "tests/api/test_job_detail_fields.py"
GROUP_ID = "synthetic-group-01"
POSITION_ID = 987650001
COMPANY_ID = 976540001
OTHER_ID = 965430001
SECRET_TEXT = "synthetic-body-text-7f3a"
REMOVE = object()

# TC ID 끝 3자리별 (테스트 함수 이름, Risk ID)
TCS = {
  "023": ("test_jobDetailIdConsistency", "RI-API-012"),
  "024": ("test_jobDetailCompanyIdConsistency", "RI-API-012"),
  "025": ("test_jobDetailApplyTypeType", "RI-API-013"),
  "027": ("test_jobDetailPreferredLanguagesType", "RI-API-013"),
  "035": ("test_jobDetailCategoryTagStructure", "RI-API-011"),
  "036": ("test_jobDetailAttractionTagElements", "RI-API-011"),
  "037": ("test_jobDetailTitleImageElements", "RI-API-011"),
}

# (pytest 결과, 판정 상태, QA Result, 원인)
PASS = ("passed", "판정", "Pass", "")
FAIL = ("failure", "판정", "Fail", "Assertion 실패")
BLOCKED = ("skipped", "판정", "Blocked", "미확인")
PREREQUISITE = ("skipped", "판정", "Blocked", "선행 API 실패")
NOT_APPLICABLE = ("skipped", "판정", "N/A", "")
DECLARED = ("failure", "미판정", "", "미확인")
SETUP_ERROR = ("error", "미판정", "", "미확인")


def makeJob() -> dict:
  """모든 TC의 기대결과를 충족하는 합성 data.job."""
  return {
    "id": POSITION_ID,
    "reward": {"wd_id": POSITION_ID},
    "company": {
      "id": COMPANY_ID,
      "application_response_stats": {"company_id": COMPANY_ID},
    },
    "address": {"company_id": COMPANY_ID},
    "additional_apply_type": None,
    "preferred_languages": None,
    "category_tag": {
      "parent_tag": {"id": 1, "text": SECRET_TEXT},
      "child_tags": [{"id": 2, "text": SECRET_TEXT}, {"id": 3, "text": "synthetic"}],
    },
    "attraction_tags": [makeAttractionTag(), makeAttractionTag()],
    "title_images": [SECRET_TEXT, "synthetic-image"],
  }


def makeAttractionTag() -> dict:
  return {"tag_type_id": 4, "tag_category_id": 5, "title": SECRET_TEXT, "kind_title": "synthetic"}


def changed(changes: dict) -> dict:
  """'reward.wd_id', 'attraction_tags.1.title' 형식의 경로에 값을 넣거나(REMOVE면 삭제) 바꾼 job."""
  job = copy.deepcopy(makeJob())
  for path, value in changes.items():
    *parents, name = path.split(".")
    target = job
    for parent in parents:
      target = target[int(parent)] if isinstance(target, list) else target[parent]
    if isinstance(target, list):
      name = int(name)
    if value is REMOVE:
      del target[name]
    else:
      target[name] = value
  return job


def replyJson(transport, value, status: int = 200, contentType: str = "application/json"):
  body = value if isinstance(value, bytes) else json.dumps(value).encode("utf-8")
  transport.reply(status, body, {"Content-Type": contentType})


def replyPrerequisites(transport, data=None):
  replyJson(transport, {"data": {"id": GROUP_ID}})
  replyJson(transport, {"data": [{"id": POSITION_ID}] if data is None else data})


def replyAll(transport, job=None, **kwargs):
  replyPrerequisites(transport)
  replyJson(transport, {"data": {"job": makeJob() if job is None else job}}, **kwargs)


@pytest.fixture
def runTcs(runApiTests):
  return lambda: runApiTests(targets=(TARGET_FILE,))


def judgements(run) -> dict:
  actual = {}
  for tcId, (outcome, properties, _) in run.cases.items():
    values = [properties[name] for name in ("judgementStatus", "qaResult", "cause")]
    assert all(len(value) == 1 for value in values), tcId
    actual[tcId.removeprefix("TC-API-")] = (outcome, *(value[0] for value in values))
  return actual


def expectAll(default, **overrides) -> dict:
  """모든 TC의 기대 판정. overrides는 tc023=FAIL 형식이다."""
  expected = dict.fromkeys(TCS, default)
  for name, value in overrides.items():
    number = name.removeprefix("tc")
    assert number in expected
    expected[number] = value
  return expected


def message(run, number: str) -> str:
  return run.cases[f"TC-API-{number}"][2]


def reason(run, number: str) -> str:
  return run.cases[f"TC-API-{number}"][1]["reason"][0]


def unverified(run, number: str) -> list[str]:
  return run.cases[f"TC-API-{number}"][1].get("unverified", [])


def test_allPassWithSingleSharedDetail(fakeTransport, runTcs):
  replyAll(fakeTransport)
  run = runTcs()
  assert judgements(run) == expectAll(PASS)
  assert len(fakeTransport.sent) == 3
  assert fakeTransport.sent[2].path.split("?")[0] == f"/api/chaos/jobs/v5/{POSITION_ID}/details"
  assert not any(unverified(run, number) for number in TCS)
  for number, (name, riskId) in TCS.items():
    _, properties, _ = run.cases[f"TC-API-{number}"]
    assert properties["apiId"] == ["API-001", "API-002", "API-003"], name
    assert properties["riskId"] == [riskId], name


def test_contentTypeViolationDoesNotBlockJudgement(fakeTransport, runTcs):
  replyAll(fakeTransport, contentType="text/plain")
  assert judgements(runTcs()) == expectAll(PASS)


# data.job 아래의 위반: (변경, 실패해야 하는 TC, 실패 메시지에 있어야 하는 위치)
VIOLATIONS = {
  # TC-API-023
  "jobIdMissing": ({"id": REMOVE}, "023", "data.job.id"),
  "jobIdNull": ({"id": None}, "023", "data.job.id"),
  "jobIdString": ({"id": str(POSITION_ID)}, "023", "data.job.id"),
  "bothIdNull": ({"id": None, "reward.wd_id": None}, "023", "data.job.reward.wd_id"),
  "booleanIds": ({"id": True, "reward.wd_id": 1}, "023", "data.job.id"),
  "wdIdMissing": ({"reward.wd_id": REMOVE}, "023", "data.job.reward.wd_id"),
  "wdIdBoolean": ({"id": 1, "reward.wd_id": True}, "023", "data.job.reward.wd_id"),
  "rewardMissing": ({"reward": REMOVE}, "023", "data.job.reward"),
  "rewardNull": ({"reward": None}, "023", "data.job.reward"),
  "rewardArray": ({"reward": []}, "023", "data.job.reward"),
  "jobIdMismatch": ({"reward.wd_id": OTHER_ID}, "023", "data.job.reward.wd_id"),
  "jobIdDecimalMismatch": ({"reward.wd_id": POSITION_ID + 0.5}, "023", "data.job.reward.wd_id"),
  # TC-API-024
  "companyMissing": ({"company": REMOVE}, "024", "data.job.company"),
  "companyNull": ({"company": None}, "024", "data.job.company"),
  "companyIdMissing": ({"company.id": REMOVE}, "024", "data.job.company.id"),
  "companyIdBoolean": ({"company.id": True}, "024", "data.job.company.id"),
  "addressMissing": ({"address": REMOVE}, "024", "data.job.address"),
  "addressIdNull": ({"address.company_id": None}, "024", "data.job.address.company_id"),
  "addressIdString": (
    {"address.company_id": str(COMPANY_ID)}, "024", "data.job.address.company_id"
  ),
  "statsNull": (
    {"company.application_response_stats": None},
    "024",
    "data.job.company.application_response_stats",
  ),
  "statsIdMissing": (
    {"company.application_response_stats.company_id": REMOVE},
    "024",
    "data.job.company.application_response_stats.company_id",
  ),
  "addressMismatch": ({"address.company_id": OTHER_ID}, "024", "data.job.address.company_id"),
  "statsMismatch": (
    {"company.application_response_stats.company_id": OTHER_ID},
    "024",
    "data.job.company.application_response_stats.company_id",
  ),
  # TC-API-025, 027
  **{
    f"{field}{label}": ({field: value}, number, f"data.job.{field}")
    for field, number in (("additional_apply_type", "025"), ("preferred_languages", "027"))
    for label, value in (
      ("Missing", REMOVE), ("Object", {}), ("String", SECRET_TEXT), ("Number", 0),
      ("Boolean", False),
    )
  },
  # TC-API-035
  "categoryMissing": ({"category_tag": REMOVE}, "035", "data.job.category_tag"),
  "categoryNull": ({"category_tag": None}, "035", "data.job.category_tag"),
  "parentMissing": (
    {"category_tag.parent_tag": REMOVE}, "035", "data.job.category_tag.parent_tag"
  ),
  "parentArray": ({"category_tag.parent_tag": []}, "035", "data.job.category_tag.parent_tag"),
  "parentIdBoolean": (
    {"category_tag.parent_tag.id": True}, "035", "data.job.category_tag.parent_tag.id"
  ),
  "parentTextNull": (
    {"category_tag.parent_tag.text": None}, "035", "data.job.category_tag.parent_tag.text"
  ),
  "childMissing": (
    {"category_tag.child_tags": REMOVE}, "035", "data.job.category_tag.child_tags"
  ),
  "childNull": ({"category_tag.child_tags": None}, "035", "data.job.category_tag.child_tags"),
  "childObject": ({"category_tag.child_tags": {}}, "035", "data.job.category_tag.child_tags"),
  "childElementString": (
    {"category_tag.child_tags.1": SECRET_TEXT}, "035", "data.job.category_tag.child_tags[1]"
  ),
  "childIdString": (
    {"category_tag.child_tags.1.id": "3"}, "035", "data.job.category_tag.child_tags[1].id"
  ),
  "childTextMissing": (
    {"category_tag.child_tags.1.text": REMOVE},
    "035",
    "data.job.category_tag.child_tags[1].text",
  ),
  # TC-API-036
  "attractionMissing": ({"attraction_tags": REMOVE}, "036", "data.job.attraction_tags"),
  "attractionNull": ({"attraction_tags": None}, "036", "data.job.attraction_tags"),
  "attractionObject": ({"attraction_tags": {}}, "036", "data.job.attraction_tags"),
  "attractionString": ({"attraction_tags": ""}, "036", "data.job.attraction_tags"),
  "attractionElementNull": ({"attraction_tags.1": None}, "036", "data.job.attraction_tags[1]"),
  "attractionElementEmpty": (
    {"attraction_tags.1": {}}, "036", "data.job.attraction_tags[1].kind_title"
  ),
  **{
    f"attraction_{field}{label}": (
      {f"attraction_tags.1.{field}": value}, "036", f"data.job.attraction_tags[1].{field}"
    )
    for field, wrong in (
      ("tag_type_id", True), ("tag_category_id", "5"), ("title", 1), ("kind_title", None)
    )
    for label, value in (("Missing", REMOVE), ("Wrong", wrong))
  },
  # TC-API-037
  "imagesMissing": ({"title_images": REMOVE}, "037", "data.job.title_images"),
  "imagesNull": ({"title_images": None}, "037", "data.job.title_images"),
  "imagesObject": ({"title_images": {}}, "037", "data.job.title_images"),
  "imagesString": ({"title_images": ""}, "037", "data.job.title_images"),
  "imageElementNull": ({"title_images.1": None}, "037", "data.job.title_images[1]"),
  "imageElementNumber": ({"title_images.1": 1}, "037", "data.job.title_images[1]"),
  "imageElementObject": ({"title_images.1": {}}, "037", "data.job.title_images[1]"),
}


@pytest.mark.parametrize("changes, number, path", VIOLATIONS.values(), ids=VIOLATIONS.keys())
def test_violationFailsOnlyOwningTc(fakeTransport, runTcs, changes, number, path):
  replyAll(fakeTransport, changed(changes))
  run = runTcs()
  assert judgements(run) == expectAll(PASS, **{f"tc{number}": FAIL})
  failure = message(run, number)
  assert f"TC-API-{number} 기대결과 위반" in failure and path in failure
  # 실패 메시지에 응답의 값과 ID를 넣지 않는다.
  violationText = failure.split("기대결과 위반", 1)[1].split("\n", 1)[0]
  for value in (SECRET_TEXT, str(COMPANY_ID), str(OTHER_ID), str(POSITION_ID)):
    assert value not in violationText


def test_allViolationsOfOneTcAreCollected(fakeTransport, runTcs):
  replyAll(
    fakeTransport,
    changed({
      "address.company_id": OTHER_ID,
      "company.application_response_stats.company_id": "x",
      "attraction_tags.0.title": 1,
      "attraction_tags.1.tag_type_id": REMOVE,
    }),
  )
  run = runTcs()
  assert judgements(run) == expectAll(PASS, tc024=FAIL, tc036=FAIL)
  for path in ("data.job.address.company_id", "application_response_stats.company_id"):
    assert path in message(run, "024")
  for path in ("attraction_tags[0].title", "attraction_tags[1].tag_type_id"):
    assert path in message(run, "036")


@pytest.mark.parametrize(
  "changes",
  [
    {"id": 1, "reward.wd_id": 1.0},
    {"id": 2.5, "reward.wd_id": 2.5},
    {"company.id": 7.0, "address.company_id": 7,
     "company.application_response_stats.company_id": 7.0},
    {"additional_apply_type": [], "preferred_languages": []},
    # 요소 타입은 TC-API-025·027의 기대결과가 아니다.
    {"additional_apply_type": [1, None], "preferred_languages": [{}]},
    {"category_tag.parent_tag.id": 1.5, "attraction_tags.0.tag_type_id": 4.0},
    {"title_images": [""]},
  ],
  ids=repr,
)
def test_allowedValuesPass(fakeTransport, runTcs, changes):
  replyAll(fakeTransport, changed(changes))
  assert judgements(runTcs()) == expectAll(PASS)


def test_emptyChildTagsRecordsOnlyThatItemAsUnverified(fakeTransport, runTcs):
  replyAll(fakeTransport, changed({"category_tag.child_tags": []}))
  run = runTcs()
  assert judgements(run) == expectAll(PASS)
  [item] = unverified(run, "035")
  assert "child_tags[]" in item and "N/A" in item
  assert not any(unverified(run, number) for number in TCS if number != "035")


def test_emptyChildTagsStillFailsOnParentTag(fakeTransport, runTcs):
  replyAll(
    fakeTransport,
    changed({"category_tag.child_tags": [], "category_tag.parent_tag.text": 1}),
  )
  run = runTcs()
  assert judgements(run) == expectAll(PASS, tc035=FAIL)
  assert len(unverified(run, "035")) == 1


@pytest.mark.parametrize("value", [REMOVE, None], ids=["missing", "null"])
def test_childTagsViolationIsNotRecordedAsNotApplicable(fakeTransport, runTcs, value):
  replyAll(fakeTransport, changed({"category_tag.child_tags": value}))
  assert unverified(runTcs(), "035") == []


def test_emptyConditionalArraysAreNotApplicable(fakeTransport, runTcs):
  replyAll(fakeTransport, changed({"attraction_tags": [], "title_images": []}))
  run = runTcs()
  assert judgements(run) == expectAll(PASS, tc036=NOT_APPLICABLE, tc037=NOT_APPLICABLE)
  assert "attraction_tags" in reason(run, "036") and "title_images" in reason(run, "037")


@pytest.mark.parametrize("job", [{}, {"unrelated": SECRET_TEXT}], ids=["empty", "unrelated"])
def test_jobWithoutFieldsFailsEveryTc(fakeTransport, runTcs, job):
  replyAll(fakeTransport, job)
  assert judgements(runTcs()) == expectAll(FAIL)


@pytest.mark.parametrize(
  "status, body",
  [
    (500, {}),
    (401, {}),
    (200, b"not json"),
    (200, []),
    (200, {}),
    (200, {"data": None}),
    (200, {"data": []}),
    (200, {"data": {}}),
    (200, {"data": {"job": None}}),
    (200, {"data": {"job": []}}),
    (200, {"data": {"job": SECRET_TEXT}}),
  ],
  ids=repr,
)
def test_unreachableJobBlocksEveryTc(fakeTransport, runTcs, status, body):
  replyPrerequisites(fakeTransport)
  replyJson(fakeTransport, body, status)
  run = runTcs()
  assert judgements(run) == expectAll(BLOCKED)
  assert len(fakeTransport.sent) == 3
  for number in TCS:
    assert "API-003" in reason(run, number) and SECRET_TEXT not in reason(run, number)


@pytest.mark.parametrize(
  "error",
  [
    lambda pool, conn, url: ReadTimeoutError(pool, url, "timed out"),
    lambda pool, conn, url: NewConnectionError(conn, "refused"),
  ],
  ids=["timeout", "refused"],
)
def test_noDetailResponseBlocksEveryTc(fakeTransport, runTcs, error):
  replyPrerequisites(fakeTransport)
  fakeTransport.fail(error)
  assert judgements(runTcs()) == expectAll(BLOCKED)
  assert len(fakeTransport.sent) == 3


def test_unlistedDetailFailureIsNotJudged(fakeTransport, runTcs):
  replyPrerequisites(fakeTransport)
  for _ in range(31):
    fakeTransport.redirect(f"/api/chaos/jobs/v5/{POSITION_ID}/details")
  assert judgements(runTcs()) == expectAll(DECLARED)


@pytest.mark.parametrize("data", [[], [{"id": None}], None], ids=["empty", "invalidId", "null"])
def test_missingPositionIdBlocksWithoutDetailCall(fakeTransport, runTcs, data):
  replyJson(fakeTransport, {"data": {"id": GROUP_ID}})
  replyJson(fakeTransport, {"data": data})
  assert judgements(runTcs()) == expectAll(PREREQUISITE)
  assert len(fakeTransport.sent) == 2


def test_blockedDetailRequestIsNotJudged(fakeTransport, runTcs):
  replyPrerequisites(fakeTransport)
  fakeTransport.redirect("https://other.invalid/")
  fakeTransport.reply()
  assert judgements(runTcs()) == expectAll(SETUP_ERROR)
  # 차단 결과를 공유하므로 다시 전송하지 않으며, 외부 Host로는 전송하지 않는다.
  assert len(fakeTransport.sent) == 3
  assert all(sent.host != "other.invalid" for sent in fakeTransport.sent)
