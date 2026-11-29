# AI 기반 리스크 중심 API 테스트 자동화

**원티드 추천 포지션 서비스 적용 PoC** · 개인 QA 포트폴리오

원티드 추천 포지션의 API 데이터 무결성과 API 간 정합성을 검증하기 위해, QA 전략 수립부터 테스트 케이스 설계, 자동화 구현, CI 및 결과 보고까지 연결한 프로젝트입니다. AI Agent를 활용하되 QA 엔지니어가 검증 기준과 실행 범위를 결정하고 각 주요 산출물을 승인하는 방식으로 설계했습니다.

> 실제 서비스 API 자동화 실행 및 정기 CI는 호출 허용 여부와 실행 조건이 확정되지 않아 보류했습니다. 아래 통과 건수는 Mock 기반 코드 검증 결과이며 실제 서비스 품질 검증 결과가 아닙니다.

## 1. 프로젝트 결과

| 항목 | 결과 |
|---|---:|
| 분석 대상 API | 3개 |
| 식별 리스크 | 17개 |
| 설계 및 구현 TC | 36건 (P0 30 / P1 6) |
| 자동화 대상 분류 | 선정 22 / 조건부 14 |
| 리스크 설계 커버리지 | 14/17 (전체 3 / 부분 11 / 보류 3) |
| 최신 Mock CI | 4,343건 통과 |
| 실제 서비스 QA | TC 36건 미실행 |
| Slack 발송 시험 | 성공·모의 실패 메시지 각 1건 수신 |

## 2. 문제 정의 및 테스트 전략

추천 그룹과 추천 공고가 동적으로 변경되는 개인화 서비스에서는 고정된 데이터를 기준으로 반복 검증하기 어렵습니다. 또한 응답의 정상 여부만 확인해서는 목록과 상세 데이터의 불일치를 발견하기 어렵습니다.

```mermaid
flowchart LR
    A[API-001 추천 그룹 조회] -->|그룹 ID| B[API-002 그룹별 추천 포지션 조회]
    B -->|공고 ID| C[API-003 공고 상세 조회]
    B --> D[목록·상세 데이터 정합성 검증]
    C --> D
```

| 검증 영역 | 접근 방식 |
|---|---|
| 응답 구조 | 상태, 데이터 구조 및 타입 검증 |
| 데이터 무결성 | 공고 ID 유일성, 조회 건수, null 및 허용 타입 검증 |
| API 간 정합성 | 공고·회사 ID, 공고명, 지역, 경력, 고용 형태 등 승인된 비교 필드 검증 |
| 동적 데이터 | 실행 시점의 응답을 기반으로 비교 대상 선정 |
| 실행 효율 | 동일 실행 내 응답 공유 및 불필요한 중복 호출 방지 설계 |

관찰 데이터
- 공식 API 명세나 비즈니스 요구사항으로 간주하지 않음
- 확인되지 않은 정책은 검증 범위 보류

## 3. AI 활용 프로세스와 직접 기여

```mermaid
flowchart TD
    A[사용자: API 분석 및 Sample 수집] --> B[사용자: QA Plan·리스크 분석]
    B --> C{사용자 승인}
    C --> D[AI: 리스크 기반 TC 생성]
    D --> E[사용자: TC 검토·자동화 범위 선정]
    E --> F{사용자 승인}
    F --> G[AI: 자동화 코드 구현]
    G --> H[사용자·AI: 코드 리뷰 및 Mock 검증]
    H --> I{사용자 승인}
    I --> J[승인된 Mock CI 실행 및 리포트]
    J --> K[별도 승인된 Slack 발송 시험]
```

| 구분 | 수행 내용 |
|---|---|
| 직접 기여 | DevTools 기반 API 분석 및 데이터 수집, QA Plan·리스크 분석, TC 기대결과 검토 및 승인, 자동화 범위 선정, 실행 정책 및 보안 위험 판단, CI 실행 및 Slack 수신 확인 |
| AI 활용 | Claude Code의 Agent·Skill을 활용한 TC 초안 생성, 자동화 코드 구현, Mock 테스트 작성, 독립 코드 리뷰, 로드맵 및 문서 관리 |
| 작업 관리 | Shrimp Task Manager MCP를 활용한 단계별 Task 관리 |
| 품질 통제 | CLAUDE.md 공통 규칙, 승인된 산출물 참조, 사용자 승인 게이트, 미확인 정보 임의 생성 금지 |

AI 활용의 기대 효과
- 반복적인 TC·코드 작성 부담 감소
- 검증 기준의 일관성 확보
- 변경 시 반복 검증의 재사용성 향상
##### 실제 업무 시간 절감률은 측정하지 않았습니다.

## 4. 자동화 프레임워크

```mermaid
flowchart TD
    A[pytest TC] --> B[API별 Client]
    B --> C[공통 Base Client]
    C --> D[Mock Transport]
    A --> E[공통 Validator·응답 공유]
    E --> F[판정 및 결과 집계]
    F --> G[HTML Report·JUnit XML]
    G --> H[GitHub Actions 업로드 및 판정 게이트]
    H --> I[별도 승인된 Slack 발송 시험]
```

- Client, Validator, 실행 설정, 결과 처리 모듈을 분리하여 재사용 가능한 구조로 구성
- Pass / Fail / Blocked / N/A 및 미판정·미실행 구분
- 기본 실행에서 실제 API TC를 선택 해제하고 네트워크 차단 장치 적용
- 실제 요청 제한, 인증 주입 인터페이스 및 민감정보 마스킹을 설계
(실제 인증 연결과 운영 설정은 미확정)

**기술 스택**
- Python
- Requests
- pytest
- pytest-html
- GitHub Actions
- Slack Incoming Webhook
- Google Sheets
- Claude Code

## 5. CI 및 결과 보고 검증

| Workflow | 검증 결과 | 실행 시간 |
|---|---|---:|
| mock-ci #5 | 4,213건 통과 / 36건 선택 해제 | 4분 21초 |
| slack-verify #1 | 4,343건 통과 / 36건 선택 해제 | 5분 33초 |

[GitHub Actions 실행 이력](https://github.com/erik042156/wanted-api/actions)에서 확인할 수 있습니다. 두 성공 실행 모두 수동 실행이며, 이전 취소·Skipped 이력도 동일 페이지에 남아 있습니다.

HTML 및 JUnit XML 리포트 생성과 업로드 게이트를 구성했습니다. 별도 Slack Workflow에서 성공 및 모의 실패 메시지의 발송·수신을 검증했으며, 모의 실패는 실제 테스트 실패가 아닙니다.

## 6. 프로젝트 구조

```text
wanted-api/
├── .claude/               # Agent 및 Skill
├── .github/workflows/     # Mock CI 및 Slack 발송 시험
├── automation/
│   ├── clients/           # API Client 및 공통 요청 처리
│   ├── config/            # 실행 설정 및 TC 관리
│   ├── validators/        # 공통 데이터 검증
│   ├── support/           # 응답 공유, 마스킹, 결과 기록
│   ├── reporting/         # 리포트 및 결과 집계
│   └── tests/             # API TC 및 Mock 테스트
├── docs/                  # TC, 자동화 기준, 로드맵, 리뷰
├── scripts/sheets/        # Google Sheets 지원 도구
├── CLAUDE.md              # 프로젝트 공통 지침
└── requirements.txt
```

## 7. 주요 산출물

| 문서 | 내용 |
|---|---|
| [CLAUDE.md](CLAUDE.md) | AI 작업 지침 및 사용자 승인 워크플로우 |
| [API TC](docs/tc/api-tc.md) | 승인된 API 테스트 케이스 |
| [자동화 대상 선정](docs/automation/automation-scope.md) | 사용자 직접 선정 및 검증 범위 정의 |
| [자동화 개발 가이드](docs/automation/AUTOMATION_GUIDE.md) | 구현·판정·보안·실행 기준 |
| [ROADMAP](docs/roadmap/ROADMAP.md) | Phase별 구현 범위 및 검증 이력 |
| [Mock CI 실행 리뷰](docs/review/mock-ci-first-run-review.md) | 최초 GitHub Mock CI 검증 및 잔여 위험 |
| [보안 리뷰](docs/review/phase7a-security-review.md) | 초기 Push 전 보안 점검 및 공개 범위 관리 |
| [Slack 발송 검증 리뷰](docs/review/phase7as-slack-verify-review.md) | Slack 발송·수신 검증 결과 및 잔여 위험 |

## 8. 현재 범위 및 후속 과제

2026-11-29 기준 Mock 기반 자동화 구현, GitHub Actions 실행 검증, Slack 발송 시험을 완료했습니다. 실제 API 자동화 실행과 정기 CI는 보류 상태입니다.

- 실제 서비스 호출 허용 여부 및 인증·호출 제한·실행 조건 확정
- 실제 QA TC 36건과 리스크 17개에 대한 서비스 검증 (현재 실제 리스크 검증 0/17)
- 실제 실패 알림 및 정기 CI 검증
- Public 저장소 전환 이후 보안·로그·Artifact 접근 범위 재검토 및 잔여 위험 관리

본 프로젝트는 개인 학습 및 포트폴리오 목적의 PoC이며 원티드의 공식 프로젝트 또는 공식 API 명세가 아닙니다. 실제 수집 원본과 인증정보는 공개 대상에서 제외하도록 설계했고, Mock 검증에는 합성 Fixture를 사용합니다.
