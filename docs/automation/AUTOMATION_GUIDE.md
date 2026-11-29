---
문서유형: Automation Guide
상태: 승인완료
참고: 라프텔 스토어 UI 자동화에 사용한 AUTOMATION_GUIDE.md의 0~22절 구조와 재사용 가능한 개발
      원칙을 바탕으로 원티드 API 자동화 프로젝트에 맞게 재작성함. 이전 문서의 승인 상태는 승계하지 않음
최초 작성일: 2026-11-26
최근 변경일: 2026-11-29
승인일: 2026-11-26
---

# AUTOMATION_GUIDE.md - 원티드 API 자동화 코드 개발 기준

> 이 문서에서 **[제안]** 표시는 사용자 확인 전까지 확정되지 않은 설계 사항이고, **[미확정]** 표시는 값이나
> 정책이 정해지지 않은 사항입니다. 두 항목을 확정된 기준처럼 구현하지 않습니다.

## 0. API 자동화 개발 기준 및 범위

### 0.1 문서 목적

이 문서는 원티드 API 자동화의 **코드 작성 방식(구조, 컨벤션, 원칙)과 개발 프로세스**를 정의합니다.
승인 후 다음 작업의 공통 판단 근거로 사용합니다.

- `ROADMAP.md` 작성
- Shrimp Task 생성 및 작업 분해
- 자동화 코드 개발
- 코드 리뷰 및 테스트 실행·검증

이 문서는 API별 검증 시나리오와 기대결과를 정의하지 않습니다. 문서의 우선순위는 다음과 같습니다.

| 판단 대상 | 기준 문서 |
|---|---|
| 프로젝트 공통 정책, 워크플로우, 승인 게이트 | `CLAUDE.md` |
| 검증 시나리오, 기대결과, 판정 기준 | `docs/tc/api-tc.md` (판정 규칙의 작성 기준: `.claude/skills/tc-writing/SKILL.md`) |
| 구현 범위, 분류, CI 편입 방향, 실행 조건 | `docs/automation/automation-scope.md` |
| 코드 작성 방식과 개발 프로세스 | 이 문서 |

문서 간 내용이 충돌하면 임의로 판단하거나 수정하지 않고 사용자에게 보고합니다.

### 0.2 개발 프로세스

| 순서 | 내용 | 산출물·상태 | 사용자 승인 |
|---|---|---|---|
| 1 | AUTOMATION_GUIDE 작성 및 사용자 승인 | 이 문서 | 필요 |
| 2 | Roadmap Agent를 통한 `ROADMAP.md` 생성 | `docs/roadmap/ROADMAP.md` 초안 | - |
| 3 | 사용자 ROADMAP 검토 및 승인 | 승인된 ROADMAP | 필요 |
| 4 | Shrimp Task Manager를 통한 Phase별 Task 분해(메인 세션) | Task 분해안, Shrimp Task | 필요(분해안, `split_tasks` 실행 전). Phase 4~5만 연속 진행 적용(0.4절) |
| 5 | Automation Developer Agent를 통한 Task별 코드 구현 및 검증 | 코드, Task 검증 결과 | - |
| 6 | Phase별 검증 및 진행 상태 관리 | Phase 검증 결과, ROADMAP의 Phase 상태 | Phase 완료 승인 |
| 7 | 전체 통합 검증 및 사용자 승인 | 전체 Mock 통합 검증·코드 리뷰 결과, 승인된 코드 | 필요(실행 승인 단계 1) |
| 8 | GitHub Actions 및 Slack 연동 | Workflow, 알림 | 실제 API 정기 CI 활성화에 필요(실행 승인 단계 4) |

- 이전 순서의 완료 조건을 충족한 후 다음 순서를 진행합니다. 단계별 완료 기준은 20.2절을 따릅니다.
- 순서 5~7은 코드 구현 및 Mock 검증 Phase에 적용합니다. **실제 API 검증 Phase**는 순서 7의 승인 이후 실행
  조건을 충족하고 실행 승인을 받은 시점에 진행합니다.
- 실제 API 실행 조건이 충족되지 않아도 Mock 기반 구현 승인(7)과 **Mock 기반 CI 구축(8)** 은 가능합니다.
  실제 API 검증 Phase는 Mock 기반 CI 구축의 선행 조건이 아닙니다.
- **실제 API 검증이 완료되지 않은 상태에서 실제 API 정기 CI를 활성화하지 않습니다.**
- `CLAUDE.md` 워크플로우의 5~8단계를 세분화한 절차이며, `CLAUDE.md`의 승인 게이트를 대체하지 않습니다.
- 이 문서의 승인은 자동화 코드 생성, 실제 API 호출, CI 실행의 승인이 아닙니다.

**실행 승인 단계**

| 단계 | 승인 | 선행 조건 | 승인으로 가능해지는 것 |
|---|---|---|---|
| 1 | Mock 기반 코드 구현 및 통합 검증 승인 | 전체 Mock 통합 검증과 코드 리뷰 결과 | 구현 확정, Mock 기반 CI 구축 |
| 2 | 최초 실제 API 실행 승인 | 단계 1, 실제 실행에 필요한 조건 충족 | 승인된 범위의 실제 API 실행 |
| 3 | 실제 API 검증 결과 및 코드 안정성 승인 | 단계 2에 따른 실행 결과 | 검증 결과와 코드 안정성 확정 |
| 4 | 실제 API 정기 CI 활성화 승인 | 실제 API 검증, `automation-scope.md`의 실행 조건 충족 | 승인된 범위의 정기 실행 |

- **승인 기록**: 단계 1은 2026-11-28 **Mock 기반으로만** 승인됐습니다(Phase 5 통합 검증·코드 리뷰 결과 기준).
  단계 2~4는 승인되지 않았으며 실제 API 실행과 CI 활성화 차단을 유지합니다.
- 각 승인은 사용자 승인이며, 앞 단계의 승인은 뒤 단계의 승인을 대신하지 않습니다.
- **단계 3은 단계 2의 선행 조건이 아닙니다.** 최초 실제 API 실행에 실제 API 검증 결과의 승인을 요구하지
  않습니다.
- 실제 실행에 필요한 조건은 0.6절의 확정 사항과 승인된 TC·선정 문서의 실행 조건으로 확인합니다.
- CI 환경에서의 접근 가능 여부 확인도 실제 호출입니다. 승인 범위에 포함해 승인받은 후에만 수행합니다.
- **단계 1(Mock 승인)만으로 정기 CI 활성화 조건을 충족했다고 판단하지 않습니다.** `automation-scope.md`
  6절의 "자동화 코드 리뷰·실행 검증 승인"도 Mock 승인만으로 충족한 것으로 보지 않습니다.
- `CLAUDE.md`의 실행 승인 절차는 이 문서와 일치시켰습니다(2026-11-26). `automation-scope.md`와의 남은 해석
  사항은 0.6절의 미결 사항으로 관리합니다.

### 0.3 Agent 상태

2026-11-26 현재 Agent 상태는 다음과 같습니다. 개발 Agent 두 개는 원티드 API 자동화에 맞게 수정해 사용자
승인을 받았으며 `CLAUDE.md`에 등록했습니다.

| Agent | 경로 | 상태·담당 |
|---|---|---|
| tc-agent | `.claude/agents/doc/tc-agent.md` | 사용. TC 생성 |
| roadmap-agent | `.claude/agents/dev/roadmap-agent.md` | 사용. ROADMAP 작성, Phase 상태 갱신 |
| automation-developer-agent | `.claude/agents/dev/automation-developer-agent.md` | 사용. 코드·CI·Slack 연동 코드 구현과 Mock 검증, 자체 리뷰 |
| code-review-agent | `.claude/agents/dev/code-review-agent.md` | 사용. 읽기 전용 코드 리뷰와 수정 결과 재검증(2026-11-27 생성) |
| api-spec-generator | `.claude/agents/doc/api-spec-generator.md` | **미사용**(`api-spec-writing` Skill 포함) |

### 0.4 ROADMAP과 Shrimp Task Manager의 역할

Shrimp Task Manager MCP는 `.mcp.json`에 Project Scope로 등록되어 있으며 데이터는 `shrimp_data/`에
저장됩니다.

| 구분 | `ROADMAP.md` | Shrimp Task Manager |
|---|---|---|
| 관리 단위 | Phase | Task |
| 정의 내용 | Phase별 개발 범위, 구현 순서, 의존성, 완료 기준 | 세부 작업 분해, Task 간 의존성, 진행 상태 |
| 상태 관리 | Phase 단위 요약과 검증 결과 | Task 단위 진행 상태 |
| 변경 | 사용자 승인 필요 | Task 내용 변경은 사용자 재승인 필요, 진행 상태·검증 증적 기록은 제외 |

- ROADMAP 파일 위치: `docs/roadmap/ROADMAP.md` (기존 라프텔 Roadmap Agent와 동일. 2026-11-26 승인완료)
- **코드 구현 및 Mock 검증 Phase와 실제 API 검증 Phase를 분리**합니다. ROADMAP은 다음 방향으로 작성합니다.

| 순서 | 개발 범위 | 구분 | 의존 |
|---|---|---|---|
| ① | 공통 기반 구축 | 코드 구현·Mock | - |
| ② | API-001 구현 및 Mock 검증 | 코드 구현·Mock | ① |
| ③ | API-002 구현 및 Mock 검증 | 코드 구현·Mock | ② |
| ④ | API-003 구현 및 Mock 검증 | 코드 구현·Mock | ③ |
| ⑤ | API 연계·정합성 구현 및 Mock 검증 | 코드 구현·Mock | ④ |
| ⑥ | 전체 Mock 통합 검증 및 코드 리뷰 | 코드 구현·Mock | ⑤ |
| ⑦ | 실제 API 검증 | 실제 API 검증 | ⑥의 승인(실행 승인 단계 1), 단계 2 |
| ⑧ | CI 및 Slack 연동 | Mock 기반 구축 / 정기 실행 활성화 | Mock 기반 구축: ⑥의 승인. 실제 API 정기 CI 활성화: ⑦, 단계 4 |

- 위 순서는 개발 범위와 의존성의 방향이며 `automation-scope.md` 5절의 구현 순서를 포함합니다. **구체적인
  Phase 번호와 Task 구성은 ROADMAP 작성 단계에서 결정**합니다. 이 문서의 "Phase 0"은 ① 공통 기반 구축을
  가리킵니다.
- 공통 기반 구축에는 0.6절의 Phase 0 항목을 포함합니다.
- CI 및 Slack 연동 코드의 구현 담당은 **Automation Developer Agent**입니다.
- Phase 0의 `.venv`·패키지 구성은 Agent가, **Git 저장소 초기화·GitHub 연동과 Python 설치는 사용자**가
  수행합니다.
- **비코드 작업**(환경 구성, Git·GitHub 연동 등)은 ROADMAP에 **담당자, 완료 기준, 증적**을 정의합니다.
- **Phase 상태 갱신**: 사용자가 Phase 완료를 승인한 후 **Roadmap Agent**가 ROADMAP의 해당 Phase 상태와 검증
  결과, 변경 이력을 갱신합니다. 이 갱신은 범위·순서·의존성·완료 기준을 바꾸지 않습니다.
- **Shrimp Task 분해는 메인 세션**이 담당합니다.
- **사용자 승인이 완료된 ROADMAP을 기준으로만** Shrimp Task를 생성합니다.
- `split_tasks`의 `updateMode`는 **`append`만 사용**합니다. `overwrite`, `selective`, `clearAllTasks`는 사용하지
  않습니다.

**Task 분해 절차** (기존 라프텔의 ROADMAP·Shrimp 연동 방식을 유지합니다. Task 생성 전 승인을 둡니다. Phase 4~5는
아래 "Phase 4~5의 연속 진행"을 적용했고, 2026-11-28부터는 `plan_task` → **계획 승인** → `execute_task`로
진행합니다)

ROADMAP 승인 후 **Phase별로** 다음 순서를 진행합니다.

| 순서 | 작업 | 담당 |
|---|---|---|
| 1 | 대상 Phase에 대해 `plan_task` 실행 | 메인 세션 |
| 2 | `process_thought` | 메인 세션 |
| 3 | `analyze_task` | 메인 세션 |
| 4 | `reflect_task` | 메인 세션 |
| 5 | **Task 분해안을 사용자에게 보고하고 승인 대기**(`split_tasks`를 호출하지 않음) | 메인 세션 |
| 6 | 승인 후 `split_tasks`(`updateMode: append`)로 Task 생성 | 메인 세션 |
| 7 | 승인된 Task 단위로 구현 및 검증 | Automation Developer Agent |

- 1~4번의 순서는 현재 설치된 Shrimp 영문 템플릿(`.mcp.json`의 `TEMPLATES_USE=en`, `ENABLE_THOUGHT_CHAIN`
  미설정)을 기준으로 합니다. Shrimp 서버나 설정이 바뀌면 순서를 다시 확인합니다.
- `reflect_task`가 반환하는 안내문은 `split_tasks`를 바로 호출하도록 지시하지만, **5번의 승인 대기가
  우선**합니다. 도구의 안내문은 사용자 승인을 대신하지 않습니다.
- 분해안에는 Task별 아래 필수 항목과 Task 간 의존성을 포함합니다.
- 승인받은 분해안대로 생성합니다. 생성 전에 분해안이 달라지면 다시 보고하고 승인을 받습니다.
- 분해안 승인은 Phase별로 받으며 다른 Phase에 적용하지 않습니다. 실제 API 호출이나 CI 활성화의
  승인(0.2절 실행 승인 단계)이 아닙니다.
- 메인 세션은 생성하는 Task의 `notes`에 **분해안 승인 일자와 범위**(Phase 4부터는 연속 진행 승인 일자와 대상
  Phase의 ROADMAP 근거)를 기록합니다.

**Phase 4~5의 연속 진행** (2026-11-27 승인, **2026-11-28 이후 작업에는 적용하지 않음**)

- 2026-11-28 사용자 지시에 따라 Phase 5 완료 처리 이후의 작업은 위 표대로 분해안을 보고해 승인받은 뒤
  Task를 생성하고 실행합니다. 아래는 Phase 4~5에 적용한 기록입니다.
- 선행 Phase의 완료 승인과 ROADMAP의 착수 조건을 충족하면 `plan_task`부터 `execute_task`까지 **별도 중간 승인 없이
  연속 진행**합니다. 위 표의 5번(분해안 승인 대기)은 적용하지 않습니다.
- 승인된 ROADMAP과 이 문서를 기준으로 Task 분해·등록(`split_tasks`, `append`)·구현·검증을 수행합니다. 기존 승인
  범위와 판정 기준은 유지합니다.
- 다음처럼 **사용자 결정이 필요한 경우에만** 해당 작업을 중단하고 보고합니다.
  - 승인 문서에 없는 판정 기준
  - 구현 범위, 대상 TC, 의존성, 완료 기준 등 범위 변경
  - 보안 문제 또는 잔여 보안 위험의 범위 변경
  - 새 라이브러리, 승인 문서 간 충돌, 해결되지 않은 미결 사항, 완료 기준 미충족
- Phase 완료 시 **통합 검증 결과와 작업 시간**을 Task 구성과 함께 보고하고 사용자 승인을 기다립니다. 완료 승인 없이
  다음 Phase를 시작하지 않습니다.
- 이 방식은 실제 API 실행과 CI 활성화의 승인 절차(0.2절 실행 승인 4단계, 16.1절)를 바꾸지 않습니다. Task 생성은
  실행 승인이 아니며, Git 작업처럼 사용자 수행으로 정한 항목은 그대로입니다.

**절차 편차와 재발 방지** (2026-11-28 승인)

- 사용자의 금지(Git 작업 등)에는 **읽기 전용 명령도 포함**합니다. Agent는 자신의 정의에 허용된 도구·명령만
  사용하며, 범위를 벗어난 명령이 필요하거나 거부되면 우회하지 않고 보고합니다.
- 메인 세션은 Agent 호출 지시에 금지 항목을 명시하고, 보고의 `절차 편차` 항목과 원본 해시를 확인합니다.
- 발생한 편차는 해당 Phase의 리뷰 문서에 기록합니다. 위 규칙은 도구가 강제하지 않습니다.

**Developer Agent의 Task 시작 조건**

- 승인된 ROADMAP의 Phase에 속한 Task
- 사용자가 승인한 분해안에 따라 생성된 Task(Phase 4~5는 위 연속 진행 승인에 따라 승인된 ROADMAP·Guide 범위에서
  생성된 Task). 메인 세션이 승인 일자와 범위를 전달하고, Agent는 승인
  기록 및 Task 내용과의 일치를 확인합니다.
- 선행 작업과 실행 조건 충족

**사용자 수행 Task**

- Python 설치, Git 초기화, GitHub 연동 등 사용자 수행 항목도 Shrimp Task로 관리합니다.
- 사용자가 직접 수행하고, **메인 세션**이 완료 기준과 증적을 확인한 후 상태를 갱신합니다.
- Developer Agent는 해당 작업을 대신 수행하거나 완료 처리하지 않습니다.

**Task 생성 후 변경**

- 구현 범위, 대상 TC, 의존성, 검증 방법, 완료 기준 등 **Task 내용의 변경은 사용자 재승인**이 필요합니다.
  변경 후 승인 기록을 갱신합니다.
- 단순 진행 상태 갱신과 검증 증적 기록은 재승인 대상이 아닙니다.
- Task 내용 변경은 **메인 세션**이 담당합니다. Developer Agent의 도구 권한은 바꾸지 않습니다.

**작업 수행 방식** (2026-11-27 승인, Phase 1부터 적용)

- **구현 전 판단 기준 확정**: 분해안에 판정 해석, 완료 기준의 적용 범위(예: "0건"의 대상과 제외 범위), 설계
  선택과 한계처럼 구현 결과를 좌우하는 결정 사항을 모아 함께 승인받습니다.
- **승인된 규칙은 다시 묻지 않습니다.** 승인 범위 안의 구현 세부는 결과 보고에 기록합니다. 다음은 계속
  승인받습니다: Task 분해안, Task 범위·완료 기준 변경, Phase 완료, 실행 승인 4단계, 새 라이브러리, 승인
  문서에 없는 판정 기준, 잔여 보안 위험의 범위 변경.
- **중복 검증 최소화**: 메인 세션은 Task마다 변경 파일, Task 상태, 관련 테스트를 확인합니다. 전체 재실행과
  독립 확인은 Phase 완료 직전과 20.4절의 전체 실행 대상 변경 때 수행합니다.
- **구현 현황 갱신은 Phase 종료 시 일괄** 수행합니다. 결정과 규칙은 Agent의 작업 기준이므로 즉시 기록합니다.
- **핵심 기능과 무관한 개선 사항**은 ROADMAP의 "개선 후보"에 기록합니다. 보안 문제, 결함, 완료 기준에 영향이
  있는 항목은 미루지 않습니다.
- **결과 보고**는 구현 결과, 검증 결과, 미해결 사항 중심으로 작성합니다. 실패, 미검증, 가정은 생략하지
  않습니다.
- **작업 시간 기록**: Task별 Agent 작업의 시작·종료 시각과 소요 시간, 최종 전체 테스트 실행 시간을 메인 세션이
  Task `notes`(완료된 Task는 완료 요약)와 Phase 완료 보고에 기록합니다. 증적 기록이므로 재승인 대상이
  아닙니다.
- **병렬 수행**(2026-11-27 승인, Phase 3 T2~T4에 한정): `automation/`과 `docs/`의 격리 사본에서 작업하고 공유
  파일은 수정하지 않습니다. 메인 세션이 신규 파일과 `tc_catalog.py` 항목만 병합해 검증하며, `verify_task`는 병합
  확인 후 하나씩 실행합니다. 작업 시간과 병합 시간을 기록합니다.

- 각 Task에는 다음 항목을 포함합니다.

| 항목 | 내용 |
|---|---|
| 관련 Phase | ROADMAP의 Phase |
| TC ID | 대상 TC ID(공통 기반 작업은 `해당 없음`) |
| 구현 범위 | 작성·수정할 파일과 책임 |
| 선행 작업 | 의존하는 Task |
| 검증 방법 | 실행할 Mock 검증. 실제 API 검증 목적의 Task는 실행 조건과 승인 근거 |
| 완료 기준 | 판정 가능한 조건과 남길 증거(20.2절) |

- Automation Developer Agent는 승인된 ROADMAP과 Task 범위 안에서만 구현합니다.
- Shrimp Task를 통해 승인된 TC, 기대결과, Priority, 개발 범위를 변경하지 않습니다.
- Task 완료 여부는 **실제 코드와 검증 결과**를 근거로 판단합니다. 코드 작성만으로 완료 처리하지 않습니다.
- 코드 구현 Task는 구현과 Task 단위 Mock 검증이 끝나야 완료입니다. **실제 API 검증을 목적으로 하는 Task는
  Mock 검증만으로 완료 처리하지 않으며, 검증 목표를 충족해야 완료**입니다(20.2절). Task에 목적(코드 구현 /
  실제 API 검증)이 드러나게 작성합니다.
- Task 상태와 Repository의 구현 상태가 다르면 임의로 맞추지 않고 보고합니다. 구현 상태의 사실 기준은
  Repository의 코드입니다.
- Task 목록을 ROADMAP에 복제하거나 Phase 정의를 Task에 다시 작성하지 않고 참조합니다.
- **기존 Task의 삭제·전체 초기화는 금지**합니다(`delete_task`, `clear_all_tasks`, 기존 Task를 지우거나
  교체하는 분해 방식).
- Task 내용에 인증 정보나 개인정보를 기록하지 않습니다.

### 0.5 자동화 대상 범위

**Source of Truth는 `docs/automation/automation-scope.md`(승인완료, 2026-11-26)** 입니다. 아래는 이 문서
작성 시점의 요약이며, 내용이 다르면 선정 문서를 따르고 사용자에게 보고합니다. TC별 목록은 복제하지
않습니다.

| 구분 | 건수 | 의미 |
|---|---|---|
| 구현 대상 | TC 36건 전체 | 보류 항목 29건은 구현 대상이 아님 |
| 분류 | 선정 22 / 조건부 14 / 제외 0 | TC 고유 실행 조건의 유무 |
| CI 편입 방향 | 기본 22 / 핵심 7 / 검토 7 | 편입 방향. **실행 승인이 아님** |

- **구현 범위와 실제 실행 승인 범위를 구분합니다.** 36건 구현이 36건의 실제 호출 승인을 뜻하지 않습니다.
- 조건부 TC도 구현합니다. 실제 실행 시에는 승인된 실행 조건을 적용합니다.
- 대상 API는 API-001, API-002, API-003입니다.
- 승인된 TC ID, Priority, 기대결과, 검증 범위를 유지합니다. 새로운 기대결과를 추가하지 않습니다.

### 0.6 향후 확인·구현 사항

아래 항목은 아직 수행하거나 확정하지 않았습니다. **미확정 사항은 임의로 확정하지 않습니다.**

**Phase 0 공통 기반 구축 단계**

| 항목 | 담당 | 현재 상태 (2026-11-27) |
|---|---|---|
| Python 3.12 설치 | 사용자 | 설치 확인(3.12.16, `/opt/homebrew/bin/python3.12`) |
| Python 환경 확인 및 `.venv`·패키지 구성 | Automation Developer Agent(ROADMAP·Task에 명시한 경우) | 완료: `.venv` 3.12.16, `requirements.txt` 패키지 설치. 기존 3.9.6 환경은 `.venv-py39-backup`에 보존 |
| Git 저장소 초기화 및 GitHub 연동 | 사용자 | 초기화 완료(커밋 없음). 비공개 원격 저장소 연결, Push 없음 |
| `shrimp_data/` Git 추적 제외(`.gitignore` 편집) | Automation Developer Agent | 규칙 반영, 제외 동작 확인 |
| 필요한 라이브러리의 `requirements.txt` 반영 | Automation Developer Agent | 반영: `requests`, `pytest`, `pytest-html`, `python-dotenv` 추가, `pluggy` 명시(기존 `gspread`, `google-auth` 유지) |

Phase 0에서는 Mock 실행 방식과 fixture 구성(20.1절)을 설계·검증하고, Result 기록기의 기록·집계 동작(8.3절)을
Mock으로 검증합니다. 이후 단계에서 구현하는 기록·집계 기능은 해당 단계에서 Mock으로 검증합니다.

**실제 API 실행 전 확정 사항 [미확정]**

| # | 항목 | 관련 절 |
|---|---|---|
| 1 | 실제 API 호출 및 정기 실행 허용 여부 | 16.1 |
| 2 | 인증 방식 및 테스트 계정 | 11.4, 12 |
| 3 | 인증 만료 판별 기준 | 8.2 |
| 4 | 환경 문제 확인 방법 | 8.2 |
| 5 | 정상 응답 확보 기준(Timeout의 분류 포함): **결정(2026-11-27, 8.5절)** | 8.5 |
| 6 | Timeout 및 Retry 정책 | 7 |
| 7 | 호출 상한 및 호출 간격 | 6, 7 |
| 8 | 비교 대상 수 | 11.2 |
| 9 | TC-API-026 추가 호출 허용 여부 | 11.2 |
| 10 | 미확정 API 요청 조건(API-001 Header, API-003 Referer, 숫자 Query Key, SAMPLE-009 수집 조건) | 6 |
| 11 | CI 러너 및 Artifact 보관 정책(보관 기간·접근 범위) | 14.2, 16.2 |
| 12 | Blocked 및 미판정 발생 시 Workflow 결과 처리 기준 | 16.3 |
| 13 | 같은 대상 리다이렉트의 처리와 호출 상한 반영(현재 Requests 기본 동작으로 따라가며 호출 1회가 여러 전송이 될 수 있음) | 6, 7 |
| 14 | 요청 차단의 판정은 결정됨(8.3절, 2026-11-27). 남은 사항: 차단이 확인된 환경 문제인지의 확인 방법(4번과 함께 결정) | 8.2, 8.3 |
| 15 | 민감정보 노출 잔여 위험(R1~R7 등)의 재검토. 실제 API 실행, CI 활성화, CI 리포트 업로드 전의 필수 조건 | 14.1 |
| 16 | 본문 수신 중 끊김의 판정(현재 표 밖 요청 실패로 `미판정`) | 8.5 |
| 17 | HTTP 200·정상 Content-Type의 JSON 해석 실패에서 Fail이 없는 판정(001 Pass, 002·003 Blocked)의 재확인 | 8.5 |
| 18 | 호출 상한·호출 간격·재시도 상한의 적용 코드와 TC-API-003 지정 계정 선행 조건 확인(현재 없음). 호출 상한·간격·재시도 상한의 적용 코드는 **Phase 5에서 구현**하고 Mock 시험 값으로 검증하며 자동 재시도는 구현하지 않음. TC-API-026 추가 호출 허용 설정도 Phase 5에 포함. TC-API-003 지정 계정 확인은 **Phase 6**(2026-11-27). **구현·검증·승인 전에는 실제 API 전송 차단 유지**. 호출 제한 코드는 Phase 5에서 Mock 검증(운영값·지정 계정 확인은 남음) | 7, 11.4 |
| 19 | API-002 요청 경로의 `group_id`가 **로그, 터미널, HTML Report, JUnit XML 등 전체 출력 경로**에 남는 것의 보안 검토와 보완(계정 식별 가능성 미확인. Mock에서 연결 오류 시 로그·터미널·HTML Report 노출 확인, 2026-11-27). **실제 API 실행과 CI 활성화(CI 리포트 업로드 포함) 전 보완·검증이 필수**이며 15번과 함께 확인. API-003 요청 경로의 `position_id`도 같은 검토 대상에 포함(2026-11-27). Mock 합성 값으로 확인한 노출 조건(2026-11-27, Phase 3): 기본 실행의 연결 거부·대상 차단은 터미널·HTML, `--log-level=INFO`/`DEBUG`는 HTML(정상 실행 포함)과 상황에 따른 터미널, `--log-cli-level=INFO`는 터미널·HTML, `junit_logging=all`은 JUnit에도 노출. urllib3 DEBUG 로그의 추가 노출 가능성은 미측정. **Phase 5에서 보완·Mock 검증**(지원하는 출력 경로 기준), 남는 한계는 20번 | 13, 14.1 |
| 20 | 14.1절 "실제 실행·CI 활성화 전 필수 검토 항목"의 검토(2026-11-28 승인). 실제 API 실행, CI 활성화, CI 리포트 업로드, 리포트 외부 공유 전의 필수 조건 | 14.1 |

**미결 사항 (해결 시점별)**

2026-11-26 정합성 검토에서 남은 항목입니다. ROADMAP에는 해결 시점에 해당하는 Phase의 **선행 조건**으로
반영합니다. "권장 방향"은 확정된 기준이 아니며, "결정"으로 표시한 항목은 확정된 기준입니다. 결정은 구현 완료를
뜻하지 않습니다.

| ID | 항목 | 해결 시점 | 권장 방향 [미확정] |
|---|---|---|---|
| C-10 | Python 설치 및 사용 버전 | 공통 기반 구축 착수 전 | **결정(2026-11-26)**: 3.12 사용. 기존 `.venv`는 임의로 삭제하지 않음. 교체 완료(2026-11-27, 기존 환경 보존) |
| C-1 | 실제 호출의 코드 차단(자동 허용 규칙은 제거함) | 공통 기반 구축, TC 코드 실행 전 | **결정(2026-11-26)**: 20.1절의 기본 비활성과 차단 적용, 차단 검증 포함. 샌드박스·hook은 추가하지 않음. 구현·Mock 검증 완료(2026-11-27) |
| C-7 | 8.1절 "조건부 검증" 규칙의 대상 TC 한정 | 코드 구현 전 | **결정(2026-11-26)**: `api-tc.md` 공통 전제의 6건으로 한정(8.1절 반영). 적용 대상 TC 코드는 Phase 1 이후 |
| C-8 | `.gitignore`(`settings.local.json`, `.DS_Store`, 리포트 등)와 `.env.example`의 Spreadsheet 변수 이름 | Git 초기화 전 | **결정(2026-11-26)**: 제외 규칙 보완·확인, `API_`·`RISK_`·`TC_SPREADSHEET_ID` 이름 추가, `SPREADSHEET_ID`는 선택 항목, 실제 값 미기재. 반영 완료와 Git 제외 동작 확인(2026-11-27) |
| C-9 | 수집 JSON의 비식별 검토, `.mcp.json`의 로컬 절대 경로(계정명 포함 가능) 검토, 저장소 공개 범위 | 첫 Push 전 | **결정(2026-11-28)**: 비공개 유지(공개 전환 별도 승인), 수집 JSON은 로컬 유지·Git 제외(Mock은 합성 Fixture, 11.3절), `.mcp.json` Git 제외와 예시 파일, `SESSION_HANDOFF.md` 제외, 커밋 작성자는 noreply 이메일(사용자 설정). 상세는 `docs/review/phase7a-security-review.md` 8절. **첫 Commit·Push 완료(2026-11-28, 사용자)**, 확인 범위는 16.4절. 추가 기록(2026-11-29): Public 전환 완료(사용자 보고). 기존 비공개 조건의 위험 수용은 확대하지 않으며 공개 범위 재검토는 미수행 |
| C-5 | TC-API-011 빈 목록: 선정 문서와 TC의 N/A 조건 차이(11.2절) | API-002 구현 전 | **결정(2026-11-27)**: TC 기준 적용, 선정 문서와 시트 탭 문구 수정 완료 |
| C-6 | TC-API-026: 선정 문서 요약과 TC의 표현 차이 | API-003 구현 전 | **결정(2026-11-27)**: TC 문서 기준. 선정 문서 2절과 시트 탭 문구 수정 완료(TC 변경 없음) |
| C-11 | 전체 코드 리뷰 담당 | 전체 Mock 통합 검증 전 | **결정(2026-11-27)**: 별도의 `code-review-agent`가 리뷰하고 `automation-developer-agent`가 수정. Agent 구성안(모델 `opus`, 3개 영역 병렬 리뷰)과 검토 범위 승인(2026-11-27, 20.5절) |
| L-1 | 실제 실행 승인의 기록 위치와 Agent의 확인 방법 | 실제 API 실행 전 | ROADMAP 승인 기록과 호출 시 전달이 모두 일치할 때 실행 |
| L-2 | 최초 실제 실행과 CI 편입(선정 문서 6절)의 조건 구분 | 실제 API 실행 전 | 최초 실행은 선정 문서 공통 조건·7절·TC 조건, 6절은 CI에 적용(민감정보 미노출 확인은 공통) |
| L-3 | 위 표 11·12번(CI 러너·Artifact, Workflow 기준)의 적용 시점 | 실제 API 실행 전 | CI 시점 항목으로 이동. CI에서 최초 실행하면 선행 |
| L-4 | 위 "실제 API 실행 전 확정 사항"의 확정 | 실제 API 실행 전 | 실행 준비 단계에서 확정 |
| A-4 | CI 러너와 Blocked·미판정의 Workflow 처리 기준(Mock CI에도 필요) | CI 및 Slack 연동 착수 전 | **결정(2026-11-28, Mock CI)**: 16.4절. 실제 API CI의 Blocked·미판정 처리와 선언한 `미판정`의 FAILED 처리는 정기 CI 활성화(Phase 7B) 때 재검토 |
| A-2 | 선정 문서 6절 조건 4의 의미와 실행 승인 단계 4의 선행 승인 | 정기 CI 활성화 전 | 승인 1과 승인 3 |
| A-3 | 활성화 전 "실제 API 검증 완료"의 범위 | 정기 CI 활성화 전 | 편입 대상 TC 기준, N/A가 지속되는 TC의 처리 정의 |

---

## 1. API 자동화 Technology Stack

| 항목 | 결정 | 비고 |
|---|---|---|
| 언어 | **Python** | 3.12 사용(2026-11-26 결정), Phase 0에서 환경 확인·구성(0.6절). 로컬 `.venv`는 3.12.16(2026-11-27 구성) |
| HTTP Client | **Requests** | |
| 테스트 러너 | **pytest** | |
| HTML 리포트 | **pytest-html** | 사람이 확인하는 Artifact |
| 기계 판독 결과 | **JUnit XML** (`--junitxml`) | Slack 메시지 조립과 집계에 사용 |
| 환경 설정 | **python-dotenv** | 로컬 `.env` |
| CI/CD | **GitHub Actions** | Mock CI 러너는 `ubuntu-24.04`(16.4절, 2026-11-28). 실제 API CI 러너는 **[미확정]**(16.2절) |
| 알림 | **Slack Webhook** | 결과 알림 전용 |
| 작업 관리 | **Shrimp Task Manager MCP** | 개발 프로세스 도구(테스트 실행 의존성 아님) |
| 패키지 버전 관리 | 루트 `requirements.txt` 공용 | `gspread`, `google-auth`, `requests`, `pytest`, `pytest-html`, `python-dotenv`(2026-11-27 반영), 테스트용 `PyYAML`(2026-11-28 승인, 16.4절). 목록 외 라이브러리는 승인 후 추가 |

- 위 목록 외의 라이브러리는 임의로 도입하지 않고 **[제안]** 으로 보고해 승인받습니다(예: Mock 전용
  라이브러리, JSON Schema 검증 라이브러리, 병렬 실행·재시도 플러그인).
- Mock 검증은 우선 pytest 기본 기능(`monkeypatch`)과 표준 라이브러리 `unittest.mock`으로 구성합니다.

### 1.1 코딩 스타일

전역 `CLAUDE.md`의 규칙(들여쓰기 2칸, camelCase / PascalCase, 한국어 주석, 영어 식별자, 에러 핸들링
필수)을 적용합니다. 기존 `scripts/sheets/sheets_cli.py`도 같은 방식입니다. 상세 규칙은 17~18절을 따릅니다.

> 이전 프로젝트의 PEP8 예외(4칸, snake_case)는 적용하지 않습니다.

---

## 2. API Automation Architecture

책임을 4개 계층으로 분리합니다.

```
Test Layer          승인된 TC 기반 시나리오 구성, 최종 Assertion, QA Result 결정
   │         │
   │         └──▶ Validation Layer   구조·타입·중복·정합성 비교 (결과 반환, Assertion 없음)
   ▼
API Client Layer    API별 Endpoint와 요청 구성
   │
   ▼
Base API Client     공통 HTTP 요청, Session, 인증 주입, Timeout, 예외 처리
```

- 의존 방향은 위에서 아래로만 허용합니다. Client Layer와 Validation Layer는 서로 참조하지 않습니다.
- Base API Client는 서비스 규칙을 알지 못하게 작성해 다른 서비스에서도 재사용할 수 있게 합니다. 원티드
  전용 값(Host, Endpoint, 헤더 구성)은 API Client Layer와 설정에 둡니다(`CLAUDE.md` 범용성).
- 보조 구성(`support/`): 실행 세션 내 **응답 저장소**(9절), QA Result를 남기는 **Result 기록기**(8.3절)를
  도입합니다.
- Base API Client는 **요청 결과 객체**를 반환합니다.
- 위 구성 외의 새로운 설계 패턴은 승인 후 적용합니다.

**요청 결과 객체**

| 전달 정보 | 비고 |
|---|---|
| API ID | 추적성 |
| HTTP 응답 확보 여부 | 응답 자체를 받았는지 여부 |
| Status Code | 응답을 확보한 경우 |
| 응답 데이터 | Header 판정에 필요한 정보를 포함해 구현 시 설계 |
| JSON 파싱 상태 | 파싱 실패를 임의의 기본값으로 대체하지 않음 |
| 요청 실패 원인 | 8.2절의 원인 구분에 사용 |
| 응답 소요 시간 | 기록용. 판정 기준(SLA)으로 사용하지 않음 |

- 위 항목은 설계 방향이며 클래스명, 필드명, 타입은 구현 단계에서 결정합니다.
- **요청 결과 객체는 QA Result를 결정하지 않습니다.** 최종 QA Result는 Test Layer가 승인된 TC의 기대결과와
  판정 기준에 따라 결정합니다.
- 요청 결과 객체와 응답 저장소의 정보를 로그·리포트에 기록할 때는 민감정보 보호 규칙(12~14절)을
  적용합니다.

---

## 3. Project Structure

### 3.1 현재 구조 (2026-11-28 확인)

```
wanted-api/                         # Git 저장소(비공개 원격 연결, 첫 Commit·Push 2026-11-28, 16.4절)
├── CLAUDE.md
├── .mcp.json / .mcp.json.example   # Shrimp Task Manager 등록(실제 파일은 Git 제외, 예시 제공)
├── .env / .env.example             # 현재 Google Sheets 연동 설정
├── .gitignore                      # 커밋 제외 규칙
├── requirements.txt                # Sheets 연동 + 자동화 의존성
├── constraints-ci.txt              # 검증 버전 고정(Mock CI 설치)
├── .github/workflows/mock-ci.yml   # Mock CI(저장소 변수 설정 전에는 job 미실행, Push·실행 이력 없음)
├── .venv/                          # Python 3.12.16 (커밋 제외)
├── .venv-py39-backup/              # 이전 3.9.6 환경 보존본 (커밋 제외, 이 위치에서 실행하지 않음)
├── .claude/                        # agents/dev/, agents/doc/, skills/
├── automation/                     # 자동화 코드(Phase 4 연계·정합성까지)
│   ├── clients/                    # Base API Client(대상 제한), API-001~003 Client
│   ├── config/                     # Host·실행 설정(값 미지정), TC 카탈로그
│   ├── support/                    # 마스킹, 로깅, 비밀값 등록, 리포트 마스킹, 리포트의 로컬 계정 정보 치환, 응답 저장소, Result 기록기, 공통 선행 판정, 비교 대상 선정·집계
│   ├── validators/                 # 구조·타입, Content-Type, 건수, 중복, 값 일치 검증
│   ├── reporting/                  # 결과 집계, 실행 식별값, 업로드 게이트, 필수 Mock 목록, Slack 메시지·비활성 발송
│   ├── tests/api/                  # TC 36건(TC-API-001~003, 007~028, 030~040)
│   ├── tests/mock/                 # Mock 검증(fixtures/는 합성 데이터)
│   ├── conftest.py                 # --live, 실행 거부 조건, 판정·리포트 연결
│   ├── network_guard.py            # 외부 통신 차단 장치(pytest.ini의 -p)
│   └── pytest.ini
├── credentials/                    # 커밋 제외
├── docs/
│   ├── api-samples/API-001~003/SAMPLE-001~009/    # 원본 JSON (읽기 전용, 로컬 보관·Git 제외)
│   ├── automation/                 # AUTOMATION_GUIDE.md, automation-scope.md
│   ├── roadmap/ROADMAP.md
│   ├── tc/api-tc.md
│   └── google-sheets-setup.md
├── logs/                           # 시트 변경 로그, 환경 구성 증적 env/ (커밋 제외)
├── scripts/sheets/sheets_cli.py    # Google Sheets 연동 (자동화 코드와 별개)
├── shrimp_data/tasks.json          # Shrimp Task 데이터 (커밋 제외)
└── tests/test_sheets_cli.py        # sheets_cli 단위 테스트 (unittest)
```

Phase 7A의 Mock CI Workflow와 `reporting/`은 구현·Mock 검증을 마치고 2026-11-28 Phase 완료 승인을 받았습니다. 이후
첫 Commit·Push는 사용자가 완료했으며 GitHub·Linux의 Mock CI는 `mock-ci #5`에서 성공했습니다. 이 결과를 검증하는 7A-V는
2026-11-28 완료 승인을 받았습니다(미검증 항목과 잔여 위험 유지, 상시 CI 활성화 승인 아님, 16.4절 7A-V). 호출 상한·간격의 적용 코드는 Phase 5에서 구현했고 자동 재시도는 없습니다. Phase 0의 공통 기반(응답 저장소,
Result 기록기·리포트 포함)은 구현과 Mock 검증을 마치고 2026-11-27 Phase 완료 승인을 받았습니다. Phase 1(API-001, TC-API-001~003)도 Mock 검증 후 2026-11-27 완료
승인을 받았습니다. Phase 2(API-002, TC-API-007~015, 034)도
Mock 검증 후 2026-11-27 완료 승인을 받았습니다. Phase 3(API-003, TC-API-016~028, 035~037)도 Mock 검증 후 2026-11-27 완료 승인을
받았습니다. Phase 4(TC-API-030~033, 038~040)도 Mock 검증 후 2026-11-27 완료 승인을 받아 대상 TC 36건이
모두 구현됐습니다. Phase 5(전체 Mock 통합 검증과 코드 리뷰)와 실행 승인 단계 1(Mock 기반)은 2026-11-28
승인됐습니다. 실제 API 검증은 수행하지 않았습니다.

### 3.2 목표 구조

아래는 향후 구현할 목표 구조이며 현재 존재하는 구조(3.1절)가 아닙니다. 각 항목은 필요한 시점에
생성합니다.

```
wanted-api/
├── automation/
│   ├── clients/              # base_client.py + API별 Client
│   ├── validators/           # 구조·타입·중복·정합성 비교
│   ├── support/              # 응답 저장소, Result 기록기, 마스킹
│   ├── config/               # Host, 실행 설정, 환경변수 로딩
│   ├── tests/
│   │   ├── api/              # TC 시나리오 (test_<feature>.py), 실제 API 실행과 Mock 검증의 대상
│   │   └── mock/             # Mock 검증 코드, mock 전용 fixtures/
│   ├── reports/              # pytest-html, JUnit XML (커밋 제외)
│   ├── reporting/            # 결과 집계, 업로드 게이트, Slack 메시지·발송(16.4절, 2026-11-28)
│   ├── conftest.py
│   └── pytest.ini
├── docs/roadmap/ROADMAP.md   # 개발 프로세스 2번째 순서에서 생성
├── .github/workflows/        # 개발 프로세스 8번째 순서에서 생성
└── requirements.txt          # 루트 파일 공용, 자동화 의존성 추가
```

- 기존 `tests/`(sheets_cli 테스트)와 `scripts/sheets/`는 자동화 코드와 목적이 다르므로 혼용하지 않습니다.
- `automation/reports/`와 `shrimp_data/`의 Git 추적 제외 규칙은 `.gitignore`에 반영했습니다(2026-11-27).
- 구조를 바꿔야 하면 이 문서를 먼저 갱신하고 사용자 확인을 받습니다.

### 3.3 Import 경로 규칙

- `automation/pytest.ini`를 두고 `automation/`을 루트로 삼아 **`automation.` prefix 없이** import합니다.
  - 올바른 예: `from clients.base_client import BaseApiClient`
  - 잘못된 예: `from automation.clients.base_client import BaseApiClient`
- 이 규칙의 정상 동작은 첫 테스트 실행 시점에 확인합니다.

---

## 4. API Client / Validation / Test Layer 책임

| 계층 | 담당 | 하지 않는 것 |
|---|---|---|
| Base API Client | 공통 HTTP 요청, Session, 인증 주입, Timeout, 요청 예외 처리, 마스킹된 로깅, 실제 호출 차단 장치 | Assertion, API별 Endpoint 지식 |
| API Client Layer | API별 Method·Endpoint·Path·Query·Header 구성, 요청 결과 객체(2절) 반환 | Assertion, 응답 값 판정, `raise_for_status()`를 통한 판정 |
| Validation Layer | 응답 구조, 데이터 타입, 중복, 데이터 정합성 비교. 위반 내역(필드 경로, 기대, 실제)을 반환 | Assertion, API 호출, 테스트 중단·skip |
| Test Layer | 승인된 TC 기반 시나리오 구성, 선행 조건 확인, **최종 Assertion**, QA Result 기록 | 직접 HTTP 호출, 검증 로직 중복 구현 |

- Base API Client는 설정에서 주입받은 대상(scheme·host·port)으로만 요청을 보내며, 다른 대상으로의 요청과
  리다이렉트는 전송 전에 차단합니다(2026-11-27 승인).
- **Client Layer(Base API Client 포함)와 Validation Layer에서는 최종 Assertion을 수행하지 않습니다.**
- 원칙: Client는 "어떻게 호출하는가", Validator는 "무엇이 다른가", Test는 "어떤 Result인가"를 담당합니다.
- TC 1개는 테스트 함수 1개로 구현해 TC 단위의 판정과 추적이 가능하게 합니다. 승인된 API TC 함수
  (`tests/api`)에는 parametrize를 사용하지 않습니다. 공통 모듈의 단위 테스트와 Mock 테스트에서는 허용합니다
  (2026-11-27 승인).

```python
# 구조 예시이며 확정된 클래스·함수명이 아닙니다.

# clients/position_client.py
class PositionClient:
  def __init__(self, baseClient):
    self.baseClient = baseClient

  def getRecommendedPositions(self, groupId):
    path = f"/api/chaos/recruit/v1/positions/recommended-group/{groupId}/positions"
    return self.baseClient.get(path, params={"offset": 0, "limit": 100})


# validators/position_validator.py
def findIdViolations(items):
  """id가 누락·null·Number 아님인 위치와 중복 id를 반환한다."""
  ...


# tests/api/test_position_list.py
def test_positionIdUniqueness(positionListResult, resultRecorder):
  """TC-API-010 동일 응답 내 공고 ID 중복 유일성 검증"""
  if not positionListResult.hasDataArray():
    resultRecorder.blocked("API-002 data 배열 미확보", positionListResult.cause)
  items = positionListResult.data
  if items == []:
    resultRecorder.notApplicable("data가 빈 Array")
  violations = findIdViolations(items)
  assert not violations, f"TC-API-010 기대: id가 Number이며 중복 없음, 실제: {violations}"
```

---

## 5. API 관찰 자료 및 참조 규칙

### 5.1 참조 자료

| 자료 | 위치 | 용도 |
|---|---|---|
| 승인된 TC | `docs/tc/api-tc.md` | 구현 기준(시나리오, 기대결과, 판정) |
| 자동화 대상 선정 | `docs/automation/automation-scope.md` | 구현 기준(범위, 분류, CI, 실행 조건) |
| API 목록, API Samples | Google Sheets | 요청·응답 구조의 근거 |
| 원본 JSON | `docs/api-samples/{API-ID}/{SAMPLE-ID}/` | 요청·응답 구조의 근거 |
| QA plan, 리스크 기반 테스트 전략, 리스크 아이템, 리스크 매트릭스 | Google Sheets | 검증 범위, 깊이, 미확인 정책 처리 |
| TC 작성 규칙 | `.claude/skills/tc-writing/SKILL.md` | 판정 구분, 비교 TC 규칙 |

- **API 명세서(`API 명세서` 시트 포함)와 PRD는 참조하지 않습니다.**
- 참조 우선순위와 Google Sheets 조회 조건은 `CLAUDE.md` "참조 우선순위 (TC 승인 이후 단계)"를 따릅니다.
- 조회가 필요한 경우 Google Sheets는 `scripts/sheets/sheets_cli.py`의 `check`, `read`로만 읽습니다
  (`docs/google-sheets-setup.md`). 자동화 테스트 실행은 Google Sheets에 의존하지 않습니다.
- 자동화 대상 선정은 Markdown과 TC 스프레드시트 `자동화 대상 선정` 탭의 내용이 같아야 합니다. 다르면
  임의로 변경하지 않고 확인합니다.

### 5.2 해석 원칙

- 정보를 **관찰된 사실 / 추정 / 미확인**으로 구분합니다.
- 수집된 JSON은 공식 명세가 아닌 관찰 근거입니다. 관찰 데이터를 공식 요구사항으로 해석하지 않습니다.
- 공식적으로 확인되지 않은 API 정책, 오류 응답, SLA(응답 시간 기준 포함)를 임의로 정의하지 않습니다.
  API Samples의 Response Time은 판정 기준이 아닙니다.
- 근거가 부족하면 구현하지 않고 미확인으로 남겨 사용자에게 확인합니다.
- 서로 다른 Sample의 데이터를 하나의 요청 결과처럼 섞지 않습니다.

### 5.3 데이터 상태 구분

| 상태 | 의미 | 코드에서의 처리 |
|---|---|---|
| 필드 미존재 | 응답에 Key가 없음 | `null`과 다른 값으로 구분(`dict.get()`의 기본값 `None`에 의존하지 않음) |
| `null` | 실제 JSON null | Key가 있고 값이 `None` |
| `[]` | 빈 Array | 미존재·`null`과 구분 |
| `{}` | 빈 Object | 미존재·`null`과 구분 |

- 타입 판정 기준 Number에는 Boolean을 포함하지 않습니다. Python의 `bool`은 `int`의 하위 타입이므로
  별도로 제외합니다.
- `N/A`, `UNKNOWN`, 빈 셀, `[MASKED]`는 `CLAUDE.md`의 정의를 따릅니다.

### 5.4 추적성

- API ID ↔ Sample ID ↔ Risk ID ↔ TC ID ↔ 코드를 연결합니다.
- 모든 TC 테스트 함수는 docstring 첫 줄에 `TC-API-<3자리>`를 명시합니다.
- API ID, Risk ID, 분류, CI 구분은 **카탈로그 파일 한 곳**에 표현하며 구현한 TC만 등록합니다(2026-11-27 승인).
  한 곳에서만
  관리하고 승인 문서와의 일치를 Mock 검증에 포함합니다.

---

## 6. Endpoint 및 Request 작성 원칙

- Endpoint와 Path는 API Client Layer 한 곳에만 정의합니다. 테스트 코드에 URL을 하드코딩하지 않습니다.
- Host(`https://www.wanted.co.kr`)는 설정에서 관리합니다.
- 승인된 TC가 요구하는 요청만 구현합니다.

| API | 요청 | 선행 값 |
|---|---|---|
| API-001 | `GET /api/chaos/recruit/v1/positions/recommended-group` | 없음 |
| API-002 | `GET /api/chaos/recruit/v1/positions/recommended-group/{group_id}/positions` (offset=0, limit=100) | API-001 `data.id` |
| API-003 | `GET /api/chaos/jobs/v5/{position_id}/details` | API-002 `data[].id` |

- `group_id`, `position_id`는 **실행 시점 응답에서 확보**합니다. 수집 Sample의 값을 고정 입력으로 쓰지
  않습니다.
- 요청 Header는 대상 API 수집 Sample의 구성을 사용합니다(인증 값 제외).
- API-002, API-003에는 승인된 TC에 따라 수집 Sample 형식의 숫자 Query Parameter Key(값은 빈 문자열)를
  실행 시점 값으로 포함합니다.

| 구분 | 내용 |
|---|---|
| 관찰 | 숫자 형태의 Query Parameter Key와 빈 문자열 값이 요청에 포함됨 |
| 추정 | Key가 밀리초 타임스탬프임(코드 주석에 추정임을 명시) |
| **[미확정]** | Key의 생성 방식과 실제 요청 재현 조건 |

- 생성 방식과 재현 조건이 확정되기 전에는 **임의로 값을 생성해 실제 API를 호출하지 않습니다.** Mock에서는
  통제된 시험 값을 사용할 수 있습니다.
- `limit=100`은 관찰된 요청 조건이며 상한 정책이 아닙니다.
- **[미확정]** API-001 헤더 재현 방식(수집은 주소창 호출), API-003 `Referer`(Sample 간 상이). 확정 전에는
  임의의 값을 정하지 않습니다.
- 승인되지 않은 API 호출, 데이터 변경 요청, 접근 제한·인증 우회 요청을 구현하지 않습니다.
- **불필요한 반복 호출을 금지**합니다. 호출 횟수는 9절의 응답 공유로 제한합니다.

| 호출 | 횟수(테스트 대상 API, 재시도·인증 요청 제외) |
|---|---|
| API-001 | 1 |
| API-002 | 1 |
| API-003 첫 유효 공고 | 1 |
| API-003 나머지 비교 대상 | 최대 N-1 |
| API-003 TC-API-026 후보 | 최대 1 (후보가 비교 대상 밖일 때) |

N=5(설계 기본값) 기준 최대 8회입니다. **실행에 사용할 N, 호출·재시도 상한, 호출 간격은 [미확정]** 입니다.

---

## 7. Timeout 및 Retry 처리 원칙

- 모든 요청에는 **Timeout을 명시**합니다. Requests는 기본 Timeout이 없으므로 Base API Client에서 항상
  전달합니다. Timeout 값은 **[미확정]** 이며 설정으로 관리합니다.
- Retry 횟수, 대상 조건, 호출 간격은 **[미확정]** 입니다. 확정 전에는 자동 Retry를 구현·활성화하지
  않습니다.
- 실행 설정(Timeout, 비교 대상 수, 호출·재시도 상한, 호출 간격)이 지정되지 않으면 **실제 API 실행을
  시작하지 않습니다.** 설계 기본값을 확정값처럼 자동 적용하지 않습니다. Mock 검증은 통제된 시험 값을
  사용합니다.
- **실제 API 전송 차단 유지**(2026-11-27 승인): 실행 제한(호출 상한·간격·재시도 상한의 적용)과 선행 조건이
  구현·검증·승인되기 전에는 실제 API 전송을 차단합니다. `--live`를 사용하지 않고 `config/settings.py`의
  `RUN_SETTINGS`를 지정하지 않습니다.
- 실패를 회피하기 위한 무한·반복 재시도와 `time.sleep()` 기반의 임시 우회를 금지합니다. 호출 간격이
  확정되면 Base API Client 한 곳에서만 적용합니다.
- 값 불일치가 발생해도 자동 재조회하지 않습니다.
- 확보에 실패한 응답은 실패 상태를 저장해, 후속 TC가 같은 요청을 다시 호출하지 않게 합니다. 전송 전
  차단(대상 제한, 실행 비활성)도 상태를 저장해 같은 요청을 다시 시작하지 않습니다(2026-11-27 승인).

---

## 8. Assertion 원칙

- 최종 Assertion은 **Test Layer에서만** 수행합니다.
- pytest 실행 결과와 QA Result는 **별도로 관리**합니다(8.3절).
- pytest의 `assert`를 사용하며 실패 메시지에 **TC ID, 필드 경로, 기대결과, 실제 결과**를 포함합니다. 응답
  전체를 메시지에 넣지 않습니다.
- Assertion은 승인된 Expected Result 항목과 대응해야 합니다. 항목을 추가하거나 더 좁은 조건(예: Number를
  정수로 제한)을 적용하지 않습니다.
- 한 TC의 판정 항목이 여러 개면 가능한 범위의 위반을 모두 수집해 한 번에 보고합니다.
- 저장된 JSON의 실제 값(ID, 개수, 제목, 점수 등)을 Production의 고정 기대결과로 사용하지 않습니다.

### 8.1 QA Result

판정 기준의 원문은 `docs/tc/api-tc.md` "공통 전제", `automation-scope.md` 4절, `tc-writing` Skill 2절
Result이며, 아래는 구현용 요약입니다.

| QA Result | 기준 |
|---|---|
| Pass | 기대결과 충족 |
| Fail | 검증 대상 API의 응답이 해당 TC의 기대결과를 위반(필수 필드 누락 포함) |
| Blocked | 선행 조건 실패 또는 확인된 환경 문제로 기대결과를 판정할 수 없음 |
| N/A | 승인된 미적용 조건 충족(사유 기록) |

- 선행 API 실패 시 후속 TC 판정은 승인 문서를 따릅니다(`automation-scope.md` 4절 적용 예).
- 선행 TC가 실패해도 독립적으로 판정 가능한 TC는 계속 검증합니다. 비정상 응답을 이유로 모든 TC를 일괄
  Fail 처리하지 않습니다.
- 조건부 검증(**TC-API-013, 015, 026, 028, 036, 037에만 적용**)은 대상 필드의 존재·타입을 먼저 판정합니다.
  누락·허용되지 않은 타입은 Fail, 허용된 `null` 또는 빈 Array만 있어 대상이 없으면 N/A, 상위 실패로 도달할 수
  없고 그 실패를 다른 TC가 판정하면 Blocked입니다. 그 외 TC는 각 TC의 기대결과와 공통 전제를 따릅니다.
- 일부 항목만 데이터 상태가 없으면 그 항목을 N/A로 기록하고 미검증 항목을 남깁니다.
- 비교 TC(TC-API-028, 031~033, 038~040)는 대상별 결과를 **Fail > Blocked > Pass > N/A** 로 집계하고, 전체
  대상 수, Result별 건수, 제외한 ID의 개수와 사유를 기록합니다.
- API 간 정합성은 **동일한 공고 ID**와 **승인된 비교 필드**를 기준으로 비교합니다.

### 8.2 발생 원인

- **Result와 발생 원인은 별도 항목으로 기록**합니다.
- 실행 시 관찰 원인 구분(리스크 기반 테스트 전략): Assertion 실패 / 인증 실패 / 네트워크 오류 / 선행 API
  실패. 확인할 수 없으면 `미확인`으로 기록합니다.
- 분석 시 근본 원인 범주: 자동화 코드 / 테스트 데이터 / 테스트 환경 / 실제 서비스. 근거 없이 단정하지
  않습니다.
- 확인된 환경 문제(인증 만료, 네트워크 오류 등)는 Blocked로 처리합니다.
- **401 또는 403만으로 인증 만료를 단정하지 않습니다.** 인증 만료 판별 기준은 **[미확정]** 이므로 판별
  로직을 임의로 구현하지 않습니다. 확정 전에는 각 TC의 기대결과대로 판정하고 원인은 `미확인`으로
  기록합니다.
- "정상 응답 확보"의 판별 기준과 Timeout의 판정은 8.5절에 결정했습니다(2026-11-27).
- **[미확정]** 환경 문제의 확인 방법. 실제 실행 전에 확정합니다.

### 8.3 pytest 결과와 QA Result

pytest 실행 결과와 QA Result는 **별도로 관리**합니다. 아래 매핑은 승인된 판정 기준을 바꾸지 않습니다.

**관리 항목**

| 항목 | 값 | 의미 |
|---|---|---|
| pytest 결과 | PASSED / FAILED / ERROR / SKIPPED | 테스트 도구의 실행 결과 |
| 실행 상태 | 실행 / 미실행 | 해당 TC가 이번 실행에서 수행되었는지 |
| 판정 상태 | 판정 / 미판정 | 실행한 TC의 QA Result가 결정되었는지 |
| QA Result | Pass / Fail / Blocked / N/A | 판정 상태가 `판정`일 때만 기록. 그 외에는 빈 값 |

- **QA Result 유형은 4개뿐입니다.** `미판정`과 `미실행`은 QA Result가 아닙니다.

**매핑**

| QA Result | pytest 결과 | 성립 조건 |
|---|---|---|
| Pass | PASSED | 기대결과의 Assertion 통과(미검증 항목이 있으면 함께 기록) |
| Fail | FAILED | 기대결과의 Assertion 실패 |
| Blocked | SKIPPED | 8.1절의 Blocked 기준을 충족하고 Result 기록기에 QA Result Blocked와 원인을 기록 |
| N/A | SKIPPED | 승인된 미적용 조건을 충족하고 Result 기록기에 QA Result N/A와 사유를 기록 |

- pytest 결과, 실행 상태, 판정 상태, QA Result, 발생 원인은 각각 별도로 관리합니다.

**일괄 변환 금지**

| 상황 | 처리 |
|---|---|
| 자동화 코드 예외 등 기대결과 Assertion이 아닌 FAILED | Fail로 변환하지 않음. `미판정`, 원인: 자동화 코드 |
| fixture setup의 예상하지 못한 ERROR | Fail·Blocked로 일괄 변환하지 않음. `미판정`으로 두고 원인 분석 |
| teardown ERROR | 이미 기록한 QA Result를 바꾸지 않고 실행 오류로 별도 기록 |
| Result 기록이 없는 SKIPPED | Blocked·N/A로 간주하지 않음. `미판정`. 자동화 코드에서 사용하지 않음 |
| deselected·미수집(필터, CI 구분, 실행 미승인) | `미실행`. Fail·Blocked·N/A가 아님 |

- **Fail은 Assertion이 발생한 파일의 위치가 아니라 승인된 TC 기대결과의 불충족 여부로 판정**합니다. 자동화
  코드 오류는 Fail과 구분해 `미판정`으로 둡니다(2026-11-27 승인).
- **기대결과의 Assertion은 Result 기록기의 `expectedResult()` 블록에 직접 작성**합니다(2026-11-27 승인).
  - Pass는 블록 안에서 기대결과 검증이 실제로 수행되어 통과한 경우입니다. **블록 누락 또는 기대결과 검증
    미수행은 Pass가 아니라 `미판정`** 입니다.
  - 블록에는 기대결과의 Assertion만 두고, 실패를 잡거나 다른 예외로 바꾸지 않습니다. 블록 밖이나 블록에서
    호출한 헬퍼 내부의 Assertion 실패는 `미판정`입니다.
  - 블록이 여러 개면 **하나라도 검증이 수행되지 않은 경우 TC 전체가 `미판정`**(원인: 자동화 코드)입니다. 검증
    대상이 없으면 블록에 들어가지 않고 미검증 항목 또는 N/A를 기록합니다(2026-11-27 승인).
  - **감지하지 못하는 형태**(코드 리뷰에서 확인): 조건 분기로 블록의 Assertion 일부만 실행, `assert True`처럼
    기대결과와 무관한 Assertion, 어떤 블록에 아예 진입하지 않음, 블록 안에서 실패를 잡아 삼키고 다른
    Assertion이 통과
  - 블록의 Assertion이 승인된 기대결과와 맞는지는 코드 리뷰에서 확인합니다.
- Test Layer가 `declareNotJudged`로 선언한 `미판정`의 pytest 결과는 **FAILED**이며 QA Result는 비워 둡니다.
  CI 처리 기준(A-4)을 정할 때 재검토합니다(2026-11-27 승인).
- xfail과 xpass는 `미판정`입니다(2026-11-27 승인).
- **요청 차단**은 기존 QA 판정 기준을 적용합니다. 확인된 환경 문제 또는 선행 조건 불충족은 Blocked, 원인이
  확인되지 않은 실행 오류는 `미판정`입니다. 차단을 자동으로 Blocked로 바꾸지 않습니다(2026-11-27 승인).
- 선행 조건 실패는 fixture에서 예외로 흘리지 않고 Test Layer에 전달해 Test Layer가 Blocked를 결정합니다.
- 실행 대상에서 제외할 때는 skip을 쓰지 않고 수집 단계에서 선택 해제합니다.

**리포트 구분**

- Result 기록기는 skip 등으로 테스트가 중단되기 **전에** QA Result, 발생 원인, 사유를 `user_properties`에
  기록합니다.
- Blocked와 N/A가 pytest에서 같은 SKIPPED여도 다음에서 구분되어야 합니다.

| 출력 | 구분 방법 |
|---|---|
| HTML Report | QA Result 컬럼과 사유 표시 |
| JUnit XML | `<testcase>`의 `<properties>`에 QA Result 기록(`<skipped>` 요소만으로 구분하지 않음) |
| Slack | `<properties>`를 읽어 Blocked와 N/A 건수를 따로 집계 |

- `미판정`은 `<properties>`와 pytest 결과로, `미실행`은 실행 대상 TC 목록과 실행 결과를 비교해 집계합니다.
- 기록·집계 기능의 정상 동작은 Phase 0과 해당 기능 구현 단계에서 Mock으로 검증합니다.

### 8.4 실패 TC와 결함

- **TC 실패 건수와 실제 서비스 결함 건수를 구분**해 보고합니다. 동일 원인으로 여러 TC가 Fail일 수 있습니다.
- `(관찰 기준)` 위반의 Fail은 결함 확정이 아닙니다.
- API 간 값 불일치는 Fail로 판정하되 결함 여부는 별도로 기록하며, 시점 차이 가능성이 있으면 미확정으로
  둡니다.
- N/A와 Blocked는 검증 완료로 집계하지 않습니다.

### 8.5 응답 확보 상황별 판정 (2026-11-27 승인, Phase 1~4 공통)

같은 상황에는 API가 달라도 이 기준을 재사용합니다. **개별 TC의 승인된 기대결과와 미적용 조건이 우선**하며,
이 절은 기대결과를 추가하거나 바꾸지 않습니다.

- **응답 판정 TC**: 검증 대상 API의 Status Code·Content-Type을 기대결과로 갖는 TC
- **정상 응답 필요 TC**: 정상 JSON 응답이 있어야 기대결과를 판정할 수 있는 TC

| 상황 | 응답 판정 TC (예: TC-API-001) | 정상 응답 필요 TC (예: TC-API-002, 003) |
|---|---|---|
| HTTP 200, JSON 해석 가능 | 개별 판정 | 개별 판정 |
| Content-Type만 위반, JSON 해석 가능 | Fail | 개별 판정 |
| HTTP 200 이외의 Status | Fail | Blocked |
| HTTP 200, JSON 해석 실패 | 승인된 기대결과로 판정 | Blocked |
| Timeout·연결 오류로 응답이 없고 원인 미확인 | `미판정` | Blocked |
| 확인된 환경 문제로 검증 불가 | Blocked | Blocked |

- **판정과 원인을 분리해 기록**합니다. Status Code만으로 인증 만료나 서비스 결함을 단정하지 않습니다.
- 원인이 확인되지 않으면 `미확인`입니다. 선행 API(다른 API)의 정상 응답 미확보로 Blocked인 TC는 `선행 API
  실패`로 기록합니다.
- 환경 문제의 확인 방법은 **[미확정]** 이며 자동 판별을 만들지 않습니다.
- 위 표에 없는 실패(전송 전 요청 차단, 리다이렉트 한도 초과 등)는 8.3절의 기존 기준을 따릅니다.
- **Content-Type 비교**: `application/json` 미디어 타입의 일치를 봅니다. 대소문자를 구분하지 않고 `charset` 등
  부가 값은 허용합니다.

### 8.6 API-002 판정 (2026-11-27 승인, Phase 2)

8.5절과 승인된 TC 기대결과·미적용 조건을 전제로 합니다. 직접적인 기대결과 위반(Fail)과 선행 구조 오류에 따른
검증 불가(Blocked)를 구분합니다.

- **`group_id`**: API-001의 `data.id`가 비어 있지 않은 String일 때만 사용하고 경로 한 구간으로 인코딩합니다. 그
  외의 값, `.`·`..`, UTF-8로 인코딩할 수 없는 String(짝 없는 surrogate 포함, 2026-11-27 추가 승인)이면 후속 TC는 Blocked(`선행 API 실패`)이며 API-002를 호출하지 않습니다.
- **API-001의 8.5절 표 밖 실패**(리다이렉트 한도 초과 등): 후속 TC는 Blocked(`선행 API 실패`)입니다. 전송 전
  차단은 8.3절대로 `미판정`입니다.
- **API-002 최상위가 Object가 아님**: TC-API-008 Fail, TC-API-009~015·034 Blocked.
- **TC-API-011 판정 순서**

| 순서 | 조건 | 판정 |
|---|---|---|
| 1 | 최상위가 Object가 아님 | Blocked |
| 2 | `data`가 Array가 아님(미존재·`null` 포함) | Blocked |
| 3 | `links.next` 필드가 없음(`links`가 Object가 아닌 경우 포함) | Fail |
| 4 | `links.next`에 값이 있음 | N/A |
| 5 | `total`이 Number가 아니거나 `data` 길이와 다름 | Fail |
| 6 | `data` 길이와 `total`이 일치(빈 목록 포함) | Pass |

- **`data`에 Object가 아닌 요소**: TC-API-009(요소 Object), 010(모든 `id`), 012·014(모든 요소의 필드 존재)는
  기대결과의 직접 위반이므로 Fail입니다. 조건부 TC-API-013·015는 확인 가능한 요소에 위반이 있으면 Fail,
  없으면 Blocked입니다(8.1절, 요소 타입은 TC-API-009가 판정). Pass·N/A로 하지 않습니다. TC-API-011은 길이에
  포함합니다.
- **숫자 Query Key**: 값의 주입 지점만 두고 기본은 전송하지 않습니다. Mock만 시험 값을 주입하며 응답 저장소의
  요청 조건에서는 제외합니다. 생성 방식은 [미확정]이고 실제 전송은 계속 차단합니다.
- **TC-API-011의 기록**: JUnit `properties`에 `data` 길이, `total`, `links.total`, `links.next` 상태를 남깁니다.
  숫자와 타입·상태만 기록하고 URL 값은 남기지 않습니다. 확인할 수 없는 항목은 상태로 표시합니다.
- **공통 판정 모듈**: `support/response_preconditions.py`(20.4절 표).
- **Mock 데이터**: Phase 2의 새 Mock 검증은 합성 데이터와 합성 `group_id`를 사용합니다.

### 8.7 API-003 판정 (2026-11-27 승인, Phase 3)

8.1·8.5·11.2절과 승인된 TC 기대결과·미적용 조건을 전제로 합니다.

- **구조 오류**: API-003 최상위·`data`·`data.job`이 Object가 아니면 TC-API-017 Fail이며, 그 구조에 의존하는
  TC는 Blocked입니다. TC-API-016은 Status Code·Content-Type으로 따로 판정합니다. `data.job` 아래 객체(`detail`,
  `company`, `address`, `reward`, `wpoint_reward`, `category_tag` 등)의 누락·타입 오류는 그 객체를 기대결과로
  갖는 TC의 Fail입니다.
- **TC-API-026 후보**: 요소가 있는 Array가 유효한 공고 ID가 없는 요소에만 있거나, 후보가 없고 `data`에 Object가
  아닌 요소가 있으면 Blocked입니다. 그 밖의 후보 판정은 TC 원문을 따릅니다.
- **TC-API-026·028의 첫 번째가 아닌 대상**에서 구조 때문에 판정 대상에 도달할 수 없으면 해당 대상은 Blocked입니다.
  이 구조 오류를 판정하는 TC가 없으므로 **잔여 위험**으로 기록합니다.
- **`position_id`**(`data[].id`)
  - 근거: TC 공통 전제·TC-API-010의 타입 기준은 **Number**이며 ID가 정수인 것은 참고 기록이고 Fail 기준이
    아닙니다. 수집 Sample(SAMPLE-004~009)의 확인한 ID는 모두 정수입니다.
  - 유효: 유한한 Number. Boolean은 Number가 아닙니다(타입 위반으로 제외).
  - 정수가 아닌 소수: 유효한 ID입니다. Fail이나 제외로 하지 않고 해석한 값을 반올림·절삭 없이 문자열로 바꿔
    경로에 사용합니다. 값이 정수인 소수(`1.0`)는 `1`로 보내고 `1`과 중복으로 봅니다.
  - `NaN`·`Infinity`: 타입 위반으로 제외합니다.
  - 제외한 ID의 개수·사유(누락·`null`·타입 위반·중복)는 비교 대상 N건을 채울 때까지 확인한 범위에서 기록합니다.
- **TC-API-028 판정 순서**
  1. 대상 요청의 **전송 전 차단**은 대상별 결과가 아닌 실행 오류이므로 집계 없이 TC 전체가 `미판정`입니다(8.3절).
  2. 그 밖에는 대상별 결과를 **Fail > `미판정` > Blocked > Pass > N/A** 순서로 집계합니다. QA Result 사이의
     순서(8.1절)는 그대로이며 `미판정`은 QA Result가 아닌 판정 상태입니다.
  3. 대상 `미판정`은 8.5절 표에 없는 요청 실패(리다이렉트 한도 초과 등)입니다. Timeout·연결 오류, HTTP 200
     이외, JSON 해석 실패는 8.5절대로 대상 Blocked입니다.
  - 대상 수와 결과별 건수(`미판정` 포함)를 기록하고 대상은 ID 대신 순번으로 구분합니다.
  - Phase 4 비교 TC(TC-API-031~033, 038~040)에도 위 1·2번의 순서를 적용합니다(2026-11-27 승인). 대상별로 어느
    상황이 `미판정`·Blocked인지는 8.5절과 각 TC의 기대결과를 따릅니다.
- **TC-API-026 추가 호출**: Phase 3은 Mock으로 추가 호출 경로를 구현합니다. 허용 여부를 반영하는 설정은 Phase 5의
  호출 제한 코드에 포함합니다.
- **Mock 데이터**: Phase 3의 새 Mock 검증은 합성 데이터와 합성 ID를 사용합니다.

### 8.8 API 연계·정합성 판정 (2026-11-27 승인, Phase 4)

8.1·8.5·8.7·11.2절과 승인된 TC 기대결과·미적용 조건을 전제로 합니다.

- **HTTP 200, JSON 해석 실패**: TC-API-030은 Blocked, TC-API-031은 해당 대상 Blocked입니다.
- **TC-API-030의 API-002 최상위가 Object가 아님**: Fail입니다.
- **비교 대상 상세의 최상위·`data`·`data.job`이 Object가 아님**: TC-API-031은 해당 대상 Fail(`data.job.id`가 검증
  항목), TC-API-032·033·038~040은 해당 대상 Blocked입니다. `data.job` 아래 객체의 누락·타입 오류는 8.7절대로 그
  객체를 기대결과로 갖는 TC의 Fail입니다.
- **목록 위반과 상세 미확보의 겹침**(TC-API-032·033·038~040): 목록 요소의 비교 필드가 누락·`null`·타입 위반이면
  상세 응답을 확보하지 못해도(표 밖 요청 실패 포함) 해당 대상은 **Fail**입니다. 전송 전 차단은 TC 전체
  `미판정`입니다.
- **TC-API-030의 요청 경로 불일치와 JSON 해석 실패의 겹침**: Blocked를 유지합니다(경로 불일치는 API 응답이 아니라
  자동화의 요청 구성 문제).
- 비교 TC의 집계 순서는 8.7절의 TC-API-028 판정 순서 1·2번과 같습니다.

---

## 9. Fixture 원칙

- Session 등 정리가 필요한 자원은 `conftest.py`의 fixture로 관리하며 `yield` 패턴으로 종료를 보장합니다.
- 기본 scope는 `function`입니다. 다음은 **호출 수를 제한하기 위한 `session` scope 예외**입니다.
  - HTTP Session과 API Client
  - 응답 저장소(실행 시점에 확보한 API 응답)
- 응답은 **동일한 실행 세션의 동일한 요청 조건**(API, Path, 의미 있는 Parameter, 인증 계정)에서만
  재사용합니다. 요청 시 매번 달라지는 숫자 Query Key는 조건 구분에 포함하지 않습니다.
- 응답은 처음 필요할 때 1회 확보합니다(지연 호출). 성공과 실패 모두 저장합니다.
- 공유 응답 원본은 변경하지 않습니다. 복사본을 전달하거나 읽기 전용으로 제공합니다.
- **응답을 재사용해도 각 TC의 판정은 독립적으로 수행합니다.** fixture에서 Assertion이나 판정을 하지
  않습니다.
- 응답 공유는 단일 프로세스 실행을 전제로 합니다. 병렬 실행은 도입하지 않습니다.
- Mock 실행에서는 서로 다른 입력 시나리오의 응답이 저장소에서 섞이지 않게 합니다. 구성 방식은 Phase 0에서
  설계합니다.

---

## 10. 테스트 독립성

- 각 테스트는 **단독 실행 가능**해야 하며 다른 테스트 함수의 실행 순서에 의존하지 않습니다.
- 선행 값(`group_id`, `position_id`, 비교 대상)은 다른 테스트가 아닌 fixture를 통해 확보합니다. 테스트 간
  전역 변수로 값을 전달하지 않습니다.
- 단독 실행 시에는 필요한 선행 호출만 수행합니다.
- 한 테스트의 실패가 다른 테스트의 실행을 중단시키지 않습니다.
- 실행 순서가 달라져도 같은 응답에 대해 같은 Result가 나와야 합니다.

---

## 11. 테스트 데이터 관리

### 11.1 동적 데이터

- 그룹 ID, 공고 ID, 목록 개수, 제목 등 변경 가능한 값은 **실행 시점에 확보**합니다.
- 기대결과는 값이 바뀌어도 유효한 구조·타입·관계로 판정합니다.
- 필요한 데이터 상태가 없을 수 있으므로 N/A·Blocked 처리를 8.1절대로 구현합니다.

### 11.2 비교 대상

- API-002 1회 응답에서 목록 순서대로 **유효한 공고 ID**(존재, `null` 아님, Number)를 중복 없이 선정합니다.
- 대상 수는 설정값입니다(설계 기본값 최대 5, **실행값 [미확정]**).
- 제외한 ID의 개수와 사유(누락·`null`·타입 위반·중복)를 기록합니다.
- 빈 Array, 유효 비교 대상 미확보 등의 판정은 **승인된 개별 TC와 `automation-scope.md`의 판정 기준**을
  따릅니다. 이 절의 데이터 관리 규칙은 판정 기준을 만들거나 바꾸지 않으며, 한 TC의 기준을 다른 TC에 일괄
  적용하지 않습니다.
- 비교 대상 미확보가 Blocked로 정의된 TC에는 그 기준을 적용합니다. 현재 승인 기준의 요약은 다음과 같으며
  원문이 우선합니다.

| 대상 TC | 상황 | QA Result |
|---|---|---|
| TC-API-031~033, 038~040 | `data`가 빈 Array | N/A |
| TC-API-028 | `data`가 빈 Array이거나 모든 대상의 `preferred_languages`가 `null` 또는 빈 Array | N/A |
| TC-API-028, 031~033, 038~040 | `data`에 요소가 있으나 유효 대상 0건 | Blocked |
| TC-API-026 | 후보 없음, 필드 누락·타입 위반 등 | TC 원문의 조건별 기준 |

- **TC-API-011의 빈 목록**(C-5, 2026-11-27 결정): `api-tc.md`의 TC-API-011을 따릅니다. `links.next`가
  `null`이면 빈 목록도 검증 대상이며, `data` 길이와 `total`이 일치하면 Pass, 다르면 Fail입니다.
  `links.next`에 값이 있으면 N/A입니다. 선행 조건 실패와 구조 오류는 기존 판정 기준을 따릅니다.
- TC-API-026의 후보 선정과 추가 호출 1회는 TC와 선정 문서의 조건을 따릅니다. 추가 호출 허용 여부는
  **[미확정]** 입니다.

### 11.3 원본 데이터와 Mock Fixture

- 원본 API Samples와 JSON은 **읽기 전용**입니다. 수정하거나 최신 데이터로 덮어쓰지 않습니다.
- 수집 원본 JSON(`docs/api-samples/`)은 **로컬에 유지하고 Git에서 제외**합니다(2026-11-28 승인). Mock 검증과
  CI는 원본에 의존하지 않습니다.
- Mock 검증의 파일 입력은 `automation/tests/mock/fixtures/`의 **합성 Fixture**를 읽어 메모리상의 복사본을 변형해
  사용합니다. 원본의 데이터 구조·타입과 검증 조건을 유지하고, 실제 식별값은 가상 값으로 대체하며, 합성
  데이터임을 명시하고 원본 Sample ID를 기록합니다. 인증 정보·개인정보·원본의 실제 값을 포함하지 않습니다.
- Fixture와 원본의 대응은 작성·변경 시 대조합니다. 원본이 바뀌면 Fixture를 다시 확인합니다.

### 11.4 계정과 데이터 변경

- 로그인 테스트 계정은 사용자가 지정합니다(신규 가입 계정 제외, **현재 미지정**).
- Production 데이터를 생성·수정·삭제하는 요청은 수행하지 않습니다.

---

## 12. 환경변수 및 민감정보 관리

- 인증 쿠키, 토큰, 계정 정보, Slack Webhook은 **환경변수(로컬 `.env`)와 GitHub Secrets**로 관리합니다.
- 민감정보를 **코드, JSON, Git, Shrimp Task, 로그, 리포트**에 기록하지 않습니다.
- `.env`는 `.gitignore` 대상입니다. 자동화용 변수를 추가하면 `.env.example`에는 이름만 적습니다.
- 환경변수 이름과 인증 방식은 **[미확정]** 입니다. 확정 전에는 인증 주입 지점만 분리해 설계합니다. Slack Webhook의
  이름은 `SLACK_WEBHOOK_URL`로 정했습니다(2026-11-28, 16.4절 7A-S).
- 필요한 설정이 없으면 값을 출력하지 않고 누락된 변수 이름만 안내합니다.
- 인증 정보는 설정된 대상 Host에만 전송합니다.
- 명령행 인자와 테스트 parametrize 값에 민감정보를 넣지 않습니다.
- 실제 인증 정보가 노출된 것을 발견하면 즉시 중단하고 사용자에게 보고합니다.

---

## 13. Logging

- `print()` 대신 Python 표준 `logging`을 사용합니다.

| 레벨 | 용도 |
|---|---|
| DEBUG | 마스킹된 요청 구성, 응답 요약 |
| INFO | API 호출(API ID, Method, 마스킹된 Path), Status Code, 응답 재사용 |
| WARNING | 대상 제외, N/A·Blocked 사유 |
| ERROR | 요청 예외, 응답 해석 실패 |
| CRITICAL | 실행 자체가 불가능한 설정 오류 |

- Cookie, Authorization, Set-Cookie 등 인증 Header와 Session 객체를 그대로 기록하지 않습니다.
- 응답 본문 전체를 기본으로 기록하지 않습니다.
- 마스킹은 한 곳(공통 함수)에서 처리하고 로그·실패 증적이 함께 사용합니다.
- 긴 값은 **마스킹한 후 자릅니다**. 자르기 상한은 문자열 500자, 항목 20개, 메시지 2,000자, traceback
  4,000자입니다(2026-11-27 승인).
- 로깅 마스킹은 `automation/conftest.py`에서 실행에 연결합니다(2026-11-27 승인).
- 로그 저장 경로·포맷·보관 방식은 **[미확정]** 입니다.

---

## 14. 실패 증적 및 Artifact

### 14.1 실패 증적

| 항목 | 내용 |
|---|---|
| 식별 | TC ID, API ID, Risk ID |
| 응답 | Status Code |
| 위반 | 실패 필드 경로, 기대결과, 실제 결과 |
| 분류 | QA Result, 발생 원인, 사유 |
| 비교 TC | 전체 대상 수, Result별 건수, 대상별 불일치 항목 |

- 요청·응답 정보는 판정에 필요한 범위로 제한하고 마스킹합니다. 긴 값은 잘라서 기록합니다.
- 개인화 데이터와 개인정보는 외부에 공개되는 Artifact에 포함하지 않습니다.
- pytest의 자동 출력(traceback의 지역 변수, Assertion 비교 내용, 캡처 로그, 리포트의 환경 정보)에도
  민감정보가 포함되지 않는지 확인합니다. `--showlocals`는 사용하지 않습니다.

**노출 방지 기준** (2026-11-27 승인)

- 환경변수·Secrets에서 읽은 비밀값은 **등록**해 모든 리포트 출력에서 치환합니다.
- 마스킹 대상 이름·형식(정의된 민감정보 패턴)에는 bytes 이름, name/value 표기, 추가 인증 Header 이름을
  포함합니다.
- `-s`와 `record_xml_attribute`를 사용하면 실행을 거부합니다. 비밀값을 parametrize에 넣지 않습니다(12절).
- 검증 기준: **정상적으로 지원하는 pytest 실행 방식에서, 리포트·마스킹 지점을 거치는 출력의 등록된 비밀값과
  정의된 민감정보 패턴 노출 0건**. 임의의 모든 값이나 모든 출력 경로를 가린다는 뜻이 아닙니다.
- 확인된 노출 사례는 재검증해 처리 결과를 기록합니다. 해결하지 못한 경로는 잔여 위험으로 기록하며 **실제
  API 실행 전, CI 활성화 전, CI 리포트 업로드 전의 재검토가 필수 조건**입니다.

**실제 API 테스트와 CI에서 사용 금지** (2026-11-27 승인)

- 직접 출력 우회: `sys.__stdout__`·`sys.__stderr__` 쓰기, `os.write` 등 file descriptor 직접 쓰기, `atexit`
  출력, `capsys`·`capfd`의 `disabled()` 안에서의 직접 쓰기
- `--capture=sys`, `--debug`
- 위 금지는 규칙이며 모두를 코드로 거부하지는 않습니다.

**잔여 위험** (등록값과 패턴 값 모두 해당)

| ID | 조건 | 노출 출력 |
|---|---|---|
| R1 | `sys.__stdout__` 직접 쓰기 | 터미널 |
| R2 | `disabled()` 구간의 `os.write`·`sys.__stdout__` | 터미널 |
| R3 | `--capture=sys`에서 `os.write` | 터미널 |
| R4 | `atexit`의 출력 | 터미널 |
| R5 | conftest의 설정·종료 hook에서 처리되지 않은 예외 | 터미널 |
| R6 | conftest `pytest_configure`의 `pytest.exit` | 터미널 |
| R7 | `--debug` | `pytestdebug.log` 파일 |

- 그 밖의 한계: 등록하지 않은 단서 없는 값, 이름이 소스 표현에만 있는 값, 등록 전에 이미 출력된 값, image·video
  extra의 binary, 8자 미만 조각과 지원하지 않는 변형(압축·암호화·2중 인코딩 등)
- **테스트 ID는 마스킹하지 않습니다.** 비밀값이나 인증 정보 형식의 값을 테스트 이름·ID에 넣지 않으며, 코드
  리뷰에서 확인합니다.
- CI에서는 터미널 출력이 CI 로그가 됩니다.

**지원하지 않는 실행 옵션** (2026-11-27 승인)

- **live logging은 모든 레벨을 지원하지 않습니다**(2026-11-27, 20.5절. INFO·WARNING에서도 Mock 검증 실패 확인, 노출
  가능성이 있으면 실행 거부).
- Phase 5 재검토 결과: live logging은 터미널에 직접 쓰므로 리포트의 2차 마스킹을 거치지 않아 합성 값이 노출됨을
  확인했습니다. 명령행의 `log_cli_level` 옵션이나 ini의 `log_cli`로 live logging을 켜면 `-s`와 같이 실행을
  거부합니다.

- **`--pastebin`은 거부합니다**(2026-11-28). 명령행·`PYTEST_ADDOPTS`·ini 지정과 `conftest.py`를 읽지 않는 실행에
  적용합니다. 차단 장치와 `conftest.py`를 모두 뺀 실행에는 적용되지 않습니다.

**리포트의 로컬 계정 정보 치환** (2026-11-28 승인, `support/report_privacy.py`)

- 실행이 **쓴** 모든 HTML·JUnit XML(asset 포함)의 계정명, 홈 디렉터리 경로, 호스트명을 `[USER]`, `[HOME]`,
  `[HOST]`로 치환하고 다시 읽어 확인합니다. 외부 공유용 사본을 따로 만들지 않습니다.
- `conftest.py`가 연결하며, 읽지 않거나 늦게 읽는 실행에서는 `network_guard`가 연결합니다.
- 치환·확인에 실패하면 리포트를 삭제하고 실행을 실패 처리합니다. 이 실행이 쓰지 않은 기존 파일은 바꾸거나
  지우지 않습니다.
- `-p no:reportPrivacy`와 같은 이름의 다른 plugin이 있으면 리포트를 지정한 실행을 거부합니다.
  `generate_report_on_test`는 끕니다.
- 5자 이상이고 일반적이지 않은 이름은 위치와 관계없이, 3~4자는 단어 단위로, 일반적인 이름(`runner`, `root`
  등)과 2자 이하는 홈 경로처럼 문맥이 드러나는 위치만 치환합니다.

**실제 실행·CI 활성화 전 필수 검토 항목** (2026-11-28 승인)

실제 API 실행, CI 활성화, CI 리포트 업로드, 리포트 외부 공유 전에 검토해 처리 결과를 기록합니다. R1~R7과
함께 확인합니다.

| ID | 항목 |
|---|---|
| P1 | `conftest.py`를 읽지 않는 실행: 비밀값 마스킹과 `-s`·`--showlocals` 거부가 적용되지 않음(계정 정보 치환은 적용). TC의 API 전송은 불가 |
| P2 | 차단 장치와 `conftest.py`를 모두 뺀 실행: 소켓 차단 보장 없음, 로그 파일 생성, `--pastebin` 전송, 계정 정보 치환 미적용. TC의 API 전송은 불가 |
| P3 | `PYTEST_DEBUG`, `--debug`의 직접 출력 |
| P4 | 터미널 출력과 CI 로그의 로컬 경로·계정명(치환 대상은 리포트 파일) |
| P5 | 치환되지 않고 남을 수 있는 경우: 강제 종료, 실행 중 권한 상실, 반복 중단, 코드로 plugin 교체, 일반·짧은 이름, 계정 실제 이름·컴퓨터 표시 이름·압축 등 찾지 않는 변형 |
| P6 | 중단·거부된 실행은 기존 파일을 바꾸지 않음. **2026-11-28 이전에 만든 리포트와 사본은 첫 Push(C-9)·업로드·공유 전에 삭제하거나 점검** |
| P7 | 리포트에 남는 합성 비밀값·합성 ID(의도적 잔여 위험 테스트와 테스트 ID), urllib3 로그 인자 형식에 의존하는 가림, urllib3 1.x 미확인, 요청 예외가 아닌 오류의 traceback에 등록하지 않은 URL이 남을 가능성 |
| P8 | 호출 제한: 리다이렉트로 상한에 걸리면 `미판정` 대상이 순서에 따라 다름, 전송 전 검사는 제한기 객체 교체를 막지 않음, 026·028의 첫 대상이 아닌 대상의 구조 오류는 판정하는 TC가 없음 |
| P9 | 미검증: 실제 응답·인증, 환경 문제 Blocked 경로, 운영값, `Referer`·숫자 Query Key, 네트워크 패킷 관측(차단은 pytest 프로세스 수준) |

**pytest 비공개 API·내부 구조 의존** (검증 버전: pytest 9.2.0, pytest-html 4.2.0, pluggy 1.7.0)

| 의존 지점 | 용도 |
|---|---|
| `capturemanager._method` | `-s` 등 capture 방식 확인 |
| `_pytest.config._print_import_error` | conftest import 오류 마스킹 |
| terminal reporter의 `_keyboardinterrupt_memo` | 중단 traceback 마스킹(이름이 바뀌면 조용히 빠질 수 있어 테스트로 감지) |
| `config._inicache` | `verbosity_assertions` 강제 |
| `capturemanager.global_and_fixture_disabled` | capture 해제 구간의 출력 마스킹 |
| 플러그인 이름 `capturemanager`, `terminalreporter` | 위 객체의 조회 |
| 실패 표현 객체의 구조(`chain`, `reprtraceback`, `reprentries`, `reprfuncargs`, `reprlocals`, `reprcrash`)와 `toterminal` 교체 | traceback·실패 메시지 마스킹, 인자·지역 변수 제거 |
| `item.callspec` | API TC 함수의 parametrize 확인 |
| `_pytest.config.ConftestImportFailure`와 `cause` | 중단된 중첩 실행의 conftest import 오류 마스킹 |
| plugin 이름 `pytestconfig`, `pytest.ini`의 `-p` 로딩 순서(`pythonpath` 적용 후 import, conftest보다 먼저 실행) | 차단 장치 모듈(`network_guard`)의 설치와 복원 |
| plugin 이름 `logging`, 옵션 `log_cli_level`, ini `log_cli` | live logging 거부 |
| urllib3(`>=2,<3`, 검증 2.8.0): `parse_url`, `LocationParseError`, logger `urllib3`의 인자 형태. Mock의 비공개 `_make_request`, `_validate_conn`, `HTTPResponse._fp` | URL 로그 가림, 가짜 전송 |
| requests: `resolve_proxies`, `select_proxy`, 리다이렉트의 본문 수신 후 `send` 재호출, `stream=False`의 수신 후 반환, Adapter 기본 재시도 0 | 대상 제한, 호출 상한·간격 |
| `pytest_assertion_pass` hook(공개, experimental) | `expectedResult()` 검증 수행 확인 |
| `pytest.Item`의 파일 위치와 `pluggy` 패키지 경로 | Assertion을 실행한 위치 확인 |
| plugin 이름 `html`·`junitxml`, pytest-html 요약 `prefix`가 escape 없이 렌더링되고 테스트 출력은 escape되는 동작 | 리포트의 실행 식별값 기록과 확인(16.4절 리포트 출처, 2026-11-28) |

- `requirements.txt`는 pytest와 pytest-html을 검증 버전으로 고정하고 pluggy를 명시합니다.
- pytest 의존 추가(2026-11-27): logging plugin의 옵션·ini `log_file`, 파일을 여는 조건(`os.devnull` 제외)과 trylast
  `pytest_configure`에서 여는 순서(로그 파일 출력 거부).
- 의존 추가(2026-11-28): pastebin 옵션 이름과 trylast configure 순서, tryfirst `pytest_configure`가 pytest-html의
  asset 작성보다 먼저 실행되는 순서, cleanup이 sessionfinish 뒤에 실행되는 순서, `pluginmanager.is_blocked`,
  `config._inicache`(`generate_report_on_test`), pytest-html의 `assets/`·`self_contained_html`·`data-jsonblob`,
  JUnit `testsuite`의 `hostname` 속성.
- **pytest, pytest-html, pluggy, requests 또는 urllib3 버전이 바뀌면 마스킹·판정 검증(automation의 Mock 테스트 전체)을 다시
  수행하고 통과를 확인한 후 사용**합니다.

### 14.2 리포트와 TC ID

- docstring 첫 줄의 `TC-API-<3자리>`를 `conftest.py`의 훅 한 곳에서 추출해 `user_properties`에 기록합니다.
- TC ID와 QA Result(8.3절)를 **pytest-html의 TC ID·QA Result 컬럼, JUnit XML의 `<properties>`, Slack
  메시지**에서 재사용합니다.
- TC 테스트에 TC ID가 없거나 중복되면 Mock 검증에서 실패로 처리합니다.
- Mock 검증 리포트와 실제 API 검증 리포트는 파일을 분리하고 구분해 표시합니다.
- CI에서는 pytest-html과 JUnit XML을 GitHub Actions Artifact로 업로드합니다. Mock CI의 대상·보관·접근 범위는
  16.4절에 따릅니다(2026-11-28). 실제 API 리포트의 보관 기간과 접근 범위는 **[미확정]** 입니다.

---

## 15. Exception Handling

- 광범위한 `except Exception:`을 지양하고 구체적 예외(`requests.exceptions.Timeout`, `ConnectionError`,
  `RequestException`, JSON 해석의 `ValueError` 등)를 처리합니다.
- 예외를 조용히 삼키지 않습니다. 마스킹된 로그를 남깁니다.
- Base API Client는 요청 예외를 원인이 담긴 **요청 결과 객체**(2절)로 변환합니다. QA Result는 Test Layer가
  결정합니다.
- Status Code가 4xx·5xx인 것은 요청 예외가 아니라 판정 대상 응답입니다.
- 응답 해석 실패와 예상하지 못한 구조는 임의의 기본값으로 대체하지 않습니다.
- 자동화 코드의 오류를 Fail이나 Blocked로 바꿔 숨기지 않습니다.

---

## 16. CI/CD

CI Workflow와 Slack 연동 코드는 개발 프로세스 8번째 순서에서 작성하며, 구현 담당은 Automation Developer
Agent입니다.

### 16.1 트리거

| 트리거 | 방향 |
|---|---|
| Push, Pull Request | **Mock 기반 코드 검증 우선**. 실제 API 호출과 원티드 인증 Secrets 사용 없음 |
| Schedule | 목표: 매일 08:00 KST(UTC cron `0 23 * * *`). 실행 승인 단계 4 전에는 활성화하지 않음 |
| workflow_dispatch | 수동 실행 고려. 실제 API 호출은 승인된 범위 안에서만 |

- CI에서는 14.1절의 사용 금지 항목(직접 출력 우회, `--capture=sys`, `--debug`)을 사용하지 않으며, CI 활성화 전에
  잔여 위험을 재검토합니다.
- 실제 API 실행 조건이 충족되지 않아도 Mock 기반 CI는 구축할 수 있습니다.
- **실제 API 검증이 완료되지 않은 상태에서 실제 API 정기 CI를 활성화하지 않으며**, Mock 승인만으로 활성화
  조건을 충족했다고 판단하지 않습니다(0.2절 실행 승인 단계).
- 실제 API의 CI 실행 대상은 승인된 `automation-scope.md`(2절 CI 구분, 6절 편입 조건)를 따릅니다.
- **실제 API 정기 CI는 실제 API 검증을 마치고, `automation-scope.md` 6절의 공통 조건(호출 허용·이용약관,
  인증·계정·Secrets, 호출·재시도 상한과 비교 대상 수, 코드 리뷰·실행 검증 승인, CI 접근 가능 여부, 민감정보
  미노출, 사용자 실행 승인)과 대상별 추가 조건을 충족한 후 사용자 승인을 받아 활성화**합니다.
- **최초 활성화 승인** 때 실행 범위와 조건을 기록합니다.
- 최초 승인 이후에는 **승인된 실행 범위와 조건 안에서 회차별 사용자 승인 없이** 실행할 수 있도록
  설계합니다.
- **실행 범위나 조건이 바뀌면 다시 사용자 승인**을 받습니다. 재승인 전에는 변경된 범위·조건으로 실행하지
  않습니다.
- 위 방식은 `CLAUDE.md` 워크플로우에 반영했습니다. `automation-scope.md`와의 남은 해석 사항은 0.6절에서
  관리합니다.
- GitHub Actions의 schedule은 지정 시각보다 지연될 수 있습니다.

### 16.2 러너와 인증

- QA plan의 계획은 GitHub Actions / Ubuntu입니다. **실제 API CI의 러너는 실제 접근 가능 여부를 확인한 후
  확정**합니다. Mock CI의 러너는 16.4절에 따릅니다.
- 인증 세션 관리 방식, 만료 판별, 갱신 방식은 **[미확정]** 이며 임의로 확정하거나 자동 갱신을 구현하지
  않습니다.
- 접근이 제한되면 우회하지 않고 보고합니다.

### 16.3 리포트와 알림

- 실행 흐름: `트리거 → GitHub Actions → 테스트 실행 → HTML Report·JUnit XML → 결과 집계 → Slack`
- Slack은 **결과 알림 전용**이며 승인 용도로 사용하지 않습니다.
- 알림에는 실행 종류(Mock / 실제 API), QA Result별 건수(Pass·Fail·Blocked·N/A), 이와 구분한 `미판정`·
  `미실행` 건수, 실패 TC ID와 마스킹된 원인 요약, 리포트 위치를 포함합니다.
- Blocked는 SKIPPED이므로 pytest 종료 코드에 드러나지 않을 수 있습니다. **pytest 종료 코드만으로 실행
  성공을 판단하지 않습니다.**
- 테스트가 실패해도 리포트 업로드와 알림 단계는 실행되도록 구성합니다.
- **[미확정]** 실제 API CI에서 Blocked·미판정이 있을 때의 Workflow 성공·실패 처리(Mock CI는 16.4절).

### 16.4 Mock CI 기준 (2026-11-28 승인, Phase 7A)

| 항목 | 기준 |
|---|---|
| 활성화 차단 | 트리거는 Push, Pull Request, workflow_dispatch이며 저장소 변수 `MOCK_CI_ENABLED`가 `true`일 때만 job을 실행합니다. 7A에서 변수를 설정하지 않으며 `schedule`은 두지 않습니다 |
| 러너 | `ubuntu-24.04`, Python 3.12 |
| 성공 조건 | pytest 종료 코드 0, JUnit XML 정상, 테스트 1건 이상, 실패·오류·skip 0, 대상 TC 36, **필수 Mock 테스트의 누락·부분 실행 없음**, 업로드 게이트 통과 |
| 결과 표시 | **Mock 테스트(코드 검증) 결과와 실제 QA TC 36건의 `미실행` 상태를 구분**해 표시합니다. Mock 결과를 QA Result로 집계하지 않습니다 |
| Artifact | Mock `report.html`·`junit.xml`만, 보관 7일, 저장소 권한자 접근. pytest 종료 코드가 0 또는 1이고 업로드 게이트를 통과할 때만 업로드합니다 |
| Slack | 발송 코드는 코드 상수로 비활성, 실행 도구는 미리보기만, Workflow에 Webhook을 연결하지 않습니다. 실제 발송은 별도 승인 대상입니다. **`mock-ci.yml`에는 이 기준을 유지**하며 별도의 수동 발송 검증은 아래 7A-S를 따릅니다 |
| 의존성 | 테스트용 `PyYAML` 추가, 검증 버전 고정 파일 사용, GitHub Actions는 커밋 SHA 고정 |
| 코드 위치 | `automation/reporting/` |
| 완료 범위 | 첫 Push, Workflow Push, GitHub에서의 실행은 Phase 7A 완료에서 제외하고 별도 승인을 받습니다. GitHub·Linux 동작은 그때까지 미검증입니다 |
| 보안 점검 | 첫 Push 전 점검에는 점검 이후 생성·수정한 파일을 포함한 최종 점검을 수행합니다. 비식별 조치·공개 범위(C-9)는 점검 결과 보고 후 사용자가 별도로 결정합니다 |
| 리포트 출처 | 업로드 게이트는 **이번 실행에서 생성한 리포트**만 통과시킵니다. 이전 실행의 리포트는 업로드하지 않습니다(2026-11-28, CR-P7A-01) |
| CI 환경 파일 | pytest 단계의 프로세스에는 `GITHUB_OUTPUT` 등 후속 단계에 영향을 주는 환경변수를 전달하지 않습니다. 완전한 방어가 아니며 코드 리뷰가 1차 방어선입니다(2026-11-28, CR-P7A-02) |

**CI 활성화 전 필수 검토** (2026-11-28 승인, `MOCK_CI_ENABLED` 설정 전. 14.1절 P1~P9·R1~R7과 함께 확인)

| ID | 항목 | 상태 |
|---|---|---|
| CI-1 | Push·Pull Request는 해당 ref의 Workflow가 실행되어 작성자가 활성화 조건과 게이트를 바꿀 수 있음(추정, CR-P7A-03). fork Pull Request의 Workflow 승인 설정과 브랜치 보호를 검토 | 검토(7A-V A2·U-A). **`#5` 1회 실행에 한해 조건부 수용**(2026-11-28, `#5` 적용은 사후 확정), 상시 활성화 전 재판단 필요 |

- Artifact 접근 범위(CR-P7A-04, R4)는 **비공개 저장소의 읽기 권한자가 열람하는 조건으로 수용**합니다(2026-11-28).
  공개 전환 시에는 별도로 재검토합니다. 2026-11-29 Public 전환 완료가 사용자에게서 보고됐으나 공개 상태의
  Artifact 접근 범위·보안 설정은 재검증하지 않았습니다. 기존 위험 수용을 공개 환경에 확대하지 않습니다.
- **첫 Push 전 필수 조건**(2026-11-28, 사용자 직접 수행): noreply 작성자 이메일 설정(U1-4)과 실제 Git의 포함·제외
  목록 확인. 이 조건의 충족은 Push 승인이 아닙니다. 첫 Push 이후의 확인 결과는 아래 7A-V에 기록합니다.
- Base API Client의 `trust_env=False`는 Mock CI 러너 결정 후에도 **유지**하며 Phase 7B에서 재검토합니다.
- P1~P9의 검토 상태와 후속 처리 조건은 `docs/review/phase7a-security-review.md`에 기록합니다. 검토 상태의
  기록은 위험의 수용이나 해결을 뜻하지 않습니다.

**7A-V: Mock CI GitHub 최초 실행 검증** (2026-11-28 승인, Phase 7A 완료 이후의 별도 작업)

Phase 7A의 완료 상태와 완료 기준, Phase 6·7B의 착수 조건은 바꾸지 않으며 Phase 7B는 보류합니다.

*첫 Push (2026-11-28)*

아래 표는 **첫 Push를 확인한 시점의 기록**입니다. 이후 GitHub 설정·변수·첫 Push 실행 이력은 사용자가 확인해 전달했고
(U-A), GitHub·Linux의 job 실행과 Artifact 업로드는 `#5`에서 확인했습니다. 확인 범위는 아래 "완료와 남은 항목"과 리뷰
문서를 따릅니다.

| 구분 | 내용 | 근거 |
|---|---|---|
| 확인 | 첫 Commit·Push 완료 | 사용자 보고. 로컬 `.git` 파일 대조: Commit 1건(`dc1f818`), 로컬 `origin/main` 참조가 `main`과 같음 |
| 확인 | Commit의 파일이 `docs/review/phase7a-security-review.md` 9.4절의 128개와 일치 | 파일 대조 |
| 확인 | 작성자·커미터가 noreply 형식 | 파일 대조(값 미기록) |
| 사용자 보고 | 저장소 Private 유지 | 사용자 보고(원격 설정 미확인) |
| 미검증 | 원격 저장소의 실제 내용·공개 설정, 저장소 변수, 첫 Push의 실행 이력 | - |
| 미검증 | `git status --ignored`·`git add -n .`의 수행 여부(결과의 파일 목록만 사후 대조) | - |
| 미검증 | GitHub·Linux에서의 job 실행, Artifact 업로드 | - |

*기준*

| 항목 | 기준 |
|---|---|
| 순서 | A0 문서 반영 → A1 `CI=true` 로컬 사전 검증 → A2 위험 독립 리뷰 → U-A 사용자 설정 확인·위험 결정 → U-B 최초 실행 → A3 결과 검증 → A4 실패 시 수정 → A5 보고·완료 승인 |
| 위험 수용 | CI-1, P1·P2·P4, R1~R6, P5·P7은 A2와 U-A 이후 결정합니다. 그 전에는 수용으로 보지 않으며, P5·P7의 이전 수용(U1-8)도 CI 활성화 전 재검토 대상입니다 |
| 사전 검증 | Git 제외를 반영한 격리 사본에서 `CI=true`로 전체 Mock을 실행하고 최신 Mock 리포트를 보존합니다. 새 가상환경 설치와 Linux wheel 존재 확인을 위한 PyPI 접속을 허용합니다. **macOS 결과를 Linux 검증 완료로 처리하지 않습니다** |
| 차단 문제 | A1·A2에서 실행을 막는 문제가 나오면 중단·보고하고, 승인 후 수정·재검증합니다. 임의로 수정하거나 Push하지 않습니다 |
| U-A 결정(2026-11-28) | CI-1, P1·P2·P4·P5·P7, R1~R6은 **최초 1회 `workflow_dispatch` 실행에 한해 조건부 수용**. 상시 활성화 승인이 아님. P3·R7은 `--debug` 금지와 로그 파일 제외, P6은 이전 점검 기록(재검증 아님), P8·P9는 미검증 유지. 조건은 `docs/review/mock-ci-first-run-review.md` 3절 |
| U-B 승인(2026-11-28) | `main`의 `dc1f818`, `workflow_dispatch` 1회, 실제 API 호출 없는 Mock CI, 재실행·추가 실행 금지, 종료 직후 변수 삭제. 사용자가 직접 수행하며 상시 활성화 승인이 아님 |
| 실행 결과(2026-11-28, 사용자 전달) | #2~#4는 중복 요청으로 생성된 뒤 취소(승인 조건 이탈), **#5 Success**(`main`, `dc1f818`, 4213건 통과·36건 선택 해제)를 최종 검증 대상으로 함. 변수 삭제 완료. U-B 완료, A3 검증 완료(실패·결함 0, 판단 필요 2, `mock-ci-first-run-review.md` 8절). Mock 결과이며 실제 QA TC 36건은 미실행 |
| 최초 실행 | U-A 이후 **별도 승인**을 받아 사용자가 `workflow_dispatch`로 1회 실행합니다 |
| 비활성화 | 실행 종료와 자료 저장을 확인한 직후, A3 전에 `MOCK_CI_ENABLED`를 비활성화합니다. 상시 활성화는 별도 승인입니다 |
| 확인 주체 | GitHub 설정, 실행 결과, 로그, Artifact는 사용자가 직접 확인해 전달합니다 |
| 기록 | A2·A3 결과는 `docs/review/mock-ci-first-run-review.md`에 기록합니다 |

*완료와 남은 항목 (2026-11-28 사용자 완료 승인)*

| 항목 | 내용 |
|---|---|
| 상태 | **7A-V 완료.** A0~A5, U-A, U-B 완료. A4는 수정 사항 없음(N/A) |
| 승인 이탈과 사후 확정 | 1회 승인에 `#2~#4`가 중복 생성되어 취소(추가 실행 금지 조건 미충족). U-A 조건의 나머지를 `#5`에 적용하는 것은 실행 후 확정 |
| J1 | CI 리포트의 잘린 러너 홈 경로 조각 7곳은 현재 설계의 한계로 수용(조각까지 0건이라는 뜻이 아님) |
| 변수 | `MOCK_CI_ENABLED` 삭제(사용자 보고) |
| 개선 후보(미처리) | J2(테스트 ID 표시), CR-7AV-01의 문서 표현, pytest-metadata의 재검증 대상 여부 |
| 외부 공유 전 확인 | 로컬 리포트의 계정명 일부 노출 가능성(리뷰어 보고, 재확인하지 않음) |
| 미검증 | 실제 API 응답·인증·환경 문제 판정·운영값·요청 조건(P8·P9), Slack 실제 발송, 상시 CI 동작, 테스트 실패 시의 CI 동작, pip 버전·접속 인덱스, 러너의 실제 호스트명, 실행 요약의 annotation |
| 잔여 위험 | CI-1과 해시 미고정 설치는 상시 활성화 전에 재판단. 위험 수용은 `#5` 1회에 한정 |
| 승인하지 않은 것 | 상시 CI 활성화, 추가 CI 실행, 실제 API 호출, Slack 발송, Phase 6·7B 착수. 실행 승인 단계 2~4는 미승인 |

**7A-S: GitHub Actions의 Slack 발송·수신 검증** (2026-11-28 승인, 7A·7A-V 완료 이후의 별도 작업)

Mock 결과의 알림만 검증합니다. 실제 API 호출은 없고 Phase 6·7B는 보류를 유지합니다.

| 항목 | 기준 |
|---|---|
| 발송 스위치 | `SEND_ENABLED` 상수는 `False`를 유지합니다. 전송 객체와 발송 함수에 명시적 허용 인자 `allowSend`(기본 `False`)를 추가하고, 전용 발송 도구(`automation/notify/`)만 `True`를 전달합니다. 12절·위 표의 "인자로 켤 수 없음" 원칙은 이 경로에 한해 바뀝니다 |
| 실행 경로 | 신규 `.github/workflows/slack-verify.yml`. 트리거는 `workflow_dispatch`뿐이며 `main`에서만, 저장소 변수 `SLACK_VERIFY_RUN`이 실행 번호와 같고 첫 시도일 때만 실행합니다. 이전 실행의 자동 취소를 끕니다. 발송 조건을 충족하지 않으면 보내지 않습니다 |
| 기존 안전장치 | `mock-ci.yml`은 바꾸지 않습니다(Secrets·Webhook·발송 모듈 금지 유지). 실제 API 차단을 유지합니다. 기존 테스트의 기대값 변경은 Workflow 목록 확인 1건만 승인합니다 |
| 발송 범위 | 승인한 시험 채널에 **성공 1건과 모의 실패 1건**. 모의 실패는 실제 테스트 실패가 아님을 메시지에 표시합니다. 재시도 없음, Timeout 10초 |
| Secret | `SLACK_WEBHOOK_URL`은 발송 단계의 환경에만 전달합니다. 실행 직전에 등록하고 직후 삭제하며 Webhook은 검증 후 폐기를 검토합니다 |
| 구성 | 단일 job(조건부 승인). **남는 CI-1 위험의 수용 여부는 독립 리뷰 결과 확인 후 사용자가 결정**합니다 |
| 순서 | S1 문서 → S2 구현·Mock → S3 독립 리뷰 → S4 Commit·Push(사용자) → S5 준비(사용자) → S6 발송 승인·실행 1회(사용자) → S7 검증·완료 승인 |
| 최초 승인 범위 | S1~S3의 수행에 한정했던 승인입니다. 이후 S4~S7의 결정 및 승인 기록은 아래를 따릅니다 |
| 완료해도 미검증 | 실제 테스트 실패의 알림, 정기·상시 알림, 실제 API 결과의 알림 |

**7A-S 후속 결정 및 완료 승인 기록** (2026-11-29, ROADMAP 5절 7A-S의 사용자·ChatGPT 후속 수행 기록 기준)

| 항목 | 결정 및 적용 범위 |
|---|---|
| CI-1 | 단일 job의 잔여 위험은 시험용 Webhook을 사용하는 S6 1회에 한해 조건부 수용했습니다. 의존성 유지, 실행 중 Push·PR 금지, `MOCK_CI_ENABLED` 미설정 조건을 적용합니다. 위험 자체는 미해결이며 추가 실행 전 재판단합니다 |
| Mock 게이트 실패 | 이번 발송 시험에서는 실제 발송 0건으로 처리합니다. 운영 환경의 실패 알림 정책을 변경한 것이 아닙니다 |
| 두 번째 발송 실패 | 자동 재시도하지 않고 정리 및 보고합니다. 재실행은 별도 사용자 승인과 실행 번호 지정이 필요합니다 |
| 시험 종료 | 시험용 Secret `SLACK_WEBHOOK_URL`과 변수 `SLACK_VERIFY_RUN`을 삭제하고 시험용 Webhook을 폐기합니다 |
| 후속 개선 | CR-7AS-01~04(Minor 4건)와 GitHub Environment 적용은 보류합니다. 해결 완료로 간주하지 않습니다 |
| 완료 승인 | S7 및 Phase 7A-S는 2026-11-29 사용자가 잔여 위험 및 미검증 항목 유지 조건으로 최종 완료 승인했습니다. 실행 증적과 상세 결과는 ROADMAP 5절 7A-S를 따릅니다 |

- 위 결정은 일회성 Slack 발송 시험에 한정합니다. 추가 Slack 발송, Mock CI 상시 활성화, 실제 API 호출 및 정기 CI 활성화의 승인이 아닙니다.
- 실제 API 실행 허용 여부는 미확인이고 실행 승인 단계 2~4는 미승인입니다. Phase 6·7B의 보류를 유지합니다.
- Public 전환 이후의 보안·Artifact 접근 범위 재검토는 미수행입니다. 비공개 환경에서의 위험 수용을 확대하지 않습니다.
- Shrimp Task 상태는 이번 문서 갱신에서 변경하지 않습니다.


---

## 17. Coding Convention

- 들여쓰기 2칸(1.1절).
- 한 줄 최대 길이 100자 권장.
- 함수 파라미터·반환값에 타입 힌트를 권장합니다. Python 3.12 환경을 확인하기 전(0.6절)에는 특정 버전에
  의존하는 문법이 실행 환경에서 동작하는지 확인합니다.
- 주석과 docstring은 한국어, 변수명·함수명은 영어를 사용합니다.
- 설정값(Host, 실행 설정)은 `config/`에 모으고 코드에 흩어 두지 않습니다. 미확정 값에는 주석으로 상태를
  표시합니다.
- 에러 핸들링은 필수입니다(15절).

---

## 18. Naming Convention

| 대상 | 규칙 | 예시(형식 설명용) |
|---|---|---|
| 파일명 | snake_case(Python 모듈, 기존 코드와 동일) | `base_client.py`, `test_position_list.py` |
| 클래스명 | PascalCase | `BaseApiClient`, `PositionClient` |
| Client 클래스 | `Client` 접미사 | `JobDetailClient` |
| 함수·메서드명 | camelCase, 동사로 시작 | `getJobDetail`, `findIdViolations` |
| 테스트 함수명 | `test_` + camelCase | `test_positionIdUniqueness` |
| 변수·fixture명 | camelCase | `groupId`, `positionListResult` |
| 상수 | UPPER_SNAKE_CASE | `BASE_URL`, `RECOMMENDED_GROUP_PATH` |

- pytest 훅과 외부 라이브러리의 고정 이름(`pytest_runtest_makereport`, `user_properties`), API의 필드·
  파라미터명(`group_id`, `error_code`)은 원문을 그대로 사용합니다.

---

## 19. 공통 코드 분리 기준

- **2회 이상 반복**되는 코드는 공통 메서드·함수로 분리합니다.
- 분리 위치: 공통 HTTP 처리 → Base API Client, 타입·중복·비교 → Validation Layer, 마스킹·Result 기록·응답
  저장 → `support/`.
- 범용 로직(Base API Client, 타입 검증, 마스킹)에는 원티드 전용 값을 넣지 않습니다.
- 한 TC에서만 쓰는 로직을 섣불리 공통화하지 않습니다.
- 공통화를 이유로 서로 다른 TC의 판정을 하나로 합치지 않습니다.

---

## 20. 테스트 실행 및 검증

### 20.1 Mock 검증과 실제 API 검증

| 구분 | Mock 검증 | 실제 API 검증 |
|---|---|---|
| 대상 | 공통 모듈, Mock 검증 코드, **TC 36건의 실제 자동화 테스트 코드** | 실제 서비스의 응답 |
| 입력 | 저장된 JSON과 통제된 응답 | 실행 시점의 Production 응답 |
| 실제 호출 | **금지** | 승인된 범위 안에서만 |
| 조건 | 실제 실행 조건 없이 진행 가능 | 서비스 이용 조건, 실행 권한, 실행 승인(0.2절 단계 2 이후) |
| 결과 | 코드 검증 결과 | QA Result |

- Mock 검증은 TC 36건의 실제 테스트 코드에 정상 응답, 기대결과 위반, 선행 조건 실패, 조건부 미적용 등의
  **통제된 입력을 주어 판정 경로를 확인**합니다. TC별로 해당하는 경로를 확인합니다.
- **별도 Mock 테스트 코드만 통과한 것은 전체 TC 구현의 검증 완료가 아닙니다.**
- Mock 검증의 통과 기준은 의도한 판정과 TC 코드의 실제 판정이 일치하는 것입니다. Mock 실행에서 기록된
  Pass·Fail·Blocked·N/A는 코드 검증용이며 QA Result 집계와 검증 커버리지에 포함하지 않습니다.
- 구체적인 pytest 실행 방식과 fixture 구성은 Phase 0에서 설계하고 검증합니다.
- Mock 실행에서는 실제 네트워크 호출과 Slack 전송을 금지하며, 외부 전송을 차단하는 장치를 두어 호출이
  발생하면 실패하게 합니다. 차단 장치가 동작하는지도 검증합니다.
- `--live`가 없는 실행에서 `tests/api`는 **선택 해제해 `미실행`** 으로 둡니다(skip 아님). Mock 검증은 실제 TC
  코드를 가짜 전송으로 실행하며 외부 네트워크 차단을 유지합니다(2026-11-27 승인).
- 실제 API 실행은 **기본 비활성**이며 명시적으로 켠 경우에만 수행합니다. 활성화 방식은 **pytest 옵션
  `--live`**(2026-11-27 확정, 환경변수 활성화 없음)입니다.
  - `--live`는 사용자의 실행 승인(0.2절)을 대체하지 않습니다.
  - Mock 테스트(`tests/mock`)는 `--live`와 관계없이 외부 네트워크를 차단하며, 외부 통신을 수행하는 하위
    프로세스를 사용하지 않습니다.
  - 패키지 설치와 승인된 Google Sheets 조회는 Mock 실행과 분리합니다.
- Mock 검증에는 정상 응답뿐 아니라 Fail, Blocked, N/A가 의도대로 나오는지, 필드 미존재·`null`·빈 Array·
  빈 Object가 구분되는지, 응답 재사용으로 호출 수가 지켜지는지를 포함합니다.
- Mock에서 만드는 오류 응답은 코드의 처리 경로를 확인하기 위한 것이며 실제 서비스 동작이나 새로운
  기대결과가 아닙니다.
- **Mock 통과를 실제 서비스 검증 완료로 간주하지 않습니다.** 실제 실행 조건이 충족되지 않아도 Mock 기반
  코드 검증은 진행합니다.

### 20.2 완료 기준

| 구분 | 완료 기준 |
|---|---|
| Task 완료 (코드 구현) | 코드 구현 및 Task 단위 Mock 검증 완료 |
| Phase 완료 (코드 구현·Mock) | 해당 Phase의 Task 완료, Phase 통합 Mock 검증(해당 기능과 선행 의존성) 및 완료 직전 전체 Mock 테스트 1회 통과(20.3·20.4절) |
| 전체 구현 완료 | 전체 Mock 통합 검증 및 코드 리뷰 완료 |
| 실제 API 검증 완료 (Task) | 승인된 실제 API 실행 및 결과 확인, 검증 목표 충족 |
| 실제 API 검증 Phase 완료 | 해당 Phase의 실제 API 검증 Task가 모두 검증 목표를 충족해 완료 |
| CI 활성화 | 실제 실행 조건 충족 및 사용자 승인(0.2절 단계 4) |

**실제 API 검증의 TC 결과 처리**

| 결과·상태 | 처리 |
|---|---|
| Pass, Fail | 해당 TC 검증 수행 완료 |
| Blocked | 검증 미완료. 차단 원인 기록 |
| N/A | 미적용 사유 기록 |
| 미판정, 미실행 | 검증 미완료 |

- **검증 실행 여부와 검증 목표 달성 여부를 구분**합니다.
- 검증 대상 전체가 Blocked 또는 N/A이면 검증 목표를 달성한 것으로 간주하지 않습니다.
- 일부 TC가 Blocked 또는 N/A이면 미검증 범위와 사유를 기록하고 Task의 완료 기준 충족 여부를 판단합니다.
- 검증 목표를 충족하지 못한 Task는 완료 처리하지 않습니다.
- **Task 완료를 위해 승인되지 않은 추가 호출이나 반복 실행을 하지 않습니다.**

**공통**

- 실제 API 실행 조건이 충족되지 않아도 Mock 기반 구현과 통합 검증에 대한 사용자 승인은 가능합니다.
- **Mock 검증 완료를 실제 서비스 검증 완료로 간주하지 않습니다.**
- **실제 API 검증을 목적으로 하는 Task는 Mock 검증만으로 완료 처리하지 않습니다.**
- 코드 작성만 끝난 상태는 완료가 아니며 `Mock 검증 전`으로 보고합니다.
- **비코드 작업**(환경 구성, Git·GitHub 연동 등)은 ROADMAP에 정의한 담당자의 수행과 완료 기준, 증적으로 완료를
  판단합니다. 코드 구현이 포함된 작업에는 이 기준으로 Mock 검증을 대신하지 않습니다.
- Phase 완료는 완료 기준 충족을 확인해 **사용자가 승인**하며, 승인 후 ROADMAP의 상태를 갱신합니다(0.4절).
- TC 단위의 검증 커버리지는 Pass 또는 Fail로 판정한 항목만 검증된 것으로 집계합니다. Blocked, N/A,
  미판정, 미실행은 검증 완료로 집계하지 않습니다.
- 구현 상태, Mock 검증 상태, 실제 API 검증 상태는 구분해 보고합니다.

### 20.3 3단계 검증

3단계 검증은 **코드 구현 및 Mock 검증 Phase**에 적용합니다.

1. **Task 단위**: 작성·수정한 범위의 Mock 검증을 즉시 실행합니다. 실행하지 않은 Task는 완료가 아닙니다.
2. **Phase 단위**: 해당 Phase의 기능과 선행 의존성(그 코드가 사용하는 공통 모듈과 이전 API의 테스트)을
   Mock으로 검증하고 PASSED/FAILED/ERROR/SKIPPED와 QA Result 기록 처리를 확인합니다. **Phase 완료 승인을
   요청하기 직전에 전체 Mock 테스트를 1회** 실행합니다. 실패하면 원인을 수정하고 관련 테스트를 먼저 실행한
   뒤 전체를 다시 실행합니다. Phase 3부터는 이 전체 실행에서 **Mock 전용 HTML Report·JUnit XML도 함께
   생성**합니다(2026-11-27 승인).
3. **전체 통합 검증**: 공통 기반부터 API 연계·정합성까지의 구현 Phase(0.4절 ①~⑤)를 완료한 후 TC 36건을
   포함한 **전체 회귀, 통합 검증, 코드 리뷰, 보안 검증**(민감정보 노출 검증과 14.1절 잔여 위험 확인)을 수행하고
   사용자 승인(단계 1)을 받습니다. 수정이 발생하면 영향
   범위를 확인한 뒤 다시 실행합니다.

- **실제 API 검증 Phase는 3단계 검증과 별도**이며 20.2절의 실제 API 검증 기준을 적용합니다. 전체 통합
  검증의 선행 조건이 아닙니다.
- CI 및 Slack 연동(0.4절 ⑧)의 Mock 기반 구축은 단계 1 승인 후 진행하며 Task·Phase 단위 Mock 검증을
  적용합니다. 실제 API 정기 CI 활성화는 이 구축의 완료와 별도로 관리합니다.
- 실제 API 검증은 Task·Phase마다 반복하지 않고 승인된 범위와 호출 상한을 지킵니다.
- Mock 실행 명령은 `automation/`에서 `../.venv/bin/python -m pytest`입니다(루트에서는 `automation/` 경로를
  지정합니다. 루트에서 인자 없이 실행하는 방식은 지원 대상으로 검증하지 않았습니다). Mock과 실제 API의 HTML Report·JUnit XML은
  파일을 분리합니다.
- 실패 원인은 8.2절의 범주로 구분하며, 불명확하면 추측하지 않고 보고합니다.
- 기존 `tests/test_sheets_cli.py`는 이 검증 범위에 포함되지 않습니다.

### 20.4 검증 시점과 실행 대상 (2026-11-27 승인, Phase 1부터 적용)

기존 검증 범위와 품질 기준은 유지하고 실행 시점과 대상을 정합니다.

**Task 단위**

- 신규·변경 코드와 영향 범위의 테스트만 실행합니다. 코드 수정마다 전체 테스트를 반복하지 않으며, Task 완료를
  위한 전체 실행은 요구하지 않습니다(2026-11-27 승인).
- 영향 범위가 불확실하거나 새 공통 모듈이 생기면 전체를 실행합니다.

**공통·보안 코드 변경 시** 아래 테스트(`automation/tests/mock/`)를 즉시 실행합니다.

| 변경한 대상 | 즉시 실행할 테스트 |
|---|---|
| `network_guard.py` | `test_network_guard`, `test_guard_absence`, `test_live_option`, `test_execution_refusal`, `test_report_privacy`, `test_report_masking` |
| `support/report_privacy.py` | `test_report_privacy`, `test_report_masking`, `test_execution_refusal` |
| `config/` | `test_run_settings`, `test_live_option`, `test_call_limit`, `test_report_masking`, `test_tc_catalog` |
| `clients/base_client.py` | `test_base_client`, `test_target_restriction`, `test_response_store`, `test_call_limit`, `test_identifier_path_exposure`, `test_report_masking` |
| `support/masking.py`, `secret_registry.py`, `logging_setup.py` | `test_masking`, `test_secret_registry`, `test_logging_setup`, `test_logging_connection`, `test_identifier_path_exposure`, `test_report_masking` |
| `support/report_masking.py` | `test_report_masking`, `test_execution_refusal` |
| `support/result_recorder.py` | `test_result_recorder`, `test_judgement`, `test_declared_not_judged`, `test_report_masking` |
| `support/response_store.py` | `test_response_store`, `test_call_limit` |
| `support/response_preconditions.py` | `test_api001_judgement`, `test_api002_judgement`, `test_api003_structure_judgement`, `test_api003_fields_judgement`, `test_api003_targets_judgement`, `test_report_masking` |
| `support/target_selection.py` | `test_target_selection`, `test_api003_fixtures`, `test_api003_targets_judgement` |
| `support/target_aggregation.py` | `test_target_aggregation`, `test_api003_targets_judgement`, `test_report_masking` |
| `clients/job_detail_client.py`, `clients/numeric_query_key.py` | `test_api003_client`, `test_api002_client`, `test_api003_fixtures`, `test_identifier_path_exposure` |
| `clients/recommended_group_client.py`, `clients/recommended_group_positions_client.py` | `test_api001_client`, `test_api002_client`, `test_api_linkage_judgement`, `test_identifier_path_exposure` |
| `validators/` | 해당 검증의 테스트(`test_type_validator` 등), `test_non_finite_numbers` |
| `tests/` 아래 테스트 코드 추가·변경 | 해당 테스트와 `test_isolation_rules` |
| `reporting/result_summary.py`, `report_gate.py`, `run_marker.py`, `required_tests.py` | `test_result_summary`, `test_report_gate`, `test_run_marker`, `test_required_tests`, `test_slack_message`, `test_mock_ci_workflow` |
| `reporting/slack_message.py`, `slack_sender.py` | `test_slack_message`, `test_slack_sender`, `test_send_slack`, `test_report_gate` |
| `notify/`(보안 코드, 2026-11-28) | `test_send_slack`, `test_slack_sender`, `test_slack_message`, `test_report_gate`, `test_isolation_rules` |
| 게이트(`reporting/report_gate.py` 등), `network_guard.py`, 마스킹·`secret_registry` | 위 해당 행에 더해 `test_send_slack` |
| `.github/workflows/`, `constraints-ci.txt`, `requirements.txt` | `test_mock_ci_workflow`, `test_slack_verify_workflow`(pytest·requests 등 버전 변경은 아래 "전체") |
| `tests/mock`의 테스트 추가·삭제 | `reporting/required_mock_tests.json`을 `required_tests.py`의 방법으로 직접 갱신하고 `test_required_tests` |
| `conftest.py`, `pytest.ini`, 차단 장치 모듈, `tests/mock/conftest.py`, `tests/api/conftest.py`, pytest·pytest-html·pluggy·requests·urllib3 버전 | **전체** |

- 보안 코드는 `config/`, `clients/base_client.py`, 마스킹·비밀값·로깅·리포트 마스킹·리포트 계정 정보 치환, 판정 코드와 전체 실행
  대상입니다. 새 공통·보안 모듈은 이 표에 추가합니다.

`exposure` marker의 대상은 `test_report_masking`과 `test_identifier_path_exposure` 전체(2026-11-27 승인),
`test_report_privacy`, `test_slack_message`, `test_slack_sender`, `test_send_slack` 전체(2026-11-28)입니다.

**변형 확인**(보호 코드를 일부러 바꿔 테스트가 실패하는지 확인)

- 새로 만들거나 바꾼 **안전 코드(차단, 마스킹, 판정)** 에 한해, 관련 테스트로 **Task 끝에 1회** 수행합니다.
- 그 밖의 코드의 테스트 적정성은 전체 코드 리뷰(Phase 5)에서 확인합니다.
- 수행 방식(2026-11-27 승인, Phase 3부터 적용): 원본 작업 파일이 아닌 **격리된 사본**에서 수행하고, 동일
  파일의 변형 확인을 **동시에 수행하지 않으며**, 종료 후 **원본 파일이 변경되지 않았는지 확인**합니다.
  순차 실행과 원본 보존이 보장되면 실행 환경의 백그라운드 전환을 허용합니다(2026-11-27 승인).

**민감정보 노출 검증**

- 일반 기능 검증과 실행 대상을 구분할 수 있게 `exposure` marker를 둡니다. **marker 적용은 Phase 1 Task
  분해안에 포함**하며, 적용 전에는 전체를 실행합니다.
- 옵션 없는 `pytest`는 계속 전부 실행합니다. 기본 설정에서 제외하지 않습니다.
- 다음 경우에는 반드시 실행합니다.
  - 마스킹, 비밀값, 리포트, 판정 코드, `clients/base_client.py`, `config/`, `conftest.py`, `pytest.ini` 변경
  - pytest 또는 pytest-html 버전 변경
  - Phase 완료 직전의 전체 실행(Phase 5의 보안 검증 포함)
  - 실제 API 실행 전, CI 활성화와 리포트 업로드 전(14.1절의 잔여 위험 재검토 포함)
- 여러 실행 옵션의 검증은 관련 테스트를 중심으로 수행합니다.
- 승인된 보안 기준과 검증 항목은 줄이지 않습니다.

### 20.5 코드 리뷰와 Phase 5 기준 (2026-11-27 승인)

**담당 분리**: 리뷰와 재검증은 `code-review-agent`, 수정은 `automation-developer-agent`가 합니다. 리뷰는 원본이
아닌 scratchpad의 검토 사본에서 실행하고, 원본 수정과 외부 전송(Bash 포함)을 금지하며 메인 세션이 원본 해시를
대조합니다.

| 영역 | 검토 범위(`automation/`) |
|---|---|
| R1 | 판정 정합성: TC 36건 Assertion과 기대결과·8절 대조, `expectedResult()`가 감지하지 못하는 형태 |
| R2 | 실행 차단·보안: `--live`, 외부 전송 차단, 대상 제한·리다이렉트, 마스킹, 14.1절 잔여 위험, 19번 노출, 테스트 ID |
| R3 | 순서 의존 테스트 실패 |
| R4 | `NaN`·`Infinity`, `--log-cli-level`, pytest 비공개 API 의존 |
| R5 | 호출 제한 코드(18번) |
| R6 | 구조·품질: 계층 책임, 중복, 예외 처리, 컨벤션, 의존성 |
| R7 | Mock 테스트 적정성: 실제 TC 코드 검증, 기대값의 독립성, 순서 의존, 실행 시간 |

- 병렬 리뷰는 R1 / R2·R3·R4·R5 / R6·R7의 3개로 나눕니다. 제외: `scripts/sheets`와 해당 테스트, 문서 내용,
  CI·Slack, 실제 API.
- **완료 기준**: 모든 지적에 처리 상태가 있습니다. **Critical은 반드시 해결**하며, **Major의 이월은 사용자 승인**이
  필요합니다. Minor는 개선 후보로 기록합니다.
- **Phase 5 필수 해결**: 순서 의존 테스트 실패, `group_id`·`position_id` 노출(19번), 실행 차단 관련 문제.
- 판정 기준이나 범위를 바꿔야 하는 지적은 사용자에게 확인합니다.

**호출 제한(18번)**

- `maxCallCount`는 실행 1회 전체의 **모든 실제 전송**(리다이렉트 단계 포함)을 세며, 호출 간격도 모든 전송에
  적용합니다. 상한 초과는 전송 전 차단이며 8.3절대로 `미판정`입니다.
- 자동 재시도는 구현하지 않습니다.
- TC-API-026의 추가 호출이 필요한데 설정에서 허용하지 않으면 TC-API-026은 **Blocked**이며 추가 호출을 하지
  않습니다.
- Mock 시험 값으로 검증하며 **운영값은 확정하지 않습니다.** 구현과 검증은 실제 전송 차단의 해제가 아닙니다.

**리뷰 지적에 따른 결정** (2026-11-27 승인)

| 항목 | 기준 |
|---|---|
| `NaN`·`Infinity` | Number가 아닌 값(타입 위반)입니다. Number를 기대하는 TC는 Fail입니다 |
| 호출 상한의 시작 검사 | `maxCallCount`가 필요 최소치(비교 대상 수 + 2, TC-API-026 추가 호출 허용 시 + 1)보다 작으면 실행을 시작하지 않습니다. 시작 검사와 별개로 **실행 중에도** 리다이렉트를 포함해 상한을 넘는 전송을 차단합니다. 리다이렉트로 상한에 걸려 `미판정`이 되는 대상이 순서에 따라 달라지는 것은 잔여 위험입니다 |
| 호출 간격 | 직전 응답 완료(실패는 실패 확정)부터 다음 전송까지로 적용합니다 |
| `maxRetryCount` | 실제 실행에서 0이 아니면 거부합니다 |
| TC-API-026 추가 호출 거부 | Blocked, 원인 `미확인`이며 사유로 구분합니다 |
| TC-API-030 요청 경로 불일치 | Fail을 유지합니다(TC 기대결과 1번). 해석 실패와 겹치면 8.8절 |
| 외부 통신 차단 장치 | `pytest.ini`로 불러오는 별도 모듈에 둡니다. 모듈이나 pytest 설정이 누락되어도 실제 API 전송이 발생하지 않음을 검증합니다 |
| live logging(`--log-cli-level` 등) | 모든 레벨을 지원하지 않습니다. 민감 데이터가 노출될 수 있으면 문서화에 그치지 않고 **실행을 거부**합니다 |
| 로그 파일 출력(`--log-file`, ini `log_file`) | 마스킹 없이 남는 것을 확인해 **실행을 거부**합니다(2026-11-27 추가 승인) |
| `--pastebin` | **실행을 거부**합니다(2026-11-28 승인) |
| 리포트의 로컬 계정 정보 | 생성하는 HTML·JUnit에 계정명·홈 경로·호스트명을 남기지 않습니다(2026-11-28 승인, 14.1절) |
| 의존성 | `requirements.txt`에 `urllib3>=2,<3`을 명시합니다. requests·urllib3 버전이 바뀌면 재검증합니다 |
| 개선 후보 | CR-R6-05, R6-06, R7-01, R7-02, R7-04, B-01, B-02, P5C-04, P5C-05(`docs/review/phase5-code-review.md`) |

---

## 21. Self Review 체크리스트

코드 작성을 완료로 보고하기 전에 점검합니다.

**범위·추적성**

- [ ] 승인된 Task와 TC 범위 안에서만 구현했는가?
- [ ] Assertion이 승인된 Expected Result와 대응하며 새 기대결과나 SLA를 추가하지 않았는가?
- [ ] 모든 TC 테스트 함수에 TC ID가 있고 API ID·Risk ID로 추적되는가?

**구조·판정**

- [ ] Client·Validation Layer에 최종 Assertion이 없는가?
- [ ] 필드 미존재, `null`, `[]`, `{}`를 구분하고 Boolean을 Number로 통과시키지 않는가?
- [ ] pytest 결과, 실행·판정 상태, QA Result(Pass·Fail·Blocked·N/A), 발생 원인이 분리 기록되는가?
- [ ] ERROR·미실행·기록 없는 SKIPPED를 Fail·Blocked로 일괄 변환하지 않는가?
- [ ] HTML Report, JUnit XML, Slack에서 Blocked와 N/A가 구분되는가(해당 출력을 구현한 경우)?
- [ ] 401·403만으로 인증 만료를 판정하지 않는가?
- [ ] 실행 대상 제외를 Blocked·N/A로 기록하지 않는가?
- [ ] 비교 TC의 집계와 제외 사유 기록이 구현되었는가?

**호출·데이터**

- [ ] 동적 ID를 실행 시점에 확보하고 Sample의 값을 고정 기대결과로 쓰지 않았는가?
- [ ] 응답을 재사용하고 불필요한 호출이 없는가? 공유 응답을 변경하지 않는가?
- [ ] 테스트 간 실행 순서 의존성이 없는가?
- [ ] 모든 요청에 Timeout이 있고 미확정 수치를 임의로 확정하지 않았는가?
- [ ] 원본 Samples와 JSON을 변경하지 않았는가?

**보안·품질**

- [ ] 인증 정보가 코드, JSON, Git, Shrimp Task, 로그, 리포트에 없는가?
- [ ] `print()` 대신 `logging`을 쓰고 예외를 구체적으로 처리·기록했는가?
- [ ] 17~18절의 컨벤션(2칸, camelCase / PascalCase, 한국어 주석)을 지켰는가?

**검증**

- [ ] 실제로 pytest를 실행해 결과를 확인했는가?
- [ ] Mock 검증에서 실제 호출이 차단되는가?
- [ ] 별도 Mock 코드뿐 아니라 대상 TC의 실제 테스트 코드 판정 경로를 Mock으로 검증했는가?
- [ ] 20.2절의 완료 기준을 적용하고 Mock 검증과 실제 API 검증을 구분해 보고하는가?
- [ ] 실제 API 검증 Task는 검증 목표 충족 여부와 미검증 범위·사유를 기록했는가?
- [ ] Task 상태와 실제 코드 상태가 일치하는가?

---

## 22. 알려진 Production 서비스 결함

자동화 코드와 Assertion은 정상이지만 실제 서비스의 결함으로 확인되어 TC가 실패하는 사례를 기록합니다.

**현재 등록된 사례는 없습니다.**

- TC 실패만으로 등록하지 않습니다. 근거를 분석하고 사용자 확인을 거쳐 등록합니다.
- `(관찰 기준)` 위반, API 간 값의 시점 차이처럼 결함 여부가 미확정인 사례는 확정 결함으로 등록하지 않고
  실행 결과 보고에 남깁니다.

| 결함 ID | 발견일 | API ID | 관련 TC ID | 현상 | 근거 | 상태 |
|---|---|---|---|---|---|---|

---

## 변경 이력

| 날짜 | 변경 사유 | 상태 |
|---|---|---|
| 2026-11-26 | 라프텔 스토어 UI 자동화용 Guide를 원티드 API 자동화용으로 재작성. 0~22절 번호 유지, UI·사이트 종속 내용과 이전 승인·변경 이력 제외 | 검토 대기 |
| 2026-11-26 | 사용자 검토 결정 반영: 코딩 스타일 유지, 목표 구조·`automation/`·루트 `requirements.txt`·응답 저장소·Result 기록기 수용, ROADMAP 경로 `docs/roadmap/ROADMAP.md`, pytest 결과와 QA Result 분리 관리, 완료 기준, Agent 상태, CI 실행 승인 방식, 향후 확인 사항(0.6절) | 검토 대기 |
| 2026-11-26 | 추가 결정 반영: 실제 API 검증 Task 완료 기준, 실제 API 검증 Phase 분리, 실행 승인 4단계, Blocked의 pytest 처리(SKIPPED) 확정, 요청 결과 객체 도입. 원문 검토 반영: 숫자 Query Key 사용 조건, 빈 Array 판정 기준(승인 TC 우선), TC 실제 코드의 Mock 검증 | 검토 대기 |
| 2026-11-26 | 사용자 최종 승인. 추가 반영 사항(CI 접근 확인의 순환 의존 방지, 실제 API 검증 Phase 완료 기준, CI·Slack Mock 구축과 정기 실행 활성화 분리, Mock 통과 기준, 빈 Array·유효 비교 대상 미확보의 승인 TC 기준 유지) 수용. 미결 사항(TC-API-011 빈 목록 차이, 선정 문서 6절 조건 4 해석, 최초 실제 실행과 정기 CI의 조건 구분, CI 러너·Artifact·Workflow 기준의 적용 시점, TC-API-026 표현 차이, `CLAUDE.md` 승인 절차 정합성, 정기 CI 활성화 전 실제 API 검증 완료 범위)은 승인 차단 조건이 아니며 이후 정합성 검토 또는 실행 준비 단계에서 처리. TC 기대결과·판정 기준 변경 없음 | 승인완료 |
| 2026-11-26 | 사용자 승인(정합성 검토 결과 반영): CI·Slack 구현 담당 지정, Phase 0의 Agent·사용자 담당 분리, Shrimp 분해 담당(메인 세션)과 `append` 전용·삭제·초기화 금지, 비코드 작업의 ROADMAP 정의, 사용자 Phase 완료 승인 후 Roadmap Agent의 상태 갱신(0.2·0.4·16·20.2절). Agent 상태·경로 현행화와 API 명세서 Agent 미사용 표기(0.3·3.1절). 남은 미결 사항을 해결 시점별로 기록(0.6절). `CLAUDE.md` 실행 승인 절차 일치 반영. TC 기대결과·판정 기준 변경 없음 | 승인완료 |
| 2026-11-26 | 사용자 승인(Shrimp 연동 절차 반영): ROADMAP 승인 후 Phase별 `plan_task` → `process_thought` → `analyze_task` → `reflect_task`, `split_tasks` 실행 전 분해안 보고·승인 대기, 승인 후 `append` 생성, Developer Agent의 승인된 Task 단위 구현·검증(0.2·0.4절). Phase 완료 승인·상태 갱신 규칙, 실행 승인 기준, 구현 범위 변경 없음 | 승인완료 |
| 2026-11-26 | 사용자 승인(Shrimp 연동 절차 수정 승인 및 추가 확정): Developer Agent의 Task 시작 조건(분해안 승인 일자·범위 전달과 일치 확인, 승인 기록은 Task `notes`), 사용자 수행 항목의 Shrimp 관리와 메인 세션의 상태 갱신(미결 N-1 해소), Task 생성 후 내용 변경의 재승인(0.4·0.6절). 승인 기준과 구현 범위 변경 없음 | 승인완료 |
| 2026-11-26 | 사용자 승인(문서 참조 정책 개선): 참조 우선순위와 Google Sheets 조회 조건은 `CLAUDE.md`를 참조(5.1절). 구현 범위·판정 기준·승인 절차 변경 없음 | 승인완료 |
| 2026-11-26 | 사용자 결정 반영: C-10(Python 3.12, 기존 `.venv` 미삭제), C-8(제외 규칙·환경변수 이름), C-1(외부 네트워크·Slack 전송 차단과 검증, 샌드박스·hook 미추가), C-7(조건부 검증 대상 6건 한정). 구현은 미착수. TC 판정 기준·구현 범위 36건 변경 없음 | 승인완료 |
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
| 2026-11-27 | Phase 0 완료 승인에 따른 현황 문구 갱신(C-1·C-7·C-8 상태, 구현 현황). 범위·판정 기준·승인 절차 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(검증 시점 권장안): Task는 영향 범위 테스트, Phase 1~4는 해당 기능·선행 의존성 검증, Phase 완료 직전 전체 Mock 1회, Phase 5는 전체 회귀·통합·코드 리뷰·보안 검증, 공통·보안 코드 변경 시 즉시 실행 대상. TC 36건·판정 기준·품질 기준·실행 및 CI 승인 절차 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(Phase 1 분해안과 판단 기준 D1~D9): 응답 확보 상황별 판정(Phase 1~4 공통), Content-Type 비교, --live 없는 tests/api 선택 해제, ID 카탈로그, API-001 관련 결정, exposure 대상, 20.4절 추가 검증 조건 2건. 승인된 TC 기대결과·구현 범위 36건·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(Phase 1 완료 시 결정 1~5): 선언한 미판정의 pytest FAILED 유지와 A-4 때 재검토, 실행 전 확정 사항 16~18 추가, 실제 API 전송 차단 유지, 20.4절 표 보완, 현황 갱신. TC·기대결과·구현 범위 36건·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | Phase 1 완료 승인에 따른 현황 문구 갱신. 범위·판정 기준·승인 절차 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인: C-5 결정(TC-API-011은 TC 기준) 반영, 현황 문구 현행화(0.4절 ROADMAP 상태, 3.1절 `support/` 설명, 0.6절 `pluggy`). TC·기대결과·판정 기준·구현 범위 36건·승인 절차 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(Phase 2 분해안과 판단 기준 D1~D8, D4는 사용자 지정 순서): 8.6절 추가, 20.4절 표에 공통 판정 모듈 추가, 실행 전 확정 사항 19 추가. TC·기대결과·구현 범위 36건·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(Phase 2 완료 처리 조건): 실행 전 확정 사항 19를 전체 출력 경로로 확대, 18의 호출 제한 코드 담당을 Phase 5로 명시, 8.6절에 인코딩할 수 없는 `group_id` 추가, 변형 확인 수행 방식(20.4절)과 Phase 완료 전체 Mock의 리포트 생성(20.3절)을 Phase 3부터 적용. TC·기대결과·구현 범위 36건·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | Phase 2 완료 승인에 따른 구현 현황 갱신(3.1절). 범위·판정 기준·승인 절차 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(Phase 3 분해안과 D1~D9, D5·D6 보완): C-6 결정, 8.7절 추가, 18·19번 보완, 변형 확인의 백그라운드 전환 조건, Phase 3 T2~T4 병렬 수행. TC·기대결과·구현 범위 36건·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(작업 방식 변경, Phase 4부터): Task 분해부터 실행까지 중간 승인 없이 연속 진행, 사용자 결정이 필요한 경우에만 중단, Phase 완료 승인 유지. 실제 API 실행·CI 활성화 승인 절차, 구현 범위·판정 기준 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(Phase 3 완료): 구현 현황 갱신(3.1절), 20.4절 표에 새 모듈 추가, 19번에 확인한 노출 조건 추가, 8.7절에 Phase 4 비교 TC의 판정 순서 적용, `NaN`·`Infinity` 처리는 Phase 5 코드 리뷰 대상. TC·기대결과·구현 범위 36건·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 결정(Phase 4 판정 기준 3건): 8.8절 추가. TC·기대결과·구현 범위 36건·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(Phase 4 결정): 8.8절에 겹침 판정 2건 추가, C-11 결정, 순서 의존 테스트 실패를 Phase 5 필수 해결 항목으로 지정. TC·기대결과·구현 범위 36건·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | Phase 4 완료 승인에 따른 구현 현황 갱신(3.1절). 범위·판정 기준·승인 절차 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(Phase 5 리뷰 구성·범위·완료 기준과 추가 기준, 호출 제한 결정 2건): 0.3절에 `code-review-agent`, 20.5절 추가, C-11 갱신. TC·기대결과·구현 범위 36건·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | 사용자 승인(Phase 5 리뷰 지적 결정 1~12번과 추가 조건 3건): 20.5절 결정 표, 20.4절 표와 `exposure` 대상 갱신, 14.1절 live logging. TC·기대결과·구현 범위 36건·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-27 | Phase 5 수정에 따른 현행화: 14.1절 의존 목록·live logging 결과, 20.4절 표, 3.1절. 판정 기준·범위 변경 없음 | 승인완료 |
| 2026-11-28 | 사용자 승인(Phase 5 완료 전 보완과 완료 처리, 실행 승인 단계 1은 Mock 기반만): `--pastebin` 거부, 리포트의 로컬 계정 정보 치환, 실제 실행·CI 전 필수 검토 항목(14.1절, 0.6절 20번), 20.4절 표와 `exposure` 대상, 이후 작업의 분해안 승인 방식(0.4절). TC·기대결과·구현 범위 36건 변경 없음 | 승인완료 |
| 2026-11-28 | 사용자 승인(Phase 7A 분해안과 D1~D7, 추가 조건 4건): 16.4절 Mock CI 기준 추가, A-4 Mock CI분 결정, 3.2절 `reporting/`, 14.2·16.3절 갱신. TC·기대결과·판정 기준·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-28 | 사용자 승인(Phase 7A 리뷰 R1~R4): 16.4절에 리포트 출처·CI 환경 파일 기준, CI 활성화 전 필수 검토(CI-1), `trust_env=False` 유지·7B 재검토, 0.4절에 절차 편차와 재발 방지. TC·판정 기준·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-28 | Phase 7A 구현에 따른 현행화: 3.1절, 14.1절 의존 목록, 20.4절 표와 `exposure` 대상. 판정 기준·범위 변경 없음(Phase 완료 승인 아님) | 승인완료 |
| 2026-11-28 | 사용자 승인(U1-1~U1-8): C-9 결정, 11.3절을 합성 Fixture 기준으로 변경(수집 원본은 로컬 유지·Git 제외), 3.1절. TC·기대결과·판정 기준·선정 범위·원본 Sample 변경 없음 | 승인완료 |
| 2026-11-28 | 사용자 승인(Phase 7A 완료, T0~T12 완료 범위): 3.1절 상태, 16.4절의 R4 수용과 첫 Push 전 필수 조건. 잔여 위험·CI 활성화 전 검토 조건 유지. 실제 API·Slack·CI·Git·다음 Phase 승인 아님 | 승인완료 |
| 2026-11-28 | 사용자 승인(7A-V 분해안, D1~D5, Q1~Q5): 16.4절에 7A-V 기준과 첫 Push의 확인·미검증 구분, 0.6절 C-9, 3.1절. Phase 7A 완료 기준, Phase 6·7B 착수 조건, TC·기대결과·판정 기준·선정 범위 변경 없음. CI 활성화 승인 아님 | 승인완료 |
| 2026-11-28 | 사용자 승인(U-A의 UA-2·UA-3): 16.4절에 최초 1회 실행에 한한 위험 조건부 수용과 CI-1 상태, U-B 최초 1회 실행 승인. 상시 활성화, 실제 API, TC·판정 기준 변경 승인 아님 | 승인완료 |
| 2026-11-28 | 사용자 전달(U-B 실행 결과)의 반영: 3.1절, 16.4절의 실행 결과. U-B·A3 미완료, 상시 활성화·실제 API 승인 아님 | 승인완료 |
| 2026-11-28 | 사용자 전달 증빙과 사후 확정(UA-2의 #5 적용) 반영: 3.1절, 16.4절의 U-B 완료와 A3 결과. 7A-V 완료, 상시 활성화, 실제 API 승인 아님 | 승인완료 |
| 2026-11-28 | 사용자 승인(Guide 갱신): 7A-V 완료 승인(같은 날)에 맞춰 3.1절과 16.4절의 상태 갱신, 완료와 남은 항목 표 추가. 미검증·잔여 위험·이탈 이력 유지. 실제 API 검증·상시 CI 활성화·Commit·Push·Phase 6·7B 승인 아님. TC·판정 기준·실행 승인 단계 변경 없음 | 승인완료 |
| 2026-11-28 | 사용자 승인(문서 표현 차이 1·2·4번 정리): 16.4절 CI-1 상태 표현 통일. 검증 결과·잔여 위험·이탈 이력·TC·판정 기준 변경 없음 | 승인완료 |
| 2026-11-28 | 사용자 승인(7A-S, S-1~S-4): 16.4절에 7A-S 기준(발송 허용 인자, 수동 전용 Workflow, 실행 번호 변수, 발송 2건), 12절 Webhook 변수 이름. 실제 발송·CI 실행·Commit·Push 승인 아님. TC·기대결과·판정 기준 변경 없음 | 승인완료 |
| 2026-11-29 | ROADMAP 후속 수행 기록 및 사용자 최종 승인 반영: C-9 Public 전환 사용자 보고, 16.4절 공개 환경 재검토 미수행, 7A-S 일회성 위험 수용·발송 실패 처리·시험 종료·개선 보류 및 S7 완료 승인 기록. 기존 TC·기대결과·판정 기준·실행 승인 단계 유지. Guide 수정안 자체의 검토·승인은 대기 | 현행화 검토 대기 |
