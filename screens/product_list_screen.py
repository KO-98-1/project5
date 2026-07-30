from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QButtonGroup,
)
from PySide6.QtCore import Signal, Qt

from core import api_client
from core.state import state
from core.widgets import chip, thumb_label

SORT_OPTIONS = ["가격 높은순", "가격 낮은순", "판매 많은순", "판매 적은순"]


class ProductListScreen(QWidget):
    back_home = Signal()
    product_selected = Signal(str)

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)

        header = QHBoxLayout()
        back = QPushButton("‹ 홈")
        back.setObjectName("backButton")
        back.clicked.connect(self.back_home.emit)
        header.addWidget(back)
        self.title_label = QLabel("스킨")
        self.title_label.setObjectName("headline")
        header.addWidget(self.title_label)
        header.addStretch()
        layout.addLayout(header)

        sort_row = QHBoxLayout()
        self.sort_group = QButtonGroup(self)
        self.sort_group.setExclusive(True)
        for i, label in enumerate(SORT_OPTIONS):
            btn = chip(label, checked=(i == 0), object_name="sortTab")
            btn.clicked.connect(lambda _, l=label: self._on_sort_changed(l))
            self.sort_group.addButton(btn)
            sort_row.addWidget(btn)
        sort_row.addStretch()
        layout.addLayout(sort_row)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.list_container = QWidget()
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setSpacing(12)
        self.list_layout.addStretch()
        self.scroll.setWidget(self.list_container)
        layout.addWidget(self.scroll)

    def _on_sort_changed(self, label):
        state.current_sort = label
        self._reload()

    def set_category(self, name):
        state.current_category = name
        state.current_sort = SORT_OPTIONS[0]
        self.title_label.setText(name)
        for btn in self.sort_group.buttons():
            btn.setChecked(btn.text() == SORT_OPTIONS[0])
        self._reload()

    def _reload(self):
        while self.list_layout.count() > 1:
            item = self.list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        products = api_client.get_products(state.current_category, state.current_sort)
        for p in products:
            self.list_layout.insertWidget(self.list_layout.count() - 1, self._build_card(p))

    def _build_card(self, product):
        card = QPushButton()
        card.setObjectName("productCard")
        card.setMinimumHeight(96)
        card.clicked.connect(lambda: self.product_selected.emit(product["product_id"]))

        row = QHBoxLayout(card)
        row.setSpacing(16)
        row.addWidget(thumb_label(product["name"][0], size=72))

        col = QVBoxLayout()
        col.setSpacing(4)
        brand = QLabel(product["brand"])
        brand.setObjectName("brandLabel")
        name = QLabel(product["name"])
        name.setObjectName("nameLabel")
        name.setWordWrap(True)
        price = QLabel(f"{product['price']:,}원")
        price.setObjectName("priceLabel")
        col.addWidget(brand)
        col.addWidget(name)
        col.addWidget(price)
        row.addLayout(col)
        row.addStretch()
        return card
