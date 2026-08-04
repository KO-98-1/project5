"""UI 원본(core/, screens/, main.py)을 고치지 않고 두 가지를 덧붙인다.

원본을 건드리지 않는 이유는 그대로다 - screens/ 는 프론트 담당이 계속 push
하는 파일이라 직접 고치면 다음 pull 에서 충돌한다.

예전에 있던 세 번째 기법(sys.modules['core.api_client'] 치환)은 없어졌다.
그때는 core/api_client.py 를 MySQL 직접 조회 버전으로 갈아끼워야 했지만,
지금은 그 파일이 이미 서버와 HTTP 로 이야기하는 정식 구현이다.

  1. 메서드 교체 - 원본 LoginDialog._do_login() 은 응답이 무엇이든 로그인시킨다
     (서버 실패 = mock 통과 로직). 서버가 실제로 비밀번호를 검증하므로 실패
     경로가 있어야 의미가 있다.
  2. 인스턴스 확장 - 상세 화면에 '추천 이유' 라벨을 하나 끼우고 set_product 를
     감싼다. 서버의 LLM 설명은 수 초 걸리므로(실측 약 19초) 백그라운드 스레드로
     받고, 완료되면 Qt 시그널로 위젯을 갱신한다(위젯은 메인 스레드에서만 만져야
     하므로).
"""
import threading
import time

from PySide6.QtCore import QObject, Signal

from . import paths  # noqa: F401
from core import api_client

# 상세 화면을 연 뒤 이 시간만큼 머물러 있어야 explain 을 요청한다. 목록↔상세를
# 빠르게 오갈 때 요청이 쌓이지 않게 막는 값 - 사람이 화면을 '보기로 결정한'
# 시간보다는 짧고, 스크롤하며 훑는 속도보다는 길게 잡았다.
EXPLAIN_DEBOUNCE_SEC = 0.4


def patch_login():
    """로그인 다이얼로그에 실패 경로를 만든다. 위젯 생성 전에 부를 것.

    원본 _do_login() 은 아래처럼 응답이 무엇이든 통과시킨다.

        result = api_client.login(...)
        if not result:
            result = {"access_token": "mock-token", "success": True}
        state.login(result.get("access_token"), state.profile)
        self.accept()

    서버가 401 을 주더라도 이대로면 로그인된 것처럼 보이므로 갈아끼운다.
    성공했을 때는 서버가 함께 보내 준 실제 피부 프로필로 state 를 채운다 -
    그래야 상세 화면의 매칭 점수가 내 고민 기준으로 나온다.
    """
    from PySide6.QtWidgets import QMessageBox
    from screens import login_dialog

    def _do_login(self):
        from core.state import state

        result = api_client.login(self.login_email.text(), self.login_password.text())
        if not result or not result.get("success"):
            QMessageBox.warning(
                self, "로그인 실패",
                (result or {}).get("error") or "아이디 또는 비밀번호가 올바르지 않습니다.",
            )
            self.login_password.clear()
            self.login_password.setFocus()
            return

        profile = result.get("profile") or {}
        state.login(result.get("access_token"), profile)
        # 서버가 들고 있는 즐겨찾기로 로컬 집합을 맞춘다. 안 맞추면 상세 화면의
        # 하트가 꺼진 채로 뜨고, 누르면 서버에서는 삭제가 된다(토글이므로).
        api_client.sync_favorite_ids(state.token)
        self.accept()

    login_dialog.LoginDialog._do_login = _do_login


def patch_signup():
    """회원가입도 실패를 알려 준다. 위젯 생성 전에 부를 것.

    원본 _do_signup() 은 서버 응답을 무시하고 자기가 모은 payload 로 바로
    state.login("mock-token", ...) 을 한다. 그러면 아이디가 중복이어서 가입이
    거절돼도 가입된 것처럼 보이고, 토큰이 가짜라서 이후 점수 조회가 전부
    401 로 실패한다.
    """
    from PySide6.QtWidgets import QMessageBox
    from screens import login_dialog

    def _do_signup(self):
        from core.state import state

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
        result = api_client.register(payload)
        if not result or not result.get("success"):
            QMessageBox.warning(
                self, "회원가입 실패",
                (result or {}).get("error") or "회원가입에 실패했습니다.",
            )
            return

        # 서버가 가입과 동시에 발급한 실제 토큰을 쓴다.
        profile = result.get("profile") or {
            k: v for k, v in payload.items() if k not in ("login_id", "password", "email")
        }
        state.login(result.get("access_token"), profile)
        api_client.sync_favorite_ids(state.token)
        self.accept()

    login_dialog.LoginDialog._do_signup = _do_signup


class _Signals(QObject):
    reason_ready = Signal(str, str)   # product_id, text
    caution_ready = Signal(str, str)  # product_id, text


def attach_async_reason(detail_screen):
    """상세 화면에 '추천 이유' 라벨을 추가하고, 서버의 LLM 문구가 오는 대로 채운다.

    화면을 열자마자 /analysis 로 받은 즉시 문구(DB 원문)를 먼저 보여주고,
    /analysis/explain 결과가 도착하면 갈아끼운다. 주의 문구도 같은 방식이다.

    product_id 뿐 아니라 epoch 로도 한 번 더 확인한다 - 사용자가 같은 제품을
    다시 열면 product_id 는 같지만 이전 요청의 응답이 뒤늦게 도착해 최신 화면을
    덮어쓸 수 있기 때문이다.
    """
    from PySide6.QtWidgets import QLabel

    signals = _Signals()
    reason_label = QLabel()
    reason_label.setObjectName("loginPromptText")  # 기존 QSS 의 본문 스타일 재사용
    reason_label.setWordWrap(True)
    reason_label.setVisible(False)

    layout = detail_screen.layout
    index = layout.indexOf(detail_screen.score_block)
    layout.insertWidget(index + 1, reason_label)
    detail_screen.reason_label = reason_label

    current = {"product_id": None, "epoch": 0}
    # 서버에서 이미 받아 둔 결과. 같은 제품을 다시 열 때 재요청하지 않는다.
    cache = {}
    # 동시에 explain 을 1건만 보낸다. 아래 worker() 주석 참고.
    inflight = threading.Semaphore(1)

    def _apply(product_id, result):
        """받은 결과를 화면에 반영한다. 메인 스레드에서만 부를 것."""
        if product_id != current["product_id"] or not result:
            return
        text = result.get("reason_text") or ""
        if text:
            reason_label.setText(text)
            reason_label.setVisible(True)
        caution = result.get("caution_text") or ""
        # 주의할 성분이 없을 때의 안내문까지 경고 프레임에 띄우지는 않는다.
        if caution and "발견되지 않았습니다" not in caution:
            detail_screen.caution_label.setText(f"⚠ {caution}")
            detail_screen.caution_frame.setVisible(True)

    def on_reason(product_id, text):
        if product_id == current["product_id"] and text:
            reason_label.setText(text)
            reason_label.setVisible(True)

    def on_caution(product_id, text):
        if product_id == current["product_id"] and text:
            detail_screen.caution_label.setText(f"⚠ {text}")
            detail_screen.caution_frame.setVisible(True)

    signals.reason_ready.connect(on_reason)
    signals.caution_ready.connect(on_caution)

    original_set_product = detail_screen.set_product

    def set_product(product_id):
        # 원본이 /analysis 를 불러 점수·성분·즉시 문구를 이미 그려 둔다.
        original_set_product(product_id)
        current["product_id"] = product_id
        current["epoch"] += 1
        my_epoch = current["epoch"]

        from core.state import state
        if not state.logged_in:
            reason_label.setVisible(False)
            return

        cached = cache.get(product_id)
        if cached is not None:
            _apply(product_id, cached)   # 서버를 다시 부르지 않는다
            return

        reason_label.setText("추천 이유를 생성하고 있습니다…")
        reason_label.setVisible(True)

        token = state.token

        def worker():
            """지금 화면에 떠 있는 제품 하나에 대해서만 요청을 보낸다.

            예전에는 여기서 바로 HTTP 요청을 던지고, 응답이 온 뒤에야 epoch 을
            확인했다. 그래서 결과만 버려질 뿐 요청 자체는 끝까지 살아 있었고,
            사용자가 목록↔상세를 빠르게 오가면 explain 요청이 그만큼 동시에
            쌓였다(응답 하나가 수십 초다). 서버 커넥션 풀이 그걸 못 버티고
            `QueuePool limit ... timed out` 으로 무너졌다.

            그래서 요청을 보내기 '전에' 두 번 걸러 낸다.
              1) 디바운스 - 목록을 훑는 동안에는 요청을 아예 만들지 않는다.
              2) 동시 1건 제한 - 앞 요청이 끝날 때까지 기다리고, 기다리는 동안
                 사용자가 다른 제품으로 갔으면 요청하지 않고 그냥 버린다.
            """
            # 1) 디바운스
            time.sleep(EXPLAIN_DEBOUNCE_SEC)
            if current["epoch"] != my_epoch:
                return

            # 2) 동시 1건 제한. 대기 후 다시 확인한다 - 여기가 핵심이다.
            with inflight:
                if current["epoch"] != my_epoch:
                    return
                result = api_client.get_explanation(product_id, token=token)

            if not result:
                return
            cache[product_id] = result
            # 늦게 도착한 응답이 최신 화면을 덮지 않도록 마지막으로 한 번 더 본다.
            if current["epoch"] != my_epoch:
                return
            signals.reason_ready.emit(product_id, result.get("reason_text") or "")
            caution = result.get("caution_text") or ""
            if caution and "발견되지 않았습니다" not in caution:
                signals.caution_ready.emit(product_id, caution)

        threading.Thread(target=worker, daemon=True).start()

    detail_screen.set_product = set_product
    # signals 를 detail_screen 이 들고 있게 해서 GC 로 연결이 끊기지 않게 한다.
    detail_screen._glue_signals = signals
