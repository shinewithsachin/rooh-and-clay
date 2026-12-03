"""Verified-buyer reviews: who may review, how a review looks in public, and photo housekeeping."""

import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .images import REVIEWS_DIR, media_key
from .models import Media, Order, OrderItem, Review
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


async def review_photos_exist(session: AsyncSession, urls: list[str]) -> bool:
    """True when every URL is a review photo that was uploaded (and not yet cleaned up)."""
    keys = set()
    for url in urls:
        match = REVIEW_PHOTO.fullmatch(url)
        if not match:
            return False
        keys.add(media_key(REVIEWS_DIR, f"{match.group(1)}.webp"))
    if not keys:
        return True
    found = (await session.execute(select(func.count()).select_from(Media).where(Media.key.in_(keys)))).scalar_one()
    return found == len(keys)


async def purge_unused_review_photos(session: AsyncSession) -> int:
    """
    Deletes review photos that no review uses: uploaded but never submitted, removed while
    editing, or left by a deleted review. Recent uploads are kept so a review in progress is safe.
    Returns how many photos were removed (each has a full and a small size).
    """
    in_use = (await session.execute(select(Review.images).where(func.jsonb_array_length(Review.images) > 0))).scalars()
    keep = {m.group(1) for images in in_use for url in images if (m := REVIEW_PHOTO.fullmatch(url))}
    cutoff = datetime.now(UTC) - timedelta(seconds=UNUSED_PHOTO_GRACE_SECONDS)
    old = (
        await session.execute(
            select(Media.key).where(Media.key.startswith(f"{REVIEWS_DIR}/"), Media.created_at < cutoff)
        )
    ).scalars()
    # Keys look like "reviews/<32 hex>.webp" or "reviews/<32 hex>-sm.webp".
    stale = [key for key in old if key.removeprefix(f"{REVIEWS_DIR}/")[:32] not in keep]
    if not stale:
        return 0
    await session.execute(delete(Media).where(Media.key.in_(stale)))
    await session.commit()
    return sum(1 for key in stale if not key.endswith("-sm.webp"))
