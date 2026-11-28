# Phase 7A 첫 Push 전 보안 점검

- 기준: `docs/automation/AUTOMATION_GUIDE.md` 14.1·16.4절, `CLAUDE.md` 보안 및 준수
- 1차 점검(P7A-T4): `code-review-agent`, 2026-11-28 12:04~12:10, 읽기 전용
- 대상: Push 대상 후보 135개 전체와 제외 파일 3개(Mock 리포트 2개, 로컬 설정의 구조). 점검 이후 생성·수정한 파일은
  P7A-T6의 최종 점검 대상
- 값(비밀값, 계정명, 경로, ID)은 기록하지 않고 위치·종류·건수만 기록
- 처리 결정은 **미결정**이며 P7A-U1(C-9)에서 사용자가 별도로 결정

## 1. Push 대상 후보

`.gitignore` 규칙을 직접 적용해 판단했으며 Git 명령은 사용하지 않았습니다. 실제 결과는 Push 전에 사용자가
`git status --ignored` 또는 `git add -n .`으로 확인해야 합니다.

| 구분 | 위치 | 건수 |
|---|---|---|
| 포함 | `.claude/agents/`, `.claude/skills/` (미사용 Agent·Skill 포함) | 7 |
| 포함 | `.env.example`, `.gitignore`, `.mcp.json`, `CLAUDE.md`, `SESSION_HANDOFF.md`, `requirements.txt` | 6 |
| 포함 | `automation/` 소스·테스트(점검 시점) | 82 |
| 포함 | `docs/api-samples/` JSON | 27 |
| 포함 | `docs/`의 문서 | 6 |
| 포함 | `scripts/sheets/`, `tests/` | 2 |
| 제외 | `.env`, `credentials/`, `.venv*/`, `logs/`, `shrimp_data/`, `automation/reports/`, 캐시, `.claude/settings.local.json`, `.DS_Store` | - |

심볼릭 링크 0건, 스테이징 0건, 원격 URL에 인증 정보 없음.

## 2. 검출 결과

| ID | 위치 | 종류·건수 | 심각도 | 처리 제안 | 결정 |
|---|---|---|---|---|---|
| S-01 | `.mcp.json`의 `args[0]`, `env.DATA_DIR` | 계정명이 포함된 로컬 홈 절대 경로 2건 | Major | Push에서 제외하고 예시 파일 제공, 또는 상대 경로·환경변수로 변경 | 미결정 |
| S-02 | 수집 `request_headers.json`의 `cookie` | 9건 모두 `[MASKED]` | 정보 | 유지 | - |
| S-03 | API-002 `response_body.json`의 `score`·`model_version` | 각 47건. 계정별 추천 점수일 가능성(추정, 미확인) | 판단 필요 | 유지, 마스킹, 샘플 제외 중 결정 | 미결정 |
| S-04 | 북마크·팔로우·지원·`user_country` 필드 | `is_bookmark` 170(모두 false), `is_company_follow` 3(false), `application` 3(null), `user_country` 3 | 판단 필요(낮음) | 공개 범위와 함께 결정 | 미결정 |
| S-05 | 수집 요청 Header | 지역·언어·Client 정보, 검색 조건이 있는 `referer` 1건 | 판단 필요(낮음) | 공개 범위와 함께 결정 | 미결정 |
| S-06 | 수집 요청 Parameter | `group_id`·`position_id`·숫자 Query Key 12건. 샘플 밖 Push 대상과 현재 리포트에는 0건 | 판단 필요(낮음) | 공개 범위와 함께 결정 | 미결정 |
| S-07 | `docs/api-samples/` 전체 | 이메일·전화번호·주민번호 형식·토큰 0건 | 없음 | - | - |
| S-08~S-12 | `automation/tests/mock/`, Agent 정의 | 비밀값·경로·이메일·IP·토큰 형식 | 없음(합성·오탐) | 유지 | - |
| S-13, S-14 | `docs/google-sheets-setup.md`, `.env.example` | 자리표시자, 빈 값 | 없음 | 유지 | - |
| S-15 | Push 대상 전체 | 계정명·홈 경로·호스트명·Git 이름·이메일·Spreadsheet ID·Webhook 실값·키: S-01 외 0건 | - | - | - |
| S-16 | `.gitignore` | `pytestdebug.log`, `automation/reports/` 밖의 HTML·JUnit 제외 규칙 없음(현재 해당 파일 0건) | Minor | 규칙 추가 | 미결정 |
| S-17 | `SESSION_HANDOFF.md`, `.claude/`, `docs/review/`, `scripts/`, `tests/` | 비밀값·경로 패턴 0건. 공개 포함 여부 | 판단 필요 | 공개 범위와 함께 결정 | 미결정 |

## 3. 2026-11-28 00:25 이전 리포트와 사본 (P6)

점검한 범위(`automation/reports/`, 프로젝트 내 리포트, 이 세션의 scratchpad, 같은 프로젝트의 다른 세션 임시
디렉터리)에서 **0건**입니다. `logs/`의 내용은 읽지 않았고 HTML·XML 파일은 없습니다.

현재 `automation/reports/mock/`의 2개(00:25 이후 생성)는 계정명·홈 경로·호스트명·Git 이름·이메일·수집 ID 0건입니다.
다른 이름의 홈 경로 형식(HTML 1,469, XML 8)과 이메일 형식(33, 1)은 합성 값 또는 오탐으로 추정합니다.

## 4. P1~P9, R1~R7 검토 상태와 후속 처리 조건

아래 "처리 결정" 열은 U1 결정 전 기록입니다. 2026-11-28 U1-8로 **P5·P7의 잔여 위험은 비공개 저장소와 현재 게이트
조건에서 수용**했으며 CI 활성화 전에 재검토합니다(8절). 나머지는 미결정입니다.

ID는 Guide 14.1절의 P1~P9와 R1~R7입니다(리뷰 승인 문구의 R1~R4와 다른 항목). **검토 상태의 기록이며 위험의
수용이나 해결이 아닙니다.** 상태: `점검함`은 P7A-T4에서 영향과 현재 상태를 확인한 것, `대상 아님(7A)`은 실제 API
단계에서 확인할 것입니다.

| ID | 영향(첫 Push / Mock CI / Artifact) | 검토 상태 | 현재 통제 | 후속 처리 조건(그 전에 수행) | 처리 결정 |
|---|---|---|---|---|---|
| P1 | - / 영향 / 영향 | 점검함 | Workflow 명령 고정, 구조 테스트가 `--noconftest`·`--confcutdir` 금지 | CI 활성화 전: 최종 점검 결과 확인 | 미결정 |
| P2 | - / 영향 / 영향 | 점검함 | 위와 같고 `-p no:` 금지 | CI 활성화 전: 최종 점검 결과 확인 | 미결정 |
| P3 | 낮음 / 영향 / 영향 | 점검함 | `--debug` 금지, `PYTEST_DEBUG` 미설정, 업로드 파일 2개 명시 | 첫 Push 전: `.gitignore`의 `pytestdebug.log` 제외 여부 결정 | 미결정 |
| P4 | - / 영향 / - | 점검함 | 없음(CI 로그는 치환 대상 아님) | CI 활성화 전: 로그 공개 범위 확인(C-9 연계) | 미결정 |
| P5 | 낮음 / 낮음 / 영향 | 점검함 | 업로드 게이트의 로컬 정보 재확인, 종료 코드 0·1 조건 | CI 활성화·업로드 전: 수용 여부 결정 | 미결정 |
| P6 | 해당 0건 / - / - | 점검함 | 리포트는 Git 제외, 게이트는 이번 실행 리포트만(T7) | 첫 Push·업로드·공유 전: 로컬 리포트 유지·삭제 결정, 새 사본 재확인 | 미결정 |
| P7 | 합성 값 / 낮음 / 영향 | 점검함 | 합성 값임을 확인 | 첫 Push·업로드 전: 수용 여부 결정 | 미결정 |
| P8 | - / - / - | 대상 아님(7A) | 실제 전송 차단 유지 | 실제 API 실행 전 | 미결정 |
| P9 | - / - / - | 대상 아님(7A). GitHub·Linux 미검증 포함 | 실제 전송 차단, CI 비활성 | 실제 API 실행 전, CI 최초 실행 시 | 미결정 |
| R1~R4 | - / 영향 / - | 점검함 | 직접 출력 우회·`--capture=sys` 사용 금지(규칙) | CI 활성화 전: 신규 코드 최종 점검 결과 확인 | 미결정 |
| R5, R6 | - / 영향 / - | 점검함 | 없음 | CI 활성화 전: 로그 공개 범위 확인 | 미결정 |
| R7 | 낮음 / 영향 / 영향 | 점검함 | `--debug` 금지 | 첫 Push 전: `.gitignore` 보완 여부 결정 | 미결정 |

CI 활성화 전 필수 검토에는 Guide 16.4절 CI-1(ref의 Workflow 변경)을 포함합니다.

## 5. 확인하지 못한 범위

- `.env`, `credentials/`, `logs/`, `shrimp_data/`, `.venv*`의 내용
- 자유 텍스트의 사람 이름, 계정 실제 이름·컴퓨터 표시 이름, 인코딩·압축 변형
- 추천 점수와 `user_country`의 개인화 여부
- 원격 저장소의 실제 공개 범위, 실제 Git 동작과의 차이
- 점검 이후 생성·수정 파일(`automation/reporting/`, `.github/` 등): T6 대상

## 6. 최종 점검(P7A-T6)

- `code-review-agent`, 2026-11-28 13:32~13:42, 읽기 전용. 점검 전후 원본 해시 불변(메인 세션 대조)
- Push 대상 후보 **154개**(1차 135 + 신규 19), 1차 이후 수정 8개. 신규·수정 27개와 전체 154개를 재스캔
- 정정: 1절의 `docs/api-samples/` JSON은 27이 아니라 **33**(API-001 9, 002 12, 003 12), `automation/`은 82가 아니라
  81. 총계 135는 같음

### 6.1 결과

| 항목 | 결과 |
|---|---|
| 신규·수정 27개 | 계정명·홈 경로·호스트명·이름·이메일·Spreadsheet URL·Webhook 실값·키: 0건. 해시·함수 이름·합성 값만 검출 |
| 문서 | 수집 데이터의 실제 값 0건 |
| 수집 값의 이전 | 샘플 밖 파일(테스트, 문서, `SESSION_HANDOFF.md`, TC 문서)과 현재 Mock 리포트에 0건 |
| 출력 우회·Workflow | 신규 코드의 직접 출력 우회 0건, 금지 옵션·`schedule`·Secrets 참조 0건, 발송 상수 비활성, 업로드 파일 2개 |
| S-01~S-17 | S-01(`.mcp.json` 2건)과 S-16(제외 규칙) 그대로. S-05에 숫자 ID를 경로에 포함한 Referer 5건, S-06에 API-001 `data.id` 3건, S-07에 메신저 언급 1건(회사 공고문, 낮음) 추가 |
| S-18(신규) | 전역 Git 설정의 작성자 이메일이 noreply 형식이 아님. 커밋마다 기록됨 |
| S-19(신규, Push 대상 아님) | 시스템 임시 디렉터리 `pytest-of-<계정>` 2곳의 00:25 이후 HTML·XML에 계정명(50·93개)·홈 경로·호스트명 포함 파일 |

### 6.2 로컬 리포트와 사본 (P6)

| 위치 | 00:25 이전 | 비고 |
|---|---|---|
| `automation/reports/mock/` | 0 | 13:30 생성 2개, 로컬 정보 0 |
| 이 세션 scratchpad | 0 | 검증용 HTML·XML 25개, 프로젝트 사본 7곳(수집 JSON 포함), `.mcp.json` 사본 6개 |
| 시스템 임시 `pytest-of-<계정>` | 0(테스트가 시각을 설정한 파일 가능성, 추정) | 1차 미점검. 점검 중 파일 수가 늘었다고 보고됨. 13:44에는 실행 중인 pytest와 최근 변경 파일 없음(원인 미확인) |

### 6.3 Mock CI의 런타임 의존 (비식별·제외의 영향, 코드 확인)

| 파일 | 읽는 테스트 |
|---|---|
| API-001 SAMPLE-001~003의 `response_body.json`·`response_headers.json` | `test_api001_judgement` |
| `docs/tc/api-tc.md`, `docs/automation/automation-scope.md` | `test_tc_catalog` |
| `.github/workflows/`(파일 1개), `requirements.txt`, `constraints-ci.txt` | `test_mock_ci_workflow` |

API-002·003 샘플, 모든 `request_*` 파일, `.mcp.json`, `SESSION_HANDOFF.md`에는 런타임 의존이 없습니다. 제외·비식별 후의
Mock 실행은 확인하지 않았습니다.

### 6.4 확인하지 못한 범위

`.env`·`credentials/`·`logs/` 등의 내용과 실제 값 대조, 자유 텍스트의 사람 이름, 점수·`user_country`의 개인화 여부,
원격 저장소의 공개 설정, 실제 Git 동작, GitHub의 fork·변수·Artifact 동작, `.mcp.json`의 변수 확장 지원, 수집
데이터 공개의 법적·약관 판단

## 7. U1(C-9) 결정 자료

**모두 미결정**입니다. 권장안은 제안이며 삭제·원본 변경·설정 변경은 승인 후 수행합니다. ⚠는 Git 이력에 한 번
올라가면 되돌리기 어려운 항목입니다.

| ID | 항목 | 선택지 | 권장안 | ⚠ |
|---|---|---|---|---|
| U1-1 | 공개 범위(R4 포함) | 비공개 / 공개 | 비공개 유지, Artifact는 읽기 권한자 열람 수용. 공개 전환은 이력 전체가 공개되므로 별도 점검·승인 | ⚠ |
| U1-2 | 수집 JSON | (가) 전체 포함 (나) Mock에 필요한 API-001 응답 6개만 포함 (다) 비식별 사본 별도 관리 | (나). 원본은 로컬에 그대로 두고 `.gitignore`로 제외. API-001 `data.id`(group_id 성격)의 포함 수용 여부를 함께 결정 | ⚠ |
| U1-3 | `.mcp.json` | (가) Git 제외와 예시 파일 (나) 변수·상대 경로(동작 미확인) (다) 그대로 | (가) | ⚠ |
| U1-4 | 커밋 작성자 이메일 | noreply 설정 / 현재 값 | 첫 커밋 전에 사용자가 noreply 이메일 설정 | ⚠ |
| U1-5 | `SESSION_HANDOFF.md`, `.claude/`, `docs/review/`, `scripts/`, `tests/` | 포함 / 제외 | `SESSION_HANDOFF.md` 제외(과거 시점 인계 문서), 나머지 포함 | ⚠ |
| U1-6 | `.gitignore` 보완(S-16, P3, R7) | 추가 / 유지 | `pytestdebug.log`와 `automation/reports/` 밖 HTML·JUnit 규칙 추가 | - |
| U1-7 | 로컬 리포트·사본(P6, S-19) | 삭제 / 유지 | scratchpad 사본과 `pytest-of-<계정>` 삭제, `automation/reports/mock/`은 유지 | - |
| U1-8 | P5·P7 | 수용 / 추가 조치 | 비공개와 현재 게이트 조건에서 수용. CI 활성화 전 재확인 | - |

**첫 Push 전 필수 조치**

1. U1-1~U1-5 결정과 승인된 파일 변경(`.gitignore`, 예시 파일)
2. U1-2에서 파일을 제외하면 **제외 상태의 사본으로 전체 Mock을 실행**해 성공 판정 확인
3. 변경 파일의 보안 재점검
4. 사용자가 `git status --ignored`와 `git add -n .`으로 실제 포함·제외 목록 확인(`.env`, `credentials/`, `logs/`,
   `shrimp_data/`, `automation/reports/`, `.claude/settings.local.json` 제외)

**CI 활성화 전**(첫 Push와 별개): CI-1, P1·P2·P4·R1~R6의 처리 결정, `MOCK_CI_ENABLED`는 승인 전까지 미설정

## 8. U1 사용자 결정 (2026-11-28)

7절의 "미결정"은 결정 전 기록입니다. 아래가 현재 결정입니다.

| ID | 결정 |
|---|---|
| U1-1 | 비공개 저장소 유지. 공개 전환은 별도 승인 |
| U1-2 | 수집 JSON 33개는 로컬 원본을 유지하고 **Git에서 제외**. Mock에 필요한 API-001 응답 6개는 별도 **합성 Fixture**로 만들고 실제 식별값은 가상 값으로 대체. 데이터 구조·타입·검증 조건 유지, 합성 데이터 명시 |
| U1-3 | `.mcp.json`은 Git 제외, 예시 파일 제공. 기존 Shrimp MCP 연결 유지 |
| U1-4 | noreply 이메일 사용. Git 설정은 **사용자가 직접 수행**(첫 커밋 전) |
| U1-5 | 권장안 승인(`SESSION_HANDOFF.md` 제외, `.claude/`·`docs/review/`·테스트 포함). 포함 파일의 민감정보 노출 재확인 |
| U1-6 | `.gitignore` 보완 권장안 승인 |
| U1-7 | 삭제 대상 경로와 이 프로젝트에서 만든 파일인지 확인해 보고. **삭제는 별도 승인 후** |
| U1-8 | 비공개 저장소와 현재 게이트 조건에서 P5·P7의 잔여 위험 수용. **CI 활성화 전 재검토** |

추가 조건: TC 기대결과·판정 기준·선정 범위·원본 Sample 불변, Git 포함·제외를 반영한 격리 사본의 전체 Mock, Fixture
변경의 검증 범위 독립 리뷰, 변경 파일과 최종 Push 후보의 보안 재점검, Shrimp·ROADMAP 상태 관리, 절차 편차 재발 방지.
실제 API 호출, Slack 발송, CI 활성화, Git 명령, Commit, Push는 승인하지 않음.

## 9. U1 처리 후 최종 재점검 (P7A-T12)

- `code-review-agent`, 2026-11-28 16:07 시작, 사용 한도로 중단, 16:51 재개, 16:53 종료. 읽기 전용, 삭제 없음
- 점검 전후 원본 해시 불변(메인 세션 대조 포함). 담당 Agent 모델의 사용 한도 중단이며 점검 범위 변경 없음

### 9.1 결과

| ID | 항목 | 결과 |
|---|---|---|
| T12-1, 2 | 계정명·홈 경로·호스트명·이름·이메일·원격 소유자, `.mcp.json`의 로컬 경로 | 후보에 0건 |
| T12-3~9 | Webhook·토큰·키·Spreadsheet ID·홈 경로·IP·이메일·URL 형식 | 실제 값 0건(합성·자리표시자·오탐) |
| T12-10 | 수집 JSON 33개의 값이 후보에 남았는지 | 식별자·제목·설명·회사명·주소·좌표·점수·Referer·Header 식별값 0건. 범용 값과 일반 단어만 일치 |
| T12-11 | 합성 Fixture와 원본 | 구조·타입 같음, 값이 같은 것은 `Content-Type` 표준 값. 문자열 길이는 같음 |
| T12-12 | 수집 데이터 런타임 의존 | 0건 |
| T12-13 | Git 작성자 이메일 | **아직 noreply 형식이 아님**(U1-4 미수행) |
| T12-14 | `.gitignore` 보완 | 반영, 후보에 해당 파일 0건 |

제외 27개 항목: `.env`, `credentials/`, `.venv/`, `.venv-py39-backup/`, `__pycache__/`, `.pytest_cache/`, `logs/`,
`shrimp_data/`, `automation/reports/`, `.claude/settings.local.json`, `.DS_Store`, `docs/api-samples/`(JSON 33),
`.mcp.json`, `SESSION_HANDOFF.md`, `.git/`. 이전 154개와의 차이: 추가 9(예시 파일, Fixture 7, 테스트 1), 제거 35(수집
JSON 33, `.mcp.json`, `SESSION_HANDOFF.md`).

### 9.2 삭제 후보 (U1-7, **삭제하지 않음**, 별도 승인 필요)

`<세션>`은 `/private/tmp/claude-501/-Users-<계정>-automation-wanted-api/ade85f6e-2aba-40fa-a765-53c60a265e66`입니다.
모든 후보는 모듈·경로·TC ID 또는 테스트 함수 이름으로 **이 프로젝트에서 만든 것**으로 확인했고 다른 프로젝트의
파일은 섞여 있지 않습니다.

| ID | 경로 | 내용 | 권장 |
|---|---|---|---|
| DEL-1 | `<세션>/scratchpad/` | 약 332 MB, 11,057개. 프로젝트 사본·가상환경·리포트, 수집 JSON 사본, `.mcp.json` 사본, 해시 기록. `.env`·`credentials/` 사본 0 | 삭제(메인 세션의 해시 대조가 끝난 뒤, 현재 완료) |
| DEL-2 | `/private/tmp/pytest-of-<계정>/` (`pytest-29`, `34`, `35`, `36`, `pytest-current`) | 약 67 MB. `pytest-36`에 계정명이 든 파일 1,062개. 수집 데이터 0 | 삭제(우선) |
| DEL-3 | `$TMPDIR/pytest-of-<계정>/` (`pytest-108`~`110`, `pytest-current`) | 합계 약 1.4 MB, 계정명 0. pytest가 최근 3개만 남김 | 삭제 |
| DEL-4 | 같은 프로젝트의 다른 세션 `ba50e177-6588-42c4-be26-0581704fe629/` | 빈 디렉터리 | 선택(우선순위 낮음) |
| 제외 | `<세션>/images/`, `started/`, `tasks/` | Claude Code가 관리. 세션 중 삭제하면 도구에 영향 가능 | 삭제하지 않음 |
| 유지 | `automation/reports/mock/` | 최신 Mock 리포트, 계정 정보 0, Git 제외 | 유지 |

### 9.3 첫 Push 전 남은 조치

| 구분 | 항목 | 상태 |
|---|---|---|
| 사용자 | 첫 커밋 전 noreply 이메일 설정(U1-4) | 미수행 |
| 사용자 | `git status --ignored`, `git add -n .`으로 9.4절 128개와 제외 목록 대조 | 미검증 |
| 완료 | 제외 상태 사본의 전체 Mock | P7A-T10에서 4213건 통과. 이후 변경은 Fixture README 설명과 문서뿐(관련 135건 재실행 통과) |
| 완료 | 9.2절 삭제 | 2026-11-28 조건부 승인 후 DEL-1~3 삭제, DEL-4 유지(10절) |

### 9.4 최종 포함 파일 (128개)

10절의 완료 승인 이후에도 포함·제외 대상은 같습니다.


- `.claude/agents/dev/automation-developer-agent.md`
- `.claude/agents/dev/code-review-agent.md`
- `.claude/agents/dev/roadmap-agent.md`
- `.claude/agents/doc/api-spec-generator.md`
- `.claude/agents/doc/tc-agent.md`
- `.claude/skills/api-spec-writing/SKILL.md`
- `.claude/skills/tc-writing/SKILL.md`
- `.env.example`
- `.github/workflows/mock-ci.yml`
- `.gitignore`
- `.mcp.json.example`
- `CLAUDE.md`
- `automation/clients/__init__.py`
- `automation/clients/base_client.py`
- `automation/clients/job_detail_client.py`
- `automation/clients/numeric_query_key.py`
- `automation/clients/recommended_group_client.py`
- `automation/clients/recommended_group_positions_client.py`
- `automation/config/__init__.py`
- `automation/config/settings.py`
- `automation/config/tc_catalog.py`
- `automation/conftest.py`
- `automation/network_guard.py`
- `automation/pytest.ini`
- `automation/reporting/__init__.py`
- `automation/reporting/report_gate.py`
- `automation/reporting/required_mock_tests.json`
- `automation/reporting/required_tests.py`
- `automation/reporting/result_summary.py`
- `automation/reporting/run_marker.py`
- `automation/reporting/slack_message.py`
- `automation/reporting/slack_sender.py`
- `automation/support/__init__.py`
- `automation/support/logging_setup.py`
- `automation/support/masking.py`
- `automation/support/report_masking.py`
- `automation/support/report_privacy.py`
- `automation/support/response_preconditions.py`
- `automation/support/response_store.py`
- `automation/support/result_recorder.py`
- `automation/support/secret_registry.py`
- `automation/support/target_aggregation.py`
- `automation/support/target_selection.py`
- `automation/tests/api/conftest.py`
- `automation/tests/api/test_api_linkage.py`
- `automation/tests/api/test_job_detail_fields.py`
- `automation/tests/api/test_job_detail_structure.py`
- `automation/tests/api/test_job_detail_targets.py`
- `automation/tests/api/test_list_detail_consistency.py`
- `automation/tests/api/test_recommended_group.py`
- `automation/tests/api/test_recommended_group_positions.py`
- `automation/tests/mock/conftest.py`
- `automation/tests/mock/fixtures/README.md`
- `automation/tests/mock/fixtures/api001/SAMPLE-001/response_body.json`
- `automation/tests/mock/fixtures/api001/SAMPLE-001/response_headers.json`
- `automation/tests/mock/fixtures/api001/SAMPLE-002/response_body.json`
- `automation/tests/mock/fixtures/api001/SAMPLE-002/response_headers.json`
- `automation/tests/mock/fixtures/api001/SAMPLE-003/response_body.json`
- `automation/tests/mock/fixtures/api001/SAMPLE-003/response_headers.json`
- `automation/tests/mock/test_api001_client.py`
- `automation/tests/mock/test_api001_fixtures.py`
- `automation/tests/mock/test_api001_judgement.py`
- `automation/tests/mock/test_api002_client.py`
- `automation/tests/mock/test_api002_judgement.py`
- `automation/tests/mock/test_api003_client.py`
- `automation/tests/mock/test_api003_fields_judgement.py`
- `automation/tests/mock/test_api003_fixtures.py`
- `automation/tests/mock/test_api003_structure_judgement.py`
- `automation/tests/mock/test_api003_targets_judgement.py`
- `automation/tests/mock/test_api_linkage_judgement.py`
- `automation/tests/mock/test_base_client.py`
- `automation/tests/mock/test_call_limit.py`
- `automation/tests/mock/test_consistency_validator.py`
- `automation/tests/mock/test_content_type_validator.py`
- `automation/tests/mock/test_count_validator.py`
- `automation/tests/mock/test_declared_not_judged.py`
- `automation/tests/mock/test_execution_refusal.py`
- `automation/tests/mock/test_guard_absence.py`
- `automation/tests/mock/test_identifier_path_exposure.py`
- `automation/tests/mock/test_isolation_rules.py`
- `automation/tests/mock/test_judgement.py`
- `automation/tests/mock/test_list_detail_judgement.py`
- `automation/tests/mock/test_live_option.py`
- `automation/tests/mock/test_logging_connection.py`
- `automation/tests/mock/test_logging_setup.py`
- `automation/tests/mock/test_masking.py`
- `automation/tests/mock/test_mock_ci_workflow.py`
- `automation/tests/mock/test_network_guard.py`
- `automation/tests/mock/test_non_finite_numbers.py`
- `automation/tests/mock/test_phase2_integration.py`
- `automation/tests/mock/test_phase3_integration.py`
- `automation/tests/mock/test_phase4_integration.py`
- `automation/tests/mock/test_report_gate.py`
- `automation/tests/mock/test_report_masking.py`
- `automation/tests/mock/test_report_privacy.py`
- `automation/tests/mock/test_required_tests.py`
- `automation/tests/mock/test_response_store.py`
- `automation/tests/mock/test_result_recorder.py`
- `automation/tests/mock/test_result_summary.py`
- `automation/tests/mock/test_run_marker.py`
- `automation/tests/mock/test_run_settings.py`
- `automation/tests/mock/test_secret_registry.py`
- `automation/tests/mock/test_slack_message.py`
- `automation/tests/mock/test_slack_sender.py`
- `automation/tests/mock/test_target_aggregation.py`
- `automation/tests/mock/test_target_restriction.py`
- `automation/tests/mock/test_target_selection.py`
- `automation/tests/mock/test_tc_catalog.py`
- `automation/tests/mock/test_type_validator.py`
- `automation/tests/mock/test_uniqueness_validator.py`
- `automation/validators/__init__.py`
- `automation/validators/consistency_validator.py`
- `automation/validators/content_type_validator.py`
- `automation/validators/count_validator.py`
- `automation/validators/type_validator.py`
- `automation/validators/uniqueness_validator.py`
- `constraints-ci.txt`
- `docs/automation/AUTOMATION_GUIDE.md`
- `docs/automation/automation-scope.md`
- `docs/google-sheets-setup.md`
- `docs/review/phase5-code-review.md`
- `docs/review/phase7a-code-review.md`
- `docs/review/phase7a-security-review.md`
- `docs/roadmap/ROADMAP.md`
- `docs/tc/api-tc.md`
- `requirements.txt`
- `scripts/sheets/sheets_cli.py`
- `tests/test_sheets_cli.py`

## 10. 완료 승인과 임시 자료 정리 (2026-11-28)

### 10.1 사용자 결정

| 항목 | 결정 |
|---|---|
| Phase 7A | T0~T12 완료 범위로 완료 승인 |
| R4(CR-P7A-04) | 비공개 저장소의 읽기 권한자가 Artifact를 열람하는 조건으로 수용. 공개 전환 시 재검토 |
| DEL-1~DEL-4 | 조건부 삭제 승인: 직전에 이 프로젝트의 임시 자료이며 사용 중이 아닌지 확인. 확인할 수 없으면 삭제하지 않고 보고 |
| U1-4, 실제 Git 포함·제외 확인 | 사용자가 직접 수행. **첫 Push 전 필수 조건**(미수행) |
| 잔여 위험, CI 활성화 전 검토 | 유지 |

### 10.2 삭제 직전 확인 (메인 세션)

- 실행 중인 pytest·Python 프로세스 0, 대상 경로를 연 파일 핸들 0(`lsof`). `pytest-29`의 `.lock`에 기록된 프로세스는
  실행 중이 아님
- DEL-2·3의 모든 최상위 항목이 이 프로젝트의 테스트 함수 이름과 일치. 생성 시각은 모두 이 세션 시작 이후이고
  소유자는 현재 사용자. 프로젝트 밖 홈 경로 형식 1건은 `test_report_privacy`의 합성 문자열
- DEL-1은 이 세션의 임시 디렉터리. 바깥을 가리키는 링크는 가상환경의 Python 실행 파일 6개(링크만 삭제 대상)
- 프로젝트의 심볼릭 링크·환경 설정이 삭제 대상을 참조하는 항목 0

### 10.3 결과

| ID | 처리 |
|---|---|
| DEL-1 | `scratchpad/`의 내용 삭제(약 332 MB). Claude Code가 만든 디렉터리 자체는 유지 |
| DEL-2 | 삭제(약 83 MB, 삭제 직전 `du` 측정값) |
| DEL-3 | 삭제(약 2.1 MB, 삭제 직전 `du` 측정값) |
| DEL-4 | **삭제하지 않음**. Claude Code가 관리하는 세션 디렉터리(파일 없음, 빈 하위 디렉터리 1개)이며 생성 시각이 현재 CLI 프로세스 시작과 같아 사용 중이 아니라고 확인할 수 없음 |

- 삭제 전후 해시 동일: 코드·테스트·설정 112개, 원본 Sample JSON 33개, 최신 Mock 리포트 2개, TC·선정 문서 2개
- `images/`, `started/`, `tasks/`는 유지
- 삭제한 DEL-1에는 검토 사본, 해시 기록, 검증 로그가 있었습니다. 이 문서들이 인용한 해시 대조의 원자료는 더 남아
  있지 않습니다.
- 실행 코드·테스트 변경 없음, 전체 Mock 재실행 없음
