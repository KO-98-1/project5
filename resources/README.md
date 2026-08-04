# resources/ — 폰트 · 스타일시트

`main.py`가 기동 시 통째로 로드하는 정적 리소스. 코드 없음.

## 구조

| 경로 | 내용 |
|---|---|
| `style.qss` | 앱 전체 Qt 스타일시트. 색상·폰트 토큰은 [../docs/DESIGN.md](../docs/DESIGN.md)에 근거를 정리해 뒀다. |
| `fonts/GowunBatang-{Regular,Bold}.ttf` | 제목용 세리프 (고운바탕) |
| `fonts/IBMPlexSansKR-{Regular,Medium,Bold}.ttf` | 본문용 산세리프 |

## 필요한 것

- 별도 설치 불필요 - `main.py`의 `load_bundled_fonts()`가 `QFontDatabase`로
  `fonts/*.ttf`를 전부 애플리케이션 폰트로 등록한다.
- `style.qss`는 `glue/run.py`에서 `app.setStyleSheet()`로 그대로 적용된다.

## 참고

이 폰트·색상 토큰을 웹(HTML/CSS)으로 재현한 디자인 시안이 `web/design.html`에
있었으나 정리 과정에서 제거했다(앱 코드가 아니라 참고용 목업이었고, 코드에서
참조하지 않았다). 색상·폰트 선택 이유는 `../docs/DESIGN.md`에 남아 있다.
