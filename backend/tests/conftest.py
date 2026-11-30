import os
from pathlib import Path


def _read_env(path: Path) -> dict[str, str]:
    values = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip()
    return values


# Point the app at the throwaway test database before anything imports app.config.
_env = _read_env(Path(__file__).resolve().parent.parent / ".env")
_test_url = os.environ.get("TEST_DATABASE_URL") or _env.get("TEST_DATABASE_URL")
if not _test_url:
    raise RuntimeError("Set TEST_DATABASE_URL (see .env.example) to run the tests")
os.environ["DATABASE_URL"] = _test_url
os.environ["ORDER_RATE_LIMIT"] = "1000"
# Every test client shares one fake IP, so the per-IP API budget would trip as the suite grows.
os.environ["RATE_LIMIT_PER_MINUTE"] = "100000"
os.environ["ADMIN_EMAIL"] = "admin@example.com"
os.environ["ADMIN_PASSWORD"] = "AdminPass123"
os.environ["FRONTEND_DIST"] = str(Path(__file__).parent / "no-frontend")
import tempfile  # noqa: E402

os.environ["UPLOAD_DIR"] = tempfile.mkdtemp(prefix="rooh-uploads-")
# Emails are saved here instead of being sent (no SMTP_HOST in tests).
os.environ["OUTBOX_DIR"] = tempfile.mkdtemp(prefix="rooh-outbox-")
os.environ["SMTP_HOST"] = ""
os.environ["SITE_URL"] = "https://shop.example"

import httpx  # noqa: E402
import pytest  # noqa: E402

from app.db import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402
from app.seed import seed  # noqa: E402

ADMIN_PASSWORD = "AdminPass123"


@pytest.fixture(scope="session", autouse=True)
async def database():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    await seed()
    yield
    await engine.dispose()


class Client:
    """Behaves like the storefront: cookie jar plus the CSRF header on every request."""

    def __init__(self) -> None:
        self.http = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
            headers={"x-requested-with": "rooh-and-clay"},
        )

    async def req(self, method: str, url: str, json=None, headers=None) -> httpx.Response:
        return await self.http.request(method, "/api" + url, json=json, headers=headers)


@pytest.fixture
def client():
    return Client
