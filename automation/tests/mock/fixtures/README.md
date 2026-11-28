# Mock Fixture (합성 데이터)

이 디렉터리의 JSON은 **모두 합성 데이터**입니다. 실제 서비스에서 수집한 값이 아니며, 서비스의 동작이나
기대결과의 근거로 사용하지 않습니다.

## 구성

| 경로 | 구조를 참고한 원본 Sample ID | 사용하는 테스트 |
|---|---|---|
| `api001/SAMPLE-001/` | API-001 SAMPLE-001 | `test_api001_judgement`, `test_api001_fixtures` |
| `api001/SAMPLE-002/` | API-001 SAMPLE-002 | 위와 같음 |
| `api001/SAMPLE-003/` | API-001 SAMPLE-003 | 위와 같음 |

각 디렉터리에는 `response_body.json`, `response_headers.json`이 있습니다. 원본 Sample JSON은 Git에서
제외하며(2026-11-28 승인), Mock 검증은 원본 없이 이 Fixture만으로 실행합니다.

## 작성 규칙

- 원본의 키 집합, 중첩, 타입, 배열 길이, `null`·Boolean·빈 값 상태를 유지합니다. JSON에 표시용 키를 추가하지
  않습니다.
- 식별값, 서비스 데이터 문자열, Header 값은 가상의 값으로 대체합니다.
  - `data.id`: `zzfake_`로 시작하는 값. 소문자와 `_`만 사용하고 길이를 유지합니다.
  - `data.title`, `data.description`: "가상", "합성"을 포함한 문장. 문자 수를 유지합니다. 문장부호의 종류와 UTF-8 바이트 길이는 원본과 다를 수
    있습니다(판정은 타입만 확인).
  - `message`: `zz`
  - Header: 고정한 가상 값. `X-Process-Time`, `Content-Length`는 실측값이 아니며 `Content-Length`는 본문 길이와
    맞추지 않았습니다.
- `Content-Type`은 `TC-API-001`의 검증 조건에 쓰이므로 표준 값 `application/json`을 사용합니다.
- 원본의 실제 값을 이 디렉터리에 복사하지 않습니다. 인증 정보와 개인정보를 넣지 않습니다.
