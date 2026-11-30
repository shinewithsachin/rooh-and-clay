from typing import Annotated, Literal

from fastapi import APIRouter, Path, Query, Response
from sqlalchemy import func, or_, select

from ..cache import catalog_cache
from ..candles import CANDLE_OPTIONS
from ..deps import Session
from ..errors import not_found
from ..models import Category, Product
from ..reviews import rating_map
from ..serializers import max_quantity, product_out
from ..store_settings import public_store_info

router = APIRouter(tags=["catalog"])

PUBLIC_CACHE = "public, max-age=30, stale-while-revalidate=300"

SORTS = {
    "featured": (Product.featured.desc(), Product.id.asc()),
    "newest": (Product.created_at.desc(), Product.id.desc()),
    "price-asc": (Product.price_paise.asc(), Product.id.asc()),
    "price-desc": (Product.price_paise.desc(), Product.id.asc()),
}


@router.get("/categories")
async def categories(response: Response, session: Session) -> dict:
    cached = catalog_cache.get("categories")
    if cached is None:
        count = (
            select(func.count(Product.id))
            .where(Product.category_id == Category.id, Product.is_active.is_(True))
            .scalar_subquery()
        )
        rows = (await session.execute(select(Category, count).order_by(Category.sort))).all()
        # Each collection shows its best photo (featured products first) once the shop has uploaded some.
        photos: dict[int, str] = {}
        for category_id, images in await session.execute(
            select(Product.category_id, Product.images)
            .where(Product.is_active.is_(True), func.jsonb_array_length(Product.images) > 0)
            .order_by(Product.featured.desc(), Product.id)
        ):
            photos.setdefault(category_id, images[0])
        cached = catalog_cache.set(
            "categories",
            {
                "categories": [
                    {
                        "slug": c.slug,
                        "name": c.name,
                        "subtitle": c.subtitle,
                        "tagline": c.tagline,
                        "description": c.description,
                        "productCount": n,
                        "imageUrl": photos.get(c.id),
                    }
                    for c, n in rows
                ]
            },
        )
    response.headers["Cache-Control"] = PUBLIC_CACHE
    return cached


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("/products")
async def products(
    response: Response,
    session: Session,
    category: Annotated[str | None, Query(max_length=40)] = None,
    q: Annotated[str | None, Query(max_length=60)] = None,
    sort: Literal["featured", "newest", "price-asc", "price-desc"] = "featured",
    featured: Literal["1"] | None = None,
    page: Annotated[int, Query(ge=1, le=100)] = 1,
    limit: Annotated[int, Query(ge=1, le=48)] = 24,
) -> dict:
    q = (q or "").strip() or None
    key = f"products:{category}:{q}:{sort}:{featured}:{page}:{limit}"
    cached = catalog_cache.get(key)
    if cached is None:
        conditions = [Product.is_active.is_(True)]
        if category:
            conditions.append(Category.slug == category)
        if featured:
            conditions.append(Product.featured.is_(True))
        if q:
            like = f"%{_escape_like(q)}%"
            conditions.append(
                or_(
                    Product.name.ilike(like, escape="\\"),
                    Product.short.ilike(like, escape="\\"),
                    Product.material.ilike(like, escape="\\"),
                )
            )
        base = select(Product).join(Product.category).where(*conditions)
        total = (await session.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
        rows = (
            await session.execute(base.order_by(*SORTS[sort]).limit(limit).offset((page - 1) * limit))
        ).scalars().all()
        ratings = await rating_map(session, [p.id for p in rows])
        cached = catalog_cache.set(
            key,
            {
                "products": [product_out(p, rating=ratings.get(p.id)) for p in rows],
                "page": page,
                "totalPages": max(1, -(-total // limit)),
                "total": total,
            },
        )
    response.headers["Cache-Control"] = PUBLIC_CACHE
    return cached


@router.get("/products/{slug}")
async def product_detail(slug: Annotated[str, Path(max_length=80)], response: Response, session: Session) -> dict:
    key = f"product:{slug}"
    cached = catalog_cache.get(key)
    if cached is None:
        product = (
            await session.execute(select(Product).where(Product.slug == slug, Product.is_active.is_(True)))
        ).scalar_one_or_none()
        if product is None:
            raise not_found("Product not found")
        related = (
            await session.execute(
                select(Product)
                .where(
                    Product.category_id == product.category_id,
                    Product.id != product.id,
                    Product.is_active.is_(True),
                )
                .order_by(Product.featured.desc(), Product.id)
                .limit(4)
            )
        ).scalars().all()
        ratings = await rating_map(session, [product.id, *(p.id for p in related)])
        cached = catalog_cache.set(
            key,
            {
                "product": product_out(product, rating=ratings.get(product.id)),
                "related": [product_out(p, rating=ratings.get(p.id)) for p in related],
            },
        )
    response.headers["Cache-Control"] = PUBLIC_CACHE
    return cached


@router.get("/store")
async def store_info(response: Response, session: Session) -> dict:
    """Business and customer-care details for the policy pages, order pages and footer."""
    cached = catalog_cache.get("store")
    if cached is None:
        cached = catalog_cache.set("store", {"store": await public_store_info(session)})
    response.headers["Cache-Control"] = PUBLIC_CACHE
    return cached


@router.get("/candle-options")
async def candle_options(response: Response) -> dict:
    response.headers["Cache-Control"] = "public, max-age=300"
    return CANDLE_OPTIONS


@router.get("/stock")
async def stock(
    ids: Annotated[str, Query(max_length=400, pattern=r"^\d{1,10}(,\d{1,10}){0,29}$")],
    response: Response,
    session: Session,
) -> dict:
    """
    Live availability and price for the products in a shopper's bag (up to 30 ids).
    Deliberately bypasses the catalogue cache: the bag must reflect real stock.
    """
    response.headers["Cache-Control"] = "no-store"
    wanted = sorted({int(x) for x in ids.split(",")})
    rows = (await session.execute(select(Product).where(Product.id.in_(wanted)))).scalars().all()
    return {
        "products": [
            {
                "id": p.id,
                "name": p.name,
                "available": p.is_active,
                "inStock": p.is_active and p.stock > 0,
                "maxQuantity": max_quantity(p),
                "pricePaise": p.price_paise,
                "compareAtPaise": p.compare_at_paise,
            }
            for p in rows
        ]
    }
