"""
Stock changes and their history. Every change to products.stock goes through here, so the
stock_movements table always explains the current level (sold, cancelled, edited, opening).
"""

from datetime import datetime

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Order, Product, StockMovement


async def take_stock(session: AsyncSession, product_id: int, qty: int) -> int | None:
    """Atomically removes qty from stock. Returns the new level, or None if there isn't enough."""
    return (
        await session.execute(
            update(Product)
            .where(Product.id == product_id, Product.stock >= qty)
            .values(stock=Product.stock - qty)
            .returning(Product.stock)
        )
    ).scalar_one_or_none()


async def return_stock(session: AsyncSession, product_id: int, qty: int) -> int:
    return (
        await session.execute(
            update(Product).where(Product.id == product_id).values(stock=Product.stock + qty).returning(Product.stock)
        )
    ).scalar_one()


def record(
    session: AsyncSession,
    *,
    product_id: int,
    change: int,
    stock_after: int,
    reason: str,
    at: datetime,
    order_id: int | None = None,
    actor_user_id: int | None = None,
    note: str = "",
) -> None:
    if change == 0:
        return
    session.add(
        StockMovement(
            product_id=product_id,
            change=change,
            stock_after=stock_after,
            reason=reason,
            order_id=order_id,
            actor_user_id=actor_user_id,
            note=note,
            created_at=at,
        )
    )


async def restock_order(session: AsyncSession, order: Order, *, actor_user_id: int | None, at: datetime) -> None:
    """Puts a cancelled order's items back on the shelf and records why."""
    per_product: dict[int, int] = {}
    for item in order.items:
        per_product[item.product_id] = per_product.get(item.product_id, 0) + item.quantity
    for product_id in sorted(per_product):  # fixed order avoids deadlocks with concurrent checkouts
        qty = per_product[product_id]
        stock_after = await return_stock(session, product_id, qty)
        record(
            session, product_id=product_id, change=qty, stock_after=stock_after, reason="cancel", at=at,
            order_id=order.id, actor_user_id=actor_user_id, note=f"Order {order.public_id} cancelled",
        )
