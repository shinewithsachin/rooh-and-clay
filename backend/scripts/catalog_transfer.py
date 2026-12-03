"""
Moves the shop's catalogue from this computer to the live server, without any test orders or accounts.

  On your computer:  .venv\\Scripts\\python scripts\\catalog_transfer.py export catalog-export.zip
  On the server:     docker compose exec app python scripts/catalog_transfer.py import /tmp/catalog-export.zip
  Into a hosted DB:  set DATABASE_URL to it for this one command, then run the import from your computer

Carries: collections, products (prices, MRP, stock, photos), coupons and the Studio settings (invoice details,
customer care, payments and shipping, storefront). Never carries customers, orders, reviews or passwords.
Importing again updates what is there (matched by product slug and coupon code), so it is safe to repeat.
"""

import asyncio
import json
import re
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import SessionLocal, engine  # noqa: E402
from app.images import PRODUCTS_DIR, media_key  # noqa: E402
from app.inventory import record  # noqa: E402
from app.models import Category, Coupon, Media, Product, StockMovement, StoreSetting  # noqa: E402

FORMAT = 1
CATEGORY_FIELDS = ("slug", "name", "subtitle", "tagline", "description", "sort")
PRODUCT_FIELDS = (
    "slug", "name", "short", "description", "price_paise", "compare_at_paise", "stock", "material", "dimensions",
    "care", "art", "palette", "images", "badge", "customizable", "featured", "is_active",
)
COUPON_FIELDS = (
    "code", "description", "kind", "value", "min_order_paise", "max_discount_paise", "starts_at", "ends_at",
    "usage_limit", "per_customer_limit", "first_order_only", "is_public", "is_active",
)
UPLOADED = re.compile(r"/uploads/products/([0-9a-f]{32})\.webp")
# The only files an export may contain (anything else in a zip is ignored, so a bad zip can't write elsewhere).
PHOTO_MEMBER = re.compile(r"uploads/products/[0-9a-f]{32}(-sm)?\.webp")


def _plain(value):
    return value.isoformat() if isinstance(value, datetime) else value


async def export_catalog(out: Path) -> dict:
    async with SessionLocal() as session:
        categories = (await session.execute(select(Category).order_by(Category.sort))).scalars().all()
        slugs = {c.id: c.slug for c in categories}
        products = (await session.execute(select(Product).order_by(Product.id))).scalars().all()
        coupons = (await session.execute(select(Coupon).order_by(Coupon.id))).scalars().all()
        store = (await session.execute(select(StoreSetting))).scalars().all()

    data = {
        "format": FORMAT,
        "exportedAt": datetime.now(UTC).isoformat(),
        "categories": [{f: getattr(c, f) for f in CATEGORY_FIELDS} for c in categories],
        "products": [{**{f: getattr(p, f) for f in PRODUCT_FIELDS}, "category": slugs[p.category_id]} for p in products],
        "coupons": [{f: _plain(getattr(c, f)) for f in COUPON_FIELDS} for c in coupons],
        "settings": {s.key: s.value for s in store},
    }

    wanted, external = {}, []  # media key -> product name
    for p in products:
        for url in p.images:
            if m := UPLOADED.fullmatch(url):
                for name in (f"{m.group(1)}.webp", f"{m.group(1)}-sm.webp"):
                    wanted[media_key(PRODUCTS_DIR, name)] = p.name
            else:
                external.append(f"{p.name}: {url}")
    async with SessionLocal() as session:
        photos = dict((await session.execute(select(Media.key, Media.data).where(Media.key.in_(wanted)))).all())
    missing = [f"{product}: {key.rsplit('/', 1)[-1]}" for key, product in wanted.items() if key not in photos]

    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("catalog.json", json.dumps(data, ensure_ascii=False, indent=1))
        for key in sorted(photos):
            z.writestr(f"uploads/{key}", photos[key])
    return {"products": len(products), "coupons": len(coupons), "settings": sorted(data["settings"]),
            "photos": len(photos), "missing": missing, "external": external}


async def import_catalog(path: Path) -> dict:
    with zipfile.ZipFile(path) as z:
        data = json.loads(z.read("catalog.json"))
        if data.get("format") != FORMAT:
            raise SystemExit("This export was made by a different version of the shop. Export it again.")
        photos = {member.removeprefix("uploads/"): z.read(member) for member in z.namelist() if PHOTO_MEMBER.fullmatch(member)}

    now = datetime.now(UTC)
    async with SessionLocal() as session:
        copied = 0
        for key, blob in photos.items():  # names are random and never reused, so an existing one is the same photo
            result = await session.execute(insert(Media).values(key=key, data=blob).on_conflict_do_nothing(index_elements=[Media.key]))
            copied += result.rowcount or 0

        stmt = insert(Category).values(data["categories"])
        await session.execute(stmt.on_conflict_do_update(
            index_elements=[Category.slug], set_={f: stmt.excluded[f] for f in CATEGORY_FIELDS if f != "slug"},
        ))
        category_ids = dict((await session.execute(select(Category.slug, Category.id))).all())

        existing = {p.slug: p for p in (await session.execute(select(Product))).scalars()}
        added = updated = 0
        for row in data["products"]:
            fields = {f: row[f] for f in PRODUCT_FIELDS}
            product = existing.get(row["slug"])
            if product is None:
                product = Product(**fields, category_id=category_ids[row["category"]])
                session.add(product)
                added += 1
            else:
                for f, v in fields.items():
                    setattr(product, f, v)
                product.category_id = category_ids[row["category"]]
                updated += 1
        await session.flush()

        # Stock history starts here: every product without one gets an opening entry.
        has_history = set((await session.execute(select(StockMovement.product_id).distinct())).scalars())
        for product in (await session.execute(select(Product))).scalars():
            if product.id not in has_history and product.stock > 0:
                record(session, product_id=product.id, change=product.stock, stock_after=product.stock,
                       reason="initial", at=now, note="Opening stock at launch")

        for row in data["coupons"]:
            fields = {f: row[f] for f in COUPON_FIELDS}
            for f in ("starts_at", "ends_at"):
                fields[f] = datetime.fromisoformat(fields[f]) if fields[f] else None
            coupon = (
                await session.execute(select(Coupon).where(func.upper(Coupon.code) == row["code"].upper()))
            ).scalar_one_or_none()
            if coupon is None:
                session.add(Coupon(**fields, created_at=now))
            else:
                for f, v in fields.items():
                    setattr(coupon, f, v)

        for key, value in data["settings"].items():
            stmt = insert(StoreSetting).values(key=key, value=value)
            await session.execute(stmt.on_conflict_do_update(index_elements=[StoreSetting.key], set_={"value": stmt.excluded.value}))
        await session.commit()
    return {"added": added, "updated": updated, "coupons": len(data["coupons"]), "settings": sorted(data["settings"]), "photos": copied}


async def main(argv: list[str]) -> None:
    if len(argv) != 3 or argv[1] not in ("export", "import"):
        raise SystemExit("Usage: python scripts/catalog_transfer.py export|import <file.zip>")
    path = Path(argv[2])
    try:
        if argv[1] == "export":
            r = await export_catalog(path)
            print(f"Exported {r['products']} products, {r['coupons']} coupons, settings {r['settings']} and {r['photos']} photo files to {path}")
            for line in r["missing"]:
                print(f"  Missing photo file (re-upload it in the Studio): {line}")
            for line in r["external"]:
                print(f"  Photo linked from another website (it is not copied; make sure you own it): {line}")
        else:
            r = await import_catalog(path)
            print(f"Imported: {r['added']} new and {r['updated']} updated products, {r['coupons']} coupons, "
                  f"settings {r['settings']}, {r['photos']} new photo files.")
            print("Check stock levels in Studio → Products: they are what this computer had.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main(sys.argv))
