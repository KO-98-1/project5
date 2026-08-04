from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QStackedWidget, QLineEdit,
)
from PySide6.QtCore import Signal

from core import api_client
from core.state import state
from core.widgets import card_frame, section_label, tag_label, chip_row

GENDERS = ["남성", "여성"]
AGE_GROUPS = ["10대", "20대", "30대", "40대 이상"]
SKIN_TYPES = ["건성", "지성", "복합성", "민감성"]
CONCERNS = ["모공", "여드름", "미백", "주름", "붉어짐"]
EXTERNAL_FACTORS = ["계절적요인", "스트레스", "생활습관"]


class MyInfoScreen(QWidget):
    back_home = Signal()
    logged_out = Signal()

    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)

        header = QHBoxLayout()
        back = QPushButton("‹ 홈")
        back.setObjectName("backButton")
        back.clicked.connect(self.back_home.emit)
        header.addWidget(back)
        header.addStretch()
        outer.addLayout(header)

        title = QLabel("내 정보")
        title.setObjectName("headline")
        outer.addWidget(title)

        self.stack = QStackedWidget()
        outer.addWidget(self.stack)
        self.stack.addWidget(self._build_summary_page())
        self.stack.addWidget(self._build_edit_page())
        outer.addStretch()

    def _build_summary_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)

        profile_card = card_frame("myinfoCard")
        card_layout = QVBoxLayout(profile_card)
        card_layout.addWidget(section_label("프로필"))
        self.tag_row = QHBoxLayout()
        card_layout.addLayout(self.tag_row)
        edit_link = QPushButton("정보 수정하기 ›")
        edit_link.setObjectName("linkButton")
        edit_link.clicked.connect(lambda: self.stack.setCurrentIndex(1))
        card_layout.addWidget(edit_link)
        layout.addWidget(profile_card)

        layout.addWidget(section_label("즐겨찾기"))
        self.favorites_col = QVBoxLayout()
        layout.addLayout(self.favorites_col)

        logout_btn = QPushButton("로그아웃 하기")
        logout_btn.setObjectName("btnOutline")
        logout_btn.clicked.connect(self._do_logout)
        layout.addWidget(logout_btn)

        layout.addStretch()
        return page

    def _build_edit_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)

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

        btn_row = QHBoxLayout()
        cancel = QPushButton("취소")
        cancel.setObjectName("btnOutline")
        cancel.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        save = QPushButton("저장하기")
        save.setObjectName("btnPrimary")
        save.clicked.connect(self._save_profile)
        btn_row.addWidget(cancel)
        btn_row.addWidget(save)
        layout.addLayout(btn_row)

        layout.addStretch()
        return page

    def _checked_texts(self, buttons):
        return [b.text() for b in buttons if b.isChecked()]

    def _checked_text(self, buttons):
        vals = self._checked_texts(buttons)
        return vals[0] if vals else None

    def _set_checked(self, buttons, values):
        for b in buttons:
            b.setChecked(b.text() in values)

    def _save_profile(self):
        payload = {
            "gender": self._checked_text(self.gender_buttons),
            "age_group": self._checked_text(self.age_buttons),
            "skin_type": self._checked_text(self.skin_type_buttons),
            "concerns": self._checked_texts(self.concern_buttons),
            "external_factors": self._checked_texts(self.external_buttons),
        }
        api_client.update_profile(payload, token=state.token)
        state.profile.update(payload)
        self.stack.setCurrentIndex(0)
        self.refresh()

    def _do_logout(self):
        api_client.logout(token=state.token)
        state.logout()
        self.logged_out.emit()

    def refresh(self):
        p = state.profile
        self._set_checked(self.gender_buttons, [p.get("gender")])
        self._set_checked(self.age_buttons, [p.get("age_group")])
        self._set_checked(self.skin_type_buttons, [p.get("skin_type")])
        self._set_checked(self.concern_buttons, p.get("concerns") or [])
        self._set_checked(self.external_buttons, p.get("external_factors") or [])

        while self.tag_row.count():
            item = self.tag_row.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        values = [p.get("gender"), p.get("age_group"), p.get("skin_type")]
        values += p.get("concerns") or []
        values += p.get("external_factors") or []
        for v in filter(None, values):
            self.tag_row.addWidget(tag_label(v))
        self.tag_row.addStretch()

        while self.favorites_col.count():
            item = self.favorites_col.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        # 목록을 받는 김에 로컬 집합도 서버 기준으로 맞춘다 - 상세 화면의 하트가
        # 서버와 어긋나 있으면 토글이 반대로 동작한다. 서버에서 못 받았으면
        # (로그아웃 상태·오프라인) 기존 폴백 경로를 그대로 쓴다.
        favorites = api_client.sync_favorite_ids(state.token)
        if favorites is None:
            favorites = api_client.get_favorites(state.favorite_ids, token=state.token)
        if not favorites:
            empty = QLabel("즐겨찾기한 제품이 없어요")
            empty.setObjectName("subLabel")
            self.favorites_col.addWidget(empty)
        for f in favorites:
            self.favorites_col.addWidget(self._favorite_card(f))
        self.stack.setCurrentIndex(0)

    def _favorite_card(self, product):
        from core.widgets import thumb_label
        card = card_frame("card")
        row = QHBoxLayout(card)
        row.addWidget(thumb_label(product["name"][0], size=44))
        col = QVBoxLayout()
        brand = QLabel(product["brand"])
        brand.setObjectName("brandLabel")
        name = QLabel(product["name"])
        name.setObjectName("nameLabel")
        price = QLabel(f"{product['price']:,}원")
        price.setObjectName("priceLabel")
        col.addWidget(brand)
        col.addWidget(name)
        col.addWidget(price)
        row.addLayout(col)
        row.addStretch()
        return card
