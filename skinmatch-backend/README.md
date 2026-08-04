# SkinMatch API 서버

피부 고민 맞춤 화장품 추천 서비스의 FastAPI 서버. **MySQL·Chroma 벡터 DB·
로컬 LLM(Ollama) 세 곳에 붙는 유일한 프로세스**다. PySide6 클라이언트는 HTTP로
이 서버만 부른다.

예전에는 이 서버가 SQLite 메모리 DB + 더미 데이터로 따로 놀고, 실제 데이터
접속은 클라이언트가 직접 했다. 그 배경과 변경 내역은
[../docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md).

---

## 빠른 시작

```bash
cd skinmatch-backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env        # DB_PASSWORD 등 실제 값 채우기
python main.py              # 기본 127.0.0.1:8000
```

| 주소 | 용도 |
|---|---|
| `http://127.0.0.1:8000/docs` | Swagger — 모든 API를 여기서 직접 호출해 볼 수 있다 |
| `http://127.0.0.1:8000/health` | MySQL·Chroma·Ollama 연결 상태 |

### 실행 옵션

```bash
python main.py --host 0.0.0.0     # 다른 PC(클라이언트)에서 접속 허용
python main.py --port 8010        # 8000이 이미 쓰이고 있을 때
python main.py --reload           # 코드 수정 시 자동 재시작
uvicorn main:app --reload         # 같은 효과
```

### 설정

`app/config.py`가 `.env`를 이 순서로 찾아 **먼저 발견된 값**을 쓴다.

1. `skinmatch-backend/.env` — 서버 전용
2. `../.env` — 팀 공용
3. `../rag/.env` — 하위 호환 (예전에 DB 정보를 여기 채워 둔 사람용)

주요 항목은 `.env.example`에 전부 주석과 함께 있다.

---

## 시작 로그로 상태 확인

```
INFO  skinmatch: MySQL   OK   skinmatch@10.10.10.190:3306/skinmatch_db
WARN  skinmatch: Chroma  없음 local /…/chroma_db - 유사 사례 보강 없이 동작합니다
INFO  skinmatch: Ollama  OK   http://localhost:11434 (임베딩 bge-m3 / 생성 exaone3.5:7.8b)
WARN  skinmatch:         모델 'exaone3.5:7.8b' 이 안 받아져 있습니다 - `ollama pull exaone3.5:7.8b`
```

**MySQL만 필수다.** Chroma·Ollama가 없으면 기능이 줄어든 채로 계속 동작한다
(아래 표).

| 없는 것 | 결과 |
|---|---|
| Chroma | 점수·성분·문구 정상. 유사 사례 문서 보강(`extra_context`)만 빠진다. |
| Ollama | 점수·성분 정상. 자연어 문구가 DB 원문 나열로 대체된다. |

---

## API

응답 모양은 PySide6 클라이언트(`core/api_client.py`)가 기대하는 것에 맞춰져
있다. 봉투(`{"success":…, "product":…}`)로 한 번 더 감싸지 않는 엔드포인트가
있는 이유가 그것이다.

### 인증 (`/api/auth`)

```bash
POST /api/auth/register
{
  "login_id": "user@example.com",
  "password": "비밀번호",
  "email": "user@example.com",
  "gender": "여성", "age_group": "20대", "skin_type": "지성",
  "concerns": ["모공", "미백"],
  "external_factors": ["스트레스"]
}
# -> {"success": true, "access_token": "...", "user_id": 12, "profile": {...}}
```

`nickname`은 선택이다(화면이 보내지 않는다). 가입과 동시에 `skin_profiles`
행을 만들고 토큰을 발급한다.

```bash
POST /api/auth/login
{"login_id": "test01", "password": "비밀번호"}
# -> {"success": true, "access_token": "...", "profile": {...}}
```

`login_id`로도 `email`로도 로그인된다 — 화면의 입력칸 라벨이 "이메일"이라서
사용자가 이메일을 넣어 보낸다. 실패는 **401**이며, 아이디가 없는 경우와
비밀번호가 틀린 경우를 구분해서 알려주지 않는다.

```bash
POST /api/auth/logout      # 무상태 JWT - 클라이언트가 토큰을 버리면 끝
```

### 카탈로그 (`/api/…`) — 인증 불필요

```bash
GET /api/categories
# -> [{"category_id": 18, "name": "스킨", "raw_name": "스킨(토너)"}, ...]
```

DB에는 `"스킨(토너)"`로 들어 있지만 클라이언트 홈 화면이 `"스킨"`을
하드코딩하고 있어서, 괄호를 떼어 정규화한 이름을 준다.

```bash
GET /api/products?category=스킨&sort=가격 높은순
GET /api/products?category=18&sort=price_desc&page=1&limit=100
# -> {"success": true, "products": [...], "total": 10, "page": 1, "limit": 100}
```

`category`는 이름·id 둘 다, `sort`는 한글 라벨·영문 키 둘 다 받는다.

| 한글 라벨 (화면이 보내는 값) | 영문 키 |
|---|---|
| `가격 높은순` | `price_desc` |
| `가격 낮은순` | `price_asc` |
| `판매 많은순` | `sales_desc` |
| `판매 적은순` | `sales_asc` |

```bash
GET /api/products/p_001
# -> {"product_id": "p_001", "name": "모공케어 토너", "brand": "브랜드A",
#     "price": 26000, "sales_count": 17, "category": "스킨",
#     "ingredients": ["마시멜로뿌리추출물", "오렌지껍질추출물", "효모/쌀겨발효물"]}
```

`product_id`는 **문자열**(`p_001`)이고 `ingredients`는 **문자열 리스트**다.

### 분석 (`/api/products/{id}/analysis…`) — 인증 필요

응답 시간이 크게 달라서 두 개로 나눠 뒀다.

```bash
POST /api/products/p_001/analysis
Authorization: Bearer {token}
# -> {"score": 77, "concern_summary": "지성 · 모공 · 미백 기준",
#     "positive_ingredients": [{"name": "...", "reason": "...", "reason_full": "...",
#                               "evidence": "COOS(...)"}],
#     "caution_ingredients": [], "caution_note": "", "total_ingredients": 3}
```

MySQL만 조회한다 — **실측 62ms**. 점수는 로그인한 사용자의 `skin_profiles`
고민 목록을 기준으로 계산되고, 결과가 `analysis_results`에 기록된다.
고민이 비어 있으면 점수 0 + 안내 문구를 준다.

```bash
POST /api/products/p_001/analysis/explain
Authorization: Bearer {token}
# -> {"reason_text": "...", "caution_text": "...",
#     "extra_context": [...], "disclaimer": "..."}
```

Chroma 검색 + LLM 생성 — **실측 18.9초**(`llama3.2:3b`). 화면을 멈추지 않으려면
백그라운드에서 부를 것. Chroma나 Ollama가 없으면 실패하지 않고 폴백 문구가 온다.

**점수 공식**

```
점수 = 50 + (긍정 성분 수 / 전성분 수) × 40 − (주의 성분 수 / 전성분 수) × 30
```

0~100으로 자른다. 긍정/주의는 `rag_documents`에서 `concern_type`이 사용자 고민과
일치하는 문서의 `polarity`로 가른다. 같은 성분이 여러 고민에 걸려도 한 번만 센다.

### 프로필 · 즐겨찾기 — 인증 필요

```bash
GET  /api/users/me                        # 내 정보 + 피부 프로필
PUT  /api/users/me/profile                # 프로필 수정 (없으면 만든다)
POST /api/products/{product_id}/favorite  # 즐겨찾기 토글
GET  /api/users/me/favorites              # -> {"products": [...]}
```

프로필이 없어도 404가 아니라 빈 프로필을 준다.

---

## 프로젝트 구조

```
skinmatch-backend/
├── main.py                    서버 진입점 + 시작 시 의존성 상태 점검 + /health
├── .env.example               설정 템플릿
├── requirements.txt
└── app/
    ├── config.py              .env 로딩 - 모든 접속 정보가 모이는 곳
    ├── database.py            MySQL 엔진 (create_all 하지 않음)
    ├── models.py              라이브 skinmatch_db 스키마 매핑 (9개 테이블)
    ├── auth.py                bcrypt 검증 + JWT + get_current_user 의존성
    ├── catalog.py             DB 표기 -> UI 표기 변환 (카테고리·정렬·전성분)
    ├── routes/
    │   ├── auth.py            회원가입 / 로그인 / 로그아웃
    │   ├── products.py        카테고리 / 목록 / 상세
    │   ├── analysis.py        점수(빠름) / 자연어 설명(느림)
    │   └── users.py           내 정보 / 프로필 / 즐겨찾기
    └── services/
        ├── llm.py             Ollama 어댑터 (임베딩 + 생성)
        ├── vectorstore.py     Chroma 어댑터
        └── rag_service.py     점수 계산 + 프롬프트 + 문구 생성
```

---

## DB 스키마 (MySQL `skinmatch_db`)

**라이브 공유 스키마다. 서버는 테이블을 만들거나 고치지 않는다**
(`create_all()`을 부르지 않는다). `app/models.py`는 이미 있는 스키마를 반영한
매핑일 뿐이다.

| 테이블 | 핵심 컬럼 |
|---|---|
| `users` | `user_id` PK, `login_id` UNIQUE, `password_hash`(bcrypt), `nickname`, `email` |
| `skin_profiles` | `profile_id` PK, `user_id` FK, `gender`, `age_group`, `skin_type`, `concerns_json`, `external_factors_json`, `allergies_json` |
| `categories` | `category_id` PK, `name` (`"스킨(토너)"`) |
| `products` | `product_id` **VARCHAR(20)** PK (`"p_001"`), `category_id` FK, `brand`, `name`, `price`, `sales_count`, `image_url` |
| `ingredients` | `ingredient_id` **VARCHAR(20)** PK, `inci_name`, `korean_name`, `recommended_skin_type` |
| `product_ingredients` | (`product_id`, `ingredient_id`) PK, `display_order` |
| `rag_documents` | `doc_id` PK, `ingredient_id` FK, `concern_type`, `polarity`(`positive`/`caution`), `description`, `source_title`, `chroma_id` |
| `favorites` | `favorite_id` PK, `user_id` FK, `product_id` FK |
| `analysis_results` | `analysis_id` PK, `user_id` FK, `product_id` FK, `score`, `positive_json`, `caution_json` |

`concern_type`은 UI의 고민 항목과 표기가 정확히 같다 —
`모공` / `여드름` / `미백` / `주름` / `붉어짐`.

---

## 인증 방식

JWT. 로그인·회원가입 응답의 `access_token`을 이후 요청에
`Authorization: Bearer {token}`로 넣는다.

- 비밀번호는 bcrypt로 검증한다(passlib을 쓰지 않는다 — 이유는 `app/auth.py` 주석).
- 72바이트를 넘는 비밀번호는 자르지 않고 거절한다.
- `JWT_SECRET` 기본값은 개발용이다. **발표 전에 `.env`에서 바꿀 것**
  (바꾸면 기존 토큰은 전부 무효가 되어 다시 로그인해야 한다).

---

## 문제 해결

**`Address already in use`** — 8000번을 이미 쓰고 있다. `python main.py --port 8010`
로 옮기고 클라이언트에 `SKINMATCH_API_BASE=http://127.0.0.1:8010`을 준다.
Chroma를 같은 PC에서 로컬로 띄우는 경우에도 기본 포트가 8000이라 충돌한다.

**시작 로그에 `MySQL 접속 실패`** — `.env`의 `DB_HOST`/`DB_USER`/`DB_PASSWORD`를
확인한다. 사내망 DB는 사내망에 연결된 상태에서만 붙는다.

**시작 로그에 `스키마 불일치`** — 붙은 DB에 테이블이 없다. `DB_NAME`이 맞는지
확인한다. 서버는 테이블을 만들지 않는다.

**점수가 0점** — 로그인한 사용자의 피부 고민이 비어 있다. 앱의 "내 정보"에서
고민을 저장하거나 `PUT /api/users/me/profile`로 넣는다.

**추천 이유가 `"… DB에 기록되어 있습니다"`로만 나온다** — Ollama가 꺼졌거나
`CHAT_MODEL`이 안 받아져 있다. `/health`의 `ollama.chat_model_present`를 본다.

**401** — 토큰이 없거나 만료됐다(기본 24시간). 다시 로그인한다.
