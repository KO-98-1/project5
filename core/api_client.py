"""서버(FastAPI)와 이야기하는 유일한 창구.

클라이언트는 MySQL·Chroma·Ollama 에 직접 붙지 않는다. 전부 이 파일을 통해
HTTP 로 skinmatch-backend 에 요청한다(예전에는 glue/ 가 세 곳에 직접
붙었다 - docs/ARCHITECTURE.md 참고).

접속 주소는 환경변수로 바꾼다. 서버를 다른 PC에서 띄웠거나 포트를 바꿨을 때
코드를 고칠 필요가 없다.

    export SKINMATCH_API_BASE=http://10.10.10.190:8000
    python -m glue.run

서버가 아예 없으면(연결 거부) 예전처럼 core/mock_data.py 로 폴백해서 화면
흐름을 볼 수 있다. 다만 서버가 살아 있는데 요청이 거절된 경우(401/404/500)는
mock 으로 덮지 않는다 - 로그인이 안 된 상태에서 가짜 점수 91점이 뜨는 것이
서버 오류보다 더 헷갈리기 때문이다.
"""
import os

import requests

from . import mock_data

BASE_URL = os.getenv("SKINMATCH_API_BASE", "http://127.0.0.1:8000").rstrip("/")

# 목록·상세·점수 조회는 DB만 보므로 빠르다.
TIMEOUT = float(os.getenv("SKINMATCH_API_TIMEOUT", "5"))
# 자연어 설명은 로컬 LLM 생성이라 수 초~수십 초 걸린다. 같은 타임아웃을 쓰면
# 항상 끊긴다(실측: llama3.2:3b 약 19초).
LLM_TIMEOUT = float(os.getenv("SKINMATCH_LLM_TIMEOUT", "180"))

# _request() 가 돌려주는 실패 종류
OFFLINE = "offline"   # 서버에 닿지 못함 -> mock 폴백이 타당하다
REJECTED = "rejected"  # 서버가 응답했지만 거절/오류 -> mock 으로 덮지 않는다


def _auth_header(token):
    return {"Authorization": f"Bearer {token}"} if token else {}


def _request(method, path, params=None, json=None, token=None, timeout=None):
    """(data, error) 를 돌려준다. 성공하면 error 는 None.

    error 가 OFFLINE 인지 REJECTED 인지에 따라 호출부의 폴백 전략이 달라진다.
    """
    url = f"{BASE_URL}{path}"
    try:
        response = requests.request(
            method, url, params=params, json=json,
            headers=_auth_header(token), timeout=timeout or TIMEOUT,
        )
    except requests.RequestException as e:
        print(f"[api] {method} {path} - 서버에 접속할 수 없습니다 ({e})")
        return None, OFFLINE

    if not response.ok:
        detail = ""
        try:
            detail = response.json().get("detail", "")
        except ValueError:
            detail = (response.text or "")[:120]
        print(f"[api] {method} {path} - {response.status_code} {detail}")
        return None, REJECTED

    try:
        return response.json(), None
    except ValueError:
        print(f"[api] {method} {path} - JSON 이 아닌 응답")
        return None, REJECTED


def _get(path, params=None, token=None, timeout=None):
    return _request("GET", path, params=params, token=token, timeout=timeout)


def _post(path, json=None, token=None, timeout=None):
    return _request("POST", path, json=json, token=token, timeout=timeout)


def _put(path, json=None, token=None, timeout=None):
    return _request("PUT", path, json=json, token=token, timeout=timeout)


# ---------------------------------------------------------------------------
# 카탈로그 - 로그인 없이 조회 가능
# ---------------------------------------------------------------------------

def get_categories():
    data, error = _get("/api/categories")
    if error == OFFLINE or not data:
        return mock_data.get_categories()
    return data


def get_products(category, sort):
    """category/sort 는 화면이 쓰는 한글 문자열을 그대로 보낸다.

    서버(app/catalog.py)가 "스킨" -> "스킨(토너)" 같은 표기 차이와
    "가격 높은순" 같은 정렬 라벨을 알아서 해석한다.
    """
    data, error = _get("/api/products", params={"category": category, "sort": sort})
    if error == OFFLINE or not data:
        return mock_data.get_products(category, sort)
    return data.get("products", [])


def get_product_detail(product_id):
    data, error = _get(f"/api/products/{product_id}")
    if error == OFFLINE:
        return mock_data.get_product(product_id)
    return data


# ---------------------------------------------------------------------------
# 분석 - 로그인 필요
# ---------------------------------------------------------------------------

def _unavailable_analysis(note):
    """가짜 점수를 만들어 내지 않고, 왜 점수가 없는지 화면에 알린다.

    available=False 는 호출부가 '서버가 준 결과' 와 '못 받아서 만든 결과' 를
    구분하기 위한 표시다. 화면은 이 키를 읽지 않지만, 이게 없으면 스모크
    테스트가 요청 실패를 통과로 착각한다(필수 키가 다 들어 있으므로).
    """
    return {
        "score": 0,
        "concern_summary": "분석 불가",
        "positive_ingredients": [],
        "caution_ingredients": [],
        "caution_note": note,
        "available": False,
    }


def get_analysis(product_id, token=None):
    """점수 + 매칭 성분. 서버가 MySQL 만 보므로 빠르다(실측 60ms 내외)."""
    data, error = _post(f"/api/products/{product_id}/analysis", token=token)
    if error == OFFLINE:
        return mock_data.get_analysis(product_id)
    if error or not data:
        return _unavailable_analysis("점수를 불러오지 못했습니다. 다시 로그인해 보세요.")
    return data


def get_explanation(product_id, token=None):
    """'왜 이 성분이 도움이 되는지' 자연어 문구.

    서버에서 Chroma 검색 + 로컬 LLM 생성이 돌아가므로 수 초 걸린다. 화면을
    멈추지 않으려면 백그라운드 스레드에서 부를 것
    (glue/bootstrap.py 의 attach_async_reason 이 그렇게 한다).

    실패하면 None - 호출부는 이미 표시해 둔 DB 원문 문구를 그대로 두면 된다.
    """
    data, _ = _post(f"/api/products/{product_id}/analysis/explain",
                    token=token, timeout=LLM_TIMEOUT)
    return data


# ---------------------------------------------------------------------------
# 즐겨찾기
# ---------------------------------------------------------------------------

def toggle_favorite(product_id, token=None):
    data, _ = _post(f"/api/products/{product_id}/favorite", token=token)
    return data


def get_favorites(favorite_ids, token=None):
    """서버가 사용자별 즐겨찾기를 들고 있다. favorite_ids 는 오프라인 폴백용."""
    data, error = _get("/api/users/me/favorites", token=token)
    if error == OFFLINE:
        return mock_data.get_favorites(favorite_ids)
    if error or not data:
        return []
    return data.get("products", [])


def sync_favorite_ids(token=None):
    """서버의 즐겨찾기 목록으로 state.favorite_ids 를 맞춘다.

    로컬 집합이 서버와 어긋나면 상세 화면의 하트가 반대로 표시되고, 토글이
    의도와 반대로 동작한다(서버 쪽은 있으면 삭제하는 토글이다). 로그인·가입
    직후와 즐겨찾기 목록을 볼 때 이 함수로 맞춘다.

    성공하면 서버가 준 제품 목록을, 못 받으면 None 을 돌려준다. 호출부가 이
    목록을 그대로 화면에 쓸 수 있어서 같은 엔드포인트를 두 번 부르지 않아도 된다.

    실패했을 때 아무것도 바꾸지 않는 것이 중요하다 - 서버가 잠깐 안 되는 동안
    이미 알고 있던 즐겨찾기를 지우면 하트가 또 어긋난다.
    """
    from .state import state

    if not token:
        return None
    data, error = _get("/api/users/me/favorites", token=token)
    if error or not data:
        return None
    products = data.get("products", [])
    state.favorite_ids = {p["product_id"] for p in products if p.get("product_id")}
    return products


# ---------------------------------------------------------------------------
# 인증 / 프로필
# ---------------------------------------------------------------------------

def login(login_id, password):
    """항상 dict 를 돌려준다 - {"success": bool, ...}.

    실패 사유를 error 에 담는다. glue/bootstrap.patch_login() 이 이 값을 보고
    로그인 실패를 화면에 알린다(원본 _do_login 은 응답과 무관하게 통과시킨다).
    """
    data, error = _post("/api/auth/login",
                        json={"login_id": login_id, "password": password})
    if data and data.get("success"):
        return data
    if error == OFFLINE:
        return {"success": False,
                "error": "서버에 접속할 수 없습니다. 서버가 켜져 있는지 확인해 주세요."}
    return {"success": False, "error": "아이디 또는 비밀번호가 올바르지 않습니다."}


def register(payload):
    """회원가입. 서버가 users + skin_profiles 에 실제로 저장한다."""
    data, error = _post("/api/auth/register", json=payload)
    if data and data.get("success"):
        return data
    if error == OFFLINE:
        return {"success": False,
                "error": "서버에 접속할 수 없습니다. 서버가 켜져 있는지 확인해 주세요."}
    return {"success": False, "error": "회원가입에 실패했습니다. 아이디가 이미 있는지 확인해 주세요."}


def logout(token=None):
    data, _ = _post("/api/auth/logout", token=token)
    return data or {"success": True}


def update_profile(payload, token=None):
    data, _ = _put("/api/users/me/profile", json=payload, token=token)
    return data


def get_me(token=None):
    """내 정보 + 피부 프로필. 로그인 직후 프로필을 다시 맞출 때 쓴다."""
    data, _ = _get("/api/users/me", token=token)
    return data


def server_health():
    """서버가 MySQL·Chroma·Ollama 중 무엇에 붙어 있는지 확인한다.

    앱 시작 시 한 번 찍어 두면 '점수가 왜 안 나오지' 를 훨씬 빨리 찾는다.
    """
    data, _ = _get("/health")
    return data
