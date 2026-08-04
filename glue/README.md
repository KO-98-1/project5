# glue/ — UI × FastAPI 서버 접착층

`core/`, `screens/`, `main.py`(원본 UI)를 **원본 파일을 하나도 건드리지 않고**
FastAPI 서버에 붙인다. 프론트 담당이 계속 `screens/`를 push 중이라, 직접 고치면
다음 pull 때 충돌하기 때문에 이 방식을 유지한다.

```bash
# 1) 서버를 먼저 띄운다 (다른 터미널)
cd skinmatch-backend && python main.py

# 2) 앱 실행
.venv/bin/python -m glue.run

# 서버가 다른 PC에 있으면
SKINMATCH_API_BASE=http://10.10.10.190:8000 .venv/bin/python -m glue.run

# GUI 없이 통합 경로만 검증
.venv/bin/python -m glue.smoke_test
.venv/bin/python -m glue.smoke_test --login test01 --password ****
```

## 예전과 달라진 점

이 폴더는 **대체 백엔드였다가 얇은 UI 패치로 줄었다.** 예전에는 클라이언트
프로세스가 MySQL·Chroma·Ollama 에 직접 붙었고, `glue/`가 그 접속 코드를 들고
있었다. 지금은 서버가 그 일을 하므로 모듈 3개가 사라졌다.

| 사라진 파일 | 하던 일 | 지금 그 일을 하는 곳 |
|---|---|---|
| `backend.py` | `core.api_client` 를 대체해 DB·RAG 직접 호출 | `core/api_client.py` (HTTP) + 서버 라우터 |
| `catalog.py` | `products`/`ingredients` 를 pymysql 로 조회해 UI 스키마로 조립 | `skinmatch-backend/app/catalog.py` |
| `auth.py` | `users` 조회 + bcrypt 검증 | `skinmatch-backend/app/auth.py` |

## 남은 구조

| 파일 | 역할 |
|---|---|
| `paths.py` | `sys.path` 에 프로젝트 루트를 얹고 루트 `.env`를 읽는다. 클라이언트가 알아야 할 값은 `SKINMATCH_API_BASE` 하나뿐이다(예전엔 DB 접속정보까지 필요했다). |
| `bootstrap.py` | 런타임 조작 2종: ①`LoginDialog._do_login`/`_do_signup` 을 실패 경로가 있는 버전으로 교체 ②상세 화면에 '추천 이유' 라벨을 끼우고 `/analysis/explain`(수 초)을 백그라운드 스레드로 받아 Qt 시그널로 갱신. |
| `run.py` | 진입점. 서버 상태(MySQL/Chroma/Ollama)를 한 번 찍고 → `patch_login()`/`patch_signup()` → `QApplication` → `attach_async_reason()`. |
| `smoke_test.py` | Qt 없이 카테고리·정렬·상세·점수·LLM 설명을 HTTP 로 검증. `--login` 을 주면 인증 구간까지 본다. |
| `requirements.txt` | `python-dotenv` 만 남았다(`bcrypt` 제거 - 해시 검증은 서버가 한다). |

`install_backend()`(모듈 치환)은 없어졌다. `core.api_client` 가 이제 갈아끼울
필요 없는 정식 구현이라서다.

## 왜 아직 런타임 패치가 필요한가

1. **로그인/회원가입 실패 경로** — 원본 `_do_login()`·`_do_signup()`은 서버
   응답을 무시하고 통과시킨다(서버 없이도 데모가 되게 만든 로직). 서버가 실제로
   비밀번호를 검증하는 지금은 실패를 화면에 알려야 하고, 회원가입은 서버가
   발급한 진짜 토큰을 써야 한다(가짜 `mock-token`으로는 이후 점수 조회가 전부
   401 이다).
2. **느린 LLM 응답** — 점수는 즉시(`/analysis`, 수십 ms) 나오지만 자연어 설명은
   수 초 걸린다(`/analysis/explain`, 실측 약 19초). 화면을 멈추지 않으려면
   백그라운드 스레드로 받아야 하고, 위젯은 메인 스레드에서만 만질 수 있으므로
   Qt 시그널로 넘긴다. 늦게 도착한 이전 요청이 최신 화면을 덮지 않도록 epoch
   으로 한 번 더 확인한다.

## 필요한 것

- `../requirements.txt` (PySide6, requests, python-dotenv)
- 실행 중인 서버 (`../skinmatch-backend/`) — DB 비밀번호·`chroma_db/` 사본·
  Ollama 모델은 **서버 쪽에만** 있으면 된다. 클라이언트 PC 에는 필요 없다.
