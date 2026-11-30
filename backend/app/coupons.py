"""Discount codes: whether a customer may use one, and how much it takes off."""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .errors import AppError, field_error
from .invoices import format_inr
from .models import Coupon, Order
from .serializers import epoch_ms

LIVE = Order.status != "cancelled"


def discount_for(c: Coupon, subtotal_paise: int) -> int:
    """Percentages are rounded down to whole rupees and capped; never more than the order is worth."""
    if c.kind == "percent":
        amount = subtotal_paise * c.value // 100
        amount -= amount % 100
        if c.max_discount_paise is not None:
            amount = min(amount, c.max_discount_paise)
    else:
        amount = c.value
    return max(0, min(amount, subtotal_paise))


def headline(c: Coupon) -> str:
    """What the code does, in a few words: "10% off (up to ₹300)" or "₹200 off"."""
    if c.kind == "percent":
        cap = f" (up to {format_inr(c.max_discount_paise)})" if c.max_discount_paise else ""
        return f"{c.value}% off{cap}"
    return f"{format_inr(c.value)} off"


def conditions(c: Coupon) -> str:
    bits = []
    if c.first_order_only:
        bits.append("first order only")
    if c.min_order_paise:
        bits.append(f"on orders of {format_inr(c.min_order_paise)} or more")
    return ", ".join(bits)


def public_offer(c: Coupon) -> dict:
    return {
        "code": c.code,
        "description": c.description or headline(c),
        "headline": headline(c),
        "conditions": conditions(c),
        "endsAt": epoch_ms(c.ends_at),
    }


def coupon_out(c: Coupon, used: int) -> dict:
    return {
        "id": c.id,
        "code": c.code,
        "description": c.description,
        "headline": headline(c),
        "kind": c.kind,
        "value": c.value,
        "minOrderPaise": c.min_order_paise,
        "maxDiscountPaise": c.max_discount_paise,
        "startsAt": epoch_ms(c.starts_at),
        "endsAt": epoch_ms(c.ends_at),
        "usageLimit": c.usage_limit,
        "perCustomerLimit": c.per_customer_limit,
        "firstOrderOnly": c.first_order_only,
        "isPublic": c.is_public,
        "isActive": c.is_active,
        "used": used,
        "createdAt": epoch_ms(c.created_at),
    }


def is_live(c: Coupon, at: datetime, used: int) -> bool:
    return (
        c.is_active
        and (c.starts_at is None or c.starts_at <= at)
        and (c.ends_at is None or c.ends_at > at)
        and (c.usage_limit is None or used < c.usage_limit)
    )


async def times_used(session: AsyncSession, coupon_id: int, user_id: int | None = None) -> int:
    query = select(func.count(Order.id)).where(Order.coupon_id == coupon_id, LIVE)
    if user_id is not None:
        query = query.where(Order.user_id == user_id)
    return (await session.execute(query)).scalar_one()


async def apply_coupon(
    session: AsyncSession, code: str, *, user_id: int, subtotal_paise: int, at: datetime, lock: bool = False
) -> tuple[Coupon, int]:
    """
    The coupon and the discount it gives this customer on this bag, or a field error explaining why not.
    At checkout (lock=True) the coupon row stays locked until the order commits, so two orders can't
    both take the last use of a limited code. Cancelled orders don't count, so cancelling frees a use.
    """
    query = select(Coupon).where(func.upper(Coupon.code) == code.upper())
    if lock:
        query = query.with_for_update()
    c = (await session.execute(query)).scalar_one_or_none()

    def fail(message: str) -> AppError:
        return field_error("couponCode", message)

    if c is None or not c.is_active:
        raise fail("This code isn't valid. Check it and try again.")
    if c.starts_at and c.starts_at > at:
        raise fail("This code isn't active yet.")
    if c.ends_at and c.ends_at <= at:
        raise fail("This code has expired.")
    if subtotal_paise < c.min_order_paise:
        raise fail(f"Add {format_inr(c.min_order_paise - subtotal_paise)} more to use this code "
                   f"(it needs an order of {format_inr(c.min_order_paise)}).")
    if c.usage_limit is not None and await times_used(session, c.id) >= c.usage_limit:
        raise fail("This code has been fully used.")
    if await times_used(session, c.id, user_id) >= c.per_customer_limit:
        raise fail("You've already used this code." if c.per_customer_limit == 1
                   else f"You've used this code {c.per_customer_limit} times, the most allowed.")
    if c.first_order_only:
        earlier = (await session.execute(select(Order.id).where(Order.user_id == user_id, LIVE).limit(1))).first()
        if earlier:
            raise fail("This code is for your first order only.")
    discount = discount_for(c, subtotal_paise)
    if discount <= 0:
        raise fail("This code doesn't take anything off this order.")
    return c, discount
