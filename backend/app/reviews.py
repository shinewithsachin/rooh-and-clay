"""Verified-buyer reviews: who may review, how a review looks in public, and photo housekeeping."""

import re
import time

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from .config import settings
from .images import REVIEWS_DIR
from .models import Order, OrderItem, Review
from .serializers import epoch_ms

REVIEW_PHOTO = re.compile(r"/uploads/reviews/([0-9a-f]{32})\.webp")
# Photos are uploaded before the review is submitted; ones never used are removed after a day.
UNUSED_PHOTO_GRACE_SECONDS = 24 * 3600


def public_name(full_name: str) -> str:
    """'Asha Verma' -> 'Asha V.': enough to feel real, not enough to identify a customer."""
    parts = full_name.split()
    if not parts:
        return "Customer"
    first = parts[0][:24]
    return f"{first} {parts[-1][0].upper()}." if len(parts) > 1 else first


def review_out(r: Review, author_name: str) -> dict:
    return {
        "id": r.id,
        "rating": r.rating,
        "title": r.title,
        "body": r.body,
        "images": r.images,
        "author": public_name(author_name),
        "verified": r.order_id is not None,
        "createdAt": epoch_ms(r.created_at),
        "editedAt": epoch_ms(r.edited_at),
        "reply": {"body": r.reply, "at": epoch_ms(r.reply_at)} if r.reply else None,
    }


async def rating_map(session: AsyncSession, product_ids: list[int]) -> dict[int, dict]:
    """Average rating and count of published reviews, per product."""
    if not product_ids:
        return {}
    rows = await session.execute(
        select(Review.product_id, func.avg(Review.rating), func.count(Review.id))
        .where(Review.product_id.in_(product_ids), Review.status == "published")
        .group_by(Review.product_id)
    )
    return {pid: {"average": round(float(avg), 1), "count": n} for pid, avg, n in rows}


async def delivered_order_for(session: AsyncSession, user_id: int, product_id: int) -> tuple[int, str] | None:
    """(id, public id) of the customer's latest delivered order containing this product, if any."""
    row = (
        await session.execute(
            select(Order.id, Order.public_id)
            .join(OrderItem, OrderItem.order_id == Order.id)
            .where(Order.user_id == user_id, Order.status == "delivered", OrderItem.product_id == product_id)
            .order_by(Order.created_at.desc())
            .limit(1)
        )
    ).first()
    return (row[0], row[1]) if row else None


async def has_delivered_order(session: AsyncSession, user_id: int) -> bool:
    found = await session.execute(
        select(Order.id).where(Order.user_id == user_id, Order.status == "delivered").limit(1)
    )
    return found.first() is not None


def review_photo_exists(url: str) -> bool:
    match = REVIEW_PHOTO.fullmatch(url)
    return bool(match) and (settings.upload_dir / REVIEWS_DIR / f"{match.group(1)}.webp").is_file()


def _delete_unused(keep: set[str]) -> int:
    folder = settings.upload_dir / REVIEWS_DIR
    if not folder.is_dir():
        return 0
    cutoff = time.time() - UNUSED_PHOTO_GRACE_SECONDS
    removed = 0
    for path in folder.glob("*.webp"):
        if path.stem.removesuffix("-sm") in keep:
            continue
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
                removed += not path.stem.endswith("-sm")
        except FileNotFoundError:
            pass
    return removed


async def purge_unused_review_photos(session: AsyncSession) -> int:
    """
    Deletes review photos that no review uses: uploaded but never submitted, removed while
    editing, or left by a deleted review. Recent uploads are kept so a review in progress is safe.
    """
    in_use = (await session.execute(select(Review.images).where(func.jsonb_array_length(Review.images) > 0))).scalars()
    keep = {m.group(1) for images in in_use for url in images if (m := REVIEW_PHOTO.fullmatch(url))}
    return await run_in_threadpool(_delete_unused, keep)
