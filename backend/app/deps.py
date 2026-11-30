from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .db import get_session
from .errors import forbidden, unauthorized
from .models import User
from .security import ACCESS_COOKIE, decode_access_token

Session = Annotated[AsyncSession, Depends(get_session)]


@dataclass(frozen=True)
class TokenUser:
    id: int
    role: str


def current_token_user(request: Request) -> TokenUser:
    """Requires a valid access token. Cheap: no database hit."""
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise unauthorized()
    try:
        payload = decode_access_token(token)
    except jwt.ExpiredSignatureError:
        raise unauthorized("Access token expired", "TOKEN_EXPIRED") from None
    except jwt.PyJWTError:
        raise unauthorized() from None
    return TokenUser(id=int(payload["sub"]), role=payload.get("role", "customer"))


CurrentUser = Annotated[TokenUser, Depends(current_token_user)]


async def require_admin(user: CurrentUser, session: Session) -> User:
    """Admin check against the database, not just the token, so a demoted account loses access at once."""
    db_user = (await session.execute(select(User).where(User.id == user.id))).scalar_one_or_none()
    if db_user is None:
        raise unauthorized()
    if db_user.role != "admin":
        raise forbidden()
    return db_user


AdminUser = Annotated[User, Depends(require_admin)]
