"""회원가입 · 로그인 · 로그아웃.

요청 모양은 클라이언트 화면이 실제로 보내는 것에 맞췄다
(screens/login_dialog.py 의 _do_signup / _do_login).

  회원가입 payload: login_id, password, email, gender, age_group,
                    skin_type, concerns[], external_factors[]
                    -> nickname 은 보내지 않는다. 그래서 필수가 아니다.
  로그인 payload:   login_id(= 화면의 "이메일" 칸), password
                    -> login_id 로도 email 로도 찾는다 (app/auth.authenticate).

예전 버전은 nickname·skin_type 을 필수로 받아서 화면에서 보낸 회원가입이
422 로 떨어졌다.

가입·프로필 저장이 실제로 DB에 쓰인다는 점이 예전 glue/ 방식과 다르다.
클라이언트가 공유 DB에 직접 붙던 시절에는 서로 덮어쓸 위험 때문에 쓰기를
막고 로컬 세션으로만 처리했는데, 지금은 서버 한 곳만 쓰므로 그럴 이유가 없다.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth import FAIL_MESSAGE, authenticate, create_access_token, hash_password
from app.database import get_db
from app.models import SkinProfile, User
from app.services.rag_service import profile_to_dict

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    login_id: str
    password: str
    email: Optional[str] = None
    nickname: Optional[str] = None
    gender: Optional[str] = None
    age_group: Optional[str] = None
    skin_type: Optional[str] = None
    concerns: list[str] = Field(default_factory=list)
    external_factors: list[str] = Field(default_factory=list)


class LoginRequest(BaseModel):
    login_id: str
    password: str


@router.post("/register")
def register(request: RegisterRequest, db: Session = Depends(get_db)):
    login_id = request.login_id.strip()
    if not login_id or not request.password:
        raise HTTPException(status_code=400, detail="아이디와 비밀번호를 모두 입력하세요.")

    email = (request.email or "").strip() or None

    if db.query(User).filter(User.login_id == login_id).first():
        raise HTTPException(status_code=400, detail="이미 존재하는 아이디입니다.")
    # 로그인 시 login_id 와 email 을 같이 보므로, 이미 쓰인 이메일을 또 받으면
    # 어느 계정으로 로그인되는지가 불확실해진다. 그래서 여기서 막는다.
    if email and db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="이미 등록된 이메일입니다.")

    user = User(
        login_id=login_id,
        password_hash=hash_password(request.password),
        nickname=request.nickname or login_id,
        email=email,
    )
    db.add(user)
    db.flush()   # user_id 를 받아 프로필과 같은 트랜잭션에 넣는다

    profile = SkinProfile(
        user_id=user.user_id,
        gender=request.gender,
        age_group=request.age_group,
        skin_type=request.skin_type,
        concerns_json=request.concerns,
        external_factors_json=request.external_factors,
    )
    db.add(profile)
    db.commit()
    db.refresh(user)
    db.refresh(profile)

    return {
        "success": True,
        "message": "회원가입 성공",
        "access_token": create_access_token(user.user_id),
        "token_type": "bearer",
        "user_id": user.user_id,
        "login_id": user.login_id,
        "nickname": user.nickname,
        "email": user.email,
        "profile": profile_to_dict(profile),
    }


@router.post("/login")
def login(request: LoginRequest, db: Session = Depends(get_db)):
    user = authenticate(db, request.login_id, request.password)
    if user is None:
        # 아이디가 없는 경우와 비밀번호가 틀린 경우를 구분해서 알려주지 않는다.
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=FAIL_MESSAGE)

    profile = (
        db.query(SkinProfile)
        .filter(SkinProfile.user_id == user.user_id)
        .order_by(SkinProfile.updated_at.desc())
        .first()
    )

    return {
        "success": True,
        "access_token": create_access_token(user.user_id),
        "token_type": "bearer",
        "user_id": user.user_id,
        "login_id": user.login_id,
        "nickname": user.nickname,
        "email": user.email,
        # 클라이언트가 로그인 직후 프로필을 한 번 더 요청하지 않아도 되게 같이 준다.
        "profile": profile_to_dict(profile),
    }


@router.post("/logout")
def logout():
    """서버에 세션이 없다(무상태 JWT). 클라이언트가 토큰을 버리면 끝이다."""
    return {"success": True, "message": "로그아웃 되었습니다."}
