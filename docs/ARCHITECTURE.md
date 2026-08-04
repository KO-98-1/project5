# 아키텍처 변경 — 3개 개별 접속 → FastAPI 서버 1개

**작업일**: 2026-08-03
**한 줄 요약**: MySQL·Chroma·로컬 LLM(Ollama)에 각자 붙던 구조를
`skinmatch-backend` FastAPI 서버 한 곳으로 모았다. 클라이언트는 이제 HTTP만 쓴다.

---

## 1. 왜 바꿨나

### 예전 구조

```
┌─────────────────────────────────┐
│ PySide6 클라이언트 (팀원 각 PC) │
│                                 │
│  screens/ ──> core.api_client   │
│                    ↑            │
│         glue/bootstrap.py 가    │
│         sys.modules 치환으로    │
│         갈아끼운다              │
│                    │            │
│              glue/backend.py    │
│              glue/catalog.py ───┼──> MySQL <DB_HOST>  (pymysql 직접)
│              glue/auth.py ──────┼──> bcrypt 해시 검증
│              rag/retriever.py ──┼──> Chroma  (chroma_db/ 사본 or HttpClient)
│                                 ├──> Ollama  (localhost:11434)
└─────────────────────────────────┘
                                    ↑
        skinmatch-backend (FastAPI) │ 이 서버는 따로 놀았다:
        - SQLite 메모리 DB + 더미 데이터
        - /analysis 는 "RAG 엔진 준비 중입니다" 플레이스홀더
```

문제는 셋이었다.

1. **팀원마다 세 가지를 다 갖춰야 앱이 돌았다.** DB 비밀번호, `chroma_db/` 사본
   (sqlite 파일이 GitHub 100MB 제한을 넘어서 git으로 못 받는다), Ollama + 모델
   (`bge-m3`, `exaone3.5:7.8b`). 하나만 없어도 기능이 빠졌다.
2. **FastAPI 서버가 실제 데이터와 무관했다.** SQLite 메모리 + 더미 12개 제품에,
   `product_id`가 정수(`1`)인데 실 DB·UI는 문자열(`p_001`)이었다. 분석
   엔드포인트는 플레이스홀더였다.
3. **공유 DB에 쓸 수가 없었다.** 클라이언트가 직접 붙으니 서로 덮어쓸 위험이
   있어서 `glue/`는 회원가입·프로필 수정을 **일부러 DB에 안 쓰고** 로컬 세션으로만
   처리했다. 앱을 끄면 사라졌다.

### 지금 구조

```
┌──────────────────────┐        HTTP        ┌─────────────────────────────────┐
│ PySide6 클라이언트   │ ─────────────────> │ skinmatch-backend (FastAPI)     │
│                      │                    │                                 │
│  screens/            │  GET  /api/products│  app/routes/     라우터         │
│    ↓                 │  POST /api/auth/…  │  app/catalog.py  표기 변환      │
│  core/api_client.py  │  POST /api/products│  app/services/   ┌──────────────┼──> MySQL <DB_HOST>
│    (requests 만)     │       /{id}/analysis│    rag_service   │              │
│                      │       /…/explain   │    vectorstore ──┼──────────────┼──> Chroma
│  glue/ (얇은 UI 패치)│                    │    llm ──────────┼──────────────┼──> Ollama
└──────────────────────┘                    └─────────────────────────────────┘
     필요한 것:                                  필요한 것:
     PySide6, requests                           DB 비밀번호, chroma_db/, Ollama
     + 서버 주소 1개                             (서버 한 대에만)
```

클라이언트 PC에는 `PySide6`, `requests`, `python-dotenv`만 있으면 된다.

---

## 2. 파일별 변경

### 신규 — 서버가 세 시스템을 맡는 부분

| 파일 | 역할 |
|---|---|
| `skinmatch-backend/app/config.py` | 모든 접속 정보를 한 곳에서 읽는다. `.env` 탐색 순서: `skinmatch-backend/.env` → 루트 `.env` → `rag/.env`(하위 호환). |
| `skinmatch-backend/app/services/llm.py` | Ollama 어댑터. `bge-m3` 임베딩 + 생성 모델 호출. 표준 라이브러리(urllib)만 쓴다. **꺼져 있어도 예외를 던지지 않는다.** |
| `skinmatch-backend/app/services/vectorstore.py` | Chroma 어댑터. `CHROMA_HOST` 있으면 HttpClient, 없으면 PersistentClient. 인덱스가 없으면 검색만 끈다. |
| `skinmatch-backend/app/services/rag_service.py` | 점수 계산 + 프롬프트 + 문구 생성. `rag/retriever.py`에서 옮겨온 본체. |
| `skinmatch-backend/app/catalog.py` | DB 표기를 UI 표기로 맞춘다(`"스킨(토너)"`→`"스킨"`, 한글 정렬 라벨 해석). |
| `skinmatch-backend/app/routes/analysis.py` | `/analysis`(빠름)와 `/analysis/explain`(느림) 두 엔드포인트. |
| `skinmatch-backend/.env.example` | 서버 설정 템플릿. |

### 수정

| 파일 | 변경 |
|---|---|
| `skinmatch-backend/app/database.py` | `sqlite:///:memory:` → MySQL(pymysql). `pool_pre_ping`으로 사내망 유휴 커넥션 끊김 대응. **`create_all()` 제거** — 공유 라이브 스키마를 ORM이 건드리면 안 된다. |
| `skinmatch-backend/app/models.py` | 실 스키마에 맞춤: `product_id`/`ingredient_id`를 `VARCHAR(20)`으로, `rag_documents`·`analysis_results` 테이블 추가, `allergies_json` 추가, NULL 허용 반영. |
| `skinmatch-backend/app/auth.py` | passlib 제거 → bcrypt 직접 사용(DB의 `$2b$12$` 해시와 같은 경로, passlib 1.7.4 + bcrypt 4.1+ 경고도 사라짐). JWT `sub`를 문자열로. 아이디 없을 때도 더미 해시를 비교해 계정 존재 여부가 응답 시간으로 새지 않게 했다. `login_id`와 `email` 양쪽으로 로그인 허용. |
| `skinmatch-backend/app/routes/products.py` | 상세 응답을 `{"success":…,"product":{…}}` → **평평한 dict**로, `ingredients`를 객체 리스트 → **문자열 리스트**로 (클라이언트가 기대하는 모양). `category`를 이름으로도 받고, `sort`를 한글 라벨로도 받는다. `limit` 기본값 10 → 100. |
| `skinmatch-backend/app/routes/auth.py` | `nickname`·`skin_type` 필수 → 선택 (화면이 안 보낸다 → 예전엔 422). 가입 시 프로필 저장 + 토큰 즉시 발급. 이메일 중복 차단. |
| `skinmatch-backend/app/routes/users.py` | 즐겨찾기 토글 경로를 `POST /api/products/{id}/favorite`로(클라이언트가 부르는 경로), 목록 응답 키를 `favorites` → `products`로. 프로필 없어도 404 대신 빈 프로필. |
| `skinmatch-backend/main.py` | 시작 시 MySQL·Chroma·Ollama 상태를 로그로 찍고 `/health`로도 노출. **더미 데이터 자동 로드 제거**(공유 DB에 쓰레기가 들어간다). `--port`/`--reload` 인자 추가. |
| `core/api_client.py` | 주소를 `SKINMATCH_API_BASE`로 설정 가능. 점수용(5초)과 LLM용(180초) 타임아웃 분리. `get_explanation()`·`get_me()`·`server_health()` 추가. |
| `glue/bootstrap.py` | `install_backend()`(모듈 치환) 제거 — 더 필요 없다. `patch_signup()` 추가. 비동기 문구를 `rag.retriever` 직접 호출 → `/analysis/explain` HTTP 호출로. |
| `glue/run.py` | 시작 시 서버 상태를 찍는다. 모듈 치환 단계 삭제. |
| `glue/paths.py` | `rag/.env`(DB 접속정보) 로딩 → 루트 `.env`(서버 주소) 로딩. |
| `glue/smoke_test.py` | MySQL 직접 조회 검증 → HTTP 경로 검증. `--login`으로 인증 구간까지. |
| `rag/retriever.py` | MySQL·Chroma·Ollama 직접 호출 → 서버 API 클라이언트 + CLI. |
| `requirements.txt` (루트/`glue`/`rag`) | 클라이언트에서 `pymysql`·`chromadb`·`numpy`·`bcrypt` 제거. |
| `.env.example` (루트/`rag`) | DB·Chroma·Ollama 값 제거, 서버 주소만 남김. |

### 삭제

| 파일 | 왜 |
|---|---|
| `glue/backend.py` | `core.api_client` 대체 구현이었다. 지금은 `core/api_client.py`가 정식 구현이다. |
| `glue/catalog.py` | pymysql로 카탈로그 조립 → `app/catalog.py` + `routes/products.py`. |
| `glue/auth.py` | bcrypt 검증 → `app/auth.py`. |
| `rag/chroma_client.py` | Chroma 직접 접속 → 앱 경로는 `app/services/vectorstore.py`, 인덱스 점검은 `cromadb3/chroma_index.py`. |
| `skinmatch-backend/app/dummy_data.py` | 더미 데이터를 공유 MySQL에 쓸 수 없다(정수 PK라 스키마도 안 맞는다). |
| `main.py` 의 `main()` + `__main__` 블록 | `patch_login()`/`patch_signup()` 을 거치지 않는 구식 진입점이었다(틀린 비밀번호로도 로그인되고, 가짜 토큰이라 이후 점수 조회가 401). 실행하면 `python -m glue.run` 을 안내하고 종료하는 가드로 대체. **파일 자체는 남겨 둬야 한다** — `glue/run.py` 가 `MainWindow`·`load_bundled_fonts`·`QSS_PATH` 를 여기서 가져온다. |
| `db_dump/` (폴더 전체) | `skinmatch_db` 를 테이블별 JSON 으로 떠 둔 오프라인 스냅샷이었다. 코드 참조 0건이고, 스냅샷은 곧 낡는다(생성 후 `ingredients` 가 3,153 → 1,510건으로 정리됨). 실제 JSON·`_schema.sql` 은 `.gitignore` 로 제외돼 있어 애초에 저장소에 없었고, 남아 있던 것은 `README.md` 하나뿐이었다. 현재 값이 필요하면 스냅샷 대신 라이브 DB 를 조회한다(`skinmatch-backend` 가 유일한 접속 지점). |

`cromadb3/chroma_index.py`는 **그대로 뒀다.** 앱 실행 경로가 아니라 인덱스
무결성을 오프라인으로 검증하는 CLI라서 이번 통합 대상이 아니다. 원격 Chroma
서버로도 동작한다(`CHROMA_HOST`).

`chroma_db/` 폴더도 **남겨 뒀다.** 지금은 `README.md` 하나뿐이지만(인덱스
sqlite 는 100MB 제한으로 git 에 없다), `CHROMA_HOST` 를 비웠을 때의 로컬 폴백
경로이고 README 에 컬렉션 건수와 `embedding_function=None` 함정이 적혀 있다.

---

## 3. 분석 엔드포인트를 두 개로 나눈 이유

응답 시간이 300배 다르다(실측).

| 엔드포인트 | 하는 일 | 실측 |
|---|---|---|
| `POST /api/products/{id}/analysis` | MySQL 조인 → 점수·성분·근거 | **62ms** |
| `POST /api/products/{id}/analysis/explain` | Chroma 검색 + LLM 생성 | **18.9초** (`llama3.2:3b`) |

하나로 합치면 상세 화면을 열 때마다 20초를 기다린다. 그래서 화면은

1. `/analysis`로 점수·성분·DB 원문 문구를 **즉시** 그리고,
2. `/analysis/explain`을 백그라운드 스레드로 받아 문구만 나중에 갈아끼운다
   (`glue/bootstrap.py`의 `attach_async_reason`).

늦게 도착한 이전 요청이 최신 화면을 덮지 않도록 epoch으로 한 번 더 확인한다.

---

## 4. 하나가 없어도 죽지 않는다

| 없는 것 | 결과 |
|---|---|
| **MySQL** | 서버가 뜨긴 하지만 제품·점수가 안 나온다. 시작 로그와 `/health`에 접속 실패가 찍힌다. (필수) |
| **Chroma** | 점수·성분·문구 전부 정상. 유사 사례 문서 보강(`extra_context`)만 빠진다. |
| **Ollama** | 점수·성분 전부 정상. 자연어 문구가 DB 원문 나열로 대체된다.<br>예: `"오렌지껍질추출물, 효모/쌀겨발효물 성분이 도움이 되는 것으로 DB에 기록되어 있습니다."` |
| **서버 자체** | 클라이언트가 `core/mock_data.py`로 폴백해 화면 흐름만 확인 가능. |

Chroma는 `chroma_db/`에 `chroma.sqlite3`가 실제로 있는지까지 확인한다. 폴더
존재만 보면 `PersistentClient`가 **빈 DB를 새로 만들어 놓고 성공한 척**한다
(검색은 0건인데 상태는 정상으로 보인다). 이 리포는 `chroma_db/`에 `README.md`만
커밋되어 있어서 그게 기본 상태였다.

---

## 5. 실행 방법

```bash
# --- 서버 (한 대만) ---
cd skinmatch-backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # DB_PASSWORD 등 채우기
python main.py                # 다른 PC에서 붙을 거면 --host 0.0.0.0
# Swagger: http://127.0.0.1:8000/docs
# 상태:    http://127.0.0.1:8000/health

# --- 클라이언트 (팀원 각 PC) ---
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env          # SKINMATCH_API_BASE 만 맞추면 된다
.venv/bin/python -m glue.run

# --- GUI 없이 통합 검증 ---
.venv/bin/python -m glue.smoke_test
.venv/bin/python -m glue.smoke_test --login test01 --password ****
```

### 포트 주의

`.env.example`이 예전에 Chroma를 8000번으로 잡고 있었는데, API 서버 기본값도
8000이다. 같은 PC에서 Chroma를 로컬로 띄우면 충돌한다. 서버 포트는
`API_PORT`(또는 `--port`)로, 클라이언트는 `SKINMATCH_API_BASE`로 맞출 것.

---

## 6. 검증한 것

로컬에서 실제로 돌려 확인했다(서버 `127.0.0.1:8011`, MySQL `<DB_HOST>`,
Ollama 로컬).

- 카테고리 4종이 홈 화면 하드코딩 표기(`스킨/로션/선크림/폼클렌징`)와 일치
- 제품 25개 전부 조회, 카테고리별 10/5/5/5개
- 정렬 4종 모두 순서 검증 (가격↑↓, 판매↑↓)
- 상세 응답에 `name`/`brand`/`price`/`ingredients`(문자열 리스트) 존재
- 회원가입 → 로그인(`login_id` / `email` 양쪽) → 점수 → 즐겨찾기 → 프로필 수정
- 잘못된 비밀번호 401, 중복 가입 400, 토큰 없는 분석 요청 401
- 주의 성분이 있는 케이스(`p_017` × 붉어짐) 점수 45점, 주의 문구 생성
- Ollama 모델이 없을 때 DB 원문 폴백, 있을 때 실제 생성
- 서버를 끈 상태에서 `mock_data` 폴백
- `QT_QPA_PLATFORM=offscreen`으로 GUI 기동 (패치 적용 에러 없음)

> 검증용으로 만든 계정(`apitest_tmp`)과 그때 생긴
> `analysis_results`/`favorites`/`skin_profiles` 행은 확인 후 전부 삭제했다.
> 공유 DB에 남은 것은 없다.

---

## 7. 남은 일 / 알아 둘 것

- ~~`chroma_db/` 사본이 없다~~ → **해결.** 원격 Chroma 서버(`CHROMA_HOST`)에
  연결해 4개 컬렉션(총 41,103건)을 읽는다. `CONCERN_TO_TARGET` 매핑도 실제
  인덱스로 **5종 전부 검증 완료**했다 (아래 §8).
- ~~`exaone3.5:7.8b`가 안 받아져 있다~~ → **해결.** 원격 Ollama 서버에
  `exaone3.5:7.8b`, `bge-m3` 모두 있다.
- **EXAONE 첫 호출이 느리다.** 모델(4.8GB) 로딩 때문에 콜드 스타트가 약 43초,
  이후 워밍된 상태에서는 13~22초다. 데모 전에 `/analysis/explain`을 한 번
  호출해 모델을 올려 둘 것.
- **점수 공식은 그대로 옮겼다.** `기본 50 + 긍정비율×40 − 주의비율×30`.
  다만 성분 하나가 여러 고민에 걸릴 때 같은 성분이 여러 번 세어져 분자가
  부풀 수 있었는데, 성분명으로 접어서(`polarity`별 1회) 세도록 했다. 현재
  데이터에서는 결과가 같다(중복이 없다). README가 말하는 "유사도 임계값 0.75",
  "고민별 가중치"는 아직 구현되어 있지 않다 — 지금 점수는 근거 문서 **건수**
  기반이고, 유사도를 쓰지 않는다.
- ~~`JWT_SECRET` 기본값이 개발용이다~~ → **해결.** 코드에 박힌 기본값을 없앴다.
  `.env`에 값이 없으면 서버가 뜰 때마다 임의 키를 만든다(리포를 본 사람이
  토큰을 위조할 수 없다). 대신 재시작하면 발급된 토큰이 전부 무효가 되므로,
  여러 명이 붙는 데모라면 `.env`에 고정값을 넣어 둘 것. 현재 상태는
  `/health`의 `auth.jwt_secret_configured`로 확인한다.
- **`analysis_results`에 요청마다 한 행이 쌓인다.** 상세 화면을 열 때마다
  기록되므로 곧 커진다. 지금은 기록 실패가 응답을 막지 않게만 해 뒀다.
  이 때문에 `/analysis`는 **읽기 전용이 아니다** — 공유 DB에서 테스트할 때
  알고 있어야 한다.
- **Chroma 인덱스에 UI가 안 쓰는 고민 카테고리가 3종 더 있다** —
  `과각질/악건성`, `민감성(트러블/자극감)`, `피부처짐/탄력저하`. UI 고민 5종에는
  없으므로 현재 검색되지 않는다. 고민 항목을 늘릴 여지가 있다면 후보다.

---

## 8. 원격 서버 연동 검증 (2026-08-03)

세석 원격 서버로 전 구간을 실제로 돌려 확인했다.

| 대상 | 주소 | 결과 |
|---|---|---|
| MySQL | `<DB_HOST>:3306/skinmatch_db` | OK — 9개 테이블, 제품 25건, 근거문서 3,153건 |
| Chroma | `<CHROMA_HOST>:8000` (HttpClient) | OK — `02_qa` 8,927 / `03_qa` 26,629 / `bibliography` 3,082 / `ingredients` 2,465 |
| Ollama | `<OLLAMA_HOST>:11434` | OK — `exaone3.5:7.8b`, `bge-m3:latest` 모두 존재 |

**`CONCERN_TO_TARGET` 매핑 검증** — `03_qa`에 `where={"target_concern": …}`
필터를 직접 걸어 5종 전부 매칭 확인.

| MySQL `concern_type` | Chroma `target_concern` | 결과 |
|---|---|---|
| `모공` | `모공` | 매칭됨 |
| `여드름` | `여드름/뾰루지` | 매칭됨 |
| `미백` | `미백(색소침착/기미/칙칙함)` | 매칭됨 |
| `주름` | `주름` | 매칭됨 |
| `붉어짐` | `붉어짐(홍조)` | 매칭됨 |

**응답 시간 (원격, 실측)**

| 구간 | 시간 |
|---|---|
| `/analysis` (MySQL만) | **7~18ms** |
| bge-m3 임베딩 (원격) | 0.23s |
| Chroma 검색 (원격) | 0.66s |
| EXAONE 생성 — 콜드 스타트 | 21.8s (전체 요청 43.5s) |
| EXAONE 생성 — 워밍 후 | 전체 요청 13.6~21.2s |

검색 품질도 확인했다. `20대 여성 / 지성 / 모공` 프로필로 조회하니 `03_qa`에서
`25세 지성 여성 모공`, `27세 지성 볼 모공`, `20대 지성 코·볼 모공` 사례가
올라왔고, `20대 남성 / 지성 / 여드름·미백` 프로필에서는 해당 프로필의 여드름
사례가 올라왔다.

> **읽기 전용으로 테스트했다.** 회원가입 대신 기존 계정(`user_id` 1, 10)으로
> 토큰만 직접 발급해 `users`/`skin_profiles`/`favorites`에는 아무것도 쓰지 않았다.
> `/analysis`가 구조적으로 남기는 `analysis_results` 7행만 생겼고 검증 후
> 삭제해 기준선(1행)으로 복구했다. Chroma는 컬렉션 건수 4개 전부 변화 없음
> (`vectorstore.py`에는 쓰기 호출 자체가 없다).
