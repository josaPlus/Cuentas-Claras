from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import get_settings
from .db import get_session
from .models import User

COOKIE_NAME = "cc_session"
_ALG = "HS256"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


def create_token(user_id: int) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    payload = {"sub": str(user_id), "iat": now, "exp": now + timedelta(hours=s.jwt_hours)}
    return jwt.encode(payload, s.jwt_secret, algorithm=_ALG)


def set_session_cookie(response: Response, user_id: int) -> None:
    s = get_settings()
    response.set_cookie(
        COOKIE_NAME,
        create_token(user_id),
        max_age=s.jwt_hours * 3600,
        httponly=True,
        secure=s.secure_cookies,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")


async def current_user(
    request: Request, session: AsyncSession = Depends(get_session)
) -> User:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(401, "Inicia sesión para continuar.")
    try:
        payload = jwt.decode(token, get_settings().jwt_secret, algorithms=[_ALG])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "Tu sesión expiró. Vuelve a iniciar sesión.")
    user = await session.get(User, user_id)
    # Libera la conexión de inmediato (importante para los streams SSE de larga duración).
    await session.commit()
    if user is None:
        raise HTTPException(401, "Tu sesión expiró. Vuelve a iniciar sesión.")
    return user


async def seed_admin(session: AsyncSession) -> None:
    """Crea el usuario de caja desde variables de entorno si no existe."""
    s = get_settings()
    email = s.admin_email.strip().lower()
    exists = await session.scalar(select(User.id).where(User.email == email))
    if exists is None:
        session.add(User(email=email, password_hash=hash_password(s.admin_password), name=s.admin_name))
        await session.commit()
