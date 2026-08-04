from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, QScrollArea, QSizePolicy,
)
from PySide6.QtCore import Signal, Qt

from core import api_client
from core.state import state
from core.widgets import thumb_label, section_label, card_frame


class ProductDetailScreen(QWidget):
    back_list = Signal()
    open_login = Signal()

    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)

        header = QHBoxLayout()
        back = QPushButton("‹ 목록으로")
        back.setObjectName("backButton")
        back.clicked.connect(self.back_list.emit)
        header.addWidget(back)
        header.addStretch()
        outer.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)

        body = QWidget()
        self.layout = QVBoxLayout(body)
        scroll.setWidget(body)

        self.hero = thumb_label("", size=140)
        self.hero.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.layout.addWidget(self.hero)

        head_row = QHBoxLayout()
        name_col = QVBoxLayout()
        self.brand_label = QLabel()
        self.brand_label.setObjectName("brandLabel")
        self.name_label = QLabel()
        self.name_label.setObjectName("headline")
        self.price_label = QLabel()
        self.price_label.setObjectName("priceLabel")
        name_col.addWidget(self.brand_label)
        name_col.addWidget(self.name_label)
        name_col.addWidget(self.price_label)
        head_row.addLayout(name_col)
        head_row.addStretch()

        self.heart_btn = QPushButton("♥")
        self.heart_btn.setObjectName("heartBtn")
        self.heart_btn.setCheckable(True)
        self.heart_btn.clicked.connect(self._on_heart_toggled)
        head_row.addWidget(self.heart_btn)
        self.layout.addLayout(head_row)

        self.score_block = self._build_score_block()
        self.layout.addWidget(self.score_block)

        self.login_prompt = self._build_login_prompt()
        self.layout.addWidget(self.login_prompt)

        self.layout.addWidget(section_label("매칭된 좋은 성분"))
        self.ingredient_col = QVBoxLayout()
        self.layout.addLayout(self.ingredient_col)

        self.caution_frame = self._build_caution_frame()
        self.layout.addWidget(self.caution_frame)

        self.layout.addWidget(section_label("전성분"))
        self.all_ing_label = QLabel()
        self.all_ing_label.setObjectName("allIngText")
        self.all_ing_label.setWordWrap(True)
        self.layout.addWidget(self.all_ing_label)

        self.layout.addStretch()

    def _build_score_block(self):
        frame = card_frame("scoreBlock")
        row = QHBoxLayout(frame)
        self.score_ring = QLabel("0")
        self.score_ring.setObjectName("scoreRing")
        self.score_ring.setAlignment(Qt.AlignCenter)
        row.addWidget(self.score_ring)
        col = QVBoxLayout()
        lbl = QLabel("내 피부 고민 매칭 점수")
        lbl.setObjectName("subLabel")
        self.concern_summary_label = QLabel()
        self.concern_summary_label.setObjectName("headline")
        col.addWidget(lbl)
        col.addWidget(self.concern_summary_label)
        row.addLayout(col)
        row.addStretch()
        return frame

    def _build_login_prompt(self):
        frame = card_frame("loginPrompt")
        col = QVBoxLayout(frame)
        text = QLabel("로그인을 하면 나에게 맞는 점수를 알 수 있어요!")
        text.setObjectName("loginPromptText")
        text.setWordWrap(True)
        col.addWidget(text)
        btn = QPushButton("로그인 / 회원가입")
        btn.setObjectName("btnMini")
        btn.clicked.connect(self.open_login.emit)
        col.addWidget(btn, alignment=Qt.AlignLeft)
        return frame

    def _build_caution_frame(self):
        frame = QFrame()
        frame.setObjectName("caution")
        col = QVBoxLayout(frame)
        self.caution_label = QLabel()
        self.caution_label.setObjectName("cautionText")
        self.caution_label.setWordWrap(True)
        col.addWidget(self.caution_label)
        return frame

    def _ingredient_row(self, item):
        row = card_frame("ingredientRow")
        layout = QHBoxLayout(row)
        col = QVBoxLayout()
        name = QLabel(item["name"])
        name.setObjectName("nameLabel")
        reason = QLabel(item["reason"])
        reason.setObjectName("subLabel")
        col.addWidget(name)
        col.addWidget(reason)
        layout.addLayout(col)
        layout.addStretch()
        evi = QLabel(item.get("evidence", ""))
        evi.setObjectName("allIngText")
        layout.addWidget(evi)
        return row

    def _on_heart_toggled(self, checked):
        """서버 응답이 최종 상태다.

        예전에는 로컬 favorite_ids 를 먼저 고치고 응답을 버렸다. 서버 쪽은
        토글(있으면 삭제, 없으면 추가)인데 로컬 집합이 서버와 어긋나 있으면
        (로그인 직후엔 항상 비어 있다) 하트를 켜는 동작이 DB에서는 삭제가 되어
        영구히 반대로 움직였다.
        """
        pid = state.current_product_id
        result = api_client.toggle_favorite(pid, token=state.token)
        if not result:
            # 요청이 실패했으면 버튼을 원래대로 되돌린다.
            self._set_heart(not checked)
            return
        is_fav = bool(result.get("is_favorited"))
        if is_fav:
            state.favorite_ids.add(pid)
        else:
            state.favorite_ids.discard(pid)
        self._set_heart(is_fav)

    def _set_heart(self, checked):
        """시그널 재진입 없이 하트 상태만 바꾼다."""
        self.heart_btn.blockSignals(True)
        self.heart_btn.setChecked(checked)
        self.heart_btn.blockSignals(False)

    def set_product(self, product_id):
        state.current_product_id = product_id
        product = api_client.get_product_detail(product_id)
        if not product:
            return

        self.hero.setText(product["name"][0])
        self.brand_label.setText(product["brand"])
        self.name_label.setText(product["name"])
        self.price_label.setText(f"{product['price']:,}원")
        self.all_ing_label.setText(", ".join(product["ingredients"]))

        self._set_heart(product_id in state.favorite_ids)

        while self.ingredient_col.count():
            item = self.ingredient_col.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if state.logged_in:
            self.score_block.setVisible(True)
            self.login_prompt.setVisible(False)
            analysis = api_client.get_analysis(product_id, token=state.token)
            self.score_ring.setText(str(analysis.get("score", 0)))
            self.concern_summary_label.setText(analysis.get("concern_summary", ""))
            for item in analysis.get("positive_ingredients", []):
                self.ingredient_col.addWidget(self._ingredient_row(item))
            note = analysis.get("caution_note", "")
            self.caution_frame.setVisible(bool(note))
            self.caution_label.setText(f"⚠ {note}" if note else "")
        else:
            self.score_block.setVisible(False)
            self.login_prompt.setVisible(True)
            self.caution_frame.setVisible(False)
