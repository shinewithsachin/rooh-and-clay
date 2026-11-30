import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Response
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from .config import settings
from .errors import unauthorized
from .models import PasswordResetToken, RefreshToken, User

ACCESS_COOKIE = "rc_at"
REFRESH_COOKIE = "rc_rt"

# Argon2id. Hashing is CPU-heavy, so it always runs in the thread pool to keep the event loop free.
_hasher = PasswordHasher(time_cost=3, memory_cost=32 * 1024, parallelism=2)
_DUMMY_HASH = _hasher.hash("rooh-and-clay-dummy-password")


def now() -> datetime:
    return datetime.now(UTC)


async def hash_password(password: str) -> str:
    return await run_in_threadpool(_hasher.hash, password)


async def verify_password(password: str, stored: str) -> bool:
    def check() -> bool:
        try:
            return _hasher.verify(stored, password)
        except (VerificationError, InvalidHashError):
            return False

    return await run_in_threadpool(check)


async def burn_password_check(password: str) -> None:
    """Spend the same time as a real check so unknown emails are indistinguishable from wrong passwords."""
    await verify_password(password, _DUMMY_HASH)


def sign_access_token(user: User) -> str:
    issued = now()
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "iss": settings.jwt_issuer,
        "iat": issued,
        "exp": issued + timedelta(seconds=settings.access_ttl_seconds),
    }
    return jwt.encode(payload, settings.jwt_access_secret, algorithm="HS256")


def decode_access_token(token: str) -> dict:
    return jwt.decode(
        token,
        settings.jwt_access_secret,
        algorithms=["HS256"],
        issuer=settings.jwt_issuer,
        options={"require": ["exp", "sub", "iss"]},
    )


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


async def issue_refresh_token(session: AsyncSession, user_id: int, family: str | None = None) -> str:
    token = secrets.token_urlsafe(32)
    session.add(
        RefreshToken(
            user_id=user_id,
            token_hash=_sha256(token),
            family=family or str(uuid.uuid4()),
            expires_at=now() + timedelta(days=settings.refresh_ttl_days),
        )
    )
    return token


async def rotate_refresh_token(session: AsyncSession, token: str | None) -> tuple[int, str]:
    """
    Swaps a refresh token for a new one in the same session family. Presenting a token
    that was already rotated means it leaked, so the whole family is revoked.
    Revocations are committed before raising, so they are never rolled back.
    """
    if not token:
        raise unauthorized()
    expired = unauthorized("Session expired, please sign in again", "SESSION_EXPIRED")

    row = (
        await session.execute(select(RefreshToken).where(RefreshToken.token_hash == _sha256(token)).with_for_update())
    ).scalar_one_or_none()
    if row is None:
        raise expired
    if row.revoked_at is not None:
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.family == row.family, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now())
        )
        await session.commit()
        raise expired
    row.revoked_at = now()
    if row.expires_at < now():
        await session.commit()
        raise expired

    new_token = await issue_refresh_token(session, row.user_id, row.family)
    await session.commit()
    return row.user_id, new_token


async def revoke_refresh_family(session: AsyncSession, token: str | None) -> None:
    if not token:
        return
    family = (
        await session.execute(select(RefreshToken.family).where(RefreshToken.token_hash == _sha256(token)))
    ).scalar_one_or_none()
    if family:
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.family == family, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now())
        )
        await session.commit()


async def purge_expired_sessions(session: AsyncSession) -> int:
    """
    Deletes refresh tokens that expired over a day ago. Every sign-in and refresh adds a row,
    so without this the table only ever grows. Revoked-but-unexpired rows are kept on purpose:
    they are how a replayed (stolen) token is recognised.
    """
    result = await session.execute(delete(RefreshToken).where(RefreshToken.expires_at < now() - timedelta(days=1)))
    await session.execute(delete(PasswordResetToken).where(PasswordResetToken.expires_at < now() - timedelta(days=1)))
    await session.commit()
    return result.rowcount or 0


def set_auth_cookies(response: Response, user: User, refresh_token: str) -> None:
    common = {"httponly": True, "secure": settings.is_prod, "samesite": "strict"}
    response.set_cookie(
        ACCESS_COOKIE, sign_access_token(user), max_age=settings.access_ttl_seconds, path="/api", **common
    )
    response.set_cookie(
        REFRESH_COOKIE, refresh_token, max_age=settings.refresh_ttl_days * 86400, path="/api/auth", **common
    )


def clear_auth_cookies(response: Response) -> None:
    common = {"httponly": True, "secure": settings.is_prod, "samesite": "strict"}
    response.delete_cookie(ACCESS_COOKIE, path="/api", **common)
    response.delete_cookie(REFRESH_COOKIE, path="/api/auth", **common)
