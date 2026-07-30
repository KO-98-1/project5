"""
백엔드(FastAPI, 127.0.0.1:8000)가 준비되기 전까지는 mock_data로 자동 폴백한다.
서버가 뜨면 별도 코드 수정 없이 실제 응답을 그대로 쓰게 된다.
"""
import requests

from . import mock_data

BASE_URL = "http://127.0.0.1:8000"
TIMEOUT = 2


def _auth_header(token):
    return {"Authorization": f"Bearer {token}"} if token else {}


def _get(path, params=None, token=None):
    try:
        r = requests.get(f"{BASE_URL}{path}", params=params, headers=_auth_header(token), timeout=TIMEOUT)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        print(f"[api] GET {path} 실패 → mock 데이터 사용 ({e})")
        return None


def _post(path, json=None, token=None):
    try:
        r = requests.post(f"{BASE_URL}{path}", json=json or {}, headers=_auth_header(token), timeout=TIMEOUT)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        print(f"[api] POST {path} 실패 → mock 데이터 사용 ({e})")
        return None


def _put(path, json=None, token=None):
    try:
        r = requests.put(f"{BASE_URL}{path}", json=json or {}, headers=_auth_header(token), timeout=TIMEOUT)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        print(f"[api] PUT {path} 실패 → mock 데이터 사용 ({e})")
        return None


def get_categories():
    data = _get("/api/categories")
    return data if data else mock_data.get_categories()


def get_products(category, sort):
    data = _get("/api/products", params={"category": category, "sort": sort})
    if data and "products" in data:
        return data["products"]
    return mock_data.get_products(category, sort)


def get_product_detail(product_id):
    data = _get(f"/api/products/{product_id}")
    return data if data else mock_data.get_product(product_id)


def get_analysis(product_id, token=None):
    data = _post(f"/api/products/{product_id}/analysis", token=token)
    return data if data else mock_data.get_analysis(product_id)


def toggle_favorite(product_id, token=None):
    data = _post(f"/api/products/{product_id}/favorite", token=token)
    return data


def get_favorites(favorite_ids, token=None):
    data = _get("/api/users/me/favorites", token=token)
    if data and "products" in data:
        return data["products"]
    return mock_data.get_favorites(favorite_ids)


def login(login_id, password):
    return _post("/api/auth/login", json={"login_id": login_id, "password": password})


def register(payload):
    return _post("/api/auth/register", json=payload)


def logout(token=None):
    return _post("/api/auth/logout", token=token)


def update_profile(payload, token=None):
    return _put("/api/users/me/profile", json=payload, token=token)
