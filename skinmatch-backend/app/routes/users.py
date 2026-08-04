"""내 정보 · 프로필 수정 · 즐겨찾기.

즐겨찾기 경로는 클라이언트가 실제로 부르는 것에 맞췄다
(core/api_client.py).

  POST /api/products/{product_id}/favorite   토글
  GET  /api/users/me/favorites               목록 -> {"products": [...]}

예전 버전은 토글이 /api/users/me/favorites/{id} 였고 목록을 "favorites" 키로
줘서 양쪽이 어긋나 있었다. 예전 경로도 별칭으로 남겨 둔다(Swagger 로 손 테스트
하던 흐름을 깨지 않기 위해).
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from app import catalog
from app.auth import get_current_user
from app.database import get_db
from app.models import Favorite, Product, SkinProfile, User
from app.services.rag_service import profile_to_dict

router = APIRouter(prefix="/api", tags=["users"])


class ProfileUpdateRequest(BaseModel):
    gender: Optional[str] = None
    age_group: Optional[str] = None
    skin_type: Optional[str] = None
    concerns: list[str] = Field(default_factory=list)
    external_factors: list[str] = Field(default_factory=list)


def _latest_profile(db: Session, user_id: int) -> Optional[SkinProfile]:
    return (
        db.query(SkinProfile)
        .filter(SkinProfile.user_id == user_id)
        .order_by(SkinProfile.updated_at.desc())
        .first()
    )


@router.get("/users/me")
def get_me(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """내 정보 + 피부 프로필.

    프로필이 없어도 404 를 내지 않는다 - 가입 경로에 따라 프로필 행이 없는
    계정이 실제로 존재하고(라이브 DB 확인), 그때는 빈 프로필을 주는 편이
    화면이 계속 동작하는 데 유리하다.
    """
    profile = _latest_profile(db, user.user_id)
    return {
        "success": True,
        "user": {
            "user_id": user.user_id,
            "login_id": user.login_id,
            "nickname": user.nickname,
            "email": user.email,
        },
        "profile": profile_to_dict(profile),
        "has_profile": profile is not None,
    }


@router.put("/users/me/profile")
def update_profile(
    request: ProfileUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """프로필 수정. 프로필 행이 없으면 만든다."""
    profile = _latest_profile(db, user.user_id)
    if profile is None:
        profile = SkinProfile(user_id=user.user_id)
        db.add(profile)

    profile.gender = request.gender
    profile.age_group = request.age_group
    profile.skin_type = request.skin_type
    profile.concerns_json = request.concerns
    profile.external_factors_json = request.external_factors

    db.commit()
    db.refresh(profile)

    return {
        "success": True,
        "message": "프로필이 수정되었습니다.",
        "profile": profile_to_dict(profile),
    }


def _toggle(db: Session, user: User, product_id: str) -> dict:
    product = db.query(Product).filter(Product.product_id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="제품을 찾을 수 없습니다.")

    existing = (
        db.query(Favorite)
        .filter(Favorite.user_id == user.user_id, Favorite.product_id == product_id)
        .first()
    )
    if existing:
        db.delete(existing)
        db.commit()
        return {"success": True, "product_id": product_id, "is_favorited": False,
                "message": "즐겨찾기가 삭제되었습니다."}

    db.add(Favorite(user_id=user.user_id, product_id=product_id))
    db.commit()
    return {"success": True, "product_id": product_id, "is_favorited": True,
            "message": "즐겨찾기에 등록되었습니다."}


@router.post("/products/{product_id}/favorite")
def toggle_favorite(
    product_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """즐겨찾기 등록/해제 토글 (클라이언트가 쓰는 경로)."""
    return _toggle(db, user, product_id)


@router.post("/users/me/favorites/{product_id}", include_in_schema=False)
def toggle_favorite_alias(
    product_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """예전 경로 별칭. 동작은 위와 같다."""
    return _toggle(db, user, product_id)


@router.get("/users/me/favorites")
def get_favorites(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """즐겨찾기 목록.

    클라이언트는 data["products"] 를 읽는다. 없어진 제품을 참조하는 행이
    남아 있을 수 있으므로(favorites.product_id 는 NULL 허용) 걸러 낸다.
    """
    favorites = (
        db.query(Favorite)
        # 즐겨찾기마다 f.product 와 product.category 를 읽으므로 미리 조인한다
        # (안 하면 즐겨찾기 N개에 2N+1 쿼리가 나간다).
        .options(joinedload(Favorite.product).joinedload(Product.category))
        .filter(Favorite.user_id == user.user_id)
        .order_by(Favorite.created_at.desc())
        .all()
    )
    products = [catalog.product_summary(f.product) for f in favorites if f.product]
    return {"success": True, "count": len(products), "products": products}
