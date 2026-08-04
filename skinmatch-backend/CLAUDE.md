# skinmatch-backend 개발 노트

**역할**: FastAPI 서버 — MySQL·Chroma·로컬 LLM 을 모아서 제공하는 유일한 프로세스
**상태**: 실 DB + RAG 통합 완료 (2026-08-03)

---

## 지금 상황

이 서버는 원래 SQLite 메모리 DB + 더미 데이터로 돌면서, 분석 엔드포인트가
`"RAG 엔진 준비 중입니다"` 플레이스홀더였다. 실제 데이터 접속(MySQL·Chroma·
Ollama)은 클라이언트 프로세스가 `glue/`·`rag/`를 통해 직접 하고 있었다.

2026-08-03 에 그 셋을 이 서버로 모았다. 배경·변경내역은
[../docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md), API 명세는
[README.md](README.md).

완료:
- MySQL(`skinmatch_db`) 연결 — SQLAlchemy, 실 스키마 매핑 (`product_id`는 문자열)
- 실제 매칭 점수 (`rag_documents` 기반) + `analysis_results` 기록
- Chroma 근거 검색 + Ollama 문장 생성 (`app/services/`)
- 클라이언트 응답 계약 일치 (카테고리 표기, 한글 정렬 라벨, 전성분 문자열 리스트)
- 회원가입/로그인/프로필/즐겨찾기 실제 DB 반영
- `/health` 로 세 의존성 상태 확인

---

## 개발할 때 알아 둘 것

### 공유 DB를 건드리지 않는 규칙

`skinmatch_db`(<DB_HOST>)는 팀이 같이 쓰는 **라이브** DB다.

- `Base.metadata.create_all()` 을 부르지 않는다. 모델은 이미 있는 스키마를
  반영한 매핑일 뿐이다. 스키마 변경이 필요하면 DB 담당과 협의할 것.
- 더미 데이터를 넣지 않는다(`app/dummy_data.py` 는 그래서 삭제했다).
- 테스트 계정을 만들었으면 확인 후 지운다 — `users`, `skin_profiles`,
  `favorites`, `analysis_results` 네 곳에 흔적이 남는다.

### 실 스키마의 함정

- `products.product_id` / `ingredients.ingredient_id` 는 **VARCHAR(20)** 이다
  (`"p_001"`). 정수로 다루면 조용히 404 가 된다.
- `categories.name` 은 `"스킨(토너)"` 인데 클라이언트 홈 화면은 `"스킨"` 을
  하드코딩한다. `app/catalog.normalize_category_name()` 이 괄호를 뗀다.
- `skin_profiles` 는 `user_id` 가 UNIQUE 가 **아니다** — 한 사용자에 여러 행이
  있을 수 있어서 항상 `updated_at DESC LIMIT 1` 로 최신 것을 읽는다.
- JSON 컬럼(`concerns_json` 등)은 드라이버/버전에 따라 list 로도 str 로도
  온다. `rag_service.as_list()` 로 통일해서 읽을 것.

### 클라이언트 응답 계약

`core/api_client.py` 와 `screens/*.py` 가 기대하는 모양이 정해져 있다.
바꾸면 화면이 조용히 빈다. 확인은 GUI 없이 되는 스모크 테스트로:

```bash
cd ..
.venv/bin/python -m glue.smoke_test --login <id> --password <pw>
```

특히:
- 제품 상세는 **평평한 dict** + `ingredients` 는 **문자열 리스트**
- 즐겨찾기 목록 키는 `products` (`favorites` 아님)
- 즐겨찾기 토글은 `POST /api/products/{id}/favorite`

### 빠른 경로 / 느린 경로

`/analysis`(62ms, MySQL만)와 `/analysis/explain`(18.9초, Chroma+LLM)을 반드시
분리해 둘 것. 합치면 상세 화면을 열 때마다 20초를 기다린다.

---

## 남은 일

- [x] `CHROMA_HOST` 설정 — 원격 Chroma(`<CHROMA_HOST>:8000`) 연동 완료,
      `CONCERN_TO_TARGET` 매핑 5종 실제 인덱스로 검증됨
- [x] `exaone3.5:7.8b` — 원격 Ollama(`<OLLAMA_HOST>:11434`)에 존재, 생성 동작 확인
- [x] `JWT_SECRET` 하드코딩 기본값 제거 — 미설정이면 프로세스마다 임의 키를
      만든다(위조 불가). 대신 서버를 재시작하면 발급된 토큰이 모두 무효가 되므로,
      데모처럼 여러 명이 붙는 상황이면 `.env` 에 고정값을 넣어 둘 것.
      상태는 `/health` 의 `auth.jwt_secret_configured` 로 확인한다.
- [ ] 데모 직전 `/analysis/explain` 을 한 번 호출해 EXAONE 을 미리 올려 둘 것
      (콜드 스타트 약 43초, 워밍 후 13~22초)
- [ ] 점수 공식 고도화 — README 가 말하는 유사도 임계값 0.75·고민별 가중치는
      아직 미구현이다. 현재는 근거 문서 **건수** 기반이고 유사도를 쓰지 않는다.
- [ ] `analysis_results` 가 상세 화면 열 때마다 쌓인다. 필요하면 같은
      (user, product) 최신 1건만 유지하도록 정리.

---

## 스택

| 항목 | 기술 |
|---|---|
| 프레임워크 | FastAPI |
| DB | MySQL / MariaDB (`skinmatch_db`) + SQLAlchemy 2.0 |
| 벡터 DB | Chroma (컬렉션 `03_qa`, BGE-M3 1024차원 cosine) |
| LLM | Ollama — `bge-m3` 임베딩 / `exaone3.5:7.8b` 생성 |
| 인증 | JWT (python-jose) + bcrypt |
