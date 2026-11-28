---
문서유형: Automation Development Roadmap
상태: 승인완료
관련 Automation Guide: docs/automation/AUTOMATION_GUIDE.md
관련 자동화 대상 선정: docs/automation/automation-scope.md
관련 TC 문서: docs/tc/api-tc.md
최초 작성일: 2026-11-26
최근 변경일: 2026-11-28
승인일: 2026-11-26
---

# ROADMAP - 원티드(Wanted) API 자동화 개발 Roadmap

> 이 문서는 사용자가 승인했다(2026-11-26). 이 문서의 승인은 Task 분해안, 코드 구현, 실제 API 호출, CI
> 활성화의 승인이 아니다. "초안 제안"으로 표시했던 담당자, 완료 기준, 실행 범위 구성은 이 승인으로 확정하되
> 실행 승인을 뜻하지 않는다.
> "Guide"는 `docs/automation/AUTOMATION_GUIDE.md`, "선정 문서"는 `docs/automation/automation-scope.md`,
> "TC 문서"는 `docs/tc/api-tc.md`를 가리킨다. `[미확정]`, `[제안]`으로 표시한 내용은 확정된 기준이 아니다.

## 1. 개요 및 범위

- 목적: 승인된 자동화 대상 TC를 API 호출·데이터 의존 순서에 따라 구현하고 검증하기 위한 Phase 단위 계획
- 구현 대상 정의: 선정 문서 `승인완료` AND TC 문서 `승인완료` AND 선정 문서의 구현 범위에 포함된 TC
- 대상 API: API-001(추천 그룹 조회), API-002(그룹별 추천 포지션 조회), API-003(공고 상세 조회)
- 구현 대상 TC: **36건** (선정 22 / 조건부 14 / 제외 0, P0 30 / P1 6)

| 범위 | 내용 | 근거 | 승인 상태 |
|---|---|---|---|
| 구현 범위 | TC 36건 전체(조건부 14건 포함) | 선정 문서 1·2·5절 | 범위 확정(2026-11-26). 코드 생성은 Phase 3까지 분해안 승인 후, Phase 4~5는 연속 진행(2026-11-27 승인)으로 진행했고 2026-11-28 이후 작업은 `plan_task` → 계획 승인 → `execute_task`(Guide 0.4절). Phase 0~4 완료 승인 2026-11-27, Phase 5 완료 승인 2026-11-28, 대상 36/36건 구현 |
| 실제 API 검증 범위 | 후보는 구현 대상 36건. 실행 범위·조건은 미정 | Guide 0.2절, 선정 문서 2·7절 | 미승인(실행 승인 단계 2). 실제 API 실행 차단 유지 |
| CI 실행 범위: Mock 기반 | Push·Pull Request의 Mock 기반 코드 검증 | Guide 16.1·16.4절 | 구축 완료(Phase 7A, 2026-11-28 완료 승인, 로컬 Mock 검증). CI는 활성화하지 않았으며 GitHub·Linux 실행은 미검증. 선행인 실행 승인 단계 1은 2026-11-28 Mock 기반으로만 승인 |
| CI 실행 범위: 실제 API 정기 실행 | 편입 방향 기본 22 / 핵심 7 / 검토 7 | 선정 문서 2·6절, Guide 16.1절 | 미승인(단계 4). CI 활성화 차단 유지. 편입 방향은 실행 승인이 아님 |

- Out of Scope
  - TC 문서의 보류 항목 29건(구현 대상 아님. 정책·근거 미확인)
  - 관찰 항목(RI-API-003, RI-API-014), 제외·통합·보류된 TC ID(TC-API-004, 005, 006, 029. 재사용 금지)
  - TC가 연결되지 않은 리스크 RI-API-003, RI-API-009, RI-API-014의 검증
  - API 명세서, PRD, UI 검증, 데이터 변경 요청, 접근 제한·인증 우회
  - Shrimp Task 세부 분해, 실제 코드 구현(이 문서의 범위 밖)
- 구현 대상 36건의 완료는 리스크 해소를 뜻하지 않는다. 선정 문서 8·9절의 미검증 범위는 그대로 남는다.

## 2. 입력 문서 스냅샷

| 문서 | 상태 | 최근 변경일 / 조회일 | 비고 |
|---|---|---|---|
| `CLAUDE.md` | - | 변경 이력 2026-11-26 / 조회 2026-11-26 | 디스크의 현재 파일 기준 |
| `AUTOMATION_GUIDE.md` | 승인완료 | 2026-11-26 / 2026-11-26 | 기술 기준 |
| `automation-scope.md` | 승인완료 | 2026-11-26 / 2026-11-26 | TC 스프레드시트 `자동화 대상 선정` 탭 조회 성공. 헤더와 36행을 육안 대조해 차이를 발견하지 못함 |
| `api-tc.md` | 승인완료 | 2026-11-26 / 2026-11-26 | 선정 문서 36개 ID의 존재, API ID·Risk ID·Priority 일치 확인. 개별 TC 변경 이력 없음(공통 판정 기준 수정은 재승인 기록 있음) |
| API 목록 / API Samples | - | 조회 2026-11-26 | 조회 출력 SHA-256 2건 모두 TC 문서의 승인 기록과 일치 |
| 참조 JSON (SAMPLE-001~009) | - | 조회 2026-11-26 | Sample별 해시 9건 모두 일치. 심볼릭 링크 여부를 확인하지 못해 JSON 내용은 열람하지 않음(8절) |

- QA 준비문서 4종의 해시는 이번 작성에서 대조하지 않았다(Roadmap의 수집 데이터 확인 대상이 아님).
- 두 승인 문서는 승인일과 최근 변경일이 같은 날짜여서, 날짜만으로는 선후를 판별할 수 없다. 내용 대조에서
  확인한 차이는 8절에 기록한다.

## 3. 기술 스택 및 아키텍처 (Reference)

Guide 1~4절의 요약이며 상세 규칙은 원본을 따른다.

- 언어/도구: Python 3.12(C-10 결정), Requests, pytest, pytest-html, JUnit XML, python-dotenv,
  GitHub Actions, Slack Webhook. 목록 외 라이브러리는 `[제안]` 후 승인
- 아키텍처: Test Layer(최종 Assertion·QA Result) → Validation Layer(비교 결과 반환) / API Client Layer(API별
  요청 구성) → Base API Client(공통 HTTP·Timeout·실제 호출 차단). 보조 `support/`(응답 저장소, Result 기록기,
  마스킹). Client Layer와 Validation Layer는 서로 참조하지 않음
- 코딩 기준: 들여쓰기 2칸, camelCase / PascalCase, 파일명 snake_case, 한국어 주석(Guide 17·18절)
- Import: `automation/pytest.ini` 기준, `automation.` prefix 없이 import(Guide 3.3절)
- 디렉터리 구조(현재): `automation/`에 Phase 0 공통 기반, Phase 1(API-001), Phase 2(API-002 Client, 공통 선행
  판정, 건수·중복 검증, TC-API-007~015·034), Phase 3(API-003 Client, 상세 검증, 비교 대상 선정·집계,
  TC-API-016~028·035~037), Phase 4(연계·정합성, TC-API-030~033·038~040)가 구현되어 대상 36건이 모두 구현됨. Phase 5에서
  호출 상한·간격·재시도 상한의 적용 코드(자동 재시도 미구현, 운영값 미확정), 외부 통신 차단 장치 모듈, 리포트의 로컬 계정 정보
  치환을 반영함(Mock 검증). Phase 7A에서 `automation/reporting/`과 `.github/workflows/mock-ci.yml`을 반영함(Mock 검증,
  2026-11-28 Phase 7A 완료 승인, GitHub에서 실행한 적 없음). Git 저장소는 비공개 원격에 연결됨(첫 Push 없음. 아래 Repository 현황)
- 디렉터리 구조(목표): `automation/{clients, validators, support, config, tests/api, tests/mock, reports}`,
  `automation/conftest.py`, `automation/pytest.ini`, `.github/workflows/`(Guide 3.2절)

### Repository 현황 (2026-11-27 확인, Phase 5·7A 반영 2026-11-28)

| 구분 | 항목 | 확인 내용 | 반영 Phase |
|---|---|---|---|
| 이미 존재(유지) | `scripts/sheets/sheets_cli.py`, `tests/test_sheets_cli.py` | 자동화 코드와 목적이 달라 혼용하지 않음 | - |
| 이미 존재(유지) | `.mcp.json`, `shrimp_data/tasks.json` | Shrimp 등록, Phase 0~5·7A Task 등록(상태는 Shrimp에서 관리). `.mcp.json`은 로컬 유지·Git 제외(C-9 결정, 2026-11-28) | 0, 7A |
| 반영 완료 | `.mcp.json.example` | `.mcp.json`의 예시 파일(자리표시 경로) | 7A |
| 반영 완료 | `requirements.txt` | `gspread`, `google-auth`, `requests`, `pytest`, `pytest-html`, `python-dotenv`, `pluggy`, `urllib3>=2,<3`(Phase 5), `PyYAML`(Phase 7A) | 0, 5, 7A |
| 반영 완료 | `.gitignore` | `.venv*/`, `shrimp_data/`, `automation/reports/`, `.claude/settings.local.json`, `.DS_Store` 규칙 추가. 주요 경로의 실제 제외 동작 확인(2026-11-27). 2026-11-28 추가: `docs/api-samples/`, `.mcp.json`, `SESSION_HANDOFF.md`, `pytestdebug.log`, `*.html`, `*junit*.xml`(추가분의 실제 Git 동작은 미확인) | 0, 7A |
| 이미 존재(유지) | `docs/api-samples/` 수집 원본 JSON | 읽기 전용, 로컬 보관·Git 제외(U1-2, 2026-11-28). Mock 검증은 원본에 의존하지 않음(Guide 11.3절) | 7A |
| 반영 완료 | `automation/tests/mock/fixtures/` | API-001 응답의 합성 Fixture 6개와 README(2026-11-28) | 7A |
| 반영 완료 | `.env.example` | `API_`·`RISK_`·`TC_SPREADSHEET_ID` 이름 추가(값 없음), `SPREADSHEET_ID`는 선택 항목 | 0 |
| 반영 완료 | `.venv` | Python 3.12.16. 이전 3.9.6 환경은 `.venv-py39-backup`에 보존 | 0 |
| 공통 기반 완료 | `automation/` | pytest 설정, 실행 설정(값 미지정), `--live`와 외부 전송 차단, 마스킹·로깅(실행 연결), Base API Client(대상 제한·리다이렉트 차단), 공통 구조·타입 검증, 응답 저장소, Result 기록기·리포트, Mock 통합 검증(2026-11-27, 936건 통과). Phase 0 완료 승인(2026-11-27). Phase 1: API-001 Client, TC-API-001~003, Content-Type 검증, TC 카탈로그(Mock 1102건 통과). Phase 2: API-002 Client, 공통 선행 판정, 건수·중복 검증, TC-API-007~015·034(Phase 2 완료 승인 2026-11-27, 검증 결과는 4절). Phase 3: API-003 Client, 상세 구조·타입·ID 정합성 검증, 비교 대상 선정·집계, TC-API-016~028·035~037(Phase 3 완료 승인 2026-11-27, 누적 29/36건). Phase 4: 연계·정합성 비교 검증, TC-API-030~033·038~040(Phase 4 완료 승인 2026-11-27, 대상 36/36건). Phase 5: 호출 제한, 외부 통신 차단 장치 모듈(`network_guard.py`), ID 노출 보완, 실행 거부 조건(`--pastebin` 포함), 리포트의 로컬 계정 정보 치환(`support/report_privacy.py`), 전체 Mock 검증·코드 리뷰(Phase 5 완료 승인 2026-11-28) | 0~5 |
| 반영 완료 | Git 저장소 | 초기화됨(`master`, 커밋 없음) | 0(사용자) |
| 반영 완료 | GitHub 연동 | 비공개 원격 저장소 연결(2026-11-27 확인). 2026-11-28 기준 첫 Push 없음 | 0(사용자) |
| 반영 완료(Mock 검증, 7A 완료 승인 2026-11-28) | `.github/workflows/mock-ci.yml`, 결과 집계·업로드 게이트·Slack 연동 코드(`automation/reporting/`), 검증 버전 고정 파일(`constraints-ci.txt`), `PyYAML`(`requirements.txt`와 프로젝트 `.venv`, 2026-11-28 승인) | 구현·로컬 Mock 검증. GitHub·Linux 미검증, CI 미활성화, Slack 발송 비활성 | 7A |

- 2026-11-27 확인: `.venv`는 3.12.16(`/opt/homebrew/bin/python3.12` 기반)이며 기존 테스트 58건이 통과했다.

## 4. 구현 순서 결정 기준

### API 간 호출·데이터 의존성

| 의존 | 선행 값 | 근거 |
|---|---|---|
| API-001 → API-002 | API-001 `data.id` → `group_id` | API 목록(Precondition, Trigger, 연관 API), TC 공통 전제, Guide 6절, API Samples 관찰(그룹 ID와 Path 일치 사례) |
| API-002 → API-003 | API-002 `data[].id` → `position_id` | TC 공통 전제·Preconditions, Guide 6절, 선정 문서 4·5절 |
| API-001~003 → 연계·정합성 | 동일 실행 세션의 응답 공유 | 선정 문서 4·5절, Guide 9·11.2절 |

- API-002 → API-003은 **테스트 입력 확보의 의존**이다. API 목록은 두 API의 서비스 수준 호출 의존 관계를
  `미확인`으로 기록한다.
- TC Priority와 CI 구분은 순서의 근거가 아니며 변경하지 않는다. API-001 안에서는 선정 문서 5절에 따라
  TC-API-001, 002를 우선한다.
- TC-API-030은 API-001·002만 사용하지만 선정 문서 5절의 4단계와 Guide 0.4절 ⑤에 따라 연계·정합성 Phase에
  배정한다.
- TC-API-028은 비교 TC이지만 선정 문서 5절의 3단계에 따라 API-003 Phase에 배정한다. 따라서 비교 대상 선정과
  대상별 결과 집계(Guide 8.1·11.2절)는 Phase 3에서 처음 필요하고 Phase 4가 재사용한다.

### Phase 의존 관계

Phase 번호는 초안 제안이며 Guide 0.4절의 ①~⑧에 순서대로 대응한다. ⑧은 상태를 섞지 않도록 7A(Mock 기반
구축)와 7B(정기 실행 활성화)로 나눈다.

```
0 → 1 → 2 → 3 → 4 → 5 ─(실행 승인 단계 1)─┬─ 6 (단계 2 → 실행 → 단계 3) ─┐
                                          │                              ├─(단계 4)─ 7B
                                          └─ 7A ─────────────────────────┘
```

- 7A는 Phase 6(실제 API 검증)의 완료에 종속되지 않는다. 단, 최초 실제 실행을 CI에서 한다면 Phase 6이 7A의
  산출물을 필요로 할 수 있다(L-2, L-3 미해결).
- 7B의 7A 선행은 활성화 대상 Workflow가 필요하다는 점에 근거한다. 7A 완료는 첫 Push, Workflow Push, GitHub에서의
  실행이 끝났다는 뜻이 아니다(별도 승인 항목, Guide 16.4절).

**착수 조건의 구분**

- **Phase 착수 조건**: Phase의 Task 분해를 시작하기 위한 조건. Phase 3까지는 해당 Phase의 Task 분해안 승인 후
  Task를 생성했고, Phase 4~5는 연속 진행했다. 2026-11-28 이후 작업은 `plan_task` → **계획 승인** →
  `execute_task`로 진행한다(Guide 0.4절).
- **Task 착수 조건**: 해당 Task를 시작하기 위한 조건. 같은 Phase 안의 Task에서 해결하는 항목은 Phase 착수
  조건으로 두지 않는다. 상세는 5절의 각 Phase에 적는다.

| Phase | 이름 | 구분 | Phase 착수 조건 | 상태 | 검증 결과 | 완료 승인일 |
|---|---|---|---|---|---|---|
| 0 | 공통 기반 구축 | 코드 구현·Mock | ROADMAP 승인 | 완료 | Mock 검증 통과: `automation/` pytest 936건 통과(실패·ERROR·SKIPPED 0), 기존 `tests/` 58건 통과, 실제 API·Slack 전송 0건, 비코드 작업 완료. 실제 API 미검증, 코드 리뷰 미수행(Phase 5), 노출 잔여 위험은 Guide 14.1절 | 2026-11-27 |
| 1 | API-001 구현 및 Mock 검증 | 코드 구현·Mock | Phase 0 완료 승인 | 완료 | Mock 검증 통과: P1-T1~T5 완료, TC-API-001~003 판정 경로 확인, Phase 통합 Mock 677건 통과, 전체 `automation/` pytest 1102건 통과·3건 선택 해제(`tests/api` 미실행), 실패·ERROR·SKIPPED 0, 실제 API·Slack 전송 0건(pytest 프로세스 차단 기준), 민감정보 노출 0건(지원 범위). 미검증: 환경 문제 Blocked 경로, `--live`의 실제 `tests/api` 실행 연결, 실제 서비스 응답·인증. 실제 API 검증 미실행, 코드 리뷰 미수행(Phase 5) | 2026-11-27 |
| 2 | API-002 구현 및 Mock 검증 | 코드 구현·Mock | Phase 1 완료 승인, C-5 | 완료 | Mock 검증 통과: P2-T1~T6 완료, TC-API-007~015·034 판정 경로 확인, 응답 재사용(13개 TC 함께 실행 시 API-001·002 각 1회, 선행 실패 시 API-002 0회, Mock 전송 대체 기준), Phase 통합 Mock 1640건 통과, 전체 `automation/` pytest 1770건 통과·13건 선택 해제(`tests/api` 미실행), 실패·ERROR·SKIPPED 0, 60.18초(Developer Agent 실행 기록 기준, 리포트 파일 미생성. `automation/reports/mock`의 파일은 Phase 1 결과, 2026-11-27 03:35). 이 전체 실행은 P2-T6(인코딩할 수 없는 `group_id`) 수정 전이며, 수정 후에는 영향 범위만 검증: Developer Agent 6개 파일 848건 통과(노출 검증 `test_report_masking` 포함), 메인 세션 3개 파일 720건 통과. 전체 Mock은 재실행하지 않음(사용자 지시, Guide 20.4절 전체 대상 파일 변경 없음). 실제 API·Slack 전송 0건(pytest 프로세스 차단 기준, 패킷 관측 없음). 보안: `group_id`가 연결 오류 시 로그·터미널·HTML Report에 노출(합성 값 확인, JUnit XML에는 없었음) → 확정 사항 19, 미보완. 미검증: 실제 서비스 응답·인증, 환경 문제 Blocked 경로, 숫자 Query Key 생성 방식, 요청 Header 재현. 잔여 위험(미확정 판정): JSON의 NaN·Infinity 입력, 낮은 `--log-level`에서의 노출. 실제 API 검증 미실행, 코드 리뷰 미수행(Phase 5) | 2026-11-27 |
| 3 | API-003 구현 및 Mock 검증 | 코드 구현·Mock | Phase 2 완료 승인, C-6 | 완료 | Mock 검증 통과: P3-T1~T5 완료, TC-API-016~028·035~037(16건) 구현, 누적 29/36건, C-6 해결. Phase 통합 Mock 2150건 통과, 전체 `automation/` pytest 2634건 통과·29건 선택 해제(`tests/api` 미실행), 실패·ERROR·SKIPPED 0, 375.5초(노출 검증 포함). Mock 리포트 `automation/reports/mock/report.html`·`junit.xml`(2026-11-27 14:10 생성). 메인 세션은 JUnit 집계를 확인했고 전체는 재실행하지 않음. 호출 횟수(Mock 전송 대체 기준): API-001·002 각 1회, API-003 대상별 1회와 대상 밖 026 후보 최대 1회. 실제 API·Slack 전송 0건(pytest 프로세스 차단 기준, 패킷 관측 없음). 보안: `group_id`·`position_id` 경로 노출 미보완(확정 사항 19). 잔여 위험·미검증: `NaN`·`Infinity`(`position_id` 외, Phase 5 코드 리뷰), TC-API-026·028의 첫 번째가 아닌 대상의 구조 오류를 판정하는 TC 없음, 환경 문제 Blocked 경로, 실제 응답·인증, Referer·숫자 Query Key. 실제 API 검증 미실행, 코드 리뷰 미수행(Phase 5) | 2026-11-27 |
| 4 | API 연계·정합성 구현 및 Mock 검증 | 코드 구현·Mock | Phase 3 완료 승인 | 완료 | Mock 검증 통과: P4-T1~T4 완료, TC-API-030~033·038~040(7건) 구현, 대상 36건 모두 구현. Phase 4 통합 Mock(신규 통합 파일) 103건 통과, 전체 `automation/` pytest 3184건 통과·36건 선택 해제(`tests/api` 미실행), 실패·ERROR·SKIPPED 0, 121초(노출 검증 포함), 리포트 `automation/reports/mock`(2026-11-27 15:02). 이 전체 실행과 리포트는 P4-T4(겹침 판정) 수정 전이며, 수정 후에는 관련 테스트만 검증: Developer Agent 7개 파일 733건, 메인 세션 4개 파일 649건 통과(전체 재실행 없음, 사용자 지시 "관련 검증"). 호출 횟수(Mock 전송 대체 기준): API-001·002 각 1회, 상세는 대상별 1회 공유, N=5에서 최대 8회. 실제 API·Slack 전송 0건(pytest 프로세스 차단 기준, 패킷 관측 없음). 알려진 실패: `test_report_masking` 뒤에 `test_live_option::test_liveAllowsOnlyApiTests`를 실행하면 1건 실패(원인 미확인, Phase 4 이전부터 재현된다고 Developer Agent 보고, 기본 순서 전체 실행은 통과) → Phase 5 필수 해결. 잔여 위험·미검증: `group_id`·`position_id` 경로 노출 미보완(확정 사항 19), `NaN`·`Infinity`(Phase 5), TC-API-030의 서버 그룹 귀속, 환경 문제 Blocked 경로, 실제 응답·인증. 실제 API 검증 미실행, 코드 리뷰 미수행(Phase 5) | 2026-11-27 |
| 5 | 전체 Mock 통합 검증 및 코드 리뷰 | 코드 구현·Mock | Phase 4 완료 승인, 코드 리뷰 Agent 구성안·검토 범위 승인(승인 2026-11-27) | 완료 | Mock 검증 통과: 전체 Mock(`--report`) 3831건 통과, 36건 선택 해제(`tests/api` 미실행), 실패·ERROR·SKIPPED 0, 163초. 코드 리뷰: Critical 0, 최초·수정 중 지적의 Major 5건 해결(이월 없음). 완료 전 보완 지적 7건: Major 2건 포함 4건 해결, CR-P5C-03은 문서화(필수 검토 항목 P2), Minor 2건 개선 후보. 호출 제한 코드 구현, 순서 의존 테스트 실패 해결, `group_id`·`position_id` 노출 보완(지원 출력 경로 기준), `--pastebin` 거부, 리포트의 로컬 계정명·홈 경로·호스트명 치환(리포트에서 0건). 실제 API 미검증(Mock 결과는 QA Result 집계·검증 커버리지에 미포함), 잔여 위험은 Guide 14.1절. 상세는 `docs/review/phase5-code-review.md` | 2026-11-28 |
| 6 | 실제 API 검증 | 실제 API 검증 | Phase 5 완료 승인, 실행 승인 단계 1 | 미착수 | | |
| 7A | CI 및 Slack 연동: Mock 기반 구축 | CI 및 Slack 연동 | Phase 5 완료 승인, 실행 승인 단계 1 (Phase 6 불필요) | 완료 | Mock 검증 통과: P7A-T0~T12와 U1(C-9) 완료. `.gitignore`를 반영한 격리 사본과 원본의 전체 Mock 4213건 통과, 36건 선택 해제(`tests/api` 미실행), 실패·ERROR·SKIPPED 0, 업로드 게이트·성공 판정 통과(P7A-T10. 이후 변경은 Fixture README 설명과 문서이며 관련 135건 재실행 통과, 전체 Mock 재실행 없음). 코드 리뷰·U1 처리 독립 리뷰 Critical·Major 0, CR-P7A-01·02는 T7 수정·T8 재검증으로 해결, CR-P7A-04(R4)는 조건부 수용. 보안 재점검(P7A-T12): 최종 Push 후보 128개에서 실제 민감값 0건, 수집 JSON·`.mcp.json`·`SESSION_HANDOFF.md` 제외. DEL-1~3 삭제, DEL-4 유지. 첫 Push 전 필수 조건(사용자): noreply 이메일 설정(미수행), 실제 Git 포함·제외 목록 확인(미수행). 미검증·미승인: GitHub·Linux 실행, 실제 Git 동작, 실제 API, Slack 발송, CI 활성화, Push. 상세는 `docs/review/phase7a-code-review.md`, `docs/review/phase7a-security-review.md`(9·10절) | 2026-11-28 |
| 7B | CI 및 Slack 연동: 실제 API 정기 실행 활성화 | CI 및 Slack 연동 | Phase 6 완료 승인, Phase 7A 완료 승인 | 미착수 | | |

- Phase 3까지의 Task는 Phase별 분해안 승인 후 생성했다. Phase 4~5는 분해·등록·구현·검증을 중간 승인 없이 연속
  진행했다(2026-11-27 승인). **2026-11-28 이후 작업은 `plan_task` → 계획 승인 → `execute_task`로 진행**한다(Guide
  0.4절, 2026-11-28 사용자 지시). Phase 완료 승인은 유지하며 실제 API 실행·CI 활성화의 승인 절차는 바꾸지 않는다.
  Task 목록은 이 문서에 복제하지 않는다.
- Phase 6·7B는 **미착수**이며 자동으로 착수하지 않는다. Phase 7A는 2026-11-28 사용자의 분해안·D1~D7 승인에 따라
  진행해 같은 날 **완료 승인**을 받았다(T0~T12 완료 범위). 이 승인은 다음 Phase 착수의 승인이 아니다.
- 선행 Phase의 "완료 승인"은 Guide 20.2절의 사용자 승인이다.
- Phase 1부터 Guide 0.4절의 작업 수행 방식과 20.4절의 검증 시점·실행 대상을 적용하고 실제 작업 시간을
  기록한다(2026-11-27 승인).
- Phase 3부터 Phase 완료 전체 Mock 실행의 Mock 전용 리포트 생성(Guide 20.3절)과 변형 확인의 격리 사본 수행·동일
  파일 동시 수행 금지·원본 불변 확인(대상 범위는 기존 유지, Guide 20.4절)을 적용한다(2026-11-27 승인).

## 5. Phase별 Roadmap

### Phase 0: 공통 기반 구축

- 구분: 코드 구현·Mock
- 구현 범위
  - 만드는 것: 실행 설정 로딩, 인증 주입 지점, Base API Client(Timeout 전달, 요청 예외 처리, 요청 결과 객체,
    실제 호출 차단, 설정된 대상 외 요청·리다이렉트 차단), 응답 저장소, Result 기록기(QA Result·실행 상태·판정 상태·원인 분리), 마스킹·로깅, TC ID
    추출 훅과 리포트 구분, Mock 실행 방식과 fixture 구성, Mock 실행 중 외부 네트워크·Slack 전송 차단 장치와 그
    검증, 환경 구성(기존 `.venv` 의존성 확인, 3.12 교체, 패키지 설치, Google Sheets 조회 기능 확인. 선정
    문서 5절 0단계, Guide 0.6·20.1절)
  - 만들지 않는 것: API별 Client와 TC 테스트, Retry 자동화, 인증 만료 판별 로직, 미확정 실행값의 확정,
    CI·Slack 코드
- 대상 TC (구현 배정): `없음`
- 대상 TC (검증 참조): `없음`
- 의존성(선행 조건)
  - Phase 착수 조건: ROADMAP 승인. Task 생성 전 Phase 0 Task 분해안 승인(Guide 0.4절)
  - Task 착수 조건

| 조건 | 적용 Task | 내용 | 상태 |
|---|---|---|---|
| C-10 해결(U0-1) | Python 설치(U0-2), `.venv`·패키지 구성(A0-1), 코드 구현 | Python 3.12 사용 | 결정 완료(2026-11-26). 설치 확인(3.12.16), `.venv` 교체 완료(2026-11-27) |
| C-7 | 코드 구현 | "조건부 검증" 규칙은 TC 문서 공통 전제의 6건(TC-API-013, 015, 026, 028, 036, 037)에만 적용 | 결정 완료·Guide 반영(2026-11-26). 적용 대상 TC 코드는 Phase 1 이후 |
| C-1 해결(이 Phase의 구현) | TC 코드를 실행하는 Task(Phase 1부터) | 실제 API 실행 기본 비활성, Mock 실행 중 외부 네트워크·Slack 전송 차단, 차단 기능 검증. 샌드박스·hook은 추가하지 않음 | 구현·Mock 검증 완료(2026-11-27) |
| C-8 | `.gitignore`·`.env.example` 보완(A0-2), Git 초기화(U0-3) | `.gitignore`에 `shrimp_data/`, `automation/reports/`, `.claude/settings.local.json`, `.DS_Store` 추가, 민감정보·로컬 파일 제외 규칙 확인. `.env.example`에 `API_`·`RISK_`·`TC_SPREADSHEET_ID` 이름 추가, `SPREADSHEET_ID`는 선택 항목으로 유지, 실제 값 미기재 | 파일 보완과 Git 제외 확인 완료(2026-11-27) |
| `.venv` 삭제·교체 확인 | `.venv` 구성(A0-1) 중 교체 실행 | 3.12 가상환경으로 교체. 기존 `.venv`는 임의로 삭제하지 않음 | 교체 승인(2026-11-26). 교체 완료(2026-11-27), 기존 환경 보존. 삭제는 미승인 |

  - 내부 순서: C-10 결정 → Python 설치 → `.venv`·패키지 구성. C-8 결정과 파일 보완 → Git 초기화 → GitHub 연동
  - GitHub 원격 저장소는 **비공개**를 사용한다.
  - 비식별 검토(C-9), 첫 Push, 저장소 공개 범위의 최종 결정은 Phase 7A에서 수행하며, 그 전까지 비공개를
    유지한다. Phase 0~5의 Mock 구현에는 Push가 필요하지 않다.

- 산출물
  - `requirements.txt` 보완(Requests, pytest, pytest-html, python-dotenv. 기존 항목 유지)
  - `.gitignore` 보완(C-8 결정 항목)
  - `.env.example` 보완(C-8 결정 항목. 실제 값 미기재)
  - Python 3.12 `.venv`(기존 가상환경은 보존)
  - `automation/pytest.ini`, `automation/conftest.py`
  - `automation/config/`, `automation/clients/base_client.py`, `automation/support/`, `automation/validators/`의
    공통 구조·타입 검증
  - `automation/tests/mock/`(공통 모듈의 Mock 검증, 필요 시 `fixtures/`)
- 검증 방법(Guide 20.1·20.3절)
  - Task 단위 Mock 검증과 Phase 통합 Mock 검증
  - Mock 실행에서 외부 네트워크·Slack 전송이 발생하면 차단되어 실패하는지(차단 기능 자체의 검증), 실제 실행이
    기본 비활성인지 확인
  - 새 `.venv`에서 기존 의존성 import, `tests/test_sheets_cli.py`, Google Sheets 조회 기능(읽기 전용) 확인
  - Result 기록기의 기록·집계, Blocked와 N/A의 SKIPPED 구분, 기록 없는 SKIPPED·ERROR의 `미판정` 처리,
    teardown ERROR의 별도 기록(Guide 8.3절)
  - 필드 미존재·`null`·`[]`·`{}` 구분, Boolean의 Number 제외(Guide 5.3절)
  - 응답 저장소의 재사용·실패 상태 저장과 시나리오 간 비혼합(Guide 7·9절)
  - 등록된 비밀값과 정의된 민감정보 패턴의 로그·터미널·리포트 미노출(Guide 14.1절. 잔여 경로는 기록), 로깅 마스킹의 실행 연결, Import 경로 규칙의 첫 실행
    확인(Guide 3.3·14.1절)
  - 대상 외 Host 요청과 다른 Host로의 리다이렉트가 전송 전에 차단되는지, 차단된 요청이 다시 전송되지 않는지
    확인
- 완료 기준(Guide 20.2절)
  - 코드: 해당 Phase의 Task 완료 및 Phase 통합 Mock 검증 완료
  - 비코드 작업: 아래 표의 담당자 수행, 완료 기준, 증적 충족
  - 사용자의 Phase 완료 승인
- 비코드 작업

| 비코드 작업 | 담당자 | 완료 기준 (초안 제안) | 증적 (인증 정보 제외) |
|---|---|---|---|
| U0-1 Python 버전 결정(C-10) | 사용자 | 사용할 버전이 명시적으로 결정됨 | 결정 일자와 버전 기록 |
| U0-2 Python 3.12 설치 | 사용자 | 결정한 버전의 인터프리터가 실행됨. 기존 버전 사용으로 결정하면 해당 버전의 실행 확인 | 버전 확인 명령의 출력 |
| A0-1 `.venv` 교체와 패키지 설치 | automation-developer-agent | 기존 의존성을 확인한 후 3.12 프로젝트 `.venv`에 `requirements.txt`의 패키지가 설치·import되고 Google Sheets 조회 기능이 동작함. 기존 `.venv` 미삭제, 시스템·전역 환경 미변경 | 교체 전후 Python 버전과 패키지 목록, import·테스트·조회 확인 결과(ID·시트 값 제외), 기존 환경 보존 위치 |
| A0-2 `.gitignore`·`.env.example` 보완 | automation-developer-agent | C-8 결정과 Guide 3.2·0.6절 항목이 반영됨 | 변경 파일과 반영 규칙 목록 |
| U0-3 Git 저장소 초기화 | 사용자 | 저장소가 초기화되고 `.env`, `credentials/`, `logs/`, `.venv/`, `shrimp_data/`가 추적 대상이 아님 | 저장소 상태와 제외 규칙 확인 출력 |
| U0-4 GitHub 연동(Push 제외) | 사용자 | 비공개 원격 저장소가 연결됨. 파일은 Push하지 않음 | 원격 연결과 비공개 설정 확인(토큰 미포함), Push하지 않았다는 확인 |

  - U0 항목은 Shrimp Task로 관리한다. 사용자가 수행하고 **메인 세션**이 완료 기준과 증적을 확인한 후 상태를
    갱신한다(Guide 0.4절). Developer Agent는 대신 수행하거나 완료 처리하지 않는다.
- 미확정 사항
  - 환경변수 이름과 인증 방식(Guide 12절): 인증 주입 지점만 분리
  - Timeout·Retry·호출 상한·간격(Guide 7절): 설정 항목만 두고 값은 Mock에서 시험 값 사용
  - 실제 실행 활성화 방식(확정, 2026-11-27): pytest 옵션 `--live`(기본 꺼짐, 환경변수 활성화 없음). `--live`는
    사용자 실행 승인을 대체하지 않으며, Mock 테스트는 `--live`와 관계없이 외부 네트워크를 차단한다
  - API ID·Risk ID·분류·CI 구분의 코드 표현: 카탈로그 파일 한 곳(2026-11-27 결정)
  - `[제안]` 추가
    라이브러리: 구현 시 승인
  - 로그 저장 경로·포맷·보관 방식(Guide 13절): 확인 시점 미정

### Phase 1: API-001 구현 및 Mock 검증

- 구분: 코드 구현·Mock
- 구현 범위: API-001 Client, TC 3건의 테스트 코드와 Mock 검증. API-001 `data.id`의 응답 저장소 공유.
  API-002 이후의 코드는 만들지 않음
- 대상 TC (구현 배정): TC-API-001, 002, 003 (**3건**, 001·002 우선)
- 대상 TC (검증 참조): `없음`
- 의존성(선행 조건)
  - Phase 착수 조건: Phase 0 완료 승인. Task 생성 전 Phase 1 Task 분해안 승인
  - Task 착수 조건(C-1): TC 코드를 실행하는 Task는 실제 호출 차단이 구현·확인되어 있어야 함
  - API-001은 선행 값이 없고, 응답의 `data.id`가 API-002의 입력이므로 가장 먼저 구현
- 산출물: `automation/clients/`의 API-001 Client, `automation/tests/api/`의 TC 테스트,
  `automation/validators/`의 필요한 검증, `automation/tests/mock/`의 판정 경로 검증
- 검증 방법(Guide 20.1·20.3절)
  - 실제 TC 테스트 코드에 통제된 입력을 주어 Pass·Fail·Blocked 경로 확인(TC별 해당 경로)
  - API-001이 환경 문제가 아닌 HTTP 500일 때의 판정(선정 문서 4절 적용 예: 001 Fail, 002·003 Blocked)
  - Content-Type만 위반한 경우의 독립 검증(001 Fail, 본문 검증 계속)
  - API-001 호출 1회 재사용, TC 단독 실행
- 완료 기준: 해당 Phase의 Task 완료, 해당 기능·선행 의존성의 Phase 통합 Mock 검증과 완료 직전 전체 Mock
  테스트 1회 통과(Guide 20.2~20.4절), 사용자의 Phase 완료 승인
- 비코드 작업: `없음`
- 미확정 사항
  - API-001 요청 Header 재현 방식(수집은 주소창 호출): 실제 실행 전 확정. 임의의 값을 정하지 않음
  - TC-API-003의 지정 테스트 계정: 미지정(실제 실행 조건. Mock 구현은 가능)
  - `--live`를 Base API Client의 실행 허용에 연결하는 구성: 구현 완료(Phase 1, Mock 검증. `--live`의 실제 연결 실행은 미검증)
  - 노출 검증의 `exposure` marker 적용(Guide 20.4절): 구현 완료(Phase 1)
- 결정 사항(2026-11-27)
  - 응답 확보 상황별 판정과 Content-Type 비교: Guide 8.5절(Phase 2~4에서도 재사용)
  - 최상위가 Object가 아니면 TC-API-002 Fail, TC-API-003 Blocked. 최상위가 Object이고 `data`가 없거나 `null`·
    비Object면 TC-API-003 Fail(TC-API-002는 `data` 미존재만 Fail). 개별 판정은 TC 기대결과 우선
  - API-001 요청 Header는 임의 값을 지정하지 않고 주입 지점만 둠(Requests 기본 Header 사용 여부는 실제 실행
    전 확정). 응답 저장소의 계정 구분은 `미지정`
  - "실제 전송 0건"은 pytest 프로세스의 차단 기준. TC-API-001의 환경 문제 Blocked 경로는 판별 방법이
    미확정이라 자동 판별을 만들지 않고 `미검증`으로 기록
- 작업 시간(2026-11-27, Developer Agent 보고. Task 시작 시각은 문서 확인 후 기록한 값)

| Task / 구분 | 시작~종료 | 소요 시간 |
|---|---|---|
| P1-T1 | 03:22:35~03:23:03 | 28초 |
| P1-T2 | 03:23:34~03:25:24 | 1분 50초 |
| P1-T3 | 03:25:33~03:31:19 | 5분 46초 |
| P1-T4 | 03:32:07~03:35:01 | 2분 54초 |
| P1-T5 | 03:35:26~03:36:14 | 48초 |
| Developer Agent 전체(사전 문서 확인 포함) | - | 약 15분(885초) |
| 최종 전체 테스트 실행 | - | 약 23초(Developer Agent 22.67초, 메인 세션 재실행 23.35초) |

### Phase 2: API-002 구현 및 Mock 검증

- 구분: 코드 구현·Mock
- 구현 범위: API-002 Client(offset=0, limit=100, 숫자 Query Key 전달 지점), TC 10건의 테스트 코드와 Mock 검증.
  TC-API-030(연계 대표 TC)과 비교 TC는 만들지 않음
- 대상 TC (구현 배정): TC-API-007, 008, 009, 010, 011, 012, 013, 014, 015, 034 (**10건**)
- 대상 TC (검증 참조): `없음`
- 의존성(선행 조건)
  - Phase 착수 조건: Phase 1 완료 승인, C-5. Task 생성 전 Phase 2 Task 분해안 승인
  - **C-5 (해결, 2026-11-27)**: TC-API-011은 TC 문서 기준을 적용한다. `links.next`가 `null`이면 빈 목록도
    검증 대상이며 값이 있으면 N/A다(Guide 11.2절). 선정 문서 2절과 시트 탭 문구 수정 완료
  - `group_id`는 API-001 응답의 `data.id`에서 확보하므로 Phase 1이 선행
- 산출물: `automation/clients/`의 API-002 Client, `automation/tests/api/`의 TC 테스트,
  `automation/validators/`의 구조·타입·중복·건수 검증, `automation/tests/mock/`
- 검증 방법(Guide 20.1·20.3절)
  - Pass·Fail·Blocked·N/A 경로(빈 목록, `links.next` 값 있음, score 전부 `null`, 배열 요소 없음 등 TC별 조건)
  - 선행 실패 판정(API-001 실패 → Blocked, API-002 500 → 007 Fail, 008~015 Blocked, 034 Blocked)
  - `data`가 Array가 아닐 때의 판정(008 Fail, 009~015 Blocked, 007·034 독립 검증)
  - 필드 미존재·`null`·빈 Array 구분, API-001·002 각 1회 호출 재사용
- 완료 기준: 해당 Phase의 Task 완료, 해당 기능·선행 의존성의 Phase 통합 Mock 검증과 완료 직전 전체 Mock
  테스트 1회 통과(Guide 20.2~20.4절), 사용자의 Phase 완료 승인
- 비코드 작업: `없음`
- 결정 사항(2026-11-27, 분해안 승인 D1~D8): 판정 기준은 Guide 8.6절(`group_id` 사용 조건, 선행 API의 표 밖 실패,
  최상위 비Object, TC-API-011 판정 순서, 비Object 요소, 숫자 Query Key, TC-API-011 기록, 공통 판정 모듈). 새
  Mock 검증은 합성 데이터 사용
- 결정 사항(2026-11-27, 추가 승인): UTF-8로 인코딩할 수 없는 `group_id`는 후속 TC를 Blocked(`선행 API 실패`)로
  판정하고 API-002를 호출하지 않음(Guide 8.6절)
- 미확정 사항
  - 숫자 Query Key의 생성 방식과 요청 재현 조건(Key가 밀리초 타임스탬프라는 것은 추정): 실제 실행 전 확정.
    Mock에서는 통제된 시험 값 사용
  - Timeout 등 실행값: 실제 실행 전 확정
- 작업 시간(2026-11-27, Developer Agent 보고)

| Task / 구분 | 시작~종료 | 소요 시간 |
|---|---|---|
| P2-T1 | 09:59:24~10:02:54 | 3분 30초 |
| P2-T2 | 10:02:59~10:06:27 | 3분 28초 |
| P2-T3 | 10:06:32~10:14:19 이하(종료 미측정) | 약 7분 47초 이하 |
| P2-T4 (변형 확인 중복 실행의 복원·재실행 포함) | 10:14:19~10:36:44 | 22분 25초 |
| P2-T5 | 10:36:49~10:40:50 | 4분 1초 |
| Developer Agent 전체(T1~T5) | - | 약 42분 35초(2555초) |
| P2-T6 | 12:48:56~12:54:39 | 약 5분 43초 |
| 최종 전체 테스트 실행(P2-T6 수정 전) | - | 약 60초 |

### Phase 3: API-003 구현 및 Mock 검증

- 구분: 코드 구현·Mock
- 구현 범위: API-003 Client, TC 16건의 테스트 코드와 Mock 검증, 첫 유효 공고 선정, TC-API-026 후보 선정과
  추가 호출 1회 경로, TC-API-028에 필요한 비교 대상 선정(제외 개수·사유 기록)과 대상별 결과 집계. 목록·상세
  비교 TC(031~033, 038~040)는 만들지 않음
- 대상 TC (구현 배정): TC-API-016, 017, 018, 019, 020, 021, 022, 023, 024, 025, 026, 027, 028, 035, 036, 037
  (**16건**)
- 대상 TC (검증 참조): `없음`
- 의존성(선행 조건)
  - Phase 착수 조건: Phase 2 완료 승인, C-6. Task 생성 전 Phase 3 Task 분해안 승인
  - **C-6 (해결, 2026-11-27)**: TC-API-026은 TC 문서 기준을 적용한다. 선정 문서 2절과 시트 탭 문구 수정 완료
  - `position_id`는 API-002 응답의 `data[].id`에서 확보하므로 Phase 2가 선행
- 산출물: `automation/clients/`의 API-003 Client, `automation/tests/api/`의 TC 테스트,
  `automation/validators/`의 상세 구조·타입·ID 정합성 검증, `automation/support/`의 비교 대상 선정·집계 보완,
  `automation/tests/mock/`
- 검증 방법(Guide 20.1·20.3절)
  - Pass·Fail·Blocked·N/A 경로(매력 태그·대표 이미지 빈 배열, `child_tags` 빈 Array의 항목 N/A, 026·028의
    TC별 조건)
  - API-003 첫 유효 공고 500일 때의 판정(선정 문서 4절: 016 Fail, 017~025·027·035~037 Blocked, 028은 대상별
    Blocked 후 집계, 026은 후보 사용 여부에 따라 Blocked 또는 독립 검증)
  - 비교 대상: 목록 순서·중복 제외, 빈 Array N/A, 유효 대상 0건 Blocked, 집계 Fail > Blocked > Pass > N/A
  - 호출 횟수(첫 유효 공고 1, 나머지 최대 N-1, 026 후보 최대 1). N은 Mock 시험 값
- 완료 기준: 해당 Phase의 Task 완료, 해당 기능·선행 의존성의 Phase 통합 Mock 검증과 완료 직전 전체 Mock
  테스트 1회 통과(Guide 20.2~20.4절), 사용자의 Phase 완료 승인
- 비코드 작업: `없음`
- 미확정 사항
  - API-003 `Referer`(Sample 간 상이), 숫자 Query Key, SAMPLE-009 수집 조건: 실제 실행 전 확정
  - 비교 대상 수 실행값(설계 기본값 5는 확정값이 아님): 실제 실행 전 확정
  - TC-API-026 추가 호출 허용 여부: 실제 실행 전 확정. 구현은 TC 조건을 따르되 허용을 전제하지 않음
- 결정 사항(2026-11-27, 분해안 승인 D1~D9, D5·D6 보완): 판정 기준은 Guide 8.7절(구조 오류, TC-API-026 후보,
  첫 번째가 아닌 대상, `position_id` 선정, TC-API-028 판정 순서, 026 추가 호출). T1 완료 후 T2~T4는 격리 사본에서
  병렬 수행하고 메인 세션이 병합·검증(Guide 0.4절)
- 작업 시간(2026-11-27)

| Task / 구분 | 시작~종료 | 소요 시간 |
|---|---|---|
| P3-T1 | 13:08:32~13:31:58 | 23분 26초 |
| P3-T2 | 13:34:08~약 13:42 | 약 8분 |
| P3-T3 | 13:34:08~13:46:53 | 12분 45초 |
| P3-T4 | 13:34~13:42:22 | 약 8분 42초(Agent 실행 시간) |
| P3-T2~T4 병렬 구간 | 13:34:05~13:46:53 | 약 12분 48초 |
| 병합(파일) | 13:47:17~13:47:26 | 9초 |
| 병합 후 테스트 | 13:47:30~13:50:38 | 3분 8초(pytest 184.76초) |
| P3-T5 | 13:50:57~14:11:14 | 약 20분 |
| P3-T1 시작~T5 종료 | 13:08:32~14:11:14 | 약 63분 |
| 최종 전체 테스트 실행 | - | 약 375초 |

  - 병렬 수행의 절감 시간은 약 12분으로 추정한다(순차 실행 실측이 아님). 전체 테스트가 느려진 원인은 미확인이다.

### Phase 4: API 연계·정합성 구현 및 Mock 검증

- 구분: 코드 구현·Mock
- 구현 범위: 추천 그룹 ID 연계 TC와 목록·상세 정합성 비교 TC의 테스트 코드, 승인된 비교 필드의 비교 로직,
  불일치의 기록(결함 여부는 별도 기록, 자동 재조회 없음). 보류 항목의 비교 필드는 만들지 않음
- 대상 TC (구현 배정): TC-API-030, 031, 032, 033, 038, 039, 040 (**7건**)
- 대상 TC (검증 참조): `없음`
- 의존성(선행 조건)
  - Phase 착수 조건: Phase 3 완료 승인(분해안 중간 승인 없음, Guide 0.4절)
  - API-001~003 Client, 응답 저장소, Phase 3의 비교 대상 선정·집계가 모두 필요
- 결정 사항(2026-11-27): 비교 TC(TC-API-031~033, 038~040)의 판정 순서는 TC-API-028과 같음(Guide 8.7절). 대상
  요청의 전송 전 차단은 TC 전체 `미판정`, 그 외 대상별 결과는 Fail > `미판정` > Blocked > Pass > N/A 순서로 집계
- 참고: Phase 2 통합 테스트의 카탈로그 단언(API-003 미사용 항목을 13건으로 고정)은 TC-API-030 추가 시 조정이 필요함
- 산출물: `automation/tests/api/`의 연계·정합성 테스트, `automation/validators/`의 비교 검증,
  `automation/tests/mock/`
- 검증 방법(Guide 20.1·20.3절)
  - TC-API-030의 요청 `group_id`와 API-001 `data.id` 일치 확인 경로(서버의 그룹 귀속은 검증하지 않음)
  - 동일 공고 ID 기준 비교, 필수 식별자의 `null`·누락 Fail, 값 불일치 Fail과 결함 여부 분리
  - 빈 Array N/A, 유효 대상 0건 Blocked, 대상 일부 실패 시 집계와 Result별 건수·제외 사유 기록
  - 선행 실패 판정(API-002 500 → 030 Fail, API-003 첫 유효 공고 500 → 031 Fail)
  - 응답 재사용에 따른 호출 횟수
- 완료 기준: 해당 Phase의 Task 완료, 해당 기능·선행 의존성의 Phase 통합 Mock 검증과 완료 직전 전체 Mock
  테스트 1회 통과(Guide 20.2~20.4절), 사용자의 Phase 완료 승인
- 비코드 작업: `없음`
- 미확정 사항: 비교 대상 수 실행값, API 간 호출 시점 차이에 따른 불일치의 결함 여부(실행 결과에서 판단)

- 결정 사항(2026-11-27, 추가): HTTP 200의 JSON 해석 실패, TC-API-030의 최상위 비Object, 비교 대상의 구조 도달
  불가는 Guide 8.8절
- 결정 사항(2026-11-27, 겹침 판정, Guide 8.8절)
  - TC-API-032·033·038~040: 목록 요소의 비교 필드 위반과 상세 미확보가 겹치면 해당 대상은 Fail
  - TC-API-030: 요청 경로 불일치와 JSON 해석 실패가 겹치면 Blocked 유지
- 작업 시간(2026-11-27)

| Task / 구분 | 시작~종료 | 소요 시간 |
|---|---|---|
| Phase 3 완료 처리·계획 | 14:17~14:22 | 약 5분 |
| P4-T1 | 14:23~14:40 | 약 17분 |
| P4-T2 | 14:40~15:00 | 약 20분 |
| P4-T3 | 15:00~15:03 | 약 3분 |
| 메인 세션 확인 | 15:03~15:04 | 약 1분 |
| 소계 | 14:17~15:04 | 약 47분 |
| P4-T4 | 15:19:44~15:23:05 | 약 3분 20초 |
| 최종 전체 테스트 실행(P4-T4 수정 전) | - | 약 121초 |

### Phase 5: 전체 Mock 통합 검증 및 코드 리뷰

- 구분: 코드 구현·Mock
- 구현 범위: 구현 대상 36건과 공통 기반의 전체 Mock 통합 검증, 코드 리뷰, 필요한 수정과 영향 범위 재실행.
  새 TC·기대결과 추가와 실제 API 호출은 하지 않음
  - 호출 상한·호출 간격·재시도 상한의 적용 코드 구현(Guide 0.6절 18번, 2026-11-27 승인): 실제 API 실행 전 필수.
    값은 [미확정]이므로 설정과 Mock 시험 값을 사용하며 전체 코드 리뷰 전에 구현. 실제 호출·전송 차단의 해제가
    아님. 자동 재시도는 구현하지 않으며 TC-API-026 추가 호출 허용 설정을 포함(2026-11-27)
  - 필수 해결(2026-11-27 승인): 순서 의존 테스트 실패(`test_report_masking` 뒤에
    `test_live_option::test_liveAllowsOnlyApiTests`를 실행하면 1건 실패, 원인 미확인)
- 대상 TC (구현 배정): `없음`
- 대상 TC (검증 참조): 구현 대상 전체 **36건**(6절 검증 참조)
- 의존성(선행 조건)
  - Phase 착수 조건: Phase 0~4 완료 승인(분해안 중간 승인 없음, Guide 0.4절), **코드 리뷰 Agent 구성안·검토 범위
    승인(2026-11-27 승인, Agent 파일 생성)**
  - Task 착수 조건
    - **C-11 (해결, 2026-11-27)**: 별도의 `code-review-agent`가 리뷰하고 `automation-developer-agent`가 수정.
      전체 Mock 통합 검증·코드 리뷰 Task는 구성안·검토 범위 승인 후 착수. Developer Agent의 자체 리뷰는 코드 리뷰를
      대신하지 않음
    - 실행 승인 단계 1 Task: 전체 Mock 통합 검증과 코드 리뷰 결과 확보 후
- 산출물: Mock 전용 pytest-html·JUnit XML(`automation/reports/`, 커밋 제외), 전체 Mock 통합 검증 결과와 코드
  리뷰 결과 보고, 필요한 코드 수정, 호출 상한·호출 간격·재시도 상한의 적용 코드
- 검증 방법(Guide 20.1·20.3·21절)
  - 호출 상한·호출 간격·재시도 상한 적용의 Mock 검증(시험 값 사용, 전체 코드 리뷰 전)
  - TC 36건의 실제 테스트 코드 판정 경로(의도한 판정과 실제 판정의 일치)
  - TC ID 누락·중복 실패 처리, TC 단독 실행과 순서 독립성, 실제 호출 차단, 호출 횟수
  - HTML Report·JUnit XML의 Blocked·N/A 구분, `미판정`·`미실행` 구분, 민감정보 미노출
  - 기존 `tests/test_sheets_cli.py`는 이 범위에 포함하지 않음
  - 전체 회귀, 통합 검증, 보안 검증(민감정보 노출 검증과 Guide 14.1절 잔여 위험 확인)
  - 코드 리뷰 재검토 항목(2026-11-27 결정): 전체 Mock 실행의 `--log-cli-level` 미지원, `expectedResult()`로
    감지하지 못하는 형태, 마스킹되지 않는 테스트 ID, pytest 비공개 API·내부 구조 의존(Guide 8.3·14.1절)
  - 코드 리뷰 재검토 항목(2026-11-27 결정): `NaN`·`Infinity` 처리(비교·타입 판정)
- 완료 기준
  - 전체 Mock 통합 검증 및 코드 리뷰 완료(Guide 20.2절 "전체 구현 완료")
  - 순서 의존 테스트 실패의 해결(필수, 2026-11-27 승인)
  - 사용자의 승인(실행 승인 단계 1)과 Phase 완료 승인
  - Mock 결과는 QA Result 집계와 검증 커버리지에 포함하지 않으며, 실제 서비스 검증 완료로 보고하지 않음
- 비코드 작업

| 비코드 작업 | 담당자 | 완료 기준 | 증적 |
|---|---|---|---|
| 코드 리뷰 담당 지정(C-11)과 Agent 구성안·검토 범위 승인 | 사용자 | 담당과 리뷰 중 수정 여부가 결정되고(2026-11-27 결정) 구성안·검토 범위가 승인됨(승인 2026-11-27) | 결정·승인 일자와 내용 |
| 전체 코드 리뷰 | `code-review-agent`(수정은 `automation-developer-agent`) | 리뷰 수행, 지적 사항의 처리 상태 확정 | 리뷰 결과와 처리 내역 |
| 실행 승인 단계 1 | 사용자 | 통합 검증·리뷰 결과를 확인하고 명시적으로 승인 | 승인 일자와 범위 |

- 미확정 사항: 승인 기록 위치(L-1은 실제 실행 승인 대상이며 단계 1의 기록 위치를 정한 규칙은 문서에 없음. 2026-11-28
  승인은 Guide 0.2절, 이 문서 7절, 리뷰 문서에 기록)

- 결정 사항(2026-11-27, 리뷰 구성안·검토 범위 승인): `code-review-agent` 생성, 3개 영역 병렬 리뷰, 완료 기준
  (Critical 해결 필수, Major 이월은 사용자 승인), 필수 해결(순서 의존 실패, `group_id`·`position_id` 노출, 실행
  차단 문제), 호출 제한 기준(모든 전송을 계산, TC-API-026 미허용 시 Blocked)은 Guide 20.5절

- 결정 사항(2026-11-27, 리뷰 지적 결정): Guide 20.5절 "리뷰 지적에 따른 결정". Major 전부 해결, 개선 후보는 리뷰
  문서에 기록
- 결정 사항(2026-11-28, 사용자 승인): `--pastebin` 차단과 독립 재검증, 전체 Mock 검증 완료 후 Phase 5 완료 처리(조건
  충족: P5-T12~T14). 나머지 잔여 위험은 실제 실행·CI 전 필수 검토 항목으로 기록(Guide 14.1절, 0.6절 20번), 실행 승인
  단계 1은 Mock 기반으로만 승인, 실제 API 실행·CI 활성화 차단 유지, 외부 공유용 리포트의 로컬 계정명 노출 방지, 이후
  작업은 `plan_task` → 계획 승인 → `execute_task`
- 작업 시간(2026-11-27~28)

| Task / 구분 | 시작~종료 | 소요 시간 |
|---|---|---|
| P5-T1~T11 (2026-11-27) | 15:25~20:01 | 약 4시간 36분(사용량 한도 중단 17:17~19:41 포함, 제외 시 약 2시간 12분) |
| 완료 전 보완 전체 (2026-11-28) | 00:07~01:15 | 약 1시간 8분 |
| 보완: 구현 | 00:09~00:25 | - |
| 보완: 재검증 | 00:26~00:32 | - |
| 보완: 수정 | 00:34~00:49 | - |
| 보완: 재검증 | 00:50~00:52 | - |
| 보완: 수정 | 00:53~01:08 | - |
| 보완: 재검증 | 01:09~01:10 | - |
| 보완: 전체 Mock | 01:10~01:14 | - |
| 보완: 확인 | 01:15 | - |
| 최종 전체 테스트 실행 | - | 163초 |

### Phase 6: 실제 API 검증

- 구분: 실제 API 검증
- 실행 전 필수: 민감정보 노출 검증을 포함한 전체 Mock 검증과 잔여 위험 재검토(Guide 14.1·20.4절), `group_id`의
  전체 출력 경로 노출 보완·검증(Guide 0.6절 19번, 2026-11-27 결정. Phase 5에서 지원 출력 경로 기준으로 보완·Mock
  검증, 남는 한계는 아래 필수 검토 항목)
- 실행 전 필수 검토(2026-11-28 승인): Guide 14.1절 "실제 실행·CI 활성화 전 필수 검토 항목" **P1~P9**와 잔여 위험
  **R1~R7**을 검토해 처리 결과를 기록(Guide 0.6절 15·20번). 실제 API 실행과 실제 실행 리포트의 외부 공유 전에 적용
- **실제 API 전송 차단 유지**: 실행 제한과 선행 조건(Guide 0.6절 18번 포함)이 구현·검증·승인되기 전에는
  `--live`를 사용하지 않고 실행 설정을 지정하지 않는다(Guide 7절, 2026-11-27 결정)
- 구현 범위: 승인된 범위의 실제 API 실행, 결과·원인·미검증 범위 기록. 승인되지 않은 추가 호출·반복 실행,
  접근 제한 우회, 정기 실행 활성화는 하지 않음
- 대상 TC (구현 배정): `없음`
- 대상 TC (검증 참조): 후보는 구현 대상 **36건**. 실제 실행 범위는 실행 승인 단계 2에서 확정(미승인)
- 의존성(선행 조건)
  - Phase 착수 조건: Phase 5 완료 승인과 **실행 승인 단계 1**(`plan_task` → 계획 승인 → `execute_task`, Guide 0.4절.
    Task 생성은 실제 호출의 승인이 아님)
  - 착수 상태: Phase 5 완료 승인과 단계 1(Mock 기반만)은 2026-11-28 충족. **미착수**이며 자동 착수하지 않음
  - 필수 검토 선행: 실제 API 호출 전에 Guide 14.1절 P1~P9·R1~R7의 검토와 처리 결과 기록
  - Task 착수 조건

| Task | 착수 조건 |
|---|---|
| L-1~L-4와 실행 전 확정 사항 결정, 호출 허용·이용약관 확인, 계정·인증 준비 | Phase 착수 후 가능(실제 호출 없음) |
| 실행 승인 단계 2 | 위 결정·확인·준비 완료 |
| **실제 API 호출** | L-1~L-4 해결, 실행 전 확정 사항 확정, 실행 제한·선행 조건의 구현·검증·승인(18번), **실행 승인 단계 2**. 단계 3은 선행 조건이 아님 |
| 실행 승인 단계 3 | 단계 2에 따른 실행 결과 확보 |

  - 미결 사항(실제 API 호출 Task의 선행)

| ID | 내용 | 권장 방향 [미확정] | 상태 |
|---|---|---|---|
| L-1 | 실제 실행 승인의 기록 위치와 Agent의 확인 방법 | ROADMAP 승인 기록과 호출 시 전달이 모두 일치할 때 실행 | 미해결 |
| L-2 | 최초 실제 실행과 CI 편입(선정 문서 6절)의 조건 구분 | 최초 실행은 선정 문서 공통 조건·7절·TC 조건, 6절은 CI에 적용(민감정보 미노출 확인은 공통) | 미해결 |
| L-3 | 실행 전 확정 사항 11·12번의 적용 시점 | CI 시점 항목으로 이동. CI에서 최초 실행하면 선행 | 미해결 |
| L-4 | 실행 전 확정 사항의 확정 | 실행 준비 단계에서 확정 | 미해결 |

  - 실행 전 확정 사항(Guide 0.6절)과 선정 문서 7절. L-3이 해결되기 전까지 11·12번도 이 표에 둔다.

| Guide # | 항목 | 선정 문서 7절 | 영향 | 상태 |
|---|---|---|---|---|
| 1 | 실제 API 호출 및 정기 실행 허용 여부(이용약관 포함) | 1 | 36건, 7B | 미확정 |
| 2 | 인증 방식 및 테스트 계정 | 2, 3 | 36건, 특히 TC-API-003 | 미확정 |
| 3 | 인증 만료 판별 기준 | 2 | 원인 분류. 401·403만으로 단정하지 않음 | 미확정 |
| 4 | 환경 문제 확인 방법 | 2 | Blocked 판정 | 미확정 |
| 5 | 정상 응답 확보 기준(Timeout 분류 포함) | 7 | Blocked 판정 | 결정(2026-11-27, Guide 8.5절) |
| 6 | Timeout 및 Retry 정책 | 4(재시도 상한) | 36건 | 미확정 |
| 7 | 호출 상한 및 호출 간격 | 4 | 36건 | 미확정 |
| 8 | 비교 대상 수 | 4 | TC-API-028, 031~033, 038~040 | 미확정 |
| 9 | TC-API-026 추가 호출 허용 여부 | 8 | TC-API-026 | 미확정 |
| 10 | 미확정 요청 조건(API-001 Header, API-003 Referer, 숫자 Query Key, SAMPLE-009 수집 조건) | 5, 6 | API-001~003 요청 | 미확정 |
| 11 | CI 러너 및 Artifact 보관 정책 | - | CI 실행(L-3) | 미확정 |
| 12 | Blocked·미판정의 Workflow 결과 처리 기준 | - | CI 실행(L-3, A-4) | 미확정 |
| 13 | 같은 대상 리다이렉트의 처리와 호출 상한 반영 | 4(호출 상한) | 36건 | 미확정 |
| 14 | 요청 차단 판정은 결정(Guide 8.3절). 차단이 확인된 환경 문제인지의 확인 방법(4번과 함께) | - | 36건 | 미확정 |
| 15 | 민감정보 노출 잔여 위험(R1~R7 등)의 재검토(Guide 14.1절). 필수 조건 | - | 36건, 7A, 7B | 미확정 |
| 16 | 본문 수신 중 끊김의 판정(현재 `미판정`) | - | 36건 | 미확정 |
| 17 | 200·정상 Content-Type의 JSON 해석 실패에서 Fail이 없는 판정의 재확인 | - | TC-API-001~003 등 | 재확인 대기 |
| 18 | 호출 상한·간격·재시도 상한의 적용 코드(**Phase 5에서 구현**, Mock 시험 값 검증, 자동 재시도 미구현, TC-API-026 추가 호출 허용 설정 포함), TC-API-003 지정 계정 확인(**Phase 6**, 2026-11-27). 구현·검증·승인 전에는 실제 API 전송 차단 유지 | 3, 4 | 36건, TC-API-003 | 호출 제한 코드는 Phase 5에서 구현·Mock 검증(2026-11-28 완료 승인). 운영값·TC-API-003 지정 계정 확인은 남음. 실제 전송 차단 유지 |
| 19 | API-002 요청 경로의 `group_id`가 로그, 터미널, HTML Report, JUnit XML 등 **전체 출력 경로**에 남는 것의 보안 검토와 보완(계정 식별 가능성 미확인. Mock에서 연결 오류 시 로그·터미널·HTML Report 노출 확인). **실제 API 실행과 CI 활성화(CI 리포트 업로드 포함) 전 보완·검증 필수**, 15번과 함께 확인. API-003 경로의 `position_id`도 검토 대상. Mock 합성 값으로 확인한 노출 조건(2026-11-27, Phase 3): 기본 실행의 연결 거부·대상 차단은 터미널·HTML, `--log-level=INFO`/`DEBUG`는 HTML(정상 실행 포함)과 상황에 따른 터미널, `--log-cli-level=INFO`는 터미널·HTML, `junit_logging=all`은 JUnit에도 노출. urllib3 DEBUG 로그의 추가 노출 가능성은 미측정 | - | API-002 이후, 6, 7A, 7B | Phase 5에서 보완·Mock 검증(지원하는 출력 경로 기준, 2026-11-28 완료 승인). 남는 한계는 20번(Guide 14.1절). 앞의 노출 조건은 보완 전 확인 기록 |
| 20 | Guide 14.1절 "실제 실행·CI 활성화 전 필수 검토 항목"(P1~P9)의 검토. R1~R7과 함께 확인. 실제 API 실행, CI 활성화, CI 리포트 업로드, 리포트 외부 공유 전의 필수 조건(2026-11-28) | - | 6, 7A, 7B | 미검토 |

  - 실행 설정이 지정되지 않으면 실제 실행을 시작하지 않는다(Guide 7절).
  - CI 환경의 접근 가능 여부 확인도 실제 호출이므로 승인 범위에 포함해 승인받은 후 수행한다(Guide 0.2절).
- 산출물: 실제 API 전용 pytest-html·JUnit XML(Mock과 파일 분리), TC별 QA Result·발생 원인·사유, 비교 TC의
  대상 수와 Result별 건수, 미검증 범위와 사유, 실패 TC 건수와 결함 건수의 구분
- 검증 방법(Guide 20.1·20.2절. 3단계 검증과 별도)
  - 승인된 범위·호출 상한 안에서 실행, 응답 공유 유지
  - Pass·Fail은 검증 수행 완료, Blocked·N/A·`미판정`·`미실행`은 검증 미완료 또는 미적용으로 사유 기록
  - 대상 전체가 Blocked 또는 N/A면 검증 목표 미달성
  - 리포트·로그의 인증 정보·개인정보 미노출 확인
- 완료 기준
  - 실제 API 검증 Task가 모두 검증 목표를 충족해 완료(Guide 20.2절). Mock 검증으로 대신하지 않음
  - 검증 결과와 코드 안정성에 대한 **실행 승인 단계 3**, 사용자의 Phase 완료 승인
- 비코드 작업

| 비코드 작업 | 담당자 | 완료 기준 | 증적(인증 정보 제외) |
|---|---|---|---|
| L-1~L-4와 실행 전 확정 사항 결정 | 사용자 | L-1~L-4가 해결되고 실행 전 확정 사항이 확정되어 설정값이 지정됨(11·12번의 시점은 L-3 결정에 따름) | 결정 일자와 내용 |
| 호출 허용·이용약관 확인 | 사용자(초안 제안) | 허용 여부와 허용 범위가 확인됨 | 확인 일자, 근거 요약 |
| 테스트 계정 지정과 인증 정보 준비 | 사용자 | 신규 가입이 아닌 계정을 지정하고 인증 정보가 환경변수로 주입 가능 | 지정 여부와 변수 이름(값·계정 정보 제외) |
| 실행 승인 단계 2 | 사용자 | 실행 대상, 상한, 설정을 포함해 명시적으로 승인 | 승인 일자와 범위 |
| 실행 승인 단계 3 | 사용자 | 결과와 미검증 범위를 확인하고 명시적으로 승인 | 승인 일자와 범위 |

  - 승인된 실행의 수행 담당은 실제 API 검증 Task를 맡는 automation-developer-agent다.
- 미확정 사항: 위 두 표 전체. 검증 목표(대상 TC와 충족 기준)는 단계 2 승인에서 정함

### Phase 7: CI 및 Slack 연동

구현 담당은 `automation-developer-agent`다. Mock 기반 구축(7A)과 실제 API 정기 실행 활성화(7B)는 상태와 완료를
별도로 관리한다.

#### Phase 7A: Mock 기반 구축

- 구분: CI 및 Slack 연동(Mock 기반 구축)
- 구현 범위: Push·Pull Request·workflow_dispatch의 Mock 기반 검증 Workflow(저장소 변수 `MOCK_CI_ENABLED`가 `true`일
  때만 job 실행, 7A에서 변수 미설정), 리포트 Artifact 업로드와 업로드 게이트, 결과 집계, Slack 메시지 조립·발송
  코드(Mock 검증, 코드 상수로 발송 비활성, 실행 도구는 미리보기만). 테스트가 실패해도 후속 단계를 수행하되
  업로드는 Guide 16.4절 조건(pytest 종료 코드 0 또는 1, 업로드 게이트 통과)을 따름. 실제 API 호출, 원티드 인증
  Secrets 사용, Webhook의 Workflow 연결, 실제 Slack 발송, CI 활성화, schedule 설정은 하지 않음
- 대상 TC (구현 배정): `없음`
- 대상 TC (검증 참조): Mock 기반 실행 범위로 구현 대상 **36건**(초안 제안)
- 의존성(선행 조건)
  - Phase 착수 조건: Phase 5 완료 승인과 **실행 승인 단계 1**(`plan_task` → 계획 승인 → `execute_task`, Guide
    0.4절). **Phase 6(실제 API 검증)의 완료는 조건이 아님**
  - 착수 상태: Phase 5 완료 승인과 단계 1(Mock 기반만)은 2026-11-28 충족. 2026-11-28 사용자가 Task 분해안과
    D1~D7, 추가 조건을 승인해 진행. 판단 기준은 Guide 16.4절. 이 승인은 실제 API 호출, Slack 발송,
    CI 활성화, Git 작업·Push의 승인이 아님
  - 상태(2026-11-28): **완료**. P7A-T0~T12와 U1(C-9 결정) 완료 후 사용자가 T0~T12 완료 범위로 완료 승인. P7A-T12(16:07~16:53,
    사용 한도 중단 후 재개) 결과는 최종 Push 후보 128개에서 실제 민감값 0건, 수집 JSON·`.mcp.json`·`SESSION_HANDOFF.md`
    제외. 삭제 후보는 조건부 삭제 승인에 따라 DEL-1(scratchpad 내용, 디렉터리 유지)·DEL-2·DEL-3을 삭제했고, DEL-4는
    Claude Code가 관리하는 세션 디렉터리로 사용 중이 아님을 확인할 수 없어 **삭제하지 않음**. 원본 Sample, 최신 Mock
    리포트, 코드·테스트의 해시는 삭제 전후 동일(메인 세션 확인). 첫 Push 전 필수 사용자 작업(noreply 이메일 설정,
    실제 Git 포함·제외 목록 확인)은 **미수행**. 상세는 `docs/review/phase7a-security-review.md` 9·10절
  - 필수 검토 선행: 첫 Push(C-9), CI 활성화, CI 리포트 업로드, 리포트 외부 공유 전에 Guide 14.1절 P1~P9·R1~R7을
    검토해 처리 결과를 기록. 특히 P6에 따라 **2026-11-28 이전에 만든 리포트와 사본은 첫 Push(C-9)·업로드·공유 전에
    삭제하거나 점검**
  - Task 착수 조건

| Task | 착수 조건 |
|---|---|
| A-4 결정 | 충족: Mock CI분 결정(2026-11-28) |
| CI Workflow·Slack 연동 코드 구현과 Mock 검증(P7A-T0~T6) | A-4 해결(Mock CI분, 충족). Task 간 선행 작업은 승인된 분해안을 따름(Shrimp에서 관리). P7A-T6은 아래 T7·T8 이후 |
| P7A-T7 코드 리뷰 R1(CR-P7A-01)·R2(CR-P7A-02) 수정(추가 Task, 2026-11-28 승인) | P7A-T5 코드 리뷰 결과와 수정 승인(충족) |
| P7A-T8 `code-review-agent`의 R1·R2 수정 독립 재검증(추가 Task, 2026-11-28 승인) | P7A-T7 완료 |
| P7A-T6 통합 검증·최종 보안 점검 | P7A-T8 완료. T6 수행과 U1 결정 자료 보고 후 중단 |
| U1 = U7A-1 비식별 검토와 공개 범위 결정(C-9). R4(CR-P7A-04) 포함 | P7A-T6의 최종 보안 점검 결과와 U1 결정 자료를 보고받은 후 사용자가 별도로 결정(충족, 2026-11-28 결정) |
| P7A-T9 합성 Fixture와 Git 제외 구성(추가 Task, 2026-11-28 U1 승인) | U1 결정(충족) |
| P7A-T10 Git 제외를 반영한 격리 사본의 전체 Mock(추가 Task, 같은 승인) | P7A-T9 완료 |
| P7A-T11 `code-review-agent`의 Fixture 검증 범위 독립 리뷰(추가 Task, 같은 승인) | P7A-T9 완료 |
| P7A-T12 변경 파일과 최종 Push 후보의 보안 재점검(추가 Task, 같은 승인) | P7A-T10·T11 완료, U1 결정 |
| U7A-2 첫 Push (**7A 완료 범위 밖, 별도 승인**) | 별도 승인, C-9 해결(2026-11-28), 점검 이후 생성·수정한 파일을 포함한 최종 보안 점검, Phase 0의 Git 초기화와 GitHub 연동, 아래 "첫 Push 전 필수 조건"(미수행) |
| Workflow 파일의 Commit·Push (**7A 완료 범위 밖, 별도 승인**) | 별도 승인, U7A-2 완료, Workflow 구현과 Mock 검증 완료 |
| GitHub에서의 Workflow 실행 (**7A 완료 범위 밖, 별도 승인**) | 별도 승인. `MOCK_CI_ENABLED`는 7A에서 설정하지 않음 |

  - **A-4 (Mock CI분 해결, 2026-11-28)**: 러너, 성공 조건, 결과 표시 등 Mock CI 기준은 Guide 16.4절. 실제 API CI의
    Blocked·미판정 처리와 선언한 `미판정`의 pytest 결과가 FAILED인 처리(2026-11-27 결정)는 Phase 7B에서 재검토
  - **C-9 (해결, 2026-11-28 U1)**: 비공개 저장소 유지(공개 전환은 별도 승인), 수집 JSON은 로컬 유지·Git 제외,
    `.mcp.json`은 Git 제외와 예시 파일 제공, `SESSION_HANDOFF.md` 제외, 커밋 작성자는 noreply 이메일(사용자 설정).
    상세는 Guide 0.6절 C-9와 `docs/review/phase7a-security-review.md` 8절. 이 결정은 Commit·Push의 승인이 아님
  - **첫 Push 전 필수 조건**(사용자 직접 수행, **미수행**. Guide 16.4절): (1) 첫 커밋 전에 noreply 이메일 설정(U1-4)
    (2) `git status --ignored`와 `git add -n .`으로 실제 포함·제외 목록 확인(`docs/review/phase7a-security-review.md`
    7절, 대조 대상은 9.4절). 조건의 충족은 Push 승인이 아니며 첫 Push 자체는 별도 승인
- 산출물
  - `automation/reporting/`(결과 집계, 업로드 게이트, Slack 메시지·발송 코드)
  - `.github/workflows/mock-ci.yml`
  - 검증 버전 고정 파일
  - 테스트용 `PyYAML`: `requirements.txt` 반영과 프로젝트 `.venv` 추가·설치(D5 승인, 2026-11-28)
  - `automation/tests/mock/`의 검증
  - U1 처리(2026-11-28 승인): API-001 합성 Fixture 6개와 README, 구조 확인 테스트, `.gitignore` 보완,
    `.mcp.json.example`
  - 리뷰·보안 점검 기록(`docs/review/phase7a-code-review.md`, `docs/review/phase7a-security-review.md`)
- 검증 방법(Guide 16·20.3절)
  - Task·Phase 단위 Mock 검증. Slack 등 외부 전송 대체, 실행 종류 표시, 마스킹, 실패 시 후속 단계 수행 구성 확인.
    pytest 종료 코드만으로 성공을 판단하지 않는지 확인
  - R1·R2 수정(P7A-T7, Guide 16.4절 "리포트 출처", "CI 환경 파일"): 업로드 게이트가 이번 실행에서 생성한 리포트만
    통과시키는지, pytest 단계의 프로세스에 `GITHUB_OUTPUT` 등 후속 단계에 영향을 주는 환경변수가 전달되지 않는지
    Mock 검증. 환경변수 미전달은 완전한 방어가 아니며 코드 리뷰가 1차 방어선
  - P7A-T8: `code-review-agent`가 R1·R2 수정을 독립 재검증
  - 성공 조건(Guide 16.4절): pytest 종료 코드 0, JUnit XML 정상, 테스트 1건 이상, 실패·오류·skip 0, 대상 TC 36,
    **필수 Mock 테스트의 누락·부분 실행 없음**, 업로드 게이트 통과
  - **Mock 테스트(코드 검증) 결과와 실제 QA TC 36건의 `미실행` 상태를 구분**해 표시하며 Mock 결과를 QA Result로
    집계하지 않는지 확인. 알림의 QA Result별 건수와 `미판정`·`미실행` 구분은 Guide 16.3절
  - Workflow 구성 확인: 트리거와 `MOCK_CI_ENABLED` 조건, `schedule` 없음, 러너 `ubuntu-24.04`·Python 3.12,
    Artifact는 Mock `report.html`·`junit.xml`만(보관 7일), Webhook 미연결, GitHub Actions의 커밋 SHA 고정
  - Slack 발송 코드의 비활성(코드 상수)과 실행 도구의 미리보기 전용 확인
  - 보안 점검: P7A-T4 이후 생성·수정한 파일도 최종 보안 점검에 포함
  - U1 처리(P7A-T9~T12, 2026-11-28 승인): TC 기대결과·판정 기준·선정 범위·원본 Sample 불변, Git 포함·제외를 반영한
    격리 사본의 전체 Mock(T10), Fixture 전환의 검증 범위 축소 여부 독립 리뷰(T11), 변경 파일과 최종 Push 후보의 보안
    재점검(T12)
  - GitHub·Linux에서의 동작은 7A에서 검증하지 않으며 `미검증`으로 보고
- 완료 기준(Guide 16.4·20.2·20.3절)
  - P7A-T0~T12 완료(추가 Task T7 R1·R2 수정, T8 독립 재검증, T9~T12 U1 처리와 검증 포함, 2026-11-28 승인)와 Phase
    통합 Mock 검증 완료
  - U1(C-9 결정, 2026-11-28 결정)
  - 사용자의 Phase 완료 승인
  - 첫 Push, Workflow Push, GitHub에서의 실행은 **7A 완료에서 제외**하고 별도 승인을 받음. 이 완료는 Push 완료,
    CI 활성화, Slack 발송, 실제 API 실행이나 정기 실행의 승인이 아님
- 완료 기준 충족 확인(2026-11-28)

| 완료 기준 | 확인 | 근거 |
|---|---|---|
| P7A-T0~T12 완료 | [x] | Shrimp `list_tasks`: completed 60, pending 0, in_progress 0(T0~T12와 U1 모두 completed, 메인 세션 확인) |
| Phase 통합 Mock 검증(완료 직전 전체 Mock 포함) | [x] 로컬 Mock 기준 | P7A-T10 전체 Mock 4213건 통과, 36건 선택 해제. 이후 변경은 Fixture README 설명과 문서이며 관련 135건 재실행 통과. 완료 승인 처리에서는 코드 수정과 전체 Mock 재실행 없음 |
| U1(C-9 결정) | [x] | `docs/review/phase7a-security-review.md` 8절 |
| 사용자의 Phase 완료 승인 | [x] | 2026-11-28, T0~T12 완료 범위(같은 문서 10.1절) |

  - 위 확인에 포함되지 않으며 **미검증·미승인**: GitHub·Linux 실행, 실제 Git 동작, 첫 Push·Workflow Push, CI 활성화,
    실제 API, Slack 발송. 전송 0건은 차단 장치와 그 Mock 검증에 근거하며 네트워크를 계측하지 않음
- 비코드 작업

| 비코드 작업 | 담당자 | 완료 기준 | 증적(인증 정보 제외) |
|---|---|---|---|
| A-4 결정(완료, 2026-11-28 Mock CI분) | 사용자 | Mock CI의 러너와 Blocked·미판정 처리 기준 결정 | 결정 일자와 내용(Guide 16.4절) |
| U1 = U7A-1 비식별 검토와 공개 범위 결정(C-9). 보안 점검 결과 보고 후 결정(완료, 2026-11-28. R4 수용과 로컬 사본 삭제는 아래 "완료 승인 시 결정") | 사용자 | `docs/api-samples/`와 `.mcp.json` 절대 경로의 검토 결과, 저장소 공개 범위가 최종 결정됨. 필요한 비식별 조치의 처리 방향 확정. 공개 범위에 따른 Artifact 접근 범위(R4, CR-P7A-04)를 함께 결정 | 검토 일자, 결과 요약, 공개 범위(실제 값 미기재) |
| U7A-2 첫 Push (**7A 완료 범위 밖, 별도 승인**) | 사용자 | C-9 해결 후 첫 Push에 제외 대상 파일이 포함되지 않음 | Push된 파일 목록 확인 결과(토큰 미포함) |
| Workflow 파일의 Commit·Push (**7A 완료 범위 밖, 별도 승인**) | 사용자 | 구현된 파일이 원격 저장소에 반영됨 | 반영 확인 결과 |
| Slack Webhook 준비와 Secrets 등록(필요 시) (**7A 완료 범위 밖, 실제 발송은 별도 승인**) | 사용자(초안 제안) | 필요한 Secret 이름이 등록됨. 실제 발송 시점은 별도 확인 | 등록한 이름 목록(값 제외) |

  - 사용자 수행 항목은 Shrimp Task로 관리하며 **메인 세션**이 증적 확인 후 상태를 갱신한다(Guide 0.4절).
  - 원본 JSON은 읽기 전용이다. U1-2 결정(2026-11-28)에 따라 원본은 수정하지 않고 로컬에 유지하며 Git에서 제외하고,
    Mock에 필요한 API-001 응답은 합성 Fixture를 사용한다(Guide 11.3절). 원본이 바뀌면 Fixture를 다시 확인한다.
- 재검토 사항(필수): CI 활성화와 CI 리포트(Artifact) 업로드 전에 민감정보 노출의 잔여 위험을 재검토한다.
  Workflow에서는 직접 출력 우회, `--capture=sys`, `--debug`를 사용하지 않는다(Guide 14.1절, 2026-11-27 결정). 필수
  검토 항목 P1~P9(터미널·CI 로그의 로컬 경로·계정명 P4 포함)를 함께 검토한다(2026-11-28 승인)
- CI 활성화 전 필수 검토(2026-11-28 승인, `MOCK_CI_ENABLED` 설정 전. Guide 16.4절, 14.1절 P1~P9·R1~R7과 함께
  확인): **CI-1**(코드 리뷰 R3, CR-P7A-03) Push·Pull Request는 해당 ref의 Workflow가 실행되어 작성자가 활성화
  조건과 게이트를 바꿀 수 있음(추정). fork Pull Request의 Workflow 승인 설정과 브랜치 보호를 검토. 상태: **미검토**
- P1~P9 검토 상태 기록: P1~P9의 검토 상태와 후속 처리 조건은 `docs/review/phase7a-security-review.md`에 기록한다
  (2026-11-28 승인). 검토 상태의 기록은 위험의 수용이나 해결을 뜻하지 않는다
- `trust_env=False`(해결, 2026-11-28): Base API Client가 환경의 Proxy·netrc·CA 설정을 사용하지 않는 설정은 Mock CI
  러너 결정 후에도 **유지**하며 Phase 7B에서 재검토한다(Guide 16.4절. 2026-11-27의 "CI 러너를 결정할 때 재검토"에
  따른 결과)
- 결정 사항(2026-11-28, D1~D7과 추가 조건, Guide 16.4절)
  - Artifact: Mock `report.html`·`junit.xml`만, 보관 7일, 저장소 권한자 접근
  - GitHub Actions의 실제 실행 결과: 7A 완료 증적에서 제외(별도 승인). 그때까지 GitHub·Linux 동작 미검증
  - Mock 알림의 실제 Slack 발송: 하지 않음(발송 비활성, 미리보기만). 실제 발송은 별도 승인
- 결정 사항(2026-11-28 추가 승인, 코드 리뷰 R1~R4 권장안. 여기의 R1~R4는 `docs/review/phase7a-code-review.md`의
  CR-P7A-01~04이며 Guide 14.1절의 잔여 위험 R1~R7과 다름)
  - R1·R2: 수정(P7A-T7) 후 `code-review-agent`의 독립 재검증(P7A-T8)
  - R3: CI 활성화 전 필수 검토 CI-1로 기록
  - R4: U1에서 별도로 결정하기로 함. U1-1은 비공개 유지(공개 전환은 별도 승인)이며, Artifact 접근 범위는 완료 승인
    시 수용(2026-11-28, 아래 "완료 승인 시 결정")
  - P1~P9의 검토 상태와 후속 처리 조건 기록, `trust_env=False` 유지와 Phase 7B 재검토
  - 진행 범위: 이후 P7A-T6의 통합 검증·최종 보안 점검까지 진행하고 U1 결정 자료를 보고한 후 **중단**
  - 절차 편차(Git 명령, Agent 권한 범위 위반)의 재발 방지는 Guide 0.4절 "절차 편차와 재발 방지", 발생 기록은
    `docs/review/phase7a-code-review.md`를 따름. 이 규칙은 도구가 강제하지 않음
- 결정 사항(2026-11-28, U1-1~U1-8. 원문은 `docs/review/phase7a-security-review.md` 8절)
  - U1-1: 비공개 저장소 유지. 공개 전환은 별도 승인
  - U1-2: 수집 JSON 33개는 로컬 원본 유지·Git 제외. Mock에 필요한 API-001 응답 6개는 합성 Fixture(실제 식별값은
    가상 값, 구조·타입·검증 조건 유지, 합성 데이터 명시)
  - U1-3: `.mcp.json` Git 제외와 예시 파일, 기존 Shrimp MCP 연결 유지
  - U1-4: noreply 이메일 사용. Git 설정은 사용자가 첫 커밋 전에 수행
  - U1-5·U1-6: `SESSION_HANDOFF.md` 제외, `.claude/`·`docs/review/`·테스트 포함(민감정보 노출 재확인), `.gitignore`
    보완
  - U1-7: 삭제 대상 경로와 이 프로젝트 생성 여부를 확인해 보고. **로컬 사본의 삭제는 별도 승인 후**
  - U1-8: 비공개 저장소와 현재 게이트 조건에서 P5·P7의 잔여 위험 수용. **CI 활성화 전 재검토**
  - U1 승인은 실제 API 호출, Slack 발송, CI 활성화, Git 명령, Commit, Push의 승인이 아님
- 완료 승인 시 결정(2026-11-28, 원문 요지와 처리 결과는 `docs/review/phase7a-security-review.md` 10절)
  - Phase 7A: T0~T12 완료 범위로 완료 승인(추가 Task 포함)
  - R4(CR-P7A-04): 비공개 저장소의 읽기 권한자가 Artifact를 열람하는 조건으로 **수용**. 공개 전환 시에는 별도로
    재검토(Guide 16.4절)
  - DEL-1~DEL-4 조건부 삭제 승인: DEL-1(scratchpad 내용, 디렉터리 유지)·DEL-2·DEL-3 삭제, DEL-4는 사용 중이 아님을
    확인할 수 없어 삭제하지 않음. 원본 Sample, 최신 Mock 리포트, 코드·테스트의 해시는 삭제 전후 동일
  - U1-4 noreply 이메일 설정과 실제 Git 포함·제외 목록 확인은 사용자가 직접 수행하며 첫 Push 전 필수 조건으로
    유지(미수행)
  - 기존 잔여 위험과 CI 활성화 전 필수 검토 조건 유지
  - 실제 API 호출, Slack 발송, CI 활성화, Git 명령, Commit, Push, 다음 Phase 착수는 승인하지 않음
- 작업 시간(2026-11-28, 완료 승인 요청 전까지의 기록)

| 구분 | 시작~종료 | 비고 |
|---|---|---|
| Phase 7A(계획~) | 11:55~17:00 | 승인 대기·결정 대기(U1 결정 대기 13:45~15:46 포함)와 사용 한도 중단(16:11~16:51) 포함 |
| P7A-T12 | 16:07~16:53 | 사용 한도 중단 후 재개 |

- 미확정 사항(7A 완료 후에도 유지): CI-1(미검토), Guide 14.1절 P1~P9·R1~R7 중 U1-8(P5·P7 수용, CI 활성화 전 재검토)
  외 항목의 처리 결정, 7A 완료 범위 밖 항목(첫 Push, Workflow Push, GitHub 실행, Slack 발송)의 수행 시점,
  `MOCK_CI_ENABLED` 설정의 담당과 시점(문서에 정해져 있지 않음). 첫 Push 전 필수 조건 2건은 미수행

#### Phase 7B: 실제 API 정기 실행 활성화

- 구분: CI 및 Slack 연동(정기 실행 활성화)
- 구현 범위: 승인된 범위·조건의 schedule(목표 매일 08:00 KST, cron `0 23 * * *`)과 수동 실행 활성화. 승인
  범위를 넘는 실행은 하지 않음
- 대상 TC (구현 배정): `없음`
- 활성화 필수 조건: 민감정보 노출 검증을 포함한 전체 Mock 검증과 잔여 위험의 재검토(Guide 14.1·20.4절,
  2026-11-27 결정), `group_id`의 전체 출력 경로 노출 보완·검증(Guide 0.6절 19번, CI 리포트 업로드 전 포함,
  2026-11-27 결정), Guide 14.1절 필수 검토 항목 P1~P9와 R1~R7의 검토·처리 결과 기록(Guide 0.6절 15·20번, CI
  활성화·리포트 업로드·외부 공유 전. P6의 2026-11-28 이전 리포트·사본 삭제·점검 포함, 2026-11-28 승인)
- 대상 TC (검증 참조): 정기 실행 **후보**(선정 문서 2·6절). 실행 범위는 단계 4에서 승인(미승인)
  - 기본 22건: TC-API-001, 002, 007, 008, 009, 010, 012, 014, 016, 017, 018, 019, 020, 021, 022, 023, 024, 025,
    027, 030, 034, 035
  - 핵심 7건(조건 충족 후 우선 편입): TC-API-003, 031, 032, 033, 038, 039, 040
  - 검토 7건(조건 확인·코드 검증 후 편입 검토): TC-API-011, 013, 015, 026, 028, 036, 037
- 의존성(선행 조건)
  - Phase 착수 조건: Phase 6의 실제 API 검증 완료 승인, Phase 7A 완료 승인(`plan_task` → 계획 승인 →
    `execute_task`, Guide 0.4절. Task 생성은 정기 실행의 승인이 아님)
  - Task 착수 조건: 실행 승인 단계 4 Task는 A-2·A-3 해결과 아래 공통 조건 1~6 및 대상별 추가 조건의 충족 확인
    후(공통 조건 7 "사용자의 실행 승인"은 이 Task에서 받음), **정기 실행 활성화 Task는 실행 승인 단계 4 후**. A-2·A-3 결정과 조건 확인 Task는 Phase 착수 후 가능
  - 선정 문서 6절 공통 조건 7개(호출·정기 실행 허용과 이용약관, 인증·계정·Secrets, 호출·재시도 상한과 비교
    대상 수, 코드 리뷰·실행 검증 승인, GitHub Actions 접근 가능 여부, 민감정보 미노출, 사용자 실행 승인)과
    대상별 추가 조건. 공통 조건 4는 Mock 승인만으로 충족한 것으로 보지 않음
  - **A-2 (정기 CI 활성화 전, 미해결)**: 선정 문서 6절 조건 4의 의미와 단계 4의 선행 승인. 권장 방향 [미확정]:
    승인 1과 승인 3
  - **A-3 (정기 CI 활성화 전, 미해결)**: 활성화 전 "실제 API 검증 완료"의 범위. 권장 방향 [미확정]: 편입 대상 TC
    기준, N/A가 지속되는 TC의 처리 정의
  - Guide 0.6절 실행 전 확정 사항 11·12번(러너·Artifact, Workflow 기준)의 실제 API CI 적용분
  - **A-4의 실제 API CI분 (재검토)**: Blocked·미판정의 Workflow 성공·실패 처리 기준과 선언한 `미판정`의 pytest
    결과가 FAILED인 처리(Guide 0.6절 A-4, 16.3절). Mock CI 기준(16.4절)을 그대로 적용한다고 보지 않음
  - Phase 7A 완료에는 첫 Push, Workflow Push, GitHub에서의 실행이 포함되지 않는다(별도 승인, Guide 16.4절). 7A 완료
    승인만으로 이 항목들이 끝났다고 보지 않음. 수행 시점은 문서에 정해져 있지 않음
  - **CI-1 (CI 활성화 전 필수 검토, 미검토)**: fork Pull Request의 Workflow 승인 설정과 브랜치 보호 검토(Guide
    16.4절, 7A 절 참조). 검토 시점은 Guide 16.4절의 CI 활성화 전(`MOCK_CI_ENABLED` 설정 전)이며 Phase 7B의
    선행 조건에도 포함
- 재검토 사항: Base API Client의 `trust_env=False`(Mock CI 러너 결정 후에도 유지)를 Phase 7B에서 재검토한다(Guide
  16.4절, 2026-11-28 승인)
- 산출물: 활성화된 Workflow 설정(필요한 코드 변경은 승인된 Task 범위), 활성화 승인 기록(범위·조건)
- 검증 방법: 변경 코드의 Mock 검증, 승인 범위와 Workflow 설정의 일치 확인, CI 접근 가능 여부 확인(승인된 범위의
  실제 호출), Artifact·로그의 민감정보 미노출 확인
- 완료 기준: 실제 실행 조건 충족 및 사용자 승인(단계 4)에 따른 활성화(Guide 20.2절 "CI 활성화"). 범위·조건이
  바뀌면 재승인 전에는 실행하지 않음
- 비코드 작업

| 비코드 작업 | 담당자 | 완료 기준 | 증적(인증 정보 제외) |
|---|---|---|---|
| A-2·A-3 결정 | 사용자 | 선행 승인과 검증 완료 범위가 결정됨 | 결정 일자와 내용 |
| 인증 Secrets 등록 | 사용자(초안 제안) | 확정된 인증 방식의 Secret이 등록됨 | 등록한 이름 목록(값 제외) |
| GitHub Actions 접근 가능 여부 확인 | 미지정 | 승인된 범위에서 확인. 접근 제한 시 우회하지 않고 보고 | 확인 일자와 결과 |
| 실행 승인 단계 4 | 사용자 | 실행 범위와 조건을 명시해 승인 | 승인 일자, 범위, 조건 |
| 정기 실행 활성화 조작 | 미지정(Developer Agent는 수행하지 않음) | 승인 범위대로 활성화됨 | 설정 상태 확인 결과 |

- 미확정 사항: 실제 API CI의 러너, Artifact 보관 정책, Blocked·미판정 처리(Mock CI분은 Guide 16.4절), 인증 세션
  관리·만료 판별·갱신, 활성화 조작과 접근 확인의 담당

## 6. API·TC 매핑표

### 구현 배정

| Phase | 대상 API ID | 구현 배정 TC ID (TC-API-) | TC 수 | 필요 구성 요소 | 의존 Phase |
|---|---|---|---|---|---|
| 1 | API-001 | 001, 002, 003 | 3 | API-001 Client, 구조·타입 검증, 테스트 | 0 |
| 2 | API-002 (선행 API-001) | 007, 008, 009, 010, 011, 012, 013, 014, 015, 034 | 10 | API-002 Client, 구조·타입·중복·건수 검증, 테스트 | 1 |
| 3 | API-003 (선행 API-001, 002) | 016, 017, 018, 019, 020, 021, 022, 023, 024, 025, 026, 027, 028, 035, 036, 037 | 16 | API-003 Client, 상세 검증, 비교 대상 선정·집계, 테스트 | 2 |
| 4 | API-001~003 | 030, 031, 032, 033, 038, 039, 040 | 7 | 연계·정합성 비교 검증, 테스트 | 3 |
| 합계 | | | **36** | | |

- 합계 확인: 구현 배정 36건(3 + 10 + 16 + 7) = 구현 대상 36건. **중복 0건, 누락 0건**
- 확인 방법: 선정 문서 2절의 TC ID 36개와 TC 문서 "TC 목록"의 ID 36개(001~003, 007~028, 030~040)를 ID 단위로
  대조하고, 위 표의 Phase별 목록과 다시 대조했다. 선정 문서 5절의 단계별 목록(3 / 10 / 16 / 7)과도 일치한다.
- 선정 문서의 집계(분류 22 / 14 / 0, CI 구분 22 / 7 / 7, P0·P1 30 / 6)는 2절 표의 행과 일치한다.

### TC ID별 대조 결과

| TC-API- | Phase | TC-API- | Phase | TC-API- | Phase |
|---|---|---|---|---|---|
| 001 | 1 | 015 | 2 | 027 | 3 |
| 002 | 1 | 016 | 3 | 028 | 3 |
| 003 | 1 | 017 | 3 | 030 | 4 |
| 007 | 2 | 018 | 3 | 031 | 4 |
| 008 | 2 | 019 | 3 | 032 | 4 |
| 009 | 2 | 020 | 3 | 033 | 4 |
| 010 | 2 | 021 | 3 | 034 | 2 |
| 011 | 2 | 022 | 3 | 035 | 3 |
| 012 | 2 | 023 | 3 | 036 | 3 |
| 013 | 2 | 024 | 3 | 037 | 3 |
| 014 | 2 | 025 | 3 | 038 | 4 |
| | | 026 | 3 | 039 | 4 |
| | | | | 040 | 4 |

### 검증 참조

| Phase | 참조 범위 | 참조 TC | TC 수 | 승인 상태 |
|---|---|---|---|---|
| 5 | 구현 대상 전체의 Mock 통합 검증·코드 리뷰 | 위 구현 배정 36건 | 36 | 승인(단계 1, 2026-11-28, Mock 기반으로만). Phase 5 완료 |
| 6 | 실제 API 검증 후보 | 위 구현 배정 36건 | 36 | 미승인(단계 2) |
| 7A | Mock 기반 CI 실행 범위(초안 제안) | 위 구현 배정 36건 | 36 | 선행 단계 1 승인(2026-11-28, Mock 기반). 7A 완료(2026-11-28), CI 활성화 미승인 |
| 7B | 정기 실행 후보(CI 구분별) | 기본 22 / 핵심 7 / 검토 7 | 36 | 미승인(단계 4) |

- 검증 참조는 구현 배정 합계에 포함하지 않으며, 실제 API 호출이나 CI 실행의 승인이 아니다.
- 참조 TC는 모두 구현 배정된 TC다.
- TC별 Priority·분류·CI 구분·실행 조건은 선정 문서를 참조하며 복제하지 않는다.

## 7. Definition of Done

| 구분 | 완료 기준(Guide 20.2절) | 적용 Phase |
|---|---|---|
| Task 완료(코드 구현) | 코드 구현 및 Task 단위 Mock 검증 완료 | 0~5, 7A |
| Phase 완료(코드 구현·Mock) | Phase의 Task 완료, 해당 기능·선행 의존성의 Phase 통합 Mock 검증, 완료 직전 전체 Mock 1회 통과 | 0~4, 7A |
| 전체 구현 완료 | 전체 회귀·통합 Mock 검증, 코드 리뷰, 보안 검증 완료 | 5 |
| 실제 API 검증 완료(Task) | 승인된 실제 API 실행 및 결과 확인, 검증 목표 충족 | 6 |
| 실제 API 검증 Phase 완료 | 실제 API 검증 Task가 모두 검증 목표를 충족해 완료 | 6 |
| CI 활성화 | 실제 실행 조건 충족 및 사용자 승인(단계 4) | 7B |
| 비코드 작업 | 담당자의 수행과 이 문서의 완료 기준·증적 | 0, 5, 6, 7A, 7B |

- 검증 절차: Guide 20.1·20.3절, 자체 점검: Guide 21절
- 모든 Phase의 사용자 수행 항목은 Shrimp Task로 관리한다. 사용자가 직접 수행하고 **메인 세션**이 완료 기준과
  증적을 확인한 후 상태를 갱신하며, Developer Agent는 대신 수행하거나 완료 처리하지 않는다(Guide 0.4절).
  "초안 제안"으로 표시한 담당자와 비코드 작업의 완료 기준은 ROADMAP 승인으로 확정한다.
- Phase 완료는 완료 기준 충족을 확인해 사용자가 승인하며, 승인 후 Roadmap Agent가 상태를 갱신한다.
- **Mock 검증 완료를 실제 서비스 검증 완료로 보지 않는다.** 검증 커버리지는 실제 검증에서 Pass 또는 Fail로
  판정한 항목만 집계한다.
- 코드 작성만 끝난 상태는 완료가 아니며 `Mock 검증 전`으로 보고한다.

### 실행 승인 단계

| 단계 | 승인 | 관련 Phase | 선행 조건 | 상태 |
|---|---|---|---|---|
| 1 | Mock 기반 코드 구현 및 통합 검증 승인 | 5 (6, 7A의 선행) | 전체 Mock 통합 검증과 코드 리뷰 결과 | **승인(2026-11-28, Mock 기반으로만)** |
| 2 | 최초 실제 API 실행 승인 | 6 | 단계 1, 실제 실행에 필요한 조건 충족 | 미승인 |
| 3 | 실제 API 검증 결과 및 코드 안정성 승인 | 6 | 단계 2에 따른 실행 결과 | 미승인 |
| 4 | 실제 API 정기 CI 활성화 승인 | 7B | 실제 API 검증, 선정 문서의 실행 조건 충족 | 미승인 |

- 각 승인은 사용자 승인이며 앞 단계의 승인은 뒤 단계를 대신하지 않는다. 단계 3은 단계 2의 선행 조건이 아니다.
- 단계 1(2026-11-28)은 Mock 기반 코드 구현·통합 검증에 대해서만 승인됐다. 단계 2~4는 미승인이며 **실제 API 실행과
  CI 활성화 차단을 유지**한다. 단계 1 승인만으로 선정 문서 6절의 "자동화 코드 리뷰·실행 검증 승인"을 충족한 것으로
  보지 않는다(Guide 0.2절).
- 실제 API 실행, CI 활성화, CI 리포트 업로드, 리포트 외부 공유 전에는 Guide 14.1절 P1~P9·R1~R7의 검토가 필수다.

## 8. 리스크 및 확인 필요 사항

### 미결 사항 배치 (Guide 0.6절)

| ID | 항목 요약 | 해결 시점 | 배치 Phase | 조건 구분 | 상태 |
|---|---|---|---|---|---|
| C-10 | Python 설치 및 버전 | 공통 기반 구축 착수 전 | 0 | Task(설치·`.venv`·코드 구현) | 해결: 결정(2026-11-26), `.venv` 교체 완료(2026-11-27) |
| C-7 | 조건부 검증 규칙의 대상 TC 한정 | 코드 구현 전 | 0 | Task(코드 구현) | 결정 완료·Guide 반영(2026-11-26), 적용 대상 TC 코드는 Phase 1 이후 |
| C-1 | 실제 호출의 코드 차단 | 공통 기반 구축, TC 코드 실행 전 | 0, 1 | Task(TC 코드 실행) | 해결: 구현·Mock 검증 완료(2026-11-27) |
| C-8 | `.gitignore`, `.env.example` | Git 초기화 전 | 0 | Task(파일 보완·Git 초기화) | 해결: 파일 보완과 Git 초기화·제외 확인 완료(2026-11-27) |
| C-9 | 비식별 검토, `.mcp.json` 절대 경로 검토, 저장소 공개 범위 | 첫 Push 전 | 7A | Task(첫 Push), 7A 완료(U1) | 해결(2026-11-28, U1): 비공개 유지(공개 전환 별도 승인), 수집 JSON·`.mcp.json` Git 제외, noreply 이메일(사용자 설정). T12 보안 재점검 완료(2026-11-28, 최종 Push 후보 128개에서 실제 민감값 0건), 7A 완료 승인(2026-11-28). 첫 Push 전 필수 조건(사용자 직접 수행: noreply 이메일 설정, `git status --ignored`·`git add -n .` 확인)은 미수행. 첫 Push는 7A 완료 범위 밖, 별도 승인 |
| C-5 | TC-API-011 빈 목록 | API-002 구현 전 | 2 | Phase | 해결: TC 기준 적용 결정, 선정 문서·시트 탭 수정(2026-11-27) |
| C-6 | TC-API-026 표현 차이 | API-003 구현 전 | 3 | Phase | 해결: TC 기준 적용 결정, 선정 문서·시트 탭 수정(2026-11-27) |
| C-11 | 전체 코드 리뷰 담당 | 전체 Mock 통합 검증 전 | 5 | Task(통합 검증·리뷰), 구성안·검토 범위 승인은 Phase | 해결: `code-review-agent` 리뷰, `automation-developer-agent` 수정 결정(2026-11-27). 구성안·검토 범위 승인(2026-11-27) |
| L-1~L-4 | 실행 승인 기록, 조건 구분, 적용 시점, 확정 | 실제 API 실행 전 | 6 | Task(실제 API 호출) | 미해결 |
| A-4 | CI 러너와 Workflow 처리 기준 | CI 및 Slack 연동 착수 전 | 7A (실제 API CI분 재검토는 7B) | Task(CI·Slack 코드 구현) | Mock CI분 해결(2026-11-28, Guide 16.4절). 실제 API CI의 Blocked·미판정, 선언한 `미판정`의 FAILED 처리는 7B에서 재검토 |
| A-2, A-3 | 단계 4의 선행 승인, 검증 완료 범위 | 정기 CI 활성화 전 | 7B | Task(단계 4 승인·활성화) | 미해결 |

### 문서 간 차이·구성 불일치·미확정

| 항목 | 구분 | 근거 | 영향 Phase | 확인 시점 |
|---|---|---|---|---|
| TC-API-028 선정 문서 요약에 빈 목록·유효 대상 0건 기준이 없음 | 문서 간 차이(요약 범위) | 선정 문서 2절은 "전 대상 null·빈 배열 N/A"만 기재. TC 문서와 Guide 11.2절은 빈 Array N/A, 유효 대상 0건 Blocked 포함 | 3 | 문서에 정해져 있지 않음(API-003 구현 전 확인 권장) |
| API-002 → API-003 호출 의존 | 미확정 | API 목록·SAMPLE-008 관찰은 `미확인`, TC 문서는 테스트 입력 확보 순서로 정의 | 3, 4 | 문서에 정해져 있지 않음 |
| 환경 문제 확인 방법("정상 응답 확보" 판별 기준은 Guide 8.5절로 결정, 선정 문서 7절 7번은 미갱신) | 미확정 | Guide 8.2·8.5절, 선정 문서 7절. Blocked 판정에 영향 | 0~4, 6 | 실제 실행 전(코드 단계에서 필요해지면 확인 요청) |
| 인증 방식·환경변수 이름·인증 만료 판별 | 미확정 | Guide 8.2·12절 | 0, 6, 7B | 실제 실행 전(변수 이름의 시점은 미정) |
| 실행 설정(Timeout, Retry, 상한, 간격, 비교 대상 수) | 미확정 | Guide 6·7절 | 0, 3, 4, 6, 7B | 실제 실행 전 |
| 요청 재현 조건(Header, Referer, 숫자 Query Key, SAMPLE-009) | 미확정 | Guide 6절, 선정 문서 7절 | 1~3, 6 | 실제 실행 전 |
| `[제안]` 코드 추적 표현, 추가 라이브러리 | 미확정 | Guide 1·5.4절 | 0, 1 | 구현 시 승인 |
| 로그 저장 경로·포맷·보관 | 미확정 | Guide 13절 | 0, 6, 7 | 문서에 정해져 있지 않음 |
| 민감정보 노출·실행 차단의 잔여 위험(R1~R7)과 필수 검토 항목(P1~P9) | 미확정(잔여 위험). P5·P7은 비공개 저장소와 현재 게이트 조건에서 수용(U1-8, 2026-11-28, CI 활성화 전 재검토), 그 밖은 처리 미결정. P1~P9의 검토 상태와 후속 처리 조건은 `docs/review/phase7a-security-review.md`에 기록하며 검토 상태의 기록은 위험의 수용·해결이 아님 | Guide 14.1·16.4절, 0.6절 15·20번, `docs/review/phase5-code-review.md`, `docs/review/phase7a-security-review.md` | 6, 7A, 7B | 실제 API 실행, CI 활성화, CI 리포트 업로드, 리포트 외부 공유 전. P6은 첫 Push(C-9)·업로드·공유 전 |
| CI-1: Push·Pull Request 작성자가 활성화 조건·게이트를 바꿀 수 있음(코드 리뷰 R3, CR-P7A-03) | 미확정(추정, 미검토) | Guide 16.4절, `docs/review/phase7a-code-review.md` | 7A, 7B | CI 활성화 전(`MOCK_CI_ENABLED` 설정 전) |
| Artifact 접근 범위(코드 리뷰 R4, CR-P7A-04) | 수용(2026-11-28, 비공개 저장소의 읽기 권한자 열람 조건). 공개 저장소의 접근 범위는 추정이며 미검증 | Guide 16.4절, `docs/review/phase7a-code-review.md` | 7A, 7B | 저장소 공개 전환 시 별도 재검토 |
| 첫 Push 전 필수 조건: noreply 작성자 이메일 설정(U1-4), 실제 Git 포함·제외 목록 확인 | 미수행(사용자 직접 수행), 실제 Git 동작 미검증 | Guide 16.4절, `docs/review/phase7a-security-review.md` 9.3·10.1절 | 7A(완료 범위 밖), 7B | 첫 Push 전 |
| `google-sheets-setup.md`가 미사용 `api-spec-generator`를 기준으로 설명 | 구성 불일치 | 해당 문서 서두·`SHEETS_WRITE_PREFIX`, `CLAUDE.md` 미사용 Agent | 없음(조회 명령은 사용 가능) | 문서에 정해져 있지 않음 |
| CI 접근 확인(실제 호출)의 승인 범위와 최초 실행 위치 | 미확정 | Guide 0.2절, 선정 문서 6절 5번(L-2, L-3) | 6, 7A, 7B | 실제 API 실행 전 |
| Secrets 등록, 접근 확인, 활성화 조작의 담당 | 미확정 | 문서에 담당 지정 없음(Developer Agent는 Secrets 등록·CI 실행·활성화 금지) | 7A, 7B | 문서에 정해져 있지 않음 |
| 참조 JSON의 심볼릭 링크 여부와 내용 | 미확인 | 이번 작성에서는 링크 여부를 확인할 수 없어 내용 미열람. 해시는 승인 기록과 일치. 이후 확인 수단으로 `find docs/api-samples -type l` 허용(2026-11-26) | 0~4 | 구현 시 JSON을 읽기 전(경로 확인) |

### 잔여 리스크 (선정 문서 8·9절)

- TC 미연결: RI-API-003, 009, 014. 핵심 위험 미검증: RI-API-003, 004, 009, 010, 014, 015
- 선행 API 하나의 실패로 다수 TC가 Blocked가 될 수 있으며 반복되면 계속 미검증이다.
- 관찰 기준의 Fail은 결함 확정이 아니다.
- 실제 검증 완료 리스크는 현재 0/17(미실행)이다.

### 개선 후보

핵심 기능과 무관한 개선 사항을 기록한다. 보안 문제, 결함, 완료 기준에 영향이 있는 항목은 여기에 미루지
않는다(Guide 0.4절).

| 기록일 | 항목 | 상태 |
|---|---|---|
| 2026-11-27 | `docs/google-sheets-setup.md` 첫 문단이 미사용 `api-spec-generator`를 기준으로 설명 | 미처리 |
| 2026-11-27 | 한 번 관찰한 전체 테스트 지연(약 79초, 통상 약 19초)의 원인 미확인 | 미처리 |
| 2026-11-27 | 가짜 전송과 `--live` 동시 사용 거부가 `tests/api/conftest.py` 안에 중복 | 미처리 |
| 2026-11-27 | 옵션 없이 `tests/api`만 지정하면 전부 선택 해제되어 pytest 종료 코드가 5가 될 수 있음(미확인). CI 구성 때 확인 | 미처리 |
| 2026-11-28 | CR-R6-05: `findPathViolations` 3중 정의(상세: `docs/review/phase5-code-review.md`, 아래 CR 항목 동일) | 미처리 |
| 2026-11-28 | CR-R6-06: Mock 보조 함수 중복 | 미처리 |
| 2026-11-28 | CR-R7-01: Phase 3 통합 테스트가 Phase 4와 중복 | 미처리 |
| 2026-11-28 | CR-R7-02: 노출 검증 일부 조합이 "마스킹 적용"을 단언하지 않음 | 미처리 |
| 2026-11-28 | CR-R7-04: 경과 시간 단언이 부하에 불안정할 수 있음 | 미처리 |
| 2026-11-28 | CR-B-01: `test_non_finite_numbers`가 일부 TC의 Fail·나머지 Pass를 단언하지 않음 | 미처리 |
| 2026-11-28 | CR-B-02: Guide 20.4절의 `network_guard.py` 행과 "전체" 행이 겹침(`test_report_masking` 추가 검토 포함). 그때까지 더 넓은 "전체"를 적용 | 미처리 |
| 2026-11-28 | CR-P5C-04: 계정·호스트명이 판정 용어(`Pass` 등)와 같으면 리포트 표시가 치환됨 | 미처리 |
| 2026-11-28 | CR-P5C-05: 리포트가 하드 링크이면 다른 이름에 원문이 남음 | 미처리 |
| 2026-11-28 | Developer Agent 관찰: `--junitxml=/dev/null` 실행이 실패함 | 미처리 |
| 2026-11-28 | Developer Agent 관찰: 상위 디렉터리 실행에서 늦게 읽는 conftest와 `--html`을 함께 쓰면 INTERNALERROR | 미처리 |

## 변경 이력

| 날짜 | 변경 사유 | 상태 |
|---|---|---|
| 2026-11-26 | 최초 작성 | 초안 |
| 2026-11-26 | 사용자 검토 반영: Phase 착수 조건과 Task 착수 조건 분리, 비식별 검토(C-9)와 첫 Push를 Phase 7A로 이동(Phase 0은 Push 없는 GitHub 연동까지), 7A의 Phase 6 비종속 명시. TC 배정·범위·판정 기준·실행 승인 단계 변경 없음 | 초안 |
| 2026-11-26 | 사용자 결정 반영(C-10, C-8, C-1, C-7 확정. Phase 0의 구현 범위·산출물·검증 방법·완료 기준에 반영). 구현은 미착수. TC 36건·판정 기준 변경 없음 | 승인완료 |
| 2026-11-26 | 사용자 승인. 결정 반영: GitHub 연동은 Phase 0 유지·비공개 저장소 사용, 첫 Push와 공개 범위 최종 결정은 Phase 7A, 참조 JSON 심볼릭 링크 확인 명령 허용 | 승인완료 |
| 2026-11-27 | 사용자 승인: 실제 실행 활성화 방식을 pytest 옵션 `--live`로 확정(기본 비활성, 실행 승인 대체 아님, Mock은 항상 차단). TC 판정 기준·구현 범위·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | T2·T3 수행 결과에 맞춘 환경 현황 갱신(Python 3.12.16 `.venv`, 패키지, 제외 규칙, 예시 환경변수), 사용자 지시에 따라 C-9 검토 항목에 `.mcp.json` 절대 경로 추가. 구현 범위·판정 기준·실행 승인 단계·Shrimp Task 변경 없음 | 승인완료 |
| 2026-11-27 | 환경 현황 갱신: 사용자의 Git 저장소 초기화와 주요 경로 7건의 제외 확인 반영. 구현 범위·판정 기준·실행 승인 단계·Task 내용 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인 반영(Base API Client의 대상 제한·리다이렉트 차단, 로깅 마스킹 실행 연결, 자르기 상한 유지·마스킹 후 자르기, pytest 실패 출력·리포트 민감정보 검증)과 현재 환경·구현 현황 갱신. TC 판정 기준·구현 범위 36건·실행 승인 단계 변경 없음. Phase 완료 승인 아님 | 승인완료 |
| 2026-11-27 | 구현 현황 갱신: Base API Client와 공통 구조·타입 검증 반영(Mock 검증). 구현 범위·판정 기준·실행 승인 단계·Task 내용 변경 없음. Phase 완료 승인 아님 | 승인완료 |
| 2026-11-27 | 사용자 승인 반영: 전송 전 차단 상태의 저장과 재호출 방지(T9), 실행 전 확정 사항 13·14(같은 대상 리다이렉트, 차단 시 QA 판정), `--live`의 Client 연결은 Phase 1 분해안, `trust_env=False`는 유지 후 CI 러너 결정 시 재검토. TC 판정 기준·구현 범위·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인 반영: 민감정보 노출 방지 기준(비밀값 등록, 규칙 보강, -s·record_xml_attribute 거부, 검증 범위 정의, 잔여 위험 재검토), Fail 판정 기준, API TC 함수 parametrize 금지 범위, xfail·xpass 미판정, 요청 차단 판정. 구현 현황 갱신. 승인된 TC·기대결과·구현 범위 36건·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 조건부 승인 반영: 노출 검증 범위 한정(지원하는 실행 방식, 리포트·마스킹 지점 출력), 잔여 위험 R1~R7과 실제 실행·CI 활성화 전 필수 재검토, 실제 API 테스트·CI의 사용 금지 항목, pytest 비공개 API 의존과 버전 변경 시 재검증, expectedResult() 작성 규칙(누락·검증 미수행은 미판정). 승인된 TC·기대결과·구현 범위 36건·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(작업 수행 방식 개선 1~9번): 검증 시점·실행 대상, 변형 확인 범위 제한, 노출 검증 실행 조건(`exposure` marker는 Phase 1 분해안), 구현 전 판단 기준 확정, 승인 반복 생략 범위, 중복 검증 최소화, 현황 일괄 갱신, 개선 후보, 보고·작업 시간 기록. 병렬 수행은 보류(Phase 3 분해 시 재검토). Phase 1부터 적용. 승인된 검증 범위·보안 기준·TC·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | Phase 0 종료 시점의 구현 현황 갱신(T1~T12 완료, Mock 936건 통과). Phase 완료 승인 아님. 범위·판정 기준·승인 절차 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(Phase 0 완료 승인 시 결정): 비공개 API·내부 구조 의존 보완과 버전 고정, pluggy 명시, expectedResult() 다중 블록 규칙과 감지 한계, 테스트 ID 미마스킹, 전체 Mock 실행의 --log-cli-level 미지원과 Phase 5 재검토. TC·기대결과·구현 범위 36건·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | Phase 0 상태 갱신: 사용자 완료 승인(2026-11-27, 메인 세션 전달, 범위는 Phase 0 공통 기반 구축)에 따라 상태 `완료`, Mock 검증 결과, 완료 승인일 기록. 실제 API 검증·코드 리뷰 미수행. 실행 승인 4단계, Phase 1 착수, Task 분해의 승인이 아님. 범위·순서·의존성·대상 TC·완료 기준 변경 없음 | 승인완료 |
| 2026-11-27 | Phase 0 완료 승인에 따른 현황 문구 갱신(C-1·C-7·C-8 상태, 구현 현황). 범위·판정 기준·승인 절차 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(검증 시점 권장안): Task는 영향 범위 테스트, Phase 1~4는 해당 기능·선행 의존성 검증, Phase 완료 직전 전체 Mock 1회, Phase 5는 전체 회귀·통합·코드 리뷰·보안 검증, 공통·보안 코드 변경 시 즉시 실행 대상. TC 36건·판정 기준·품질 기준·실행 및 CI 승인 절차 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(Phase 1 분해안과 판단 기준 D1~D9): 응답 확보 상황별 판정(Phase 1~4 공통), Content-Type 비교, --live 없는 tests/api 선택 해제, ID 카탈로그, API-001 관련 결정, exposure 대상, 20.4절 추가 검증 조건 2건. 승인된 TC 기대결과·구현 범위 36건·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(Phase 1 완료 시 결정 1~5): 선언한 미판정의 pytest FAILED 유지와 A-4 때 재검토, 실행 전 확정 사항 16~18 추가, 실제 API 전송 차단 유지, 20.4절 표 보완, 현황 갱신. TC·기대결과·구현 범위 36건·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | Phase 1 상태 갱신: 사용자 완료 승인(2026-11-27, 메인 세션 전달, 범위는 Phase 1 API-001 구현 및 Mock 검증, TC-API-001~003)에 따라 상태 `완료`, Mock 검증 결과, 완료 승인일, 작업 시간 기록. 실제 API 검증 미실행, 코드 리뷰 미수행. 실행 승인 4단계, Phase 2 착수, Task 분해의 승인이 아님. 범위·순서·의존성·대상 TC·완료 기준 변경 없음 | 승인완료 |
| 2026-11-27 | Phase 1 완료 승인에 따른 현황 문구 갱신. 범위·판정 기준·승인 절차 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인: C-5 해결(TC 기준 적용, 해결된 문서 간 차이 항목 삭제), Repository 현황의 `pluggy` 추가. TC·기대결과·구현 범위 36건·의존성·완료 기준·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인: Phase 2 분해안(P2-T1~T5)과 판단 기준 D1~D8, 실행 전 확정 사항 19 추가. TC·기대결과·구현 범위 36건·의존성·완료 기준·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | Phase 2 상태 갱신: 사용자 완료 승인(2026-11-27, 메인 세션 전달. 조건은 `group_id` 노출의 필수 보완 항목 반영과 인코딩할 수 없는 `group_id` 수정의 반영·검증, 범위는 Phase 2 API-002 구현 및 Mock 검증, TC-API-007~015·034)에 따라 상태 `완료`, Mock 검증 결과, 완료 승인일, 작업 시간 기록. 실제 API 검증 미실행, 코드 리뷰 미수행. `group_id` 노출은 미보완. 실행 승인 4단계, Phase 3 분해·구현의 승인이 아님. 범위·순서·의존성·대상 TC·완료 기준 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(Phase 2 완료 처리에 따른 반영): 인코딩할 수 없는 `group_id` 결정, 실행 전 확정 사항 19를 전체 출력 경로·필수 보완으로 확대(Phase 6·7B 필수 조건에 표시), 18의 호출 제한 코드 담당을 Phase 5로 명시하고 Phase 5의 구현 범위·산출물·검증 방법에 추가, Phase 3부터 적용할 리포트 생성·변형 확인 방식, 구현 현황 문구 갱신. TC·기대결과·구현 범위 36건·대상 TC·순서·의존성·완료 기준·실행 승인 단계 변경 없음. C-6 미해결, 실제 API 전송 차단 유지 | 승인완료 |
| 2026-11-27 | 사용자 승인(Phase 3 분해안 T1~T5와 D1~D9, D5·D6 보완): C-6 결정, 판정 기준(Guide 8.7절), T2~T4 병렬 수행, 18번(자동 재시도 미구현, 추가 호출 설정은 Phase 5, 지정 계정 확인은 Phase 6)과 19번(`position_id` 포함) 보완. TC·기대결과·구현 범위 36건·대상 TC·완료 기준·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(작업 방식 변경, Phase 4부터): Phase 착수 조건의 Task 분해안 중간 승인 제거와 연속 진행(Guide 0.4절). Phase 완료 승인, 실행 승인 4단계, 실제 API 실행·CI 활성화 절차, 범위·순서·의존성·대상 TC·완료 기준, 판정 기준 변경 없음. Phase 3 승인 사항 유지 | 승인완료 |
| 2026-11-27 | Phase 3 상태 갱신: 사용자 완료 승인(2026-11-27, 메인 세션 전달, 범위는 Phase 3 API-003 구현 및 Mock 검증, TC-API-016~028·035~037)에 따라 상태 `완료`, Mock 검증 결과, 완료 승인일, 작업 시간 기록. 같은 승인의 반영: 실행 전 확정 사항 19에 확인한 노출 조건 추가, Phase 4 비교 TC의 판정 순서 결정과 참고 사항, Phase 5 코드 리뷰 재검토 항목에 `NaN`·`Infinity` 처리 추가, 구현 현황 문구 갱신. 실제 API 검증 미실행, 코드 리뷰 미수행. `group_id`·`position_id` 노출은 미보완, 실제 API 전송·CI 활성화 차단 유지. Phase 4는 Guide 0.4절의 연속 진행 대상. 실행 승인 4단계의 승인이 아님. 범위·순서·의존성·대상 TC·완료 기준 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 결정(Phase 4 판정 기준 3건, Guide 8.8절) 반영. 대상 TC·순서·의존성·완료 기준 변경 없음 | 승인완료 |
| 2026-11-27 | Phase 4 상태 갱신: 사용자 완료 승인(2026-11-27, 메인 세션 전달. "Phase 4 승인 요청 1~3번 권장안 모두 승인, 판정 기준 수정 및 관련 검증 후 완료 처리", 범위는 Phase 4 API 연계·정합성, TC-API-030~033·038~040)에 따라 상태 `완료`, Mock 검증 결과, 완료 승인일, 작업 시간 기록. 같은 승인의 반영: 겹침 판정 결정(Guide 8.8절), 순서 의존 테스트 실패를 Phase 5 필수 해결 항목으로 지정(구현 범위·완료 기준), C-11 해결과 Phase 5 착수 조건에 코드 리뷰 Agent 구성안·검토 범위 승인 추가(미승인), 구현 현황 문구 갱신. 실제 API 검증 미실행, 코드 리뷰 미수행. 실제 API 전송·CI 활성화 차단 유지. Phase 5 착수와 실행 승인 4단계의 승인이 아님. 대상 TC·Phase 순서·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(Phase 5 리뷰 구성안·검토 범위·완료 기준, 호출 제한 결정 2건, Guide 20.5절): 구성안 미승인 상태 해소. 대상 TC·순서·의존성·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(Phase 5 리뷰 지적 결정, Guide 20.5절) 반영. 대상 TC·순서·의존성·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-28 | Phase 5 상태 갱신: 사용자 완료 승인(2026-11-28, 메인 세션 전달. "1~4번 권장안을 승인합니다 ... 완료 후 문서와 Shrimp 상태를 갱신", 조건인 `--pastebin` 차단·독립 재검증·전체 Mock 검증은 P5-T12~T14로 충족, 범위는 Phase 5 전체 Mock 통합 검증 및 코드 리뷰)에 따라 상태 `완료`, Mock 검증·리뷰 결과, 완료 승인일, 작업 시간 기록. 실행 승인 단계 1을 Mock 기반으로만 승인으로 기록, 단계 2~4 미승인과 실제 API 실행·CI 활성화 차단 유지. 실제 API 미검증. Phase 6·7A 착수의 승인이 아니며 자동 착수하지 않음 | 승인완료 |
| 2026-11-28 | 같은 사용자 승인의 반영: Guide 14.1절 필수 검토 항목(P1~P9, R1~R7)을 Phase 6·7A·7B의 선행 조건·리스크로 참조, 실행 전 확정 사항 20 추가와 18·19 상태 갱신, 2026-11-28 이후 작업 방식(`plan_task` → 계획 승인 → `execute_task`)으로 문구 수정, 개선 후보 추가, 현황 문구 갱신. 대상 TC·구현 범위 36건·Phase 순서·Phase 간 의존 관계·완료 기준 변경 없음 | 승인완료 |
| 2026-11-28 | 사용자 승인(2026-11-28, 메인 세션 전달. "D1~D7 권장안과 Task 분해안을 모두 승인합니다", 추가 반영 4건, Guide 16.4절): Phase 7A 상태 `진행 중`(완료 아님), A-4 Mock CI분 해결(실제 API CI분은 7B 재검토), 7A의 구현 범위·산출물(`PyYAML` 포함)·검증 방법·Task 착수 조건·비코드 작업·미확정 사항 갱신, **7A 완료 기준 변경**(첫 Push·Workflow Push·GitHub 실행 제외와 별도 승인, P7A-T0~T6·U1·완료 승인 필요), 7B 선행 조건 문구와 8절·Repository 현황 갱신. Phase 6·7B 미착수. 구현 현황, TC·기대결과·판정 기준·구현 범위 36건·실행 승인 단계 변경 없음. 실제 API 호출·Slack 발송·CI 활성화·Git 작업·Push의 승인이 아님 | 승인완료 |
| 2026-11-28 | 사용자 추가 승인(2026-11-28, 메인 세션 전달. "R1~R4 권장안을 모두 승인합니다 ... U1 결정 자료를 보고한 후 중단", Guide 0.4·16.4절): Phase 7A에 추가 Task P7A-T7(R1·R2 수정)·T8(`code-review-agent` 독립 재검증)을 반영하고 **7A 완료 기준을 P7A-T0~T8로 변경**, 순서 T7 → T8 → T6 → U1 결정 자료 보고 후 중단, R3는 CI 활성화 전 필수 검토 CI-1(미검토), R4는 U1에서 결정, P1~P9 검토 상태 기록 위치, `trust_env=False` 유지(7A 미확정 해소, 7B 재검토), 절차 편차 재발 방지 참조, 7B 선행·재검토와 8절 갱신. Phase 7A는 `진행 중`(완료 아님). TC·기대결과·판정 기준·구현 범위 36건·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-28 | 사용자 승인(U1-1~U1-8, 2026-11-28, 메인 세션 전달)과 사용자 지시("Shrimp Task와 ROADMAP의 상태를 실제 진행 결과에 맞게 관리", "Phase 7A 완료 승인을 요청한 뒤 중단") 반영: Phase 7A `진행 중`(완료 승인 대기, **완료 아님**, 완료 승인일 없음)과 중간 검증 결과(T0~T11·U1 완료, T12 진행 예정), 추가 Task P7A-T9~T12를 착수 조건·검증 방법·산출물에 반영하고 **7A 완료 기준의 Task 범위를 P7A-T0~T12로 변경**, C-9 해결과 U1 결정, 첫 Push 전 남은 사용자 작업, Repository 현황, 8절 C-9·P1~P9 행, 작업 시간. TC·기대결과·판정 기준·선정 범위·구현 범위 36건·Phase 순서·실행 승인 단계 변경 없음. 실제 API 호출·Slack 발송·CI 활성화·Commit·Push의 승인이 아님 | 승인완료 |
| 2026-11-28 | 사용자 지시("Shrimp Task와 ROADMAP의 상태를 실제 진행 결과에 맞게 관리", "Phase 7A 완료 승인을 요청한 뒤 중단", 메인 세션 전달)에 따른 진행 결과 갱신: P7A-T12 완료와 T0~T12·U1 완료, 보안 재점검 결과, 삭제 미승인, 남은 사용자 작업, 작업 시간(상태표, 7A 절, 8절 C-9). Phase 7A는 `진행 중`(완료 승인 대기) 유지, 완료 승인일 없음. TC·판정 기준·범위·순서·의존성·완료 기준·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-28 | Phase 7A 상태 갱신: 사용자 완료 승인(2026-11-28, 메인 세션 전달. "Phase 7A 완료 및 추가 Task를 반영한 T0~T12 완료 범위를 승인합니다. ROADMAP과 Shrimp 상태를 최종 결과에 맞게 반영해주세요")에 따라 상태 `완료`, Mock 검증 결과, 완료 승인일, 완료 기준 충족 확인 기록. 같은 승인의 반영: R4(CR-P7A-04) 조건부 수용(공개 전환 시 재검토), DEL-1~DEL-3 삭제와 DEL-4 유지, 첫 Push 전 필수 조건(noreply 이메일, 실제 Git 포함·제외 확인, 미수행) 유지, 기존 잔여 위험·CI 활성화 전 필수 검토 유지. Shrimp는 completed 60·pending 0·in_progress 0으로 상태 변경 불필요(메인 세션 확인). 코드 수정과 전체 Mock 재실행 없음. GitHub·Linux 실행, 실제 Git 동작, 실제 API, Slack 발송은 미검증. 실제 API 호출·Slack 발송·CI 활성화·Git 명령·Commit·Push·다음 Phase 착수의 승인이 아님. 다른 Phase의 상태, TC·판정 기준·선정 범위·순서·의존성·완료 기준·실행 승인 단계 변경 없음 | 승인완료 |
