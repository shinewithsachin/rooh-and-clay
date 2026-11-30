from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ..cache import catalog_cache
from ..coupons import apply_coupon, coupon_out, is_live, public_offer
from ..deps import CurrentUser, Session, require_admin
from ..errors import field_error, not_found, rate_limited
from ..models import Coupon, Order
from ..pricing import price_items
from ..ratelimit import FixedWindowLimiter
from ..schemas import CouponCheckIn, CouponIn
from ..store_settings import get_checkout_settings, shipping_for
from .catalog import PUBLIC_CACHE

router = APIRouter(tags=["coupons"])
admin_router = APIRouter(prefix="/admin/coupons", tags=["admin"], dependencies=[Depends(require_admin)])

# Per customer: stops anyone guessing codes by trying thousands of them.
check_limiter = FixedWindowLimiter(30, 600)


async def _usage(session) -> dict[int, int]:
    rows = await session.execute(
        select(Order.coupon_id, func.count(Order.id))
        .where(Order.coupon_id.is_not(None), Order.status != "cancelled")
        .group_by(Order.coupon_id)
    )
    return dict(rows.all())


@router.get("/offers")
async def offers(response: Response, session: Session) -> dict:
    """Codes the shop advertises (welcome pop-up, checkout). Private codes never appear here."""
    cached = catalog_cache.get("offers")
    if cached is None:
        now = datetime.now(UTC)
        coupons = (
            await session.execute(
                select(Coupon).where(Coupon.is_public.is_(True), Coupon.is_active.is_(True)).order_by(Coupon.created_at.desc())
            )
        ).scalars().all()
        used = await _usage(session)
        cached = catalog_cache.set("offers", {"offers": [public_offer(c) for c in coupons if is_live(c, now, used.get(c.id, 0))][:5]})
    response.headers["Cache-Control"] = PUBLIC_CACHE
    return cached


@router.post("/coupons/check")
async def check_coupon(body: CouponCheckIn, user: CurrentUser, session: Session) -> dict:
    """What a code takes off this bag for this customer (the same check runs again when the order is placed)."""
    if check_limiter.hit(f"user:{user.id}"):
        raise rate_limited()
    if not body.code:
        raise field_error("couponCode", "Enter a code")
    bag = await price_items(session, body.items)
    coupon, discount = await apply_coupon(
        session, body.code, user_id=user.id, subtotal_paise=bag.subtotal_paise, at=datetime.now(UTC)
    )
    shipping = shipping_for(await get_checkout_settings(session), bag.subtotal_paise)
    return {
        "coupon": public_offer(coupon),
        "subtotalPaise": bag.subtotal_paise,
        "discountPaise": discount,
        "shippingPaise": shipping,
        "totalPaise": bag.subtotal_paise + shipping - discount,
    }


# ---------- Studio ----------

@admin_router.get("")
async def list_coupons(session: Session, response: Response) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    coupons = (await session.execute(select(Coupon).order_by(Coupon.created_at.desc(), Coupon.id.desc()))).scalars().all()
    used = await _usage(session)
    savings = dict(
        (
            await session.execute(
                select(Order.coupon_id, func.coalesce(func.sum(Order.discount_paise), 0))
                .where(Order.coupon_id.is_not(None), Order.status != "cancelled")
                .group_by(Order.coupon_id)
            )
        ).all()
    )
    return {
        "coupons": [{**coupon_out(c, used.get(c.id, 0)), "discountGivenPaise": int(savings.get(c.id, 0))} for c in coupons]
    }


def _apply(c: Coupon, body: CouponIn) -> None:
    c.code = body.code
    c.description = body.description
    c.kind = body.kind
    c.value = body.value
    c.min_order_paise = body.min_order_paise
    c.max_discount_paise = body.max_discount_paise if body.kind == "percent" else None
    c.starts_at = body.starts_at
    c.ends_at = body.ends_at
    c.usage_limit = body.usage_limit
    c.per_customer_limit = body.per_customer_limit
    c.first_order_only = body.first_order_only
    c.is_public = body.is_public
    c.is_active = body.is_active


async def _save(session, c: Coupon) -> dict:
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise field_error("code", "Another coupon already uses this code") from None
    catalog_cache.clear()
    return {"coupon": coupon_out(c, used=(await _usage(session)).get(c.id, 0))}


@admin_router.post("", status_code=201)
async def create_coupon(body: CouponIn, session: Session) -> dict:
    c = Coupon(created_at=datetime.now(UTC))
    _apply(c, body)
    session.add(c)
    return await _save(session, c)


@admin_router.put("/{coupon_id}")
async def update_coupon(coupon_id: Annotated[int, Path(gt=0)], body: CouponIn, session: Session) -> dict:
    c = await session.get(Coupon, coupon_id, with_for_update=True)
    if c is None:
        raise not_found("Coupon not found")
    _apply(c, body)
    return await _save(session, c)


@admin_router.delete("/{coupon_id}", status_code=204)
async def delete_coupon(coupon_id: Annotated[int, Path(gt=0)], session: Session) -> Response:
    """Orders that used it keep the code and the discount they got (the link is cleared)."""
    c = await session.get(Coupon, coupon_id)
    if c is None:
        raise not_found("Coupon not found")
    await session.delete(c)
    await session.commit()
    catalog_cache.clear()
    return Response(status_code=204)
