"""외부 시스템(로컬 LLM, 벡터 DB) 어댑터 + 매칭 엔진.

이 폴더가 예전에 클라이언트 프로세스가 직접 하던 일을 대신한다.

  llm.py          Ollama (bge-m3 임베딩 / EXAONE 문장 생성)
  vectorstore.py  Chroma (근거 문서 유사도 검색)
  rag_service.py  MySQL 조회 + 점수 계산 + 문구 생성 조립
"""
