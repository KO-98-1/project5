"""카테고리 · 제품 목록 · 제품 상세. 전부 라이브 MySQL 조회다.

응답 모양은 클라이언트(core/api_client.py)가 이미 기대하는 것에 맞춘다.

  GET /api/categories        -> [{category_id, name}, ...]        (리스트 그대로)
  GET /api/products          -> {"success": true, "products": [...]}
  GET /api/products/{id}     -> 제품 dict 를 그대로 (봉투로 감싸지 않는다)

예전 버전은 상세를 {"success":..., "product": {...}} 로 감싸고 ingredients 를
객체 리스트로 줬는데, 클라이언트는 평평한 dict + 문자열 리스트를 기대해서
화면이 그려지지 않았다.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app import catalog
from app.database import get_db
from app.models import Category, Product

router = APIRouter(prefix="/api", tags=["products"])


@router.get("/categories")
def get_categories(db: Session = Depends(get_db)):
    """카테고리 목록.

    name 은 클라이언트 표기("스킨")로 정규화해서 준다. DB 원문("스킨(토너)")도
    raw_name 으로 같이 넣어 두면 Swagger 로 확인할 때 헷갈리지 않는다.
    """
    categories = db.query(Category).order_by(Category.category_id).all()
    return [
        {
            "category_id": c.category_id,
            "name": catalog.normalize_category_name(c.name),
            "raw_name": c.name,
        }
        for c in categories
    ]


@router.get("/products")
def get_products(
    category: Optional[str] = Query(
        None, description='카테고리. 이름("스킨") 또는 category_id("18") 둘 다 받는다.'
    ),
    sort: str = Query(catalog.DEFAULT_SORT, description='"가격 높은순" 등 한글 라벨 또는 price_desc 등'),
    page: int = Query(1, ge=1),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    """제품 목록.

    limit 기본값을 100 으로 둔 이유: 예전엔 10으로 잘려 있었는데 클라이언트가
    페이지 파라미터를 보내지 않아서 11번째부터는 조용히 사라졌다. 현재 카탈로그가
    25건이라 한 번에 다 내려주는 편이 안전하다. total 을 같이 주므로 잘렸는지
    호출부에서 확인할 수 있다.
    """
    # product_summary() 가 제품마다 product.category.name 을 읽는다. 미리 조인해
    # 두지 않으면 25개 제품에 26번 쿼리가 나간다(다대일이라 행이 늘지 않으므로
    # limit/offset 과 같이 써도 안전하다).
    query = db.query(Product).options(joinedload(Product.category))

    if category:
        value = category.strip()
        if value.isdigit():
            query = query.filter(Product.category_id == int(value))
        else:
            # DB에는 "스킨(토너)" 로 들어 있으므로 정규화한 이름끼리 비교한다.
            wanted = catalog.normalize_category_name(value)
            matching_ids = [
                c.category_id
                for c in db.query(Category).all()
                if catalog.normalize_category_name(c.name) == wanted
            ]
            if not matching_ids:
                return {"success": True, "products": [], "total": 0,
                        "page": page, "limit": limit}
            query = query.filter(Product.category_id.in_(matching_ids))

    total = query.count()
    products = (
        catalog.apply_sort(query, sort)
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )

    return {
        "success": True,
        "products": [catalog.product_summary(p) for p in products],
        "total": total,
        "page": page,
        "limit": limit,
    }


@router.get("/products/{product_id}")
def get_product_detail(product_id: str, db: Session = Depends(get_db)):
    """제품 상세 - 클라이언트가 그대로 쓰는 평평한 dict."""
    product = db.query(Product).filter(Product.product_id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="제품을 찾을 수 없습니다.")
    return catalog.product_detail(db, product)
