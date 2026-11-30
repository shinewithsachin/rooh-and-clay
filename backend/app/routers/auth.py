import hashlib
import secrets
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import case, func, select, update
from sqlalchemy.exc import IntegrityError

from ..config import settings
from ..deps import CurrentUser, Session
from ..errors import AppError, bad_request, conflict, rate_limited, unauthorized
from ..mailer import password_reset_email, send_email
from ..models import PasswordResetToken, RefreshToken, User
from ..ratelimit import FixedWindowLimiter, client_ip
from ..schemas import ForgotPasswordIn, LoginIn, RegisterIn, ResetPasswordIn
from ..security import (
    REFRESH_COOKIE,
    burn_password_check,
    clear_auth_cookies,
    hash_password,
    issue_refresh_token,
    now,
    revoke_refresh_family,
    rotate_refresh_token,
    set_auth_cookies,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])

# Counts only failed attempts per IP, so normal sign-ins are never throttled.
failed_auth = FixedWindowLimiter(settings.auth_rate_limit, 15 * 60)
# Reset emails: a few per IP and per address, so the form can't be used to flood an inbox.
reset_by_ip = FixedWindowLimiter(5, 15 * 60)
reset_by_email = FixedWindowLimiter(3, 60 * 60)
RESET_LINK_MINUTES = 30


def public_user(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role}


async def find_by_email(session, email: str) -> User | None:
    return (await session.execute(select(User).where(func.lower(User.email) == email))).scalar_one_or_none()


@router.post("/register", status_code=201)
async def register(body: RegisterIn, request: Request, response: Response, session: Session) -> dict:
    ip = client_ip(request)
    if failed_auth.blocked(ip):
        raise rate_limited()
    if await find_by_email(session, body.email):
        failed_auth.hit(ip)
        raise conflict("An account with this email already exists")

    user = User(name=body.name, email=body.email, password_hash=await hash_password(body.password), role="customer")
    session.add(user)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise conflict("An account with this email already exists") from None
    token = await issue_refresh_token(session, user.id)
    await session.commit()
    set_auth_cookies(response, user, token)
    return {"user": public_user(user)}


@router.post("/login")
async def login(body: LoginIn, request: Request, response: Response, session: Session) -> dict:
    ip = client_ip(request)
    if failed_auth.blocked(ip):
        raise rate_limited()
    invalid = unauthorized("Incorrect email or password", "INVALID_CREDENTIALS")

    user = await find_by_email(session, body.email)
    if user is None:
        await burn_password_check(body.password)
        failed_auth.hit(ip)
        raise invalid
    if user.locked_until and user.locked_until > now():
        raise unauthorized("Too many failed attempts. This account is locked for a few minutes.", "ACCOUNT_LOCKED")
    if not await verify_password(body.password, user.password_hash):
        failed_auth.hit(ip)
        # Atomic increment so parallel guesses cannot slip past the lockout.
        await session.execute(
            update(User)
            .where(User.id == user.id)
            .values(
                failed_logins=User.failed_logins + 1,
                locked_until=case(
                    (User.failed_logins + 1 >= settings.max_failed_logins,
                     func.now() + timedelta(minutes=settings.lock_minutes)),
                    else_=User.locked_until,
                ),
            )
        )
        await session.commit()
        raise invalid

    user.failed_logins = 0
    user.locked_until = None
    token = await issue_refresh_token(session, user.id)
    await session.commit()
    set_auth_cookies(response, user, token)
    return {"user": public_user(user)}


@router.post("/refresh", response_model=None)
async def refresh(request: Request, response: Response, session: Session) -> dict | JSONResponse:
    try:
        user_id, token = await rotate_refresh_token(session, request.cookies.get(REFRESH_COOKIE))
        user = await session.get(User, user_id)
        if user is None:
            raise unauthorized()
    except AppError as err:
        # Build the error response here: cookies set on `response` are dropped when an exception propagates.
        failed = JSONResponse({"error": {"code": err.code, "message": err.message}}, status_code=err.status)
        clear_auth_cookies(failed)
        return failed
    set_auth_cookies(response, user, token)
    return {"user": public_user(user)}


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response, session: Session) -> Response:
    await revoke_refresh_family(session, request.cookies.get(REFRESH_COOKIE))
    response.status_code = 204
    clear_auth_cookies(response)
    return response


@router.get("/me")
async def me(user: CurrentUser, session: Session) -> dict:
    db_user = await session.get(User, user.id)
    if db_user is None:
        raise unauthorized()
    return {"user": public_user(db_user)}


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@router.post("/forgot")
async def forgot_password(body: ForgotPasswordIn, request: Request, session: Session, background: BackgroundTasks) -> dict:
    """
    Emails a single-use reset link. The answer is the same whether or not the email has an
    account, so this form can't be used to find out who shops here.
    """
    if reset_by_ip.hit(client_ip(request)):
        raise rate_limited()
    done = {"ok": True, "message": "If an account uses this email, we've sent a link to reset the password. It works for 30 minutes."}
    if reset_by_email.hit(body.email):
        return done
    user = await find_by_email(session, body.email)
    if user is None:
        return done
    # Only the newest link works.
    await session.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now())
    )
    token = secrets.token_urlsafe(32)
    session.add(PasswordResetToken(
        user_id=user.id, token_hash=_token_hash(token), expires_at=now() + timedelta(minutes=RESET_LINK_MINUTES),
    ))
    await session.commit()
    link = f"{settings.site}/reset-password?token={token}"
    background.add_task(send_email, user.email, *password_reset_email(user.name, link))
    return done


@router.post("/reset")
async def reset_password(body: ResetPasswordIn, response: Response, session: Session) -> dict:
    """Sets a new password from a reset link, signs out every other device, and signs this one in."""
    row = (
        await session.execute(
            select(PasswordResetToken).where(PasswordResetToken.token_hash == _token_hash(body.token)).with_for_update()
        )
    ).scalar_one_or_none()
    if row is None or row.used_at is not None or row.expires_at < now():
        raise bad_request("This reset link has expired or was already used. Please ask for a new one.")
    user = await session.get(User, row.user_id)
    if user is None:
        raise bad_request("This reset link has expired or was already used. Please ask for a new one.")
    row.used_at = now()
    user.password_hash = await hash_password(body.password)
    user.failed_logins = 0
    user.locked_until = None
    # Whoever knew the old password is signed out everywhere.
    await session.execute(
        update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)).values(revoked_at=now())
    )
    token = await issue_refresh_token(session, user.id)
    await session.commit()
    set_auth_cookies(response, user, token)
    return {"user": public_user(user)}
