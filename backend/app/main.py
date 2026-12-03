import asyncio
import logging
import os
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response

from .config import settings
from .db import SessionLocal, engine
from .errors import AppError
from .middleware import SecurityMiddleware
from .images import KINDS, MEDIA_NAME, media_key
from .models import Media
from .pincodes import directory_size
from .reviews import purge_unused_review_photos
from .routers import admin, auth, catalog, coupons, orders, pincodes, reviews, uploads
from .seo import robots_txt, sitemap_xml, with_site_url
from .security import purge_expired_sessions
from starlette.concurrency import run_in_threadpool

log = logging.getLogger("rooh_and_clay")


async def _housekeeping_forever(every_seconds: int = 6 * 3600) -> None:
    """Every few hours: delete expired sign-in sessions and review photos no review uses."""
    while True:
        try:
            async with SessionLocal() as session:
                sessions = await purge_expired_sessions(session)
                photos = await purge_unused_review_photos(session)
            if sessions or photos:
                log.info("Removed %s expired sign-in sessions and %s unused review photos", sessions, photos)
        except Exception:  # never let housekeeping take the server down
            log.warning("Housekeeping failed; will retry later", exc_info=True)
        await asyncio.sleep(every_seconds)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Load the PIN directory (~0.4 s) at startup, so no shopper's first lookup waits for it.
    await run_in_threadpool(directory_size)
    housekeeping = asyncio.create_task(_housekeeping_forever())
    yield
    housekeeping.cancel()
    await engine.dispose()


class ImmutableStaticFiles(StaticFiles):
    """Vite fingerprints asset filenames, so they can be cached for a year."""

    def file_response(self, *args, **kwargs) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response

def _error(status: int, code: str, message: str, **extra) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message, **extra}}, status_code=status)

def create_app() -> FastAPI:
    app = FastAPI(
        title="Rooh & Clay API",
        lifespan=lifespan,
        docs_url="/api/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if settings.docs_enabled else None,
    )

    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError) -> JSONResponse:
        return _error(exc.status, exc.code, exc.message, **({"fields": exc.fields} if exc.fields else {}))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = []
        for e in exc.errors():
            loc = [str(p) for p in e["loc"][1:]] if e["loc"] and e["loc"][0] in ("body", "query", "path") else []
            msg = str(e["msg"]).removeprefix("Value error, ")
            # Checks that span several fields name the field themselves: "fieldName: message".
            if not loc and (named := re.fullmatch(r"([a-zA-Z]+): (.+)", msg)):
                loc, msg = [named.group(1)], named.group(2)
            if e["type"] == "string_pattern_mismatch" and loc and loc[-1] in ("phone", "pincode"):
                msg = "Enter a valid 10-digit mobile number" if loc[-1] == "phone" else "Enter a valid 6-digit PIN code"
            fields.append({"path": ".".join(loc), "message": msg})
        return _error(400, "VALIDATION_FAILED", fields[0]["message"] if fields else "Invalid input", fields=fields)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED", 413: "PAYLOAD_TOO_LARGE"}.get(exc.status_code, "HTTP_ERROR")
        return _error(exc.status_code, code, "Route not found" if exc.status_code == 404 else str(exc.detail))

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
        return _error(500, "INTERNAL", "Something went wrong. Please try again.")

    @app.get("/api/health", tags=["ops"])
    async def health() -> JSONResponse:
        async with SessionLocal() as session:
            await session.execute(text("SELECT 1"))

        return JSONResponse({"ok": True, "pid": os.getpid()}, headers={"Cache-Control": "no-store"})

    for router in (
        auth.router, catalog.router, reviews.router, coupons.router, orders.router, admin.router,
        reviews.admin_router, coupons.admin_router, uploads.router, pincodes.router,
    ):
        app.include_router(router, prefix="/api")

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    async def api_not_found(rest: str) -> JSONResponse:
        return _error(404, "NOT_FOUND", "Route not found")

    # Uploaded photos live in the database. Their names are random and never reused, so browsers
    # and the CDN in front of the API (Vercel, via CDN-Cache-Control) can keep them for a year.
    @app.get("/uploads/{kind}/{filename}", include_in_schema=False)
    async def uploaded_photo(kind: str, filename: str) -> Response:
        if kind not in KINDS or not MEDIA_NAME.fullmatch(filename):
            return Response(status_code=404, headers={"Cache-Control": "no-store"})
        async with SessionLocal() as session:
            media = await session.get(Media, media_key(kind, filename))
        if media is None:
            return Response(status_code=404, headers={"Cache-Control": "no-store"})
        forever = "public, max-age=31536000, immutable"
        return Response(
            media.data, media_type=media.content_type, headers={"Cache-Control": forever, "CDN-Cache-Control": forever}
        )

    @app.get("/robots.txt", include_in_schema=False)
    async def robots() -> Response:
        return Response(robots_txt(), media_type="text/plain", headers={"Cache-Control": "public, max-age=3600"})

    @app.get("/sitemap.xml", include_in_schema=False)
    async def sitemap() -> Response:
        async with SessionLocal() as session:
            body = await sitemap_xml(session)
        return Response(body, media_type="application/xml", headers={"Cache-Control": "public, max-age=3600"})

    # In production the API also serves the built storefront from the same origin.
    dist = settings.frontend_dist
    index = dist / "index.html"
    if index.exists():
        if (dist / "assets").is_dir():
            app.mount("/assets", ImmutableStaticFiles(directory=dist / "assets"), name="assets")
        # Link previews (WhatsApp, Facebook) need absolute image URLs, so the site address is filled in here.
        # Re-read whenever the file changes, so a new frontend build is served without a restart.
        page = {"mtime": 0.0, "html": ""}

        def index_html() -> str:
            mtime = index.stat().st_mtime
            if mtime != page["mtime"]:
                page["html"], page["mtime"] = with_site_url(index.read_text(encoding="utf-8")), mtime
            return page["html"]

        @app.get("/{path:path}", include_in_schema=False, response_model=None)
        async def spa(path: str) -> FileResponse | HTMLResponse:
            candidate = (dist / path).resolve()
            if path and path != "index.html" and candidate.is_file() and candidate.is_relative_to(dist.resolve()):
                return FileResponse(candidate, headers={"Cache-Control": "public, max-age=3600"})
            return HTMLResponse(index_html(), headers={"Cache-Control": "no-cache"})

    # Order matters: security runs first (outermost), then compression.
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    app.add_middleware(SecurityMiddleware)
    return app

app = create_app()
