"""통합 앱 진입점.

    .venv/bin/python -m glue.run          # 권장
    .venv/bin/python glue/run.py          # 직접 실행해도 동작한다

서버 주소는 SKINMATCH_API_BASE 로 바꾼다(기본 http://127.0.0.1:8000).

    SKINMATCH_API_BASE=http://10.10.10.190:8000 .venv/bin/python -m glue.run

서버가 꺼져 있어도 앱은 죽지 않는다 - core/mock_data.py 로 폴백해서 화면
흐름만 볼 수 있다(로그인·점수는 당연히 안 된다). Ollama 나 Chroma 가 없어도
마찬가지로 죽지 않고, 추천 이유가 DB 원문 그대로만 보인다.
"""
if __package__ in (None, ""):
    import os
    import sys as _sys

    _sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import glue  # noqa: F401

    __package__ = "glue"

from . import paths  # noqa: F401

import sys

from . import bootstrap
from core import api_client


def print_server_status():
    """서버가 무엇에 붙어 있는지 시작할 때 한 줄씩 찍어 둔다.

    '점수가 왜 0점이지' / '추천 이유가 왜 DB 원문이지' 를 훨씬 빨리 찾는다.
    """
    print(f"[app] 서버: {api_client.BASE_URL}")
    health = api_client.server_health()
    if not health:
        print("[app] 서버에 접속할 수 없습니다 - mock 데이터로 화면만 확인합니다.")
        print(f"[app] 서버를 띄우려면: cd skinmatch-backend && python main.py")
        return

    for key, label in (("database", "MySQL "), ("chroma", "Chroma"), ("ollama", "Ollama")):
        info = health.get(key) or {}
        mark = "OK  " if info.get("ok") else "없음"
        print(f"[app] {label} {mark} {info.get('target', '')}")
    if not (health.get("database") or {}).get("ok"):
        print("[app] MySQL 이 연결되지 않아 제품·점수가 나오지 않습니다. 서버 로그를 확인하세요.")


def main():
    from PySide6.QtWidgets import QApplication

    print_server_status()

    # screens 를 import 한다(core.api_client 는 이미 서버와 통신하는 정식 구현이다).
    import main as app_module

    # 위젯을 만들기 전에 로그인·회원가입 실패 경로를 붙인다.
    bootstrap.patch_login()
    bootstrap.patch_signup()

    app = QApplication(sys.argv)
    app_module.load_bundled_fonts()
    with open(app_module.QSS_PATH, encoding="utf-8") as f:
        app.setStyleSheet(f.read())

    window = app_module.MainWindow()
    window.setWindowTitle("스킨매치 - FastAPI 연동")
    bootstrap.attach_async_reason(window.product_detail)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
