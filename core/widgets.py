"""화면 전반에서 재사용하는 작은 위젯 헬퍼."""
from PySide6.QtWidgets import QPushButton, QLabel, QFrame, QHBoxLayout, QButtonGroup
from PySide6.QtCore import Qt


def chip(text, checked=False, object_name="chip"):
    btn = QPushButton(text)
    btn.setObjectName(object_name)
    btn.setCheckable(True)
    btn.setChecked(checked)
    btn.setCursor(Qt.PointingHandCursor)
    return btn


def card_frame(object_name="card"):
    frame = QFrame()
    frame.setObjectName(object_name)
    return frame


def section_label(text):
    lbl = QLabel(text.upper())
    lbl.setObjectName("sectionLabel")
    return lbl


def wrap_label(text="", object_name="subLabel"):
    """폭을 밀지 않는 본문 라벨.

    창이 480 고정이라 긴 문구(근거 사항·매칭 성분 설명 등)가 가로로 넘치면
    같은 레이아웃에 있는 버튼까지 화면 밖으로 밀린다. word wrap 을 켜고
    최소 폭을 1px 로 낮춰(=minimumSizeHint 무시) 항상 부모 폭에 맞춰 접히게
    하고, heightForWidth 를 켜서 접힌 만큼 세로를 차지하게 한다.
    """
    lbl = QLabel(text)
    lbl.setObjectName(object_name)
    lbl.setWordWrap(True)
    lbl.setMinimumWidth(1)
    policy = lbl.sizePolicy()
    policy.setHeightForWidth(True)
    lbl.setSizePolicy(policy)
    return lbl


def thumb_label(letter, size=56):
    lbl = QLabel(letter)
    lbl.setObjectName("thumb")
    lbl.setFixedSize(size, size)
    lbl.setAlignment(Qt.AlignCenter)
    return lbl


def tag_label(text):
    lbl = QLabel(text)
    lbl.setObjectName("tag")
    return lbl


def chip_row(options, multi=True, checked_values=None):
    """옵션들을 체크형 chip 버튼 행으로 만든다. multi=False면 단일 선택(QButtonGroup)."""
    checked_values = checked_values or []
    row = QHBoxLayout()
    row.setSpacing(6)
    buttons = []
    group = None if multi else QButtonGroup()
    if group:
        group.setExclusive(True)
    for opt in options:
        is_checked = opt in checked_values
        b = chip(opt, checked=is_checked)
        row.addWidget(b)
        buttons.append(b)
        if group:
            group.addButton(b)
    row.addStretch()
    return row, buttons, group
