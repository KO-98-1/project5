# 스킨매치 (SkinMatch)

RAG 기반 피부 고민 맞춤 화장품 추천 서비스 — 3팀 프로젝트 (2026.07.29 ~ 2026.08.06)

성분 근거(PMID/DOI) 기반으로, 화장품 제품이 내 피부 고민(모공/여드름/미백/주름/붉어짐)에
얼마나 맞는지 매칭 점수로 보여주는 데스크톱 앱입니다.

## 현재 상태

| 구성요소 | 상태 | 담당 |
|---|---|---|
| PySide6 클라이언트 (화면 5개) | ✅ 완료 | 김예지 |
| MariaDB (회원·상품·성분·근거문서) | ✅ 완료 — 제품 25개, 성분 1,510개, 근거문서 3,153건 | 원상우 |
| Chroma + 매칭엔진 | ✅ 점수·문구 생성 동작 (Chroma 근거 보강은 인덱스 사본 대기) | 고세석 |
| FastAPI 서버 | ✅ 실 DB + Chroma + 로컬 LLM 통합 완료 | 문정서 |

**2026-08-03: 아키텍처를 정리했습니다.** MySQL·Chroma·Ollama에 클라이언트가 각각
직접 붙던 구조를 FastAPI 서버 한 곳으로 모았습니다. 클라이언트 PC에는 DB
비밀번호도, `chroma_db/` 사본도, Ollama 모델도 필요 없습니다.
→ [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

## 구조

```
┌──────────────────────┐      HTTP     ┌──────────────────────────┐
│ PySide6 클라이언트    │ ───────────>  │ skinmatch-backend        │──> MySQL
│ main.py, screens/,   │               │ (FastAPI)                │──> Chroma
│ core/, glue/         │               │                          │──> Ollama
└──────────────────────┘               └──────────────────────────┘
  PySide6, requests 만 필요              세 시스템은 서버 한 대에만
```

```
skinmatch/
├── main.py, screens/, core/, resources/   클라이언트 UI (김예지)
│   └── core/api_client.py                  서버와 이야기하는 유일한 창구
├── glue/                                  UI를 원본 수정 없이 서버에 붙이는 얇은 패치
├── rag/retriever.py                       분석 결과 확인용 CLI (서버 API 호출)
├── cromadb3/chroma_index.py               Chroma 인덱스 무결성 검증 CLI (오프라인)
├── docs/                                  기획·디자인·아키텍처 문서
└── skinmatch-backend/                     ★ 서버 - MySQL·Chroma·LLM 을 맡는다
    ├── main.py                              진입점 + /health
    └── app/
        ├── config.py, database.py, models.py, auth.py, catalog.py
        ├── routes/    auth · products · analysis · users
        └── services/  llm(Ollama) · vectorstore(Chroma) · rag_service(점수·문구)
```

## 실행 방법

### 1. 서버 (한 대만)

```bash
cd skinmatch-backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # DB_PASSWORD 등 채우기
python main.py                # 다른 PC에서 붙을 거면 --host 0.0.0.0
```

- Swagger: <http://127.0.0.1:8000/docs>
- 상태 확인: <http://127.0.0.1:8000/health> (MySQL·Chroma·Ollama 연결 여부)

### 2. 클라이언트 (팀원 각 PC)

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env          # SKINMATCH_API_BASE 만 맞추면 된다
.venv/bin/python -m glue.run
```

서버가 다른 PC에 있으면:

```bash
SKINMATCH_API_BASE=http://10.10.10.190:8000 .venv/bin/python -m glue.run
```

### 3. GUI 없이 통합 검증

```bash
.venv/bin/python -m glue.smoke_test                              # 공개 API만
.venv/bin/python -m glue.smoke_test --login test01 --password **** # 점수·LLM까지
```

## 기술 스택

Python 3.12 · PySide6 · FastAPI · SQLAlchemy · MariaDB · Chroma DB · Ollama(BGE-M3 / EXAONE)

## 점수 산정

```
점수 = 50 + (긍정 성분 수 / 전성분 수) × 40 − (주의 성분 수 / 전성분 수) × 30   (0~100)
```

`rag_documents`에서 사용자 고민(`concern_type`)과 일치하는 근거 문서를 찾아
`polarity`(`positive` / `caution`)로 나눠 계산합니다. 자연어 설명은 이때 찾은
근거 문서**만** 컨텍스트로 넘겨 생성하므로, 모델이 근거 밖의 효능을 말하지
못하게 막습니다.

> 초기 기획의 "유사도 임계값 0.75 이상", "고민별 가중치"는 아직 미구현입니다.
> 현재 점수는 근거 문서 **건수** 기반이고 임베딩 유사도를 쓰지 않습니다.

## 팀 구성 및 역할

| 역할 | 담당 | 주요 산출물 |
|---|---|---|
| 데이터·큐레이션 + MariaDB 구축 | 원상우 | 성분 지식 데이터, 제품 카탈로그, MariaDB 스키마·데이터 |
| RAG·매칭엔진 | 고세석 | 점수 로직, 프롬프트, Chroma 인덱스 |
| 백엔드·인증·제품API | 문정서 | FastAPI 서버, API 명세 구현 |
| 프론트엔드·UI | 김예지 | PySide6 화면, 데모 시나리오 |

## 전체 흐름

1. `python -m glue.run` → 홈 화면
2. 로그인/회원가입 → `POST /api/auth/login` → MySQL `users`·`skin_profiles` 조회/저장
3. 카테고리 클릭 → `GET /api/products?category=스킨&sort=가격 높은순` → 정렬된 목록
4. 제품 클릭 → `GET /api/products/{id}` → 제품 정보 + 전성분
5. 로그인 상태면 `POST /api/products/{id}/analysis` (**62ms**)
   → 서버가 사용자 피부 프로필과 제품 성분을 `rag_documents`로 조인
   → 점수 + 매칭 성분 + 근거(출처)를 즉시 응답, `analysis_results`에 기록
   → 화면에 점수 링·성분 리스트가 바로 그려진다
6. 동시에 백그라운드로 `POST /api/products/{id}/analysis/explain` (**약 19초**)
   → 서버가 프로필 문장을 BGE-M3로 임베딩해 Chroma `03_qa`에서 유사 사례 검색
   → 그 근거만 컨텍스트로 로컬 LLM이 "왜 이 성분이 도움되는지" 2~3문장 생성
   → 도착하면 화면의 추천 이유·주의 문구를 갈아끼운다

Chroma나 Ollama가 없어도 5번은 그대로 동작하고, 6번은 DB 근거 원문으로
대체됩니다(앱이 죽지 않습니다).

## 일정 (7/29 수 ~ 8/6 목, 토·일 휴무)

| 날짜 | 데이터/DB (원상우) | RAG/매칭 (고세석) | 백엔드 (문정서) | 프론트 (김예지) |
|---|---|---|---|---|
| 7/29 (수) | 데이터 정리 착수, ERD 설계 | Chroma 환경 세팅 | FastAPI 뼈대 | 와이어프레임 |
| 7/30 (목) | 제품 카탈로그·성분표 완성 | 인덱싱 완료 | 로그인/프로필 API | 로그인 화면 |
| 7/31 (금) | MariaDB 생성·데이터 적재 | 매칭 로직 + API화 | 리스트/상세 API | 화면 연결 |
| 8/3 (월) | — | 매칭 API 완성 | **서버 통합 (완료)** | 상세 UI |
| 8/4 (화) | 여유일 | 정확도 점검 | Chroma 인덱스 연결 | 점수뱃지 UI |
| 8/5 (수) | 전체 통합 · 버그 픽스 (전원) | | | |
| 8/6 (목) | 데모 리허설 · 발표자료 · 제출 (전원) | | | |
