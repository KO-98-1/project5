from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QStackedWidget, QWidget,
)

from core import api_client
from core.state import state
from core.widgets import chip_row

GENDERS = ["남성", "여성"]
AGE_GROUPS = ["10대", "20대", "30대", "40대 이상"]
SKIN_TYPES = ["건성", "지성", "복합성", "민감성"]
CONCERNS = ["모공", "여드름", "미백", "주름", "붉어짐"]
EXTERNAL_FACTORS = ["계절적요인", "스트레스", "생활습관"]


class LoginDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("로그인 / 회원가입")
        self.setMinimumWidth(360)

        outer = QVBoxLayout(self)

        logo = QLabel("스킨매치")
        logo.setObjectName("appLogo")
        outer.addWidget(logo)

        tab_row = QHBoxLayout()
        self.login_tab_btn = QPushButton("로그인")
        self.signup_tab_btn = QPushButton("회원가입")
        for b in (self.login_tab_btn, self.signup_tab_btn):
            b.setCheckable(True)
        self.login_tab_btn.setChecked(True)
        self.login_tab_btn.clicked.connect(lambda: self._switch(0))
        self.signup_tab_btn.clicked.connect(lambda: self._switch(1))
        tab_row.addWidget(self.login_tab_btn)
        tab_row.addWidget(self.signup_tab_btn)
        outer.addLayout(tab_row)

        self.stack = QStackedWidget()
        outer.addWidget(self.stack)

        self.stack.addWidget(self._build_login_page())
        self.stack.addWidget(self._build_signup_page())

    def _switch(self, index):
        self.login_tab_btn.setChecked(index == 0)
        self.signup_tab_btn.setChecked(index == 1)
        self.stack.setCurrentIndex(index)

    def _build_login_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)

        layout.addWidget(QLabel("이메일"))
        self.login_email = QLineEdit()
        self.login_email.setPlaceholderText("you@example.com")
        layout.addWidget(self.login_email)

        layout.addWidget(QLabel("비밀번호"))
        self.login_password = QLineEdit()
        self.login_password.setEchoMode(QLineEdit.Password)
        layout.addWidget(self.login_password)

        submit = QPushButton("로그인")
        submit.setObjectName("btnPrimary")
        submit.clicked.connect(self._do_login)
        layout.addWidget(submit)

        switch = QPushButton("계정이 없으신가요? 회원가입")
        switch.setObjectName("linkButton")
        switch.clicked.connect(lambda: self._switch(1))
        layout.addWidget(switch)

        layout.addStretch()
        return page

    def _build_signup_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)

        layout.addWidget(QLabel("이메일"))
        self.signup_email = QLineEdit()
        self.signup_email.setPlaceholderText("you@example.com")
        layout.addWidget(self.signup_email)

        layout.addWidget(QLabel("비밀번호"))
        self.signup_password = QLineEdit()
        self.signup_password.setEchoMode(QLineEdit.Password)
        layout.addWidget(self.signup_password)

        layout.addWidget(QLabel("성별"))
        row, self.gender_buttons, _ = chip_row(GENDERS, multi=False)
        layout.addLayout(row)

        layout.addWidget(QLabel("나이대"))
        row, self.age_buttons, _ = chip_row(AGE_GROUPS, multi=False)
        layout.addLayout(row)

        layout.addWidget(QLabel("피부타입 (1개 선택)"))
        row, self.skin_type_buttons, _ = chip_row(SKIN_TYPES, multi=False)
        layout.addLayout(row)

        layout.addWidget(QLabel("피부 고민 (여러 개 선택 가능)"))
        row, self.concern_buttons, _ = chip_row(CONCERNS, multi=True)
        layout.addLayout(row)

        layout.addWidget(QLabel("외부요인 (선택)"))
        row, self.external_buttons, _ = chip_row(EXTERNAL_FACTORS, multi=True)
        layout.addLayout(row)

        submit = QPushButton("가입하고 시작하기")
        submit.setObjectName("btnPrimary")
        submit.clicked.connect(self._do_signup)
        layout.addWidget(submit)

        layout.addStretch()
        return page

    def _checked_texts(self, buttons):
        return [b.text() for b in buttons if b.isChecked()]

    def _checked_text(self, buttons):
        vals = self._checked_texts(buttons)
        return vals[0] if vals else None

    def _do_login(self):
        # api_client.login() 은 실패해도 dict 를 돌려주므로(success=False) 반드시
        # success 를 봐야 한다. 예전에는 `if not result:` 만 봤는데 그 조건이
        # 절대 참이 되지 않아서, 서버가 401 을 줘도 token=None 인 채로
        # logged_in=True 가 됐다(= 틀린 비밀번호로 로그인 통과).
        result = api_client.login(self.login_email.text(), self.login_password.text())
        if not result or not result.get("success"):
            print(f"[login] 로그인 실패: {(result or {}).get('error', '')}")
            self.login_password.clear()
            self.login_password.setFocus()
            return
        # 서버가 함께 보내 준 실제 프로필을 쓴다 - 매칭 점수가 내 고민 기준으로 나온다.
        state.login(result.get("access_token"), result.get("profile") or state.profile)
        api_client.sync_favorite_ids(state.token)
        self.accept()

    def _do_signup(self):
        payload = {
            "login_id": self.signup_email.text(),
            "password": self.signup_password.text(),
            "email": self.signup_email.text(),
            "gender": self._checked_text(self.gender_buttons),
            "age_group": self._checked_text(self.age_buttons),
            "skin_type": self._checked_text(self.skin_type_buttons),
            "concerns": self._checked_texts(self.concern_buttons),
            "external_factors": self._checked_texts(self.external_buttons),
        }
        # 가입이 거절돼도(아이디 중복 등) 통과시키면 안 된다. 예전에는 응답을
        # 무시하고 state.login("mock-token", ...) 을 해서, 가입된 것처럼 보이지만
        # 토큰이 가짜라 이후 점수 조회가 전부 401 로 실패했다.
        result = api_client.register(payload)
        if not result or not result.get("success"):
            print(f"[signup] 회원가입 실패: {(result or {}).get('error', '')}")
            return
        profile_fields = {k: v for k, v in payload.items() if k not in ("login_id", "password", "email")}
        state.login(result.get("access_token"), result.get("profile") or profile_fields)
        api_client.sync_favorite_ids(state.token)
        self.accept()
