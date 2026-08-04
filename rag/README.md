# rag/ — 매칭 결과 확인용 클라이언트

**매칭 엔진은 이 폴더에서 서버로 옮겨졌다.** 여기 남은 `retriever.py`는 서버의
분석 API를 부르는 얇은 클라이언트 + CLI다.

## 어디로 옮겨졌나

| 예전 (`rag/`) | 지금 |
|---|---|
| `retriever.compute_score()` — MySQL 조인 + 점수 공식 | `skinmatch-backend/app/services/rag_service.py` |
| `retriever.get_context_explanation()` — Chroma `03_qa` 검색 | `skinmatch-backend/app/services/vectorstore.py` |
| `retriever.generate_reason_text()` / `generate_caution_text()` — Ollama EXAONE | `skinmatch-backend/app/services/llm.py` + `rag_service.py` (프롬프트) |
| `retriever.get_db_connection()` — pymysql 직접 접속 | `skinmatch-backend/app/database.py` (SQLAlchemy) |
| `chroma_client.py` — Chroma 직접 접속 (삭제됨) | 앱 경로는 `app/services/vectorstore.py`, 인덱스 점검은 `../cromadb3/chroma_index.py` |

**왜 옮겼나.** 예전에는 이 모듈을 import 한 프로세스마다 MySQL·Chroma·Ollama에
직접 붙었다. 그래서 앱을 돌리는 팀원 모두가 DB 비밀번호, `chroma_db/` 사본
(sqlite 파일이 GitHub 100MB 제한 초과라 git으로 못 받음), Ollama 모델을 각자
갖춰야 했다. 지금은 서버 한 대만 갖추면 된다. 배경은
[../docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md).

점수 공식(`50 + 긍정비율×40 − 주의비율×30`)과 "근거 문서 밖의 내용은 말하지
마라"는 프롬프트 규칙은 그대로 옮겨졌다. 옮기면서 손본 부분은
`app/services/rag_service.py` 주석에 적혀 있다.

## 남은 함수

| 함수 | 역할 |
|---|---|
| `login(login_id, password)` | access_token 획득 |
| `get_profile(token)` / `update_profile(token, profile)` | 피부 프로필 조회·저장 |
| `get_score(product_id, token)` | 점수 + 매칭 성분 (`POST /analysis`, 빠름) |
| `get_explanation(product_id, token)` | 자연어 이유·주의 문구 (`POST /analysis/explain`, 수 초) |
| `analyze(product_id, token)` | 위 둘을 합쳐 예전 `analyze()` 와 같은 모양의 dict |

`compute_score(product_id, concerns)` 처럼 고민 목록을 임의로 넘기는 함수는
없어졌다. 서버는 채점 기준 고민을 **인증된 사용자의 피부 프로필**에서 읽는다.
다른 고민으로 시험하려면 `--concerns` 로 프로필을 바꾸고 다시 채점하면 된다.

## 단독 실행

```bash
# 서버가 떠 있어야 한다 (cd skinmatch-backend && python main.py)
python rag/retriever.py --login test01 --password ****
python rag/retriever.py --product p_017 --login test01 --password **** --concerns 붉어짐
```

## 필요한 것

- `requirements.txt`: `requests`, `python-dotenv` 뿐이다.
  `pymysql`·`chromadb`·`numpy` 는 더 이상 필요 없다 — 서버 의존성으로 옮겨졌다
  (`../skinmatch-backend/requirements.txt`).
- 환경변수 `SKINMATCH_API_BASE` (기본 `http://127.0.0.1:8000`).
  DB 비밀번호·Chroma 경로·Ollama 주소는 이제 서버만 안다.
