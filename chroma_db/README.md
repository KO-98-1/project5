# chroma_db/ — 로컬 벡터 DB (git 추적 안 됨)

BGE-M3(1024차원, cosine)로 임베딩한 컬렉션 4개. `aihubdata3/chroma_db`를
그대로 복사해 온 것 - sqlite 파일 하나가 GitHub 100MB 제한을 넘어서 git으로는
못 받으므로 `.gitignore`에서 제외돼 있다.

## 구조

| 컬렉션 | 건수 | 내용 |
|---|---:|---|
| `02_qa` | 8,927 | 문제성피부 메이크업추천 QA 케이스 |
| `03_qa` | 26,629 | 스킨케어 성분효능추천 케이스 + 단계별 청크 |
| `bibliography` | 3,082 | 참고문헌·지식자료 카탈로그 |
| `ingredients` | 2,465 | 화장품 원료·성분 사전 (AIHub 원본 - `skinmatch_db.ingredients`와는 다른, 더 큰 별도 데이터) |

## 필요한 것

- `chromadb` (`../skinmatch-backend/requirements.txt` — Chroma 접속은 이제 서버가 한다)
- 조회 시 반드시 `embedding_function=None`을 넘길 것 - 안 그러면 Chroma
  기본 ONNX(384차원) 임베더가 붙어서 여기 저장된 1024차원 BGE-M3 벡터와
  차원이 안 맞아 검색이 조용히 깨진다.
- 쓰는 쪽(서버의 `app/services/vectorstore.py`)은 Ollama `bge-m3`로 질의를
  임베딩해서 `03_qa`만 조회한다. 나머지 3개 컬렉션은 이 프로젝트 코드에서 아직
  안 쓰인다.
- 이 폴더에 `chroma.sqlite3`가 없으면 서버가 근거 검색만 끄고 나머지는 정상
  동작한다(폴더만 있고 인덱스가 없을 때 빈 DB를 새로 만들어 성공한 척하는 것을
  막기 위해 파일 존재까지 확인한다).

## 다시 만들려면

이 폴더는 원본을 복사한 것이라 여기서 직접 재생성하지 않는다. 원본은
`aihubdata3/chroma_index.py` + `aihubdata3/build_chroma_index.py`가
관리한다 - 인덱스를 새로 만들거나 갱신해야 하면 그쪽에서 하고 다시 복사해
올 것.
