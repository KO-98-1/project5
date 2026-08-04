"""카탈로그 표현 계층 - DB 행을 PySide6 클라이언트가 기대하는 모양으로 바꾼다.

클라이언트(screens/)는 이미 화면이 완성돼 있고 다음을 하드코딩하고 있다.

  - 카테고리 4종: "스킨" / "로션" / "선크림" / "폼클렌징"
    (screens/home_screen.py) - 그런데 DB에는 "스킨(토너)" 로 들어있다.
  - 정렬 라벨 4종: "가격 높은순" / "가격 낮은순" / "판매 많은순" / "판매 적은순"
    (screens/product_list_screen.py) - 이 한글 문자열이 그대로 쿼리로 온다.
  - 제품 dict 의 ingredients 는 문자열 리스트다
    (screens/product_detail_screen.py 의 ", ".join(product["ingredients"])).

서버가 이 표기를 맞춰 주면 화면 코드를 고칠 필요가 없다. 맞추는 책임을 여기
한 곳에 모아 둔다.
"""
from __future__ import annotations

import re

from sqlalchemy import asc, desc

from app.models import Ingredient, Product, ProductIngredient

# 클라이언트가 보내는 한글 정렬 라벨 -> (컬럼, 방향).
# 영문 키도 같이 받는다(Swagger 에서 손으로 테스트할 때 편하다).
SORT_OPTIONS = {
    "가격 높은순": (Product.price, desc),
    "가격 낮은순": (Product.price, asc),
    "판매 많은순": (Product.sales_count, desc),
    "판매 적은순": (Product.sales_count, asc),
    "price_desc": (Product.price, desc),
    "price_asc": (Product.price, asc),
    "sales_desc": (Product.sales_count, desc),
    "sales_asc": (Product.sales_count, asc),
}

DEFAULT_SORT = "가격 높은순"


def normalize_category_name(name: str | None) -> str:
    """DB 카테고리명의 괄호 부연설명을 떼어 클라이언트 표기에 맞춘다.

        "스킨(토너)" -> "스킨"
    """
    return re.sub(r"\(.*?\)", "", name or "").strip()


def apply_sort(query, sort: str | None):
    column, direction = SORT_OPTIONS.get(sort or DEFAULT_SORT, SORT_OPTIONS[DEFAULT_SORT])
    # price/sales_count 가 NULL 인 제품이 섞여도 순서가 뒤집히지 않게 product_id 로
    # 2차 정렬해 페이지네이션 결과를 안정적으로 만든다.
    return query.order_by(direction(column), asc(Product.product_id))


def ingredient_names(db, product_id: str) -> list[str]:
    """전성분 표시용 한글명 목록. display_order 순서를 지킨다."""
    rows = (
        db.query(Ingredient.korean_name, Ingredient.inci_name)
        .join(ProductIngredient,
              ProductIngredient.ingredient_id == Ingredient.ingredient_id)
        .filter(ProductIngredient.product_id == product_id)
        .order_by(ProductIngredient.display_order)
        .all()
    )
    return [(korean or inci) for korean, inci in rows if (korean or inci)]


def product_summary(product: Product, category_name: str | None = None) -> dict:
    """목록·즐겨찾기 카드용. 클라이언트는 product_id/brand/name/price 만 읽는다."""
    return {
        "product_id": product.product_id,
        "name": product.name,
        "brand": product.brand or "",
        "price": product.price or 0,
        "sales_count": product.sales_count or 0,
        "image_url": product.image_url,
        "category": category_name if category_name is not None
        else normalize_category_name(product.category.name if product.category else None),
    }


def product_detail(db, product: Product) -> dict:
    """상세 화면용 - summary + 전성분 문자열 리스트."""
    data = product_summary(product)
    data["ingredients"] = ingredient_names(db, product.product_id)
    return data
