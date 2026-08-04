"""UI(core/, screens/, main.py)를 파일 수정 없이 FastAPI 서버에 붙이는 접착층.

예전에는 이 폴더가 MySQL·Chroma·Ollama 에 직접 붙는 대체 백엔드였다. 지금은
core/api_client.py 가 서버와 HTTP 로 이야기하므로, 남은 일은 UI 원본 코드로는
할 수 없는 두 가지뿐이다.

  1. 로그인 실패 경로 만들기  (원본 _do_login 은 응답과 무관하게 통과시킨다)
  2. 느린 LLM 설명을 백그라운드로 받아 나중에 채워 넣기

자세한 설명은 glue/README.md 참고.
"""
