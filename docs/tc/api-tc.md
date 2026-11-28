---
문서유형: Test Case
상태: 승인완료
TC ID 상태: 확정
최초 작성일: 2026-11-26
최근 변경일: 2026-11-26
승인일: 2026-11-26
---

# API Test Case

## 참조 문서 승인 기록

| 문서명 | 위치(탭/경로) | 조회일 | 버전 정보 | 조회 해시(SHA-256) | 사용자 승인일 |
|---|---|---|---|---|---|
| QA plan | QA plan | 2026-11-26 | UNKNOWN | 7f8aa7f8ac5379892ad3c71c58937393813e18f0265ae43290d5b9564edb7a98 | 2026-11-26 |
| 리스크 기반 테스트 전략 | 리스크 기반 테스트 전략 | 2026-11-26 | UNKNOWN | ec13777758b67c11a82bfb35072247aa7d70eb4a9e54bb5d68ac8f02dcee6724 | 2026-11-26 |
| 리스크 아이템 | 리스크 아이템 | 2026-11-26 | UNKNOWN | 991e6150085509d2d073e8c4721dce2844a7cbde49cf495331a3db2fb9dd2c10 | 2026-11-26 |
| 리스크 매트릭스 | 리스크 매트릭스 | 2026-11-26 | UNKNOWN | 6b696dc85b4a8b0715118b666396e62dd13fdefc471d4fb3268255366d00fb54 | 2026-11-26 |
| API 목록 | API 목록 | 2026-11-26 | UNKNOWN | 0b8a577c56461760381c242c0f1f90d2559b4eb5981bf3c47923f04ce00a6655 | N/A |
| API Samples | API Samples | 2026-11-26 | UNKNOWN | 1b01477fbdcc0e809fbaa09e06fd56386311cc12b9667745432662e2938fd9f4 | N/A |
| JSON (API-001 SAMPLE-001) | docs/api-samples/API-001/SAMPLE-001/ | 2026-11-26 | UNKNOWN | 7de36cad02b3434a23f35ffa5e99ae136fc0a6b736e2c902c58254d5b4b40ba2 | N/A |
| JSON (API-001 SAMPLE-002) | docs/api-samples/API-001/SAMPLE-002/ | 2026-11-26 | UNKNOWN | f5bf3f280f86ef67d893a9983d4c6cc8ab2700e0cb46530b22b38b3fbc899bdc | N/A |
| JSON (API-001 SAMPLE-003) | docs/api-samples/API-001/SAMPLE-003/ | 2026-11-26 | UNKNOWN | d74e779d29a0c569e1177c233c1f38472b7061baa5861788420a8366f5100d85 | N/A |
| JSON (API-002 SAMPLE-004) | docs/api-samples/API-002/SAMPLE-004/ | 2026-11-26 | UNKNOWN | c857503744d68b97edfa6ce11f3419fec7071a6c95a58ceb9d5c3293e4367863 | N/A |
| JSON (API-002 SAMPLE-005) | docs/api-samples/API-002/SAMPLE-005/ | 2026-11-26 | UNKNOWN | b0b5b9f23e83272869a22eb894debaf0b5a40c0acab0139e6812dcf9563e1933 | N/A |
| JSON (API-002 SAMPLE-006) | docs/api-samples/API-002/SAMPLE-006/ | 2026-11-26 | UNKNOWN | 848d62567bd32cb3ac9f2e6ffa4058e8d2dd2fd7b6e76724fa9495dbcff8cc6e | N/A |
| JSON (API-003 SAMPLE-007) | docs/api-samples/API-003/SAMPLE-007/ | 2026-11-26 | UNKNOWN | 939644d731b80a2229ada2122a14b706271b8ac645889b56fecbc8c19af53dec | N/A |
| JSON (API-003 SAMPLE-008) | docs/api-samples/API-003/SAMPLE-008/ | 2026-11-26 | UNKNOWN | 59761c95a2d5b97f876d41061b6a86c49b72c89827ab216488c5d81ff52d3d5a | N/A |
| JSON (API-003 SAMPLE-009) | docs/api-samples/API-003/SAMPLE-009/ | 2026-11-26 | UNKNOWN | a2817a3d31ad340e0f06b3eb1450083f5127c9d6ae27729512e519cbc1bb3884 | N/A |

- 시트 해시: CLI `read` 출력의 SHA-256
- JSON 해시: 프로젝트 Root에서 `shasum -a 256 {경로}*.json | shasum -a 256` 출력값

## 공통 전제

**환경·요청**

- 사용자가 지정할 로그인 테스트 계정 사용(신규 가입 계정 제외, 계정은 미지정). 인증 정보는 환경변수 또는 GitHub Secrets로 주입하며 문서·리포트에 미기록
- Host: https://www.wanted.co.kr
- 요청 Header: 대상 API 수집 Sample의 요청 Header 구성 사용(인증 값 제외)
- API-002, API-003 요청: 수집 Sample 형식의 숫자 Query Parameter Key(값은 빈 문자열)를 실행 시점 값으로 포함. 해당 Key가 밀리초 타임스탬프라는 것은 추정
- API-002 요청 조건: offset=0, limit=100 (관찰된 요청 조건이며 상한 정책이 아님)
- 선행 호출: API-001 data.id → API-002 data[].id → API-003. 선행 호출은 `선행:`, 검증 대상은 `검증:`으로 표기
- group_id, position_id는 실행 시점 응답에서 확보하며 수집 Sample의 값을 고정 입력으로 미사용
- 실제 서비스 데이터 변경 요청 및 인증 우회 요청 제외

**판정 구분**

| 상황 | 구분 |
|---|---|
| 검증 대상 API의 응답이 해당 TC의 기대결과를 위반(필수 필드 누락 포함) | Fail |
| 선행 조건 실패(선행 API 실패, 선행 값 미확보, 필요한 정상 응답 미확보 등) 또는 확인된 환경 문제로 기대결과를 판정할 수 없음 | Blocked |
| 승인된 미적용 조건을 충족 | N/A (사유 기록) |
| 정책 미확인으로 기대결과 정의 불가 | TC 생성 보류 |

- 조건부 검증(TC-API-013, 015, 026, 028, 036, 037): 대상 필드의 존재·타입을 먼저 판정. 누락·허용되지 않은 타입은 Fail, 상위 응답·구조 실패로 도달 불가하고 그 실패를 다른 TC가 판정하면 Blocked, 허용된 null·빈 Array만 있어 대상이 없으면 N/A
- 일부 판정 항목만 데이터 상태가 없으면 해당 항목을 N/A로 기록하고 미검증 항목을 남김
- 검증 대상 API가 비정상 응답이어도 일괄 Fail로 처리하지 않음. 그 응답 상태가 기대결과에 있는 TC는 Fail, 정상 응답이 있어야 판정할 수 있는 TC는 Blocked
- N/A는 승인된 미적용 조건을 충족하는 경우에만 사용
- 선행 TC가 실패해도 독립적으로 판정 가능한 TC는 계속 검증
- Result와 발생 원인은 구분해 관리한다. 인증 만료, 네트워크 오류 등 확인된 환경 문제는 Blocked로 처리하고 원인을 별도로 기록한다.
- 인증 만료 판별 기준이 확정되기 전에는 특정 Status Code만으로 인증 만료를 단정하지 않는다. 판별 기준은 미확정이다.

**비교 대상과 집계** (TC-API-028, 031~033, 038~040)

- API-002 1회 응답과 대상별 API-003 응답 공유. 목록 순서의 유효 공고 ID를 중복 없이 선정(실행 설정, 기본 최대 5건)
- 선정에서 제외한 ID의 개수와 사유(누락·null·타입 위반·중복) 기록. TC-API-009, 010은 비교 TC와 같은 API-002 응답으로 판정
- data가 빈 Array면 N/A, data가 있으나 유효 대상이 0건이면 Blocked
- 필수 식별자의 null·누락은 일치로 보지 않고 Fail
- 집계: Fail > Blocked > Pass > N/A. 전체 대상 수와 Result별 건수 기록
- 값 불일치는 Fail로 판정하고 결함 여부는 별도 기록(시점 차이 가능성이 있으면 미확정). 자동 재조회 없음

**기준의 성격**

- `(관찰 기준)`: 공식 명세가 아닌 수집 Sample의 관찰 결과를 기준으로 한 판정
- 비교 필드 company.name, address.location, address.district, employment_type은 2026-11-26 사용자 승인. 프로젝트 내 관찰 기반 테스트 기준이며 공식 API 정책 확인이 아님
- 타입 판정 기준은 Number. ID·건수의 관찰 타입이 정수인 것은 참고 기록이며 Fail 기준이 아님
- 관찰 기준 위반의 Fail은 결함 확정과 구분
- 결과 보고: 동일 원인으로 여러 TC가 Fail일 수 있으며, 실패 TC 건수와 실제 결함 건수를 구분해 보고

**실행 설정** (실제 API 호출 전에 허용 범위와 함께 확인)

| 설정 | 값 |
|---|---|
| 비교 대상 수 | 기본 최대 5 |
| API 호출·재시도 상한 | 미확인 |
| API-003 Referer | 미확인(수집 Sample 간 상이) |
| 인증 만료 판별 기준 | 미확인 |
| 로그인 테스트 계정 | 미지정 |
| 실제 서비스 대상 정기 실행 허용 여부 | 미확인 |

## TC 목록

| ID | 1 Depth | 2 Depth | 3 Depth | Preconditions | Test Steps | Expected Result | Priority | API ID | Sample ID | Risk ID | Result |
|---|---|---|---|---|---|---|---|---|---|---|---|
| TC-API-001 | 추천 그룹 조회 | API 응답 및 구조 | 추천 그룹 조회 정상 응답 검증 | 공통 전제 외 추가 조건 없음 | GET /api/chaos/recruit/v1/positions/recommended-group 요청 | 1. Status Code: 200<br>2. 응답 Header Content-Type: application/json (관찰 기준) | P1 | API-001 | SAMPLE-001, SAMPLE-002, SAMPLE-003 | RI-API-001 |  |
| TC-API-002 | 추천 그룹 조회 | API 응답 및 구조 | 추천 그룹 응답 최상위 구조·타입 검증 | 공통 전제 외 추가 조건 없음 | GET /api/chaos/recruit/v1/positions/recommended-group 요청 | 1. 최상위: Object (관찰 기준)<br>2. error_code 필드 존재, 값 null (관찰 기준)<br>3. message: String (관찰 기준)<br>4. data 필드 존재 (관찰 기준) | P1 | API-001 | SAMPLE-001, SAMPLE-002, SAMPLE-003 | RI-API-001 |  |
| TC-API-003 | 추천 그룹 조회 | 추천 그룹 데이터 정합성 | 추천 그룹 필드 구조·타입 검증 | 사용자가 지정한 로그인 테스트 계정 (신규 가입 계정 제외) | GET /api/chaos/recruit/v1/positions/recommended-group 요청 | 1. data: Object (관찰 기준)<br>2. data.id 필드 존재, String (관찰 기준)<br>3. data.title 필드 존재, String (관찰 기준)<br>4. data.description 필드 존재, String (관찰 기준) | P0 | API-001 | SAMPLE-001, SAMPLE-002, SAMPLE-003 | RI-API-002, RI-API-004 |  |
| TC-API-007 | 그룹별 추천 포지션 조회 | API 응답 및 구조 | 관찰 요청 조건(offset=0, limit=100) 정상 응답 검증 | 선행: API-001 응답의 data.id를 group_id로 확보 | 검증: GET /api/chaos/recruit/v1/positions/recommended-group/{group_id}/positions 요청 (offset=0, limit=100) | 1. Status Code: 200<br>2. 응답 Header Content-Type: application/json (관찰 기준) | P0 | API-001, API-002 | SAMPLE-004, SAMPLE-005, SAMPLE-006 | RI-API-005, RI-API-010 |  |
| TC-API-008 | 그룹별 추천 포지션 조회 | API 응답 및 구조 | 추천 포지션 응답 최상위 구조·타입 검증 | 선행: API-001 응답의 data.id를 group_id로 확보 | 검증: GET /api/chaos/recruit/v1/positions/recommended-group/{group_id}/positions 요청 (offset=0, limit=100) | 1. error_code 필드 존재, 값 null (관찰 기준)<br>2. message: String (관찰 기준)<br>3. data: Array (관찰 기준)<br>4. links: Object, links.prev 및 links.next 필드 존재 (관찰 기준)<br>5. links.total: Number (관찰 기준)<br>6. total: Number (관찰 기준) | P0 | API-001, API-002 | SAMPLE-004, SAMPLE-005, SAMPLE-006 | RI-API-005 |  |
| TC-API-009 | 그룹별 추천 포지션 조회 | API 응답 및 구조 | 추천 포지션 목록 요소 구조·타입 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 필요 데이터: data 요소 1건 이상 (정상 응답의 data가 빈 Array면 N/A) | 검증: GET /api/chaos/recruit/v1/positions/recommended-group/{group_id}/positions 요청 (offset=0, limit=100) | 1. data[] 각 요소: Object (관찰 기준)<br>2. data[]의 id, category_parent_id: Number (관찰 기준)<br>3. data[]의 status, position, employment_type: String (관찰 기준)<br>4. data[].is_bookmark: Boolean (관찰 기준)<br>5. data[].title_img: Object, origin 및 thumb: String (관찰 기준)<br>6. data[].address: Object, location 및 district: String (관찰 기준)<br>7. data[].reward: Object, formatted_total: String (관찰 기준)<br>8. data[].career: Object, annual_from 및 annual_to: Number (관찰 기준)<br>9. data[].company: Object, id: Number, name: String (관찰 기준)<br>10. data[].ai_score_id 필드 존재 (관찰 기준) | P0 | API-001, API-002 | SAMPLE-004, SAMPLE-005, SAMPLE-006 | RI-API-005 |  |
| TC-API-010 | 그룹별 추천 포지션 조회 | 공고 목록 유일성 | 동일 응답 내 공고 ID 중복 유일성 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 필요 데이터: data 요소 1건 이상 (정상 응답의 data가 빈 Array면 N/A) | 1. 검증: GET /api/chaos/recruit/v1/positions/recommended-group/{group_id}/positions 요청 (offset=0, limit=100)<br>2. 검증: 응답 data[].id 전체의 null 여부 및 중복 확인 | 1. 모든 data[].id: null이 아닌 Number (관찰 기준)<br>2. data[].id 중복 없음 | P0 | API-001, API-002 | SAMPLE-004, SAMPLE-005, SAMPLE-006 | RI-API-006 |  |
| TC-API-011 | 그룹별 추천 포지션 조회 | 조회 건수 및 페이지네이션 | 단일 페이지 목록 길이와 전체 건수 정합성 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 필요 데이터: links.next 값이 null인 단일 페이지 응답 (필드가 존재하고 값이 null이 아니면 N/A, data 길이·total·links.total·links.next 기록) | 1. 검증: GET /api/chaos/recruit/v1/positions/recommended-group/{group_id}/positions 요청 (offset=0, limit=100)<br>2. 검증: links.next 필드 존재 확인<br>3. 검증: data 배열 길이와 total 비교 | 1. links.next 필드 존재 (관찰 기준)<br>2. total: null이 아닌 Number이며 data 배열 길이와 일치 (관찰 기준) | P0 | API-001, API-002 | SAMPLE-004, SAMPLE-005, SAMPLE-006 | RI-API-007 |  |
| TC-API-012 | 그룹별 추천 포지션 조회 | 복수 데이터 타입 및 null 처리 | score 필드 허용 타입 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 필요 데이터: data 요소 1건 이상 (정상 응답의 data가 빈 Array면 N/A) | 검증: GET /api/chaos/recruit/v1/positions/recommended-group/{group_id}/positions 요청 (offset=0, limit=100) | 1. 모든 data[] 요소에 score 필드 존재 (관찰 기준)<br>2. 모든 data[].score: Object 또는 null (관찰 기준) | P0 | API-001, API-002 | SAMPLE-004, SAMPLE-005, SAMPLE-006 | RI-API-008 |  |
| TC-API-013 | 그룹별 추천 포지션 조회 | 복수 데이터 타입 및 null 처리 | score Object 하위 필드 구조·타입 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 필요 데이터: data[].score가 Object인 요소 1건 이상 (data가 빈 Array이거나 모든 score가 null이면 N/A) | 1. 검증: GET /api/chaos/recruit/v1/positions/recommended-group/{group_id}/positions 요청 (offset=0, limit=100)<br>2. 검증: data[] 각 요소의 score 필드 존재·타입 확인<br>3. 검증: score가 Object인 요소의 하위 필드 확인 | 1. 모든 data[] 요소에 score 필드 존재, Object 또는 null (관찰 기준)<br>2. Object인 score의 apply_score: Number (관찰 기준)<br>3. Object인 score의 pass_score: Number (관찰 기준)<br>4. Object인 score의 sorting_score: Number (관찰 기준)<br>5. Object인 score의 model_version: String (관찰 기준) | P0 | API-001, API-002 | SAMPLE-004, SAMPLE-005 | RI-API-008 |  |
| TC-API-014 | 그룹별 추천 포지션 조회 | 복수 데이터 타입 및 null 처리 | additional_apply_type 필드 허용 타입 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 필요 데이터: data 요소 1건 이상 (정상 응답의 data가 빈 Array면 N/A) | 검증: GET /api/chaos/recruit/v1/positions/recommended-group/{group_id}/positions 요청 (offset=0, limit=100) | 1. 모든 data[] 요소에 additional_apply_type 필드 존재 (관찰 기준)<br>2. 모든 data[].additional_apply_type: Array 또는 null (관찰 기준) | P0 | API-001, API-002 | SAMPLE-004, SAMPLE-005, SAMPLE-006 | RI-API-008 |  |
| TC-API-015 | 그룹별 추천 포지션 조회 | 복수 데이터 타입 및 null 처리 | additional_apply_type 배열 요소 타입 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 필요 데이터: data[].additional_apply_type이 요소를 가진 Array인 요소 1건 이상 (data가 빈 Array이거나 모든 값이 null 또는 빈 Array면 N/A) | 1. 검증: GET /api/chaos/recruit/v1/positions/recommended-group/{group_id}/positions 요청 (offset=0, limit=100)<br>2. 검증: data[] 각 요소의 additional_apply_type 필드 존재·타입 확인<br>3. 검증: data[].additional_apply_type 배열 요소 확인 | 1. 모든 data[] 요소에 additional_apply_type 필드 존재, Array 또는 null (관찰 기준)<br>2. additional_apply_type의 모든 요소: String (관찰 기준) | P0 | API-001, API-002 | SAMPLE-004, SAMPLE-005, SAMPLE-006 | RI-API-008 |  |
| TC-API-016 | 공고 상세 조회 | API 응답 및 구조 | 공고 상세 조회 정상 응답 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 응답 data[] 목록 순서상 첫 유효 id를 position_id로 확보 | 검증: GET /api/chaos/jobs/v5/{position_id}/details 요청 | 1. Status Code: 200<br>2. 응답 Header Content-Type: application/json (관찰 기준) | P0 | API-001, API-002, API-003 | SAMPLE-007, SAMPLE-008, SAMPLE-009 | RI-API-011 |  |
| TC-API-017 | 공고 상세 조회 | API 응답 및 구조 | 공고 상세 응답 최상위 구조·타입 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 응답 data[] 목록 순서상 첫 유효 id를 position_id로 확보 | 검증: GET /api/chaos/jobs/v5/{position_id}/details 요청 | 1. error_code 필드 존재, 값 null (관찰 기준)<br>2. message: String (관찰 기준)<br>3. data: Object (관찰 기준)<br>4. data.application 필드 존재 (관찰 기준)<br>5. data.job: Object (관찰 기준) | P0 | API-001, API-002, API-003 | SAMPLE-007, SAMPLE-008, SAMPLE-009 | RI-API-011 |  |
| TC-API-018 | 공고 상세 조회 | API 응답 및 구조 | data.job 직속 필드 구조·타입 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 응답 data[] 목록 순서상 첫 유효 id를 position_id로 확보 | 검증: GET /api/chaos/jobs/v5/{position_id}/details 요청 | 1. data.job의 id, annual_from, annual_to, apply_count: Number (관찰 기준)<br>2. data.job의 status, employment_type: String (관찰 기준)<br>3. data.job의 is_bookmark, is_company_follow, hidden, is_private, is_newbie, is_extension_enabled: Boolean (관찰 기준)<br>4. data.job의 detail, company, address, reward, wpoint_reward, category_tag: Object (관찰 기준)<br>5. data.job의 attraction_tags, skill_tags, title_images: Array (관찰 기준)<br>6. data.job의 due_time, name, wanted_pick, out_link, employment_note, visa_information 필드 존재 (관찰 기준) | P0 | API-001, API-002, API-003 | SAMPLE-007, SAMPLE-008, SAMPLE-009 | RI-API-011 |  |
| TC-API-019 | 공고 상세 조회 | API 응답 및 구조 | data.job.detail 구조·타입 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 응답 data[] 목록 순서상 첫 유효 id를 position_id로 확보 | 검증: GET /api/chaos/jobs/v5/{position_id}/details 요청 | 1. data.job.detail.id: Number (관찰 기준)<br>2. data.job.detail의 position, intro, main_tasks, requirements, preferred_points, benefits, hire_rounds: String (관찰 기준) | P0 | API-001, API-002, API-003 | SAMPLE-007, SAMPLE-008, SAMPLE-009 | RI-API-011 |  |
| TC-API-020 | 공고 상세 조회 | API 응답 및 구조 | data.job.company 구조·타입 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 응답 data[] 목록 순서상 첫 유효 id를 position_id로 확보 | 검증: GET /api/chaos/jobs/v5/{position_id}/details 요청 | 1. data.job.company의 id, position_count: Number (관찰 기준)<br>2. data.job.company의 name, country_code: String (관찰 기준)<br>3. data.job.company의 is_managed_company, has_transfer_consent: Boolean (관찰 기준)<br>4. data.job.company의 company_tags, highlight_tags: Array (관찰 기준)<br>5. data.job.company.logo_img: Object, origin 및 thumb: String (관찰 기준)<br>6. data.job.company.application_response_stats: Object (관찰 기준)<br>7. application_response_stats의 id, avg_rate, target_count, remain_count_to_next, company_id: Number (관찰 기준)<br>8. application_response_stats의 level, reply_type: String (관찰 기준)<br>9. data.job.company.industry_name 및 application_response_stats.avg_day 필드 존재 (관찰 기준) | P0 | API-001, API-002, API-003 | SAMPLE-007, SAMPLE-008, SAMPLE-009 | RI-API-011 |  |
| TC-API-021 | 공고 상세 조회 | API 응답 및 구조 | data.job.address 구조·타입 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 응답 data[] 목록 순서상 첫 유효 id를 position_id로 확보 | 검증: GET /api/chaos/jobs/v5/{position_id}/details 요청 | 1. data.job.address의 id, company_id: Number (관찰 기준)<br>2. data.job.address의 country, country_code, location, district, i18n_country, i18n_location, i18n_district, full_location: String (관찰 기준)<br>3. data.job.address.geo_location: Object, bounds 필드 존재 (관찰 기준)<br>4. geo_location의 location, viewport, n_location: Object (관찰 기준)<br>5. geo_location.location의 lat, lng 및 geo_location.n_location의 lat, lng: Number (관찰 기준)<br>6. geo_location.location_type 및 geo_location.n_location.road_address: String (관찰 기준)<br>7. geo_location.viewport의 northeast, southwest: Object, 각 lat, lng: Number (관찰 기준) | P0 | API-001, API-002, API-003 | SAMPLE-007, SAMPLE-008, SAMPLE-009 | RI-API-011 |  |
| TC-API-022 | 공고 상세 조회 | API 응답 및 구조 | data.job 보상 구조·타입 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 응답 data[] 목록 순서상 첫 유효 id를 position_id로 확보 | 검증: GET /api/chaos/jobs/v5/{position_id}/details 요청 | 1. data.job.reward의 id, wd_id, reward_recommender, reward_recommendee: Number (관찰 기준)<br>2. data.job.reward의 country, user_country, reward_recommender_unit, reward_recommendee_unit, formatted_total, formatted_recommender, formatted_recommendee: String (관찰 기준)<br>3. data.job.wpoint_reward의 wpoint_reward_recommender, wpoint_reward_recommendee: Number (관찰 기준) | P0 | API-001, API-002, API-003 | SAMPLE-007, SAMPLE-008, SAMPLE-009 | RI-API-011 |  |
| TC-API-023 | 공고 상세 조회 | 공고 ID 및 회사 ID 정합성 | 응답 내부 공고 ID 정합성 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 응답 data[] 목록 순서상 첫 유효 id를 position_id로 확보 | 1. 검증: GET /api/chaos/jobs/v5/{position_id}/details 요청<br>2. 검증: data.job.id와 data.job.reward.wd_id 비교 | 1. data.job.id, data.job.reward.wd_id: null이 아닌 Number (관찰 기준)<br>2. data.job.id와 data.job.reward.wd_id 일치 | P0 | API-001, API-002, API-003 | SAMPLE-007, SAMPLE-008, SAMPLE-009 | RI-API-012 |  |
| TC-API-024 | 공고 상세 조회 | 공고 ID 및 회사 ID 정합성 | 응답 내부 회사 ID 정합성 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 응답 data[] 목록 순서상 첫 유효 id를 position_id로 확보 | 1. 검증: GET /api/chaos/jobs/v5/{position_id}/details 요청<br>2. 검증: data.job.company.id, data.job.address.company_id, data.job.company.application_response_stats.company_id 비교 | 1. 세 회사 ID 필드: null이 아닌 Number (관찰 기준)<br>2. data.job.address.company_id가 data.job.company.id와 일치<br>3. data.job.company.application_response_stats.company_id가 data.job.company.id와 일치 | P0 | API-001, API-002, API-003 | SAMPLE-007, SAMPLE-008, SAMPLE-009 | RI-API-012 |  |
| TC-API-025 | 공고 상세 조회 | 복수 데이터 타입 및 null 처리 | additional_apply_type 필드 허용 타입 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 응답 data[] 목록 순서상 첫 유효 id를 position_id로 확보 | 검증: GET /api/chaos/jobs/v5/{position_id}/details 요청 | 1. data.job.additional_apply_type 필드 존재 (관찰 기준)<br>2. data.job.additional_apply_type: Array 또는 null (관찰 기준) | P1 | API-001, API-002, API-003 | SAMPLE-007, SAMPLE-008, SAMPLE-009 | RI-API-013 |  |
| TC-API-026 | 공고 상세 조회 | 복수 데이터 타입 및 null 처리 | additional_apply_type 배열 요소 타입 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 목록 순서상 additional_apply_type이 요소를 가진 Array인 첫 유효 공고의 id를 position_id로 확보 (후보가 없을 때 data가 빈 Array이거나 모든 값이 null 또는 빈 Array면 N/A, 필드 누락·타입 위반이 있으면 Blocked)<br>3. 필요 데이터: 상세 응답의 data.job.additional_apply_type이 요소를 가진 Array (null 또는 빈 Array면 N/A) | 1. 검증: GET /api/chaos/jobs/v5/{position_id}/details 요청<br>2. 검증: data.job.additional_apply_type 필드 존재·타입 확인<br>3. 검증: data.job.additional_apply_type 배열 요소 확인 | 1. data.job.additional_apply_type 필드 존재, Array 또는 null (관찰 기준)<br>2. additional_apply_type의 모든 요소: String (관찰 기준) | P1 | API-001, API-002, API-003 | SAMPLE-009 | RI-API-013 |  |
| TC-API-027 | 공고 상세 조회 | 복수 데이터 타입 및 null 처리 | preferred_languages 필드 허용 타입 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 응답 data[] 목록 순서상 첫 유효 id를 position_id로 확보 | 검증: GET /api/chaos/jobs/v5/{position_id}/details 요청 | 1. data.job.preferred_languages 필드 존재 (관찰 기준)<br>2. data.job.preferred_languages: Array 또는 null (관찰 기준) | P1 | API-001, API-002, API-003 | SAMPLE-007, SAMPLE-008, SAMPLE-009 | RI-API-013 |  |
| TC-API-028 | 공고 상세 조회 | 복수 데이터 타입 및 null 처리 | preferred_languages 배열 요소 타입 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 목록 순서상 유효 공고 ID를 중복 없이 최대 설정 건수(기본 5) 선정, 대상별 API-003 상세 응답 확보 (비교 TC와 공유)<br>3. 필요 데이터: preferred_languages가 요소를 가진 Array인 대상 1건 이상 (data가 빈 Array이거나 모든 대상의 값이 null 또는 빈 Array면 N/A) | 1. 검증: 대상별 data.job.preferred_languages 필드 존재·타입 확인<br>2. 검증: 요소를 가진 Array의 배열 요소 확인 | 1. 모든 대상에 data.job.preferred_languages 필드 존재, Array 또는 null (관찰 기준)<br>2. preferred_languages의 모든 요소: String (관찰 기준) | P1 | API-001, API-002, API-003 | SAMPLE-009 | RI-API-013 |  |
| TC-API-030 | API 연계·정합성 | 추천 그룹 ID 연계 | 추천 그룹 ID 연계 조회 유스케이스 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보 (확보 실패 시 Blocked)<br>2. 연계 확인: TC-API-007, TC-API-008과 동일 요청의 연계 흐름 대표 TC | 검증: 확보한 data.id를 변형 없이 group_id로 GET /api/chaos/recruit/v1/positions/recommended-group/{group_id}/positions 요청 (offset=0, limit=100) | 1. API-002 요청 경로의 group_id가 API-001 응답의 data.id와 일치<br>2. API-002 Status Code: 200<br>3. API-002 error_code: null (관찰 기준)<br>4. API-002 data: Array (관찰 기준) | P0 | API-001, API-002 | SAMPLE-002, SAMPLE-003, SAMPLE-004, SAMPLE-005 | RI-API-015 |  |
| TC-API-031 | API 연계·정합성 | 공고 ID 연계 및 정합성 | 목록·상세 공고 ID 연계 정합성 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 1회 응답에서 목록 순서대로 유효 공고 ID를 중복 없이 최대 설정 건수(기본 5) 선정, 대상별 API-003 상세 응답 확보 (비교 TC 공유)<br>3. 필요 데이터: 비교 대상 1건 이상 (data가 빈 Array면 N/A) | 검증: 대상별 상세 응답의 Status Code와 data.job.id 확인 | 1. API-003 Status Code: 200<br>2. data.job.id: null이 아닌 Number (관찰 기준)<br>3. data.job.id가 요청 position_id(API-002 data[].id)와 일치 | P0 | API-001, API-002, API-003 | SAMPLE-004, SAMPLE-005, SAMPLE-007, SAMPLE-009 | RI-API-016, RI-API-012 |  |
| TC-API-032 | API 연계·정합성 | 목록·상세 공통 데이터 정합성 | 목록·상세 회사 식별 정합성 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 1회 응답에서 목록 순서대로 유효 공고 ID를 중복 없이 최대 설정 건수(기본 5) 선정, 대상별 API-003 상세 응답 확보 (비교 TC 공유)<br>3. 필요 데이터: 비교 대상 1건 이상 (data가 빈 Array면 N/A) | 검증: 대상별 동일 공고의 목록 요소와 상세 응답의 회사 ID와 회사명 비교 | 1. data[].company.id, data.job.company.id: null이 아닌 Number이며 일치<br>2. data[].company.name, data.job.company.name: null이 아닌 String이며 일치 (관찰 기준) | P0 | API-001, API-002, API-003 | SAMPLE-004, SAMPLE-005, SAMPLE-007, SAMPLE-009 | RI-API-017 |  |
| TC-API-033 | API 연계·정합성 | 목록·상세 공통 데이터 정합성 | 목록·상세 근무지 정합성 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 1회 응답에서 목록 순서대로 유효 공고 ID를 중복 없이 최대 설정 건수(기본 5) 선정, 대상별 API-003 상세 응답 확보 (비교 TC 공유)<br>3. 필요 데이터: 비교 대상 1건 이상 (data가 빈 Array면 N/A) | 검증: 대상별 동일 공고의 목록 요소와 상세 응답의 근무지 비교 | 1. data[].address.location, data.job.address.location: null이 아닌 String이며 일치 (관찰 기준)<br>2. data[].address.district, data.job.address.district: null이 아닌 String이며 일치 (관찰 기준) | P0 | API-001, API-002, API-003 | SAMPLE-004, SAMPLE-005, SAMPLE-007, SAMPLE-009 | RI-API-017 |  |
| TC-API-034 | 그룹별 추천 포지션 조회 | 조회 건수 및 페이지네이션 | links.total과 total 정합성 검증 | 선행: API-001 응답의 data.id를 group_id로 확보 | 1. 검증: GET /api/chaos/recruit/v1/positions/recommended-group/{group_id}/positions 요청 (offset=0, limit=100)<br>2. 검증: links.total과 total 비교 | 1. total, links.total: null이 아닌 Number (관찰 기준)<br>2. links.total과 total 일치 (관찰 기준) | P0 | API-001, API-002 | SAMPLE-004, SAMPLE-005, SAMPLE-006 | RI-API-007 |  |
| TC-API-035 | 공고 상세 조회 | API 응답 및 구조 | data.job 직군 태그 구조·타입 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 응답 data[] 목록 순서상 첫 유효 id를 position_id로 확보 | 검증: GET /api/chaos/jobs/v5/{position_id}/details 요청 | 1. data.job.category_tag.parent_tag: Object, id: Number, text: String (관찰 기준)<br>2. data.job.category_tag.child_tags: Array (관찰 기준)<br>3. child_tags 모든 요소의 id: Number, text: String (관찰 기준, 빈 Array면 이 항목만 N/A 기록) | P0 | API-001, API-002, API-003 | SAMPLE-007, SAMPLE-008, SAMPLE-009 | RI-API-011 |  |
| TC-API-036 | 공고 상세 조회 | API 응답 및 구조 | data.job 매력 태그 요소 타입 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 응답 data[] 목록 순서상 첫 유효 id를 position_id로 확보<br>3. 필요 데이터: data.job.attraction_tags 요소 1건 이상 (빈 Array면 N/A) | 1. 검증: GET /api/chaos/jobs/v5/{position_id}/details 요청<br>2. 검증: data.job.attraction_tags 필드 존재·타입 확인<br>3. 검증: data.job.attraction_tags 배열 요소 확인 | 1. data.job.attraction_tags 필드 존재, Array (관찰 기준)<br>2. 모든 attraction_tags 요소의 tag_type_id, tag_category_id: Number, title, kind_title: String (관찰 기준) | P0 | API-001, API-002, API-003 | SAMPLE-007, SAMPLE-008, SAMPLE-009 | RI-API-011 |  |
| TC-API-037 | 공고 상세 조회 | API 응답 및 구조 | data.job 대표 이미지 요소 타입 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 응답 data[] 목록 순서상 첫 유효 id를 position_id로 확보<br>3. 필요 데이터: data.job.title_images 요소 1건 이상 (빈 Array면 N/A) | 1. 검증: GET /api/chaos/jobs/v5/{position_id}/details 요청<br>2. 검증: data.job.title_images 필드 존재·타입 확인<br>3. 검증: data.job.title_images 배열 요소 확인 | 1. data.job.title_images 필드 존재, Array (관찰 기준)<br>2. data.job.title_images의 모든 요소: String (관찰 기준) | P0 | API-001, API-002, API-003 | SAMPLE-007, SAMPLE-008, SAMPLE-009 | RI-API-011 |  |
| TC-API-038 | API 연계·정합성 | 목록·상세 공통 데이터 정합성 | 목록·상세 공고명 정합성 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 1회 응답에서 목록 순서대로 유효 공고 ID를 중복 없이 최대 설정 건수(기본 5) 선정, 대상별 API-003 상세 응답 확보 (비교 TC 공유)<br>3. 필요 데이터: 비교 대상 1건 이상 (data가 빈 Array면 N/A) | 검증: 대상별 동일 공고의 목록 요소와 상세 응답의 공고명 비교 | data[].position, data.job.detail.position: null이 아닌 String이며 일치 | P0 | API-001, API-002, API-003 | SAMPLE-004, SAMPLE-005, SAMPLE-007, SAMPLE-009 | RI-API-017 |  |
| TC-API-039 | API 연계·정합성 | 목록·상세 공통 데이터 정합성 | 목록·상세 경력 정합성 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 1회 응답에서 목록 순서대로 유효 공고 ID를 중복 없이 최대 설정 건수(기본 5) 선정, 대상별 API-003 상세 응답 확보 (비교 TC 공유)<br>3. 필요 데이터: 비교 대상 1건 이상 (data가 빈 Array면 N/A) | 검증: 대상별 동일 공고의 목록 요소와 상세 응답의 경력 비교 | 1. data[].career.annual_from, data.job.annual_from: null이 아닌 Number이며 일치<br>2. data[].career.annual_to, data.job.annual_to: null이 아닌 Number이며 일치 | P0 | API-001, API-002, API-003 | SAMPLE-004, SAMPLE-005, SAMPLE-007, SAMPLE-009 | RI-API-017 |  |
| TC-API-040 | API 연계·정합성 | 목록·상세 공통 데이터 정합성 | 목록·상세 고용 형태 정합성 검증 | 1. 선행: API-001 응답의 data.id를 group_id로 확보<br>2. 선행: API-002 1회 응답에서 목록 순서대로 유효 공고 ID를 중복 없이 최대 설정 건수(기본 5) 선정, 대상별 API-003 상세 응답 확보 (비교 TC 공유)<br>3. 필요 데이터: 비교 대상 1건 이상 (data가 빈 Array면 N/A) | 검증: 대상별 동일 공고의 목록 요소와 상세 응답의 고용 형태 비교 | data[].employment_type, data.job.employment_type: null이 아닌 String이며 일치 (관찰 기준) | P0 | API-001, API-002, API-003 | SAMPLE-004, SAMPLE-005, SAMPLE-007, SAMPLE-009 | RI-API-017 |  |

## 기법 적용 요약

| 검증 분류 | 적용 기법 | 관련 TC ID |
|---|---|---|
| 입력·응답 / 정상 동작 | 정상 동작 | TC-API-001, TC-API-007, TC-API-016 |
| 입력·응답 / 응답 구조 | 정상 동작 | TC-API-002, TC-API-003, TC-API-008, TC-API-009, TC-API-013, TC-API-017, TC-API-018, TC-API-019, TC-API-020, TC-API-021, TC-API-022, TC-API-035, TC-API-036, TC-API-037 |
| 입력·응답 / 복수 타입·Null | 동등 분할 | TC-API-012, TC-API-014, TC-API-015, TC-API-025, TC-API-026, TC-API-027, TC-API-028 |
| 입력·응답 / 유일성·무결성 | 정상 동작 | TC-API-010, TC-API-011, TC-API-023, TC-API-024, TC-API-034 |
| 조건·흐름 / 인증·계정 상태 | 정상 동작(확인된 조건 1건, 결정테이블 미적용) | TC-API-003 |
| 조건·흐름 / API 연계·정합성 | 유스케이스 | TC-API-030, TC-API-031, TC-API-032, TC-API-033, TC-API-038, TC-API-039, TC-API-040 |
| 상태전이 | 미적용(판정 기준이 있는 TC 없음) | 해당 없음 |
| 경계값 | 미적용(확정된 상한 없음) | 해당 없음 |
| 네거티브 | 미적용(오류 응답 근거 없음) | 해당 없음 |

## 리스크 커버리지 및 Priority 근거

| Risk ID | 리스크 아이템 | Likelihood | Impact | Risk Score | Priority | 관련 TC ID | 설계 커버리지 | 실행 커버리지 | 핵심 위험 미검증 | 예상 영향 | 미검증·보류 사유 / N/A 근거 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| RI-API-001 | API 응답 및 구조 (추천 그룹 조회) | 3 | 5 | 15 | P1 | TC-API-001, TC-API-002 | 부분 커버 | 미실행 | 일부 | 조회 실패 응답의 후속 처리 문제를 놓침 | 오류 응답 미수집으로 예외 검증 보류 |
| RI-API-002 | 추천 그룹 데이터 정합성 (추천 그룹 조회) | 4 | 4 | 16 | P0 | TC-API-003 | 부분 커버 | 미실행 | 일부 | 비정상 값의 그룹 정보가 후속 조회에 사용됨 | 값 유효성·필수 여부, 그룹 ID와 title·description 매핑 보류 |
| RI-API-003 | 개인화 데이터 및 그룹 변경 (추천 그룹 조회) | 4 | 4 | 16 | P0 | - | 보류 | 미실행 | 핵심 | 이전 그룹 데이터 사용, 후속 요청과의 불일치를 놓침 | 최신성 판정 기준 없음. TC-API-030은 연결하지 않음. TC-API-004는 관찰 항목, 005는 030에 통합 |
| RI-API-004 | 계정 및 조회 조건 (추천 그룹 조회) | 5 | 4 | 20 | P0 | TC-API-003 | 부분 커버 | 미실행 | 핵심 | 계정·조회 조건 처리 오류로 추천 기능 이용 불가를 놓침 | 지정 로그인 계정 단일 조건만 확인(계정별·조회 조건별 비교 없음). 미인증·신규 계정·Feature Flag 보류 |
| RI-API-005 | API 응답 및 구조 (그룹별 추천 포지션 조회) | 4 | 5 | 20 | P0 | TC-API-007, TC-API-008, TC-API-009 | 부분 커버 | 미실행 | 일부 | 오류·빈 목록 처리 문제를 놓침 | 오류·빈 응답, null 전용 타입(ai_score_id, links.prev·next) 보류 |
| RI-API-006 | 공고 목록 유일성 (그룹별 추천 포지션 조회) | 4 | 4 | 16 | P0 | TC-API-010 | 커버 | 미실행 | 없음 | - | 판정 범위는 동일 응답 내. 회사 ID 중복과 그룹 간 공고 중복은 실패 조건 제외 |
| RI-API-007 | 조회 건수 및 페이지네이션 (그룹별 추천 포지션 조회) | 5 | 4 | 20 | P0 | TC-API-011, TC-API-034 | 부분 커버 | 미실행 | 일부 | 페이지 간 공고 누락·중복, links.next 이상을 놓침 | 페이지네이션·상한 보류. links.next가 null이 아니면 TC-API-011은 N/A |
| RI-API-008 | 복수 데이터 타입 및 null 처리 (그룹별 추천 포지션 조회) | 4 | 4 | 16 | P0 | TC-API-012, TC-API-013, TC-API-014, TC-API-015 | 부분 커버 | 미실행 | 일부 | null 전용 필드의 타입 처리 문제를 놓침 | ai_score_id 타입(RI-API-005에서도 관리), null 허용 공식 정책 미확인 |
| RI-API-009 | 공고 상태 및 정렬 (그룹별 추천 포지션 조회) | 4 | 3 | 12 | P1 | - | 보류 | 미실행 | 핵심 | 상태·정렬 오류로 목록 구성·순서 이상을 놓침 | 전략: 정책 확인 전 확정적 Pass/Fail 검증 보류 |
| RI-API-010 | Request Parameter 처리 (그룹별 추천 포지션 조회) | 4 | 4 | 16 | P0 | TC-API-007 | 부분 커버 | 미실행 | 핵심 | 파라미터 처리 오류로 잘못된 조회 결과가 반환돼도 놓침 | 관찰된 정상 요청만 검증(대표 TC는 RI-API-005와 공유) |
| RI-API-011 | API 응답 및 구조 (공고 상세 조회) | 4 | 5 | 20 | P0 | TC-API-016, TC-API-017, TC-API-018, TC-API-019, TC-API-020, TC-API-021, TC-API-022, TC-API-035, TC-API-036, TC-API-037 | 부분 커버 | 미실행 | 일부 | 오류 응답, null 전용 필드의 처리 문제를 놓침 | 오류 응답, null 전용 타입, 빈 배열만 관찰된 요소 타입 보류 |
| RI-API-012 | 공고 ID 및 회사 ID 정합성 (공고 상세 조회) | 4 | 5 | 20 | P0 | TC-API-023, TC-API-024, TC-API-031 | 커버 | 미실행 | 없음 | - | detail.id는 대상 제외. 요청·응답 ID 검증(TC-API-031)은 API-002 목록에 의존 |
| RI-API-013 | 복수 데이터 타입 및 null 처리 (공고 상세 조회) | 4 | 3 | 12 | P1 | TC-API-025, TC-API-026, TC-API-027, TC-API-028 | 부분 커버 | 미실행 | 일부 | 그 밖의 null 필드가 값을 가질 때의 처리 문제를 놓침 | 상세의 null 전용 필드(RI-API-011에서도 관리) 타입 보류 |
| RI-API-014 | 진입 경로 및 요청 조건 (공고 상세 조회) | 3 | 3 | 9 | P1 | - | 보류 | 미실행 | 핵심 | 진입 경로·요청 조건별 상세 데이터 차이를 놓침 | 보장 정책 미확인, Referer 근거 상충. TC-API-029 보류 |
| RI-API-015 | 추천 그룹 ID 연계 (API 연계·정합성) | 4 | 5 | 20 | P0 | TC-API-030 | 부분 커버 | 미실행 | 핵심 | 다른 그룹의 목록이 반환돼도 놓침 | 응답에 그룹 ID 없음. TC-API-030의 group_id 일치는 요청 구성 확인이며 서버의 그룹 귀속은 미검증 |
| RI-API-016 | 공고 ID 연계 및 정합성 (API 연계·정합성) | 4 | 5 | 20 | P0 | TC-API-031 | 커버 | 미실행 | 없음 | - | 목록 순서 최대 설정 건수의 연계 검증 |
| RI-API-017 | 목록·상세 공통 데이터 정합성 (API 연계·정합성) | 5 | 5 | 25 | P0 | TC-API-032, TC-API-033, TC-API-038, TC-API-039, TC-API-040 | 부분 커버 | 미실행 | 일부 | 보상·지원 유형·상태·이미지 불일치를 놓침 | 보류 필드, 공통 필드 일치의 상시 보장 미확인 |

- 설계 커버리지: 커버 3 / 부분 커버 11 / 보류 3
- 실행 커버리지: 전체 미실행(실행 이력 없음)
- 핵심 위험 미검증: RI-API-003, RI-API-004, RI-API-009, RI-API-010, RI-API-014, RI-API-015

## 보류 항목

| Risk ID | 검증 항목 | 보류 사유 | 예상 영향 | 필요한 확인 |
|---|---|---|---|---|
| RI-API-001 | API-001 오류 응답 | 오류 응답 미수집, 정책 미확인 | 오류 조건에서 API-001이 반환하는 Status Code·Body를 확인하지 못함 | 오류 조건별 Status Code·Body 근거 |
| RI-API-002 | data.id·title·description의 빈 문자열·형식·필수 여부 | 필드 필수 여부 미확인 | 세 필드가 빈 문자열이거나 값의 형식이 달라도 존재하고 String이면 TC-API-003을 통과함 | 허용 값 기준 |
| RI-API-002 | 그룹 ID와 title·description의 매핑 | 공식 매핑 미확인(전략: 구조·타입 중심) | 그룹 ID와 title·description의 조합이 올바른지 판정하지 못함 | 공식 매핑 정책 |
| RI-API-003 | 그룹 변경 주기·선정 정책, 이전 그룹 데이터 사용 여부 | 정책 미확인, 응답만으로 최신성 판정 불가 | 이전 그룹 데이터 사용 여부와 그룹 변경·선정 결과의 적절성을 판정하는 TC가 없음 | 판정 기준 |
| RI-API-004 | 미인증·인증 만료 상태의 API 호출 | 인증 필수 조건 미확인. 승인된 계획에 따라 미인증 시도 TC 보류 | 미인증·인증 만료 상태에서의 API 응답을 확인하지 못함 | 승인된 인증 조건 |
| RI-API-004 | 신규 계정 직접 호출 시 data 반환 | 직접 호출 결과 미확인 | 신규 계정 직접 호출 시 data의 반환 여부와 형태를 확인하지 못함 | 신규 계정의 기대 결과 및 계정 확보 방법 |
| RI-API-004 | Feature Flag·초기 추천 데이터에 따른 조회 조건 | UI(초기 HTML·JavaScript) 호출 조건으로 API 정책과 구분 필요, UI는 제외 범위 | Feature Flag·초기 추천 데이터 조건에 따라 조회 결과가 달라지는지 확인하지 못함 | API 수준 검증 대상 여부 |
| RI-API-005 | API-002 오류 응답, data 빈 배열 응답 | 미수집 | 오류 응답을 확인하지 못함. data가 빈 Array이면 data 요소가 필요한 검증은 N/A이며 빈 목록 반환의 적절성을 판정하지 못함 | 기대 Status Code·Body |
| RI-API-005 | ai_score_id, links.prev, links.next의 타입 | 관찰값이 null뿐이라 허용 타입 판단 불가 | 세 필드는 존재 여부만 확인하며, null이 아닌 값의 타입이 적절한지 판정하지 못함 | 허용 타입 |
| RI-API-007 | limit 상한 경계값(상한 초과·상한·상한 미만) | 최대치 미확정. limit=100은 수집 요청의 관찰 값 | limit 상한 전후의 반환 개수와 초과 요청의 처리 결과를 판정하지 못함 | limit 상한과 초과 시 처리 |
| RI-API-007 | offset 변경에 따른 페이지 조회, 페이지 간 중복·누락, links.prev·next 값, 대상이 limit 초과일 때 total 의미 | 페이지네이션·전체 건수 정책 미확인 | 다른 offset에서의 중복·누락, links.prev·next 값, 대상이 limit을 넘을 때의 total을 판정하지 못함(next가 null이 아니면 TC-API-011은 N/A) | 정책 및 limit 초과 데이터 확보 방법 |
| RI-API-008 | ai_score_id 타입 | 관찰값이 null뿐 | ai_score_id가 null이 아닌 값일 때 그 타입이 적절한지 판정하지 못함(필드 존재만 확인) | 허용 타입 |
| RI-API-009 | 공고 status 허용 값 | 공식 상태 정책 미확인 | status가 어떤 문자열이든 타입 검증을 통과하며 값의 적절성을 판정하지 못함 | 상태 값 정책 |
| RI-API-009 | 목록 정렬 순서 | 공식 정렬 정책 미확인(ID 내림차순은 관찰) | 목록 반환 순서를 판정하는 TC가 없음 | 정렬 정책 |
| RI-API-010 | group_id·offset·limit·숫자 Key의 누락, 형식 오류, 범위 초과, 존재하지 않는 group_id | Parameter별 정책과 오류 응답 미확인 | 파라미터 누락·형식 오류·범위 초과, 존재하지 않는 group_id 요청의 처리 결과를 확인하지 못함 | 필수 여부와 오류 응답 기준 |
| RI-API-011 | API-003 오류 응답(존재하지 않는 position_id 등) | 미수집 | 오류 조건에서 API-003이 반환하는 Status Code·Body를 확인하지 못함 | 기대 Status Code·Body |
| RI-API-011 | data.application, data.job의 due_time·name·wanted_pick·out_link·employment_note·visa_information, company.industry_name, application_response_stats.avg_day, geo_location.bounds의 타입 | 관찰값이 null뿐 | 나열한 필드는 존재 여부만 확인하며, null이 아닌 값의 타입이 적절한지 판정하지 못함 | 허용 타입 |
| RI-API-011 | skill_tags, company_tags, highlight_tags의 요소 타입 | 관찰값이 빈 배열뿐 | 세 배열은 Array 타입만 확인하며, 요소가 있을 때의 구조·타입을 판정하지 못함 | 요소 구조 |
| RI-API-011 | annual_to=100의 의미 등 값 정책 | 미확인 | annual_to는 타입과 목록·상세 일치만 확인하며, 값의 의미와 유효 범위를 판정하지 못함 | 값 정책 |
| RI-API-013 | 상세 null 전용 필드의 타입·null 처리 | 관찰값이 null뿐 | 상세의 null 전용 필드가 값을 가질 때 복수 타입·null 처리 기준의 위반 여부를 판정하지 못함 | 허용 타입 |
| RI-API-014 | 진입 경로·Referer 조건별 응답 비교와 일치 판정(TC-API-029) | 보장 정책 미확인(전략: 관찰 결과 기록), 판정 기준 없음, Referer 근거 상충 | 진입 경로·Referer에 따라 상세 응답이 달라지는지 판정하는 TC가 없음 | 보장 여부, Referer 의미 |
| RI-API-014 | SAMPLE-009 수집 조건 (사용자 확인 대상) | 직접 진입 조건과 groupId 관찰이 상충 | SAMPLE-009의 진입 조건이 확정되지 않아 진입 경로 비교의 근거로 쓸 수 없음 | 원본 수집 조건 |
| RI-API-015 | API-002 반환 데이터가 요청 그룹에 속하는지 여부 | 응답에 그룹 ID 필드 없음 | 다른 그룹의 목록이 반환되어도 TC-API-030의 판정 항목을 충족하면 검출하지 못함 | 판정 가능한 비교 기준 |
| RI-API-017 | title_img.origin과 title_images 첫 요소 비교 | 매핑 정책 미확인 | 목록의 대표 이미지와 상세 이미지가 서로 달라도 검출하지 못함 | 매핑 정책 |
| RI-API-017 | status, is_bookmark 비교 | 상태 정책 미확인(status), 사용자 상태에 따라 변경 가능(is_bookmark) | 목록과 상세의 status·is_bookmark 불일치를 검출하지 못함 | 비교 대상 포함 여부 |
| RI-API-017 | 공통 필드 일치의 상시 보장 | 보장 여부 미확인 | 비교하지 않은 시점·공고의 일치 여부를 확인하지 못하며, 불일치가 시점 차이인지 결함인지 확정하지 못함 | 보장 여부(현재 불일치는 Fail, 결함 여부 별도 판단) |
| RI-API-017 | reward.formatted_total 비교 | 사용자 보류 | 목록과 상세의 보상 표시 문자열 불일치를 검출하지 못함 | 승인 여부 |
| RI-API-017 | additional_apply_type 비교 | 사용자 보류 | 목록과 상세의 지원 유형 값이 서로 달라도 각각 타입 검증을 통과하면 검출하지 못함 | 승인 여부 |
| RI-API-017 | category_parent_id와 category_tag.parent_tag.id 비교 | 이름·경로가 다르며 매핑 미확인 | 목록의 직군 ID와 상세의 상위 직군 ID 불일치를 검출하지 못함 | 매핑 정책 |

## 관찰 항목

| Risk ID | 관찰 내용 | 근거 Sample ID | 원 TC ID | 필요한 확인 |
|---|---|---|---|---|
| RI-API-003 | 반복 조회 시 data.id·title·description의 동일·변경 여부 | SAMPLE-001, SAMPLE-002, SAMPLE-003 | TC-API-004 | 반복 횟수, 판정 기준 |
| RI-API-014 | Referer 조건별 상세 응답의 차이 필드 | SAMPLE-007, SAMPLE-008 | TC-API-029 | Referer 의미, 보장 여부 |

## 변경 이력

| 날짜 | 변경 사유 | 상태 |
|---|---|---|
| 2026-11-26 | 최초 초안 작성 (RI-API-001 ~ RI-API-017) | 초안 |
| 2026-11-26 | TC 시트 조회 성공(기존 TC 없음)으로 TC-API-001 ~ 033 ID 확정, `API TC` 탭에 33건 검토용 반영 | 초안 |
| 2026-11-26 | R1(사용자 승인): 제외 TC-API-004(관찰 항목), 005(030에 통합, RI-API-003은 미연결), 006(003에 통합), 029(보류). 추가 TC-API-034~040. 27건 수정. 비교 필드 4개 승인. 제외 ID는 재사용 금지 | 초안 |
| 2026-11-26 | R2(사용자 승인): TC-API-011, 013, 015, 026, 028, 030, 036, 037 판정 기준 보완 | 초안 |
| 2026-11-26 | 사용자가 수정한 `API TC` 시트(36건) 역동기화, 공통 전제·기법 적용 요약·커버리지·보류 항목·관찰 항목 갱신. 상태전이 표 삭제(해당 TC 없음) | 초안 |
| 2026-11-26 | 보류 항목 29건의 예상 영향을 항목별 미검증 위험으로 보완(TC 표 변경 없음) | 초안 |
| 2026-11-26 | TC 36건 최종 승인(사용자). TC 설계에 대한 승인이며 공식 API 정책 확인이나 리스크 해소를 의미하지 않음. 보류 항목 29건, 핵심 위험 미검증, 미확인 사항 유지. 리스크 아이템 Reference ID(RI-API-016, 017)는 수정하지 않으며 추가 Sample ID(SAMPLE-005, 007)는 R1에서 승인한 TC 설계 근거로 관리. 자동화 대상 선정은 별도 진행 | 승인완료 |
| 2026-11-26 | 공통 판정 기준 수정 재승인(사용자): Fail·Blocked·N/A를 TC별 기대결과 기준으로 정리, 환경 문제 별도 처리, 독립 판정 TC 계속 검증. 개별 TC 36건 변경 없음 | 승인완료 |
| 2026-11-26 | 공통 판정 기준 수정 승인(사용자): 확인된 환경 문제는 Blocked, Result와 발생 원인 구분 기록, 판별 기준 확정 전 Status Code만으로 인증 만료 단정 금지. 개별 TC 36건 변경 없음 | 승인완료 |
