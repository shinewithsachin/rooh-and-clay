from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Response, UploadFile
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from ..cache import catalog_cache
from ..deps import AdminUser, CurrentUser, Session, require_admin
from ..errors import AppError, conflict, field_error, not_found, rate_limited
from ..images import REVIEWS_DIR, process_upload, read_upload, store_image
from ..models import Order, OrderItem, Product, Review, User
from ..ratelimit import FixedWindowLimiter
from ..reviews import delivered_order_for, has_delivered_order, review_out, review_photos_exist
from ..schemas import ReviewIn, ReviewModerationIn
from .catalog import PUBLIC_CACHE

router = APIRouter(tags=["reviews"])
admin_router = APIRouter(prefix="/admin/reviews", tags=["admin"], dependencies=[Depends(require_admin)])

PAGE_SIZE = 8
Slug = Annotated[str, Path(max_length=80)]

# Per customer, not per IP: a family sharing one connection can all review.
photo_limiter = FixedWindowLimiter(20, 600)
write_limiter = FixedWindowLimiter(20, 600)

SORTS = {
    "recent": (Review.created_at.desc(), Review.id.desc()),
    "highest": (Review.rating.desc(), Review.created_at.desc(), Review.id.desc()),
    "lowest": (Review.rating.asc(), Review.created_at.desc(), Review.id.desc()),
    "photos": (Review.created_at.desc(), Review.id.desc()),
}
HAS_PHOTOS = func.jsonb_array_length(Review.images) > 0


def per_customer(limiter: FixedWindowLimiter) -> Callable[[CurrentUser], None]:
    def dependency(user: CurrentUser) -> None:
        if limiter.hit(f"user:{user.id}"):
            raise rate_limited()

    return dependency


def not_eligible() -> AppError:
    return AppError(403, "NOT_ELIGIBLE", "You can review a piece once your order with it has been delivered.")


async def _active_product(session, slug: str) -> Product:
    product = (
        await session.execute(select(Product).where(Product.slug == slug, Product.is_active.is_(True)))
    ).scalar_one_or_none()
    if product is None:
        raise not_found("Product not found")
    return product


def _product_brief(p: Product) -> dict:
    return {
        "id": p.id, "slug": p.slug, "name": p.name, "art": p.art, "palette": p.palette,
        "imageUrl": p.images[0] if p.images else None,
    }


async def _user_name(session, user_id: int) -> str:
    return (await session.execute(select(User.name).where(User.id == user_id))).scalar_one()


# ---------- public ----------

@router.get("/products/{slug}/reviews")
async def product_reviews(
    slug: Slug,
    response: Response,
    session: Session,
    sort: Literal["recent", "highest", "lowest", "photos"] = "recent",
    page: Annotated[int, Query(ge=1, le=200)] = 1,
) -> dict:
    key = f"reviews:{slug}:{sort}:{page}"
    cached = catalog_cache.get(key)
    if cached is None:
        product = await _active_product(session, slug)
        published = (Review.product_id == product.id, Review.status == "published")
        counts = dict(
            (await session.execute(select(Review.rating, func.count()).where(*published).group_by(Review.rating))).all()
        )
        with_photos = (await session.execute(select(func.count()).where(*published, HAS_PHOTOS))).scalar_one()
        total = sum(counts.values())
        query = select(Review, User.name).join(User, User.id == Review.user_id).where(*published)
        if sort == "photos":
            query = query.where(HAS_PHOTOS)
        rows = (
            await session.execute(query.order_by(*SORTS[sort]).limit(PAGE_SIZE + 1).offset((page - 1) * PAGE_SIZE))
        ).all()
        cached = catalog_cache.set(
            key,
            {
                "summary": {
                    "average": round(sum(star * n for star, n in counts.items()) / total, 1) if total else None,
                    "count": total,
                    "withPhotos": with_photos,
                    "distribution": {str(star): counts.get(star, 0) for star in range(5, 0, -1)},
                },
                "reviews": [review_out(r, name) for r, name in rows[:PAGE_SIZE]],
                "page": page,
                "hasMore": len(rows) > PAGE_SIZE,
            },
        )
    # Browsers re-check every time (the server answers from memory), so a new review shows at once.
    response.headers["Cache-Control"] = "no-cache" if page == 1 else PUBLIC_CACHE
    return cached


@router.get("/reviews/highlights")
async def review_highlights(response: Response, session: Session) -> dict:
    """Recent 4 and 5 star reviews with words, for the home page."""
    cached = catalog_cache.get("reviews:highlights")
    if cached is None:
        rows = (
            await session.execute(
                select(Review, User.name, Product)
                .join(User, User.id == Review.user_id)
                .join(Product, Product.id == Review.product_id)
                .where(Review.status == "published", Review.rating >= 4, Review.body != "", Product.is_active.is_(True))
                .order_by(Review.created_at.desc(), Review.id.desc())
                .limit(6)
            )
        ).all()
        cached = catalog_cache.set(
            "reviews:highlights",
            {"reviews": [{**review_out(r, name), "product": _product_brief(p)} for r, name, p in rows]},
        )
    response.headers["Cache-Control"] = PUBLIC_CACHE
    return cached


# ---------- the signed-in customer's own reviews ----------

def _mine(r: Review, name: str) -> dict:
    return {**review_out(r, name), "status": r.status}


@router.get("/reviews/mine")
async def my_reviews(user: CurrentUser, session: Session, response: Response) -> dict:
    """The customer's reviews, plus delivered pieces still waiting for one."""
    response.headers["Cache-Control"] = "private, no-store"
    name = await _user_name(session, user.id)
    rows = (
        await session.execute(
            select(Review, Product).join(Product, Product.id == Review.product_id)
            .where(Review.user_id == user.id).order_by(Review.created_at.desc())
        )
    ).all()
    reviewed = {r.product_id for r, _ in rows}
    delivered = (
        await session.execute(
            select(Product, Order.public_id, Order.updated_at)
            .join(OrderItem, OrderItem.product_id == Product.id)
            .join(Order, Order.id == OrderItem.order_id)
            .where(Order.user_id == user.id, Order.status == "delivered", Product.is_active.is_(True))
            .order_by(Order.updated_at.desc())
            .limit(100)
        )
    ).all()
    to_review: dict[int, dict] = {}
    for product, order_id, delivered_at in delivered:
        if product.id not in reviewed and product.id not in to_review:
            to_review[product.id] = {
                "product": _product_brief(product), "orderId": order_id,
                "deliveredAt": int(delivered_at.timestamp() * 1000),
            }
    return {
        "reviews": [{**_mine(r, name), "product": _product_brief(p)} for r, p in rows],
        "toReview": list(to_review.values()),
    }


@router.get("/reviews/mine/{slug}")
async def my_review_for(slug: Slug, user: CurrentUser, session: Session, response: Response) -> dict:
    """What the review form needs: the product, the customer's review (if any) and whether they may write one."""
    response.headers["Cache-Control"] = "private, no-store"
    product = await _active_product(session, slug)
    review = (
        await session.execute(select(Review).where(Review.user_id == user.id, Review.product_id == product.id))
    ).scalar_one_or_none()
    order = await delivered_order_for(session, user.id, product.id)
    return {
        "product": _product_brief(product),
        "review": _mine(review, await _user_name(session, user.id)) if review else None,
        "canReview": review is not None or order is not None,
        "orderId": order[1] if order else None,
    }


@router.put("/reviews/mine/{slug}", dependencies=[Depends(per_customer(write_limiter))])
async def save_my_review(slug: Slug, body: ReviewIn, user: CurrentUser, session: Session, response: Response) -> dict:
    """Writes the customer's review of a product they received, or updates it (one review per product)."""
    product = await _active_product(session, slug)
    review = (
        await session.execute(
            select(Review).where(Review.user_id == user.id, Review.product_id == product.id).with_for_update()
        )
    ).scalar_one_or_none()
    order = await delivered_order_for(session, user.id, product.id)
    if review is None and order is None:
        raise not_eligible()
    if not await review_photos_exist(session, body.images):
        raise field_error("images", "One of your photos didn't finish uploading. Remove it and add it again.")

    now = datetime.now(UTC)
    content = {"rating": body.rating, "title": body.title, "body": body.body, "images": body.images}
    if review is None:
        review = Review(product_id=product.id, user_id=user.id, order_id=order[0], created_at=now, **content)
        session.add(review)
        response.status_code = 201
    elif content != {k: getattr(review, k) for k in content}:
        for k, v in content.items():
            setattr(review, k, v)
        review.edited_at = now
    try:
        await session.commit()
    except IntegrityError:  # the same customer submitted twice at once; the first one won
        await session.rollback()
        raise conflict("Your review was saved a moment ago. Refresh the page to see it.") from None
    catalog_cache.clear()
    return {"review": _mine(review, await _user_name(session, user.id))}


@router.delete("/reviews/mine/{slug}", status_code=204)
async def delete_my_review(slug: Slug, user: CurrentUser, session: Session) -> Response:
    product = await _active_product(session, slug)
    await session.execute(delete(Review).where(Review.user_id == user.id, Review.product_id == product.id))
    await session.commit()
    catalog_cache.clear()
    return Response(status_code=204)


@router.post("/reviews/photos", status_code=201, dependencies=[Depends(per_customer(photo_limiter))])
async def upload_review_photo(file: UploadFile, user: CurrentUser, session: Session) -> dict:
    # Only customers with a delivered order can upload, so the shop can't be used as free image hosting.
    if not await has_delivered_order(session, user.id):
        raise not_eligible()
    processed = await run_in_threadpool(process_upload, await read_upload(file), REVIEWS_DIR)
    saved = await store_image(session, processed)
    return {"url": saved.url, "width": saved.width, "height": saved.height}


# ---------- Studio ----------

@admin_router.get("")
async def all_reviews(
    session: Session, response: Response, status: Literal["published", "hidden"] | None = Query(None)
) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    query = (
        select(Review, User.name, User.email, Product.slug, Product.name, Order.public_id)
        .join(User, User.id == Review.user_id)
        .join(Product, Product.id == Review.product_id)
        .outerjoin(Order, Order.id == Review.order_id)
    )
    if status:
        query = query.where(Review.status == status)
    rows = (await session.execute(query.order_by(Review.created_at.desc(), Review.id.desc()).limit(200))).all()
    average, published = (
        await session.execute(select(func.avg(Review.rating), func.count(Review.id)).where(Review.status == "published"))
    ).one()
    hidden = (await session.execute(select(func.count(Review.id)).where(Review.status == "hidden"))).scalar_one()
    return {
        "reviews": [_admin_review(*row) for row in rows],
        "summary": {
            "average": round(float(average), 1) if average is not None else None,
            "published": published,
            "hidden": hidden,
        },
    }


def _admin_review(r: Review, name: str, email: str, slug: str, product_name: str, order_id: str | None) -> dict:
    return {
        **review_out(r, name),
        "status": r.status,
        "customer": {"name": name, "email": email},
        "product": {"slug": slug, "name": product_name},
        "orderId": order_id,
    }


@admin_router.patch("/{review_id}")
async def moderate_review(
    review_id: Annotated[int, Path(gt=0)], body: ReviewModerationIn, session: Session, admin: AdminUser
) -> dict:
    review = await session.get(Review, review_id, with_for_update=True)
    if review is None:
        raise not_found("Review not found")
    if body.status:
        review.status = body.status
    if body.reply is not None:
        review.reply = body.reply or None
        review.reply_at = datetime.now(UTC) if body.reply else None
        review.reply_by = admin.id if body.reply else None
    await session.commit()
    catalog_cache.clear()
    row = (
        await session.execute(
            select(Review, User.name, User.email, Product.slug, Product.name, Order.public_id)
            .join(User, User.id == Review.user_id)
            .join(Product, Product.id == Review.product_id)
            .outerjoin(Order, Order.id == Review.order_id)
            .where(Review.id == review_id)
        )
    ).one()
    return {"review": _admin_review(*row)}
