# screens/ — PySide6 화면

앱을 이루는 5개 화면. **원본 저장소 소스라 손대지 않는다** — 카테고리 표기 같은
차이는 서버가 맞춰 주고, 로그인 실패 처리처럼 화면 코드를 바꿔야 하는 부분만
`glue/`가 런타임에 갈아끼운다.

## 구조

| 파일 | 화면 | 비고 |
|---|---|---|
| `home_screen.py` | 홈 - 카테고리 그리드, 로그인 상태 바 | `CATEGORIES = ["스킨","로션","선크림","폼클렌징"]` 하드코딩 4종. DB의 `"스킨(토너)"` 같은 표기는 서버(`skinmatch-backend/app/catalog.py`)가 괄호를 떼어 이 4종에 맞춘다. |
| `product_list_screen.py` | 카테고리별 제품 목록, 정렬(가격/판매) | `state.current_category`로 필터링 |
| `product_detail_screen.py` | 제품 상세 - 점수, 매칭 성분, 주의, 전성분 | 비로그인 시 로그인 유도 카드 표시. `glue/bootstrap.py`가 이 화면에 '추천 이유' 라벨을 하나 더 끼워 넣는다(인스턴스 확장, 파일 자체는 안 건드림). |
| `myinfo_screen.py` | 내 정보 - 프로필 요약/수정, 즐겨찾기, 로그아웃 | |
| `login_dialog.py` | 로그인/회원가입 다이얼로그 | 원본 `_do_login()`/`_do_signup()`은 서버 응답이 무엇이든 통과시킨다(실패 경로 없음) - `glue/bootstrap.py`의 `patch_login()`/`patch_signup()`이 서버 응답을 확인하는 버전으로 갈아끼운다. |

모든 화면이 공통으로 참조하는 선택지(성별/나이대/피부타입/피부고민/외부요인)는
`login_dialog.py`와 `myinfo_screen.py`에 각각 하드코딩돼 있고, DB `skin_profiles`/
`rag_documents.concern_type` 값과 1:1로 일치하므로 별도 매핑이 필요 없다.

## 필요한 것

- `PySide6`
- `core/` (api_client, state, widgets)
- 폰트/스타일: `../resources/`

## 실행

직접 실행하지 않는다. `../glue/run.py`(권장 - 서버 연동)나 `../main.py`가
이 화면들을 조립한다. 서버가 없으면 `core/mock_data.py` 로 폴백한다.
