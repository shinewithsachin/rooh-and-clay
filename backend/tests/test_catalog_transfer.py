"""Moving the catalogue to the live server: what goes in the export, and that importing is safe to repeat."""

import json
import zipfile

from sqlalchemy import delete, func, select

from app.db import SessionLocal
from app.models import Media, Product, StoreSetting
from scripts.catalog_transfer import export_catalog, import_catalog
from test_api import _admin, _png


async def test_export_has_the_catalogue_and_no_private_data(client, tmp_path):
    a = await _admin(client)
    await a.req("PUT", "/admin/settings/support", {"whatsapp": "9876543210", "grievanceOfficer": "Sachin Kumar", "reportWithinDays": 2})
    out = tmp_path / "catalog.zip"
    summary = await export_catalog(out)
    assert summary["products"] >= 18 and "support" in summary["settings"]

    with zipfile.ZipFile(out) as z:
        data = json.loads(z.read("catalog.json"))
        text = z.read("catalog.json").decode()
    assert {"categories", "products", "coupons", "settings"} <= set(data)
    tray = next(p for p in data["products"] if p["slug"] == "chandrama-terrazzo-tray")
    assert tray["category"] == "shila" and "id" not in tray
    # Customers, orders, reviews and passwords never leave this computer.
    assert "password" not in text and "@example.com" not in text and "RC-" not in text


async def test_import_updates_by_slug_and_is_safe_to_repeat(client, tmp_path):
    out = tmp_path / "catalog.zip"
    await export_catalog(out)
    with zipfile.ZipFile(out) as z:
        data = json.loads(z.read("catalog.json"))
    tray = next(p for p in data["products"] if p["slug"] == "chandrama-terrazzo-tray")
    tray["price_paise"], tray["compare_at_paise"] = 123400, 150000
    data["products"].append({**tray, "slug": "launch-only-tray", "name": "Launch Tray", "images": []})
    data["settings"]["storefront"] = {"announcement": "Now open"}
    edited = tmp_path / "edited.zip"
    with zipfile.ZipFile(edited, "w") as z:
        z.writestr("catalog.json", json.dumps(data))
        z.writestr("../../evil.txt", "should never be written")  # not a photo path: ignored

    async with SessionLocal() as session:
        before = (await session.execute(select(func.count(Product.id)))).scalar_one()
    for _ in range(2):
        result = await import_catalog(edited)
    assert result["added"] == 0 and result["updated"] == before + 1  # second run only updates

    async with SessionLocal() as session:
        assert (await session.execute(select(func.count(Product.id)))).scalar_one() == before + 1
        price = (await session.execute(select(Product.price_paise).where(Product.slug == "chandrama-terrazzo-tray"))).scalar_one()
        front = (await session.execute(select(StoreSetting.value).where(StoreSetting.key == "storefront"))).scalar_one()
    assert price == 123400 and front == {"announcement": "Now open"}
    assert not (tmp_path.parent.parent / "evil.txt").exists()
    public = (await client().req("GET", "/products/launch-only-tray")).json()["product"]
    assert public["name"] == "Launch Tray" and public["discountPercent"] == 17


async def test_photos_travel_with_the_catalogue(client, tmp_path):
    a = await _admin(client)
    url = (await a.http.post("/api/admin/uploads", files={"file": ("vase.png", _png(), "image/png")})).json()["url"]
    name = url.rsplit("/", 1)[-1]
    keys = [f"products/{name}", f"products/{name.replace('.webp', '-sm.webp')}"]
    async with SessionLocal() as session:
        tray = (await session.execute(select(Product).where(Product.slug == "chandrama-terrazzo-tray"))).scalar_one()
        original = list(tray.images)
        tray.images = [url, *original]
        await session.commit()
    try:
        out = tmp_path / "with-photo.zip"
        summary = await export_catalog(out)
        assert not summary["missing"]
        with zipfile.ZipFile(out) as z:
            assert {f"uploads/{k}" for k in keys} <= set(z.namelist())

        # A fresh database (the live server) has none of the photos until the import.
        async with SessionLocal() as session:
            await session.execute(delete(Media).where(Media.key.in_(keys)))
            await session.commit()
        assert (await client().http.get(url)).status_code == 404
        assert (await import_catalog(out))["photos"] == 2
        assert (await client().http.get(url)).status_code == 200
        assert (await import_catalog(out))["photos"] == 0  # already there: safe to repeat
    finally:
        async with SessionLocal() as session:
            tray = (await session.execute(select(Product).where(Product.slug == "chandrama-terrazzo-tray"))).scalar_one()
            tray.images = original
            await session.commit()
