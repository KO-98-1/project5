"""비밀번호 검증 + JWT 발급.

passlib 을 걷어내고 bcrypt 를 직접 쓴다. 이유는 두 가지다.

  1. 라이브 DB(users.password_hash)의 해시는 bcrypt `$2b$12$` 로 만들어져 있고,
     기존 glue/auth.py 도 bcrypt.checkpw 로 검증하고 있었다. 같은 경로를 쓰면
     해시 호환 문제가 생길 여지가 없다.
  2. passlib 1.7.4 는 bcrypt 4.1+ 의 버전 확인 방식이 달라져 import 할 때마다
     "trapped error reading bcrypt version" 경고를 뱉는다. 의존성을 하나 줄이면
     그 문제도 같이 없어진다.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
from fastapi import Depends, Header, HTTPException, status
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import User

# bcrypt 는 72바이트까지만 본다. 그보다 긴 입력은 잘라서 통과시키지 않고 거절한다
# (앞 72바이트만 맞아도 로그인되는 상황을 만들지 않기 위해).
MAX_PASSWORD_BYTES = 72

# 아이디가 없을 때도 해시 비교를 한 번 돌린다. 존재하는 아이디와 없는 아이디의
# 응답 시간이 달라져 계정 존재 여부가 새는 것을 막는다.
_DUMMY_HASH = bcrypt.hashpw(b"never-matches", bcrypt.gensalt(rounds=12))

FAIL_MESSAGE = "아이디 또는 비밀번호가 올바르지 않습니다."


def hash_password(password: str) -> str:
    raw = (password or "").encode("utf-8")
    if len(raw) > MAX_PASSWORD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"비밀번호가 너무 깁니다 (최대 {MAX_PASSWORD_BYTES}바이트).",
        )
    return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, password_hash: str | bytes | None) -> bool:
    if not password or not password_hash:
        return False
    raw = password.encode("utf-8")
    if len(raw) > MAX_PASSWORD_BYTES:
        return False
    if isinstance(password_hash, str):
        password_hash = password_hash.encode("utf-8")
    try:
        return bcrypt.checkpw(raw, password_hash)
    except (ValueError, TypeError):
        # DB에 bcrypt 형식이 아닌 값이 들어있는 경우 - 실패로 본다.
        return False


def authenticate(db: Session, login_id: str, password: str) -> Optional[User]:
    """login_id 또는 email 로 찾는다.

    email 도 보는 이유: 클라이언트 로그인 화면(screens/login_dialog.py)의
    입력칸 라벨이 "이메일" 이라서 사용자가 이메일을 넣어 보내온다.
    """
    login_id = (login_id or "").strip()
    if not login_id or not password:
        return None

    user = (
        db.query(User)
        .filter((User.login_id == login_id) | (User.email == login_id))
        .first()
    )
    stored = user.password_hash if user else _DUMMY_HASH
    ok = verify_password(password, stored)
    return user if (user and ok) else None


def create_access_token(user_id: int, expires_delta: Optional[timedelta] = None) -> str:
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.jwt_expire_minutes)
    )
    # sub 는 문자열이어야 한다 (RFC 7519, 최신 python-jose 도 문자열을 기대한다).
    payload = {"sub": str(user_id), "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> Optional[int]:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        sub = payload.get("sub")
        return int(sub) if sub is not None else None
    except (JWTError, TypeError, ValueError):
        return None


def get_current_user(
    authorization: str = Header(None),
    db: Session = Depends(get_db),
) -> User:
    """Authorization: Bearer <token> 를 검증하고 User 를 돌려준다.

    클라이언트(core/api_client.py)는 인증 실패 시 mock 데이터로 폴백하므로,
    여기서 401 을 내는 것이 조용히 빈 결과를 주는 것보다 낫다.
    """
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="인증 토큰이 필요합니다."
        )

    token = authorization.removeprefix("Bearer ").strip()
    user_id = decode_access_token(token)
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="유효하지 않은 토큰입니다."
        )

    user = db.query(User).filter(User.user_id == user_id).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="사용자를 찾을 수 없습니다."
        )
    return user
