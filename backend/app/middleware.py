"""Pure ASGI middleware (no per-request task overhead, unlike BaseHTTPMiddleware)."""

import json

from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .config import settings
from .ratelimit import FixedWindowLimiter

CSP = "; ".join(
    [
        "default-src 'self'",
        "base-uri 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
        "font-src 'self' https://fonts.gstatic.com",
        "img-src 'self' data: https:",
        "connect-src 'self'",
        "frame-ancestors 'none'",
        "form-action 'self'",
        "object-src 'none'",
    ]
    + (["upgrade-insecure-requests"] if settings.is_prod else [])
)

SECURITY_HEADERS: list[tuple[bytes, bytes]] = [
    (b"content-security-policy", CSP.encode()),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"cross-origin-resource-policy", b"same-origin"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
]
if settings.is_prod:
    SECURITY_HEADERS.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains; preload"))

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


async def _reject(send: Send, status: int, code: str, message: str) -> None:
    body = json.dumps({"error": {"code": code, "message": message}}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
        }
    )
    await send({"type": "http.response.body", "body": body})


class SecurityMiddleware:
    """
    Adds security headers to every response and guards the API:
    - per-IP request budget for /api
    - CSRF defence in depth on top of SameSite=Strict cookies: state-changing API calls
      must send a custom header (which cross-site forms cannot) and a trusted Origin.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.api_limiter = FixedWindowLimiter(settings.rate_limit_per_minute, 60)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path: str = scope["path"]
        limit: int | None = None

        if path.startswith("/api/"):
            client = scope.get("client")
            ip = client[0] if client else "unknown"
            if self.api_limiter.hit(ip):
                await _reject(send, 429, "RATE_LIMITED", "Too many requests, please slow down and try again shortly")
                return
            if scope["method"] not in SAFE_METHODS:
                headers = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
                origin = headers.get("origin")
                if headers.get("x-requested-with") != "rooh-and-clay" or (
                    origin and origin not in settings.allowed_origins
                ):
                    await _reject(send, 403, "FORBIDDEN", "Request blocked")
                    return
                # Cap request bodies before anything parses them (uploads get a larger budget).
                limit = UPLOAD_BODY_LIMIT if path in UPLOAD_PATHS else JSON_BODY_LIMIT
                declared = headers.get("content-length")
                if declared and declared.isdigit() and int(declared) > limit:
                    await _reject(send, 413, "PAYLOAD_TOO_LARGE", "Request too large")
                    return

        started = False

        async def send_secure(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                message["headers"] = list(message.get("headers", [])) + SECURITY_HEADERS
            await send(message)

        if limit is None:
            await self.app(scope, receive, send_secure)
            return

        # Also enforce the cap on streamed (chunked) bodies that declare no length.
        received = 0

        async def receive_capped() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _BodyTooLarge()
            return message

        try:
            await self.app(scope, receive_capped, send_secure)
        except _BodyTooLarge:
            if not started:
                await _reject(send, 413, "PAYLOAD_TOO_LARGE", "Request too large")


class _BodyTooLarge(HTTPException):
    """An HTTPException so FastAPI's body parsing re-raises it as-is (413) instead of masking it as 400."""

    def __init__(self) -> None:
        super().__init__(413, "Request too large")


JSON_BODY_LIMIT = settings.max_json_kb * 1024
UPLOAD_PATHS = {"/api/admin/uploads", "/api/reviews/photos"}
UPLOAD_BODY_LIMIT = settings.max_upload_mb * 1024 * 1024 + 64 * 1024  # file plus multipart overhead
