import sys
from pathlib import Path

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QMainWindow, QStackedWidget

from screens.home_screen import HomeScreen
from screens.product_list_screen import ProductListScreen
from screens.product_detail_screen import ProductDetailScreen
from screens.myinfo_screen import MyInfoScreen
from screens.login_dialog import LoginDialog

BASE_DIR = Path(__file__).parent
FONT_DIR = BASE_DIR / "resources" / "fonts"
QSS_PATH = BASE_DIR / "resources" / "style.qss"


def load_bundled_fonts():
    for font_file in FONT_DIR.glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(font_file))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("스킨매치")
        # 모바일 비율 고정. 긴 텍스트는 가로로 늘리지 말고 세로 스크롤로 처리한다
        # (상세 화면의 근거·성분 라벨은 word wrap + QScrollArea 로 받는다).
        #
        # 30c871f 가 1200 으로 넓혀 둔 것을 되돌린다. 그 커밋은 근거 사항·매칭
        # 성분 문구가 가로로 잘리고 하트 버튼이 밀려나는 증상을 창을 넓혀
        # 가렸던 것인데, 이번에 상세 화면이 줄바꿈 + 세로 스크롤로 바뀌면서
        # 원인 자체가 없어졌다.
        self.setFixedSize(480, 800)

        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        self.home = HomeScreen()
        self.product_list = ProductListScreen()
        self.product_detail = ProductDetailScreen()
        self.myinfo = MyInfoScreen()

        for w in (self.home, self.product_list, self.product_detail, self.myinfo):
            self.stack.addWidget(w)

        self.home.open_login.connect(self._open_login)
        self.home.open_myinfo.connect(self._go_myinfo)
        self.home.category_selected.connect(self._go_list)

        self.product_list.back_home.connect(self._go_home)
        self.product_list.product_selected.connect(self._go_detail)

        self.product_detail.back_list.connect(lambda: self.stack.setCurrentWidget(self.product_list))
        self.product_detail.open_login.connect(self._open_login)

        self.myinfo.back_home.connect(self._go_home)
        self.myinfo.logged_out.connect(self._go_home)

        self._go_home()

    def _open_login(self):
        dialog = LoginDialog(self)
        if dialog.exec():
            self.home.refresh()

    def _go_home(self):
        self.home.refresh()
        self.stack.setCurrentWidget(self.home)

    def _go_list(self, category):
        self.product_list.set_category(category)
        self.stack.setCurrentWidget(self.product_list)

    def _go_detail(self, product_id):
        self.product_detail.set_product(product_id)
        self.stack.setCurrentWidget(self.product_detail)

    def _go_myinfo(self):
        self.myinfo.refresh()
        self.stack.setCurrentWidget(self.myinfo)


# 이 파일은 UI 조립 모듈이다 - 직접 실행하는 진입점이 아니다.
#
# glue/run.py 가 여기서 load_bundled_fonts() / QSS_PATH / MainWindow 를 가져다
# 쓴다. 그래서 이 파일을 지우면 정식 진입점이 죽는다.
#
# 예전에는 이 아래에 QApplication 을 직접 띄우는 main() 이 있었는데 삭제했다.
# 그 경로로 실행하면 glue/bootstrap.py 의 patch_login()/patch_signup() 을 거치지
# 않아서, 원본 화면 코드가 서버 응답을 무시하고 통과시키는 문제가 그대로 남았다
# (틀린 비밀번호로도 로그인되고, 가짜 토큰이라 이후 점수 조회는 전부 401).
# 자세한 배경은 glue/README.md 와 docs/ARCHITECTURE.md 참고.

if __name__ == "__main__":
    sys.exit(
        "이 파일은 직접 실행하지 않습니다 (UI 조립 모듈).\n"
        "정식 진입점을 쓰세요:\n"
        "    python -m glue.run\n"
        "서버가 다른 PC에 있으면:\n"
        "    SKINMATCH_API_BASE=http://<서버IP>:8000 python -m glue.run"
    )
