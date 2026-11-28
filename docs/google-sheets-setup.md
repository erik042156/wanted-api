# Google Sheets 연동 설정 가이드

`api-spec-generator` Agent가 Google Sheets API(서비스 계정)로 수집 데이터를 읽고 명세서 초안 시트를 쓰기 위한 설정 절차다.

## 1. Google Cloud 설정 (사용자 작업)
1. Google Cloud 프로젝트를 만들거나 기존 프로젝트를 선택한다.
2. **Google Sheets API**를 사용 설정한다.
3. 서비스 계정을 만들고 JSON 키를 발급한다. (역할 부여는 불필요, 시트 공유로 권한 제어)
4. 대상 스프레드시트를 서비스 계정 이메일(`...@...iam.gserviceaccount.com`)에 **편집자**로 공유한다.

## 2. 로컬 환경 구성
Python 3.12를 사용한다.

```bash
python3.12 -m venv .venv          # .venv가 이미 있으면 실행하지 않는다
.venv/bin/python -m pip install -r requirements.txt
mkdir -p credentials
# 발급받은 JSON 키를 credentials/service-account.json 으로 저장 (커밋 금지)
cp -n .env.example .env           # 기존 .env는 덮어쓰지 않는다. 이후 용도별 스프레드시트 ID 입력
```

## 3. 연결 확인
```bash
.venv/bin/python scripts/sheets/sheets_cli.py --spreadsheet "$(grep '^TC_SPREADSHEET_ID=' .env | cut -d= -f2-)" check
```
확인할 문서에 맞춰 `API_SPREADSHEET_ID`, `RISK_SPREADSHEET_ID`, `TC_SPREADSHEET_ID` 중에서 선택한다.

성공 시 스프레드시트 제목과 시트 목록이 JSON으로 출력된다.

## 4. 환경변수
| 이름 | 설명 |
|------|------|
| `API_SPREADSHEET_ID` | API 목록, API Samples 문서의 ID 또는 URL |
| `RISK_SPREADSHEET_ID` | QA 준비문서의 ID 또는 URL |
| `TC_SPREADSHEET_ID` | TC 스프레드시트의 ID 또는 URL |
| `SPREADSHEET_ID` | (선택) `--spreadsheet`를 생략할 때의 기본 대상. 위 세 변수는 `--spreadsheet` 인자로 전달해 사용 |
| `GOOGLE_APPLICATION_CREDENTIALS` | 서비스 계정 키 파일 경로 (프로젝트 루트 기준 상대 경로 가능) |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | 키 JSON 전체 문자열. GitHub Actions에서는 Secrets로 주입 |
| `SHEETS_WRITE_PREFIX` | 쓰기를 허용할 시트 이름 접두사 (기본 `API 명세서`) |

## 5. CLI 명령
CLI 명령, 종료 코드, 안전장치의 정의는 이 문서를 단일 기준으로 한다. (Agent·Skill 문서는 이 내용을 다시 정의하지 않고 참조한다.)

| 명령 | 설명 |
|------|------|
| `check` | 인증·접근 확인, 시트 목록 출력 |
| `read --sheet 이름 [--range A1:Z100]` | 시트 읽기 (모든 시트 허용) |
| `create-sheet --title 이름` | 새 시트 생성. 같은 이름이 있으면 `_v2`, `_v3` 부여 |
| `write --sheet 이름 --input rows.json [--append]` | 2차원 배열 JSON 쓰기. 내용이 있는 시트는 덮어쓰지 않음 (빈 시트 판정은 5.1) |
| `format --sheet 이름 [--header-rows N] [--category-col N] [--review-col N]` | 헤더 고정, 필터, 분류 열 값 목록(관찰/추정/미확인)과 검토 상태 열 값 목록(미검토/승인/보류/수정필요) 드롭다운 제한. `--header-rows`는 컬럼 헤더 행 번호이자 고정 행 수(기본 1)이며, 필터는 헤더 행부터, 값 제한은 그 다음 행부터 적용 |
| `update-cells --sheet 이름 --input changes.json [--dry-run \| --apply --approval-ref 근거] [--log-dir 경로]` | 기존 셀 값 수정 (5.2) |

지원하지 않는 작업(행·열 삽입/삭제, 시트 삭제, 서식 변경 등)에 대한 명령은 없다. 해당 작업이 필요하면 CLI를 우회하지 말고 사용자에게 CLI 확장 또는 직접 수정을 요청한다.

### 5.1 `write`의 빈 시트 판정
- 빈 시트로 처리: 값이 없는 시트(`[]`, `[[]]`), 빈 문자열("")만 있는 시트, 서식만 있는 시트
- 내용이 있는 시트로 처리: 공백 문자, 숫자 `0`, Boolean `FALSE`, 수식이 하나라도 있는 시트. 수식은 결과가 빈 문자열이어도 수식 문자열로 조회(FORMULA 방식)하여 보호한다.
- `--append`는 판정과 무관하게 기존 내용 뒤에 행을 추가한다.

### 5.2 `update-cells`
변경 요청 파일은 `[{"cell": "G42", "expected": "변경 전 값", "value": "새 값"}, ...]` 형식이며, 세 키만 허용한다. `expected`와 `value`는 문자열이다. (셀을 비우려면 `value`를 빈 문자열로 지정)

| 구분 | 규칙 |
|------|------|
| 동작 모드 | 기본은 dry-run(전후 diff만 출력, 시트·로그 변경 없음). 반영은 `--apply`. `--dry-run`과 `--apply`는 함께 쓸 수 없음 |
| 승인 근거 | `--apply`에는 `--approval-ref`(200자 이하) 필수 |
| 수정 가능 영역 | `--sheet`가 쓰기 허용 접두사 시트이고, 4행 이후 A~K열의 단일 셀이며, 값이 있는 마지막 행 이내의 기존 데이터 행. 행 추가는 불가 |
| 수정 상한 | 한 번에 최대 200개 셀. 같은 셀 중복 지정 불가 |
| 분류 열 | H열 값은 관찰/추정/미확인만 허용 |
| 값 기록 | RAW 방식(`=`로 시작해도 수식으로 해석하지 않음). 셀당 50,000자 이하 |
| 전체 거부 | 입력·정책 검증에 하나라도 실패하면 어떤 셀도 수정하지 않음. 반영은 `batch_update` 1회 호출 |
| 변경 전 값 대조 | dry-run과 apply 모두 실행 시점의 값을 다시 읽어 `expected`와 비교. 다르면 전체 거부. 수식 셀은 수식 문자열로 대조 |
| 반영 후 검증 | 반영 후 다시 읽어 `value`와 다르면 성공으로 처리하지 않음(종료 코드 6) |
| 변경 로그 | `--apply` 실행마다 JSON 로그를 `logs/sheets/`(또는 `--log-dir`)에 기록. 시트 이름, 승인 근거, 셀별 변경 전·후 값, 결과 상태(`started` / `applied` / `rejected` / `write_failed` / `verify_failed`)를 담음. 로그를 쓸 수 없으면 반영하지 않음(종료 코드 2). 로그 파일은 `.gitignore`로 커밋에서 제외 |

`expected`와 `--approval-ref`가 보장하는 것과 보장하지 않는 것:
- 보장하는 것: 마지막으로 읽은 이후 같은 셀이 바뀌었다면 덮어쓰지 않음(동시 수정 감지), 승인 근거와 변경 전후 값의 사후 추적 가능성
- 보장하지 않는 것:
  - `--approval-ref`는 기록용 문자열이다. 실제로 사용자 승인이 있었는지는 CLI가 검증할 수 없다. 승인 여부는 호출하는 쪽(Agent)이 사용자 지시로 확인해야 하며, 승인 범위를 넘는 수정은 사전 승인을 받아야 한다.
  - `expected` 대조와 쓰기 사이에는 짧은 시간차가 있다. Google Sheets API에는 비교 후 쓰기(compare-and-set)가 없어 그 사이의 다른 사용자 수정은 감지하지 못한다.
  - `expected`는 값이 같은지만 본다. 변경 내용이 올바른지(분류·근거의 적절성)는 판단하지 않는다.
  - 검증 실패 전의 입력 형식 오류(코드 5)와 일부 정책 오류는 시트 접근 전에 거부되므로 로그가 남지 않는다.
  - 서식, 데이터 검증, 셀 메모 등 값 이외의 변경은 대조·기록하지 않는다.

### 5.3 종료 코드
| 코드 | 의미 | 처리 |
|------|------|------|
| 0 | 성공 | - |
| 2 | 설정·인증 정보 누락, 변경 로그 기록 불가 | 중단하고 사용자에게 안내 |
| 3 | 외부 접근 실패(권한, 네트워크, 시트 없음, 쓰기 API 오류) | 중단하고 안내. 쓰기 오류는 시트 상태를 확인 |
| 4 | 정책 위반(쓰기 불가 시트, 보호 영역·상한 초과, `expected` 불일치, 승인 근거 누락 등) | 재시도하지 않음. 사유를 사용자에게 보고 |
| 5 | 입력 오류(입력 파일 없음·JSON 형식 오류·구조 오류, 변경 요청 형식 오류, 인자 값 오류, `--dry-run`과 `--apply` 동시 지정) | 입력을 고쳐 다시 실행. 같은 오류가 반복되면 중단하고 보고 |
| 6 | 반영 후 재조회 값 불일치 | 성공으로 보지 않음. 재시도하지 않고 시트 상태를 확인해 사용자에게 보고 |

## 6. 보안
- `.env`, `credentials/`는 `.gitignore`로 제외되어 있다. 키 파일을 커밋하거나 리포트·로그에 출력하지 않는다.
- 쓰기는 `SHEETS_WRITE_PREFIX`로 시작하는 시트로 제한되어 원본 시트가 보호된다. 단, 서비스 계정이 편집자 권한이므로 CLI를 우회한 직접 API 호출로 수정하지 않는다. (CLI에 없는 작업은 5장 안내를 따른다.)
- 변경 로그(`logs/`)에는 시트 값이 기록되므로 커밋하거나 외부에 공유하지 않는다.
- 서비스 계정에는 이 프로젝트의 스프레드시트만 공유한다.
