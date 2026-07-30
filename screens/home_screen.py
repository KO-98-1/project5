from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton, QStackedWidget,
)
from PySide6.QtCore import Signal

from core.state import state
from core.widgets import section_label

CATEGORIES = ["스킨", "로션", "선크림", "폼클렌징"]
INITIALS = {"스킨": "스", "로션": "로", "선크림": "선", "폼클렌징": "폼"}


class HomeScreen(QWidget):
    open_login = Signal()
    open_myinfo = Signal()
    category_selected = Signal(str)

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)

        logo = QLabel("스킨매치")
        logo.setObjectName("appLogo")
        layout.addWidget(logo)

        self.profile_stack = QStackedWidget()
        self.profile_stack.addWidget(self._build_guest_bar())
        self.profile_stack.addWidget(self._build_member_bar())
        layout.addWidget(self.profile_stack)

        layout.addWidget(section_label("카테고리"))
        grid = QGridLayout()
        grid.setSpacing(10)
        for i, name in enumerate(CATEGORIES):
            btn = QPushButton(f"{INITIALS[name]}\n\n{name}")
            btn.setObjectName("categoryCard")
            btn.setMinimumHeight(90)
            btn.clicked.connect(lambda _, n=name: self.category_selected.emit(n))
            grid.addWidget(btn, i // 2, i % 2)
        layout.addLayout(grid)
        layout.addStretch()

    def _build_guest_bar(self):
        bar = QWidget()
        bar.setObjectName("profileBar")
        row = QHBoxLayout(bar)
        text_col = QVBoxLayout()
        headline = QLabel("로그인하면 맞춤 추천을 받을 수 있어요")
        headline.setObjectName("headline")
        sub = QLabel("피부 고민에 맞는 성분 점수를 보여드려요")
        sub.setObjectName("subLabel")
        text_col.addWidget(headline)
        text_col.addWidget(sub)
        row.addLayout(text_col)
        row.addStretch()
        btn = QPushButton("로그인 / 회원가입")
        btn.setObjectName("btnMini")
        btn.clicked.connect(self.open_login.emit)
        row.addWidget(btn)
        return bar

    def _build_member_bar(self):
        bar = QWidget()
        bar.setObjectName("profileBar")
        row = QHBoxLayout(bar)
        text_col = QVBoxLayout()
        self.member_headline = QLabel()
        self.member_headline.setObjectName("headline")
        self.member_sub = QLabel()
        self.member_sub.setObjectName("subLabel")
        text_col.addWidget(self.member_headline)
        text_col.addWidget(self.member_sub)
        row.addLayout(text_col)
        row.addStretch()
        link = QPushButton("내 정보 ›")
        link.setObjectName("linkButton")
        link.clicked.connect(self.open_myinfo.emit)
        row.addWidget(link)
        return bar

    def refresh(self):
        if state.logged_in:
            p = state.profile
            self.member_headline.setText(f"{p.get('age_group') or ''} · {p.get('skin_type') or ''} 피부".strip())
            concerns = ", ".join(p.get("concerns") or [])
            self.member_sub.setText(f"{concerns} 고민 설정됨" if concerns else "고민 정보 없음")
            self.profile_stack.setCurrentIndex(1)
        else:
            self.profile_stack.setCurrentIndex(0)
