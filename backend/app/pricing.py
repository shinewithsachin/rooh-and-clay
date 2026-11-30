"""Server-side pricing of a bag: the browser never decides what anything costs."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .candles import DEFAULT_CUSTOMIZATION, price_customization
from .errors import bad_request
from .models import Product
from .schemas import OrderItemIn
from .serializers import MAX_PER_ORDER


@dataclass(frozen=True)
class Line:
    product: Product
    quantity: int
    unit_paise: int
    customization: dict | None


@dataclass(frozen=True)
class PricedBag:
    lines: list[Line]
    subtotal_paise: int
    # Total quantity per product id, and product names (captured now: a rollback expires ORM objects).
    needed: dict[int, int]
    names: dict[int, str]


async def price_items(session: AsyncSession, items: list[OrderItemIn]) -> PricedBag:
    ids = sorted({i.product_id for i in items})
    products = {
        p.id: p
        for p in (
            await session.execute(select(Product).where(Product.id.in_(ids), Product.is_active.is_(True)))
        ).scalars()
    }

    lines: list[Line] = []
    for item in items:
        product = products.get(item.product_id)
        if product is None:
            raise bad_request("One of the items in your bag is no longer available")
        unit, summary = product.price_paise, None
        if product.customizable:
            c = item.customization
            choice = (
                {"size": c.size, "scent": c.scent, "wax_colour": c.wax_colour, "label": c.label, "gift_wrap": c.gift_wrap}
                if c
                else {
                    "size": DEFAULT_CUSTOMIZATION["size"],
                    "scent": DEFAULT_CUSTOMIZATION["scent"],
                    "wax_colour": DEFAULT_CUSTOMIZATION["waxColour"],
                    "label": "",
                    "gift_wrap": False,
                }
            )
            extra, summary = price_customization(**choice)
            unit += extra
        elif item.customization is not None:
            raise bad_request(f"{product.name} cannot be customised")
        lines.append(Line(product, item.quantity, unit, summary))

    needed: dict[int, int] = {}
    for line in lines:
        needed[line.product.id] = needed.get(line.product.id, 0) + line.quantity
    names = {pid: p.name for pid, p in products.items()}
    for product_id, qty in needed.items():
        if qty > MAX_PER_ORDER:
            raise bad_request(f"You can order up to {MAX_PER_ORDER} of {names[product_id]} at a time")

    return PricedBag(
        lines=lines,
        subtotal_paise=sum(line.unit_paise * line.quantity for line in lines),
        needed=needed,
        names=names,
    )
