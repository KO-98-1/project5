# core/ — 원본 UI 배후 레이어

`screens/*.py` 가 공통으로 쓰는 상태·API 클라이언트·위젯 헬퍼.

`api_client.py` 는 이제 **서버와 이야기하는 정식 구현**이다. 예전에는 `glue/` 가
`sys.modules['core.api_client']` 를 통째로 갈아끼워 MySQL 직접 조회 버전으로
바꿨는데, 지금은 서버가 DB·Chroma·LLM 을 맡으므로 그럴 필요가 없다
([../docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) 참고).

## 구조

| 파일 | 역할 |
|---|---|
| `api_client.py` | 서버(`SKINMATCH_API_BASE`, 기본 `http://127.0.0.1:8000`)에 HTTP 요청. 점수 조회는 5초, LLM 설명은 180초 타임아웃(생성이 수 초~수십 초 걸린다). 서버에 **닿지 못하면** `mock_data` 로 폴백하고, 서버가 응답했는데 거절한 경우(401/404/500)는 mock 으로 덮지 않는다 — 로그인 안 된 상태에서 가짜 점수가 뜨는 게 더 헷갈리기 때문. |
| `mock_data.py` | 서버가 전혀 없을 때 쓰는 가짜 제품 4개·분석 1건. 화면 흐름만 확인할 때 쓰인다. |
| `state.py` | `AppState` 싱글턴(`state`). 로그인 여부, 토큰, 프로필, 현재 카테고리/정렬, 즐겨찾기 id 를 들고 있다. 화면 간 공유 상태는 전부 여기로 모인다. |
| `widgets.py` | `chip`, `card_frame`, `section_label`, `thumb_label`, `tag_label`, `chip_row` — 화면들이 재사용하는 작은 PySide6 위젯 팩토리 함수. |

## 필요한 것

- `PySide6`, `requests` (루트 `requirements.txt`)
- DB 드라이버·`chromadb`·`bcrypt` 는 필요 없다 — 서버가 맡는다.

## 실행

```bash
# 권장 - 로그인 실패 처리와 비동기 LLM 설명까지 붙는다
.venv/bin/python -m glue.run

# 그냥 python main.py 로도 뜨지만, 원본 화면 코드는 로그인 실패를 통과시킨다
# (자세한 이유는 ../glue/README.md)
```

`api_client.py` 자체는 `glue` 없이도 정상 동작한다. `glue/` 가 아직 필요한 이유는
①원본 로그인/회원가입 함수가 서버 응답을 무시하고 통과시키는 것, ②느린 LLM 설명을
백그라운드로 받아 나중에 채워 넣는 것 — 두 가지뿐이다.
