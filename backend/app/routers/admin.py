from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ..cache import catalog_cache
from ..deps import AdminUser, Session, require_admin
from ..errors import bad_request, conflict, field_error, not_found
from ..inventory import record, restock_order
from ..mailer import order_shipped_email, send_email
from ..models import Category, Order, OrderEvent, OrderItem, Product, Shipment, StockMovement, User
from ..schemas import (
    CheckoutSettingsIn,
    InvoiceSettingsIn,
    OrderStatus,
    ProductIn,
    ShipmentIn,
    StatusIn,
    StorefrontSettingsIn,
    SupportSettingsIn,
)
from ..serializers import order_out, product_out
from ..store_settings import (
    get_checkout_settings,
    get_invoice_settings,
    get_storefront_settings,
    get_support_settings,
    missing_invoice_details,
    missing_support_details,
    save_checkout_settings,
    save_invoice_settings,
    save_storefront_settings,
    save_support_settings,
)

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])

NEXT_STATUS: dict[str, list[str]] = {
    "placed": ["confirmed", "cancelled"],
    "confirmed": ["shipped", "cancelled"],
    "shipped": ["delivered", "cancelled"],
    "delivered": [],
    "cancelled": [],
}


@router.get("/stats")
async def stats(session: Session, response: Response) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    live = Order.status != "cancelled"
    revenue, orders = (
        await session.execute(select(func.coalesce(func.sum(Order.total_paise), 0), func.count(Order.id)).where(live))
    ).one()
    pending = (
        await session.execute(select(func.count(Order.id)).where(Order.status.in_(["placed", "confirmed"])))
    ).scalar_one()
    customers = (await session.execute(select(func.count(User.id)).where(User.role == "customer"))).scalar_one()
    low_stock = (
        await session.execute(
            select(Product.id, Product.name, Product.stock)
            .where(Product.is_active.is_(True), Product.stock <= 5)
            .order_by(Product.stock)
            .limit(10)
        )
    ).all()
    category_revenue = (
        select(func.coalesce(func.sum(OrderItem.unit_price_paise * OrderItem.quantity), 0))
        .join(Order, Order.id == OrderItem.order_id)
        .join(Product, Product.id == OrderItem.product_id)
        .where(live, Product.category_id == Category.id)
        .scalar_subquery()
    )
    by_category = (await session.execute(select(Category.name, category_revenue).order_by(Category.sort))).all()
    return {
        "revenuePaise": int(revenue),
        "orders": orders,
        "pendingOrders": pending,
        "customers": customers,
        "lowStock": [{"id": i, "name": n, "stock": s} for i, n, s in low_stock],
        "byCategory": [{"name": n, "revenuePaise": int(r)} for n, r in by_category],
    }


@router.get("/products")
async def all_products(session: Session, response: Response) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    rows = (await session.execute(select(Product).join(Product.category).order_by(Category.sort, Product.id))).scalars()
    return {"products": [product_out(p, admin=True) for p in rows]}


async def _category_id(session, slug: str) -> int:
    cid = (await session.execute(select(Category.id).where(Category.slug == slug))).scalar_one_or_none()
    if cid is None:
        raise bad_request("Unknown category")
    return cid


def _apply(product: Product, body: ProductIn, category_id: int) -> None:
    product.category_id = category_id
    product.name = body.name
    product.slug = body.slug
    product.short = body.short
    product.description = body.description
    product.price_paise = body.price_paise
    product.compare_at_paise = body.compare_at_paise
    product.stock = body.stock
    product.material = body.material
    product.dimensions = body.dimensions
    product.care = body.care
    product.art = body.art
    product.palette = body.palette
    product.images = list(dict.fromkeys(body.images))  # keep order, drop duplicates
    product.badge = body.badge or None
    product.customizable = body.customizable
    product.featured = body.featured
    product.is_active = body.is_active


async def _save(session, product: Product) -> dict:
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise conflict("Another product already uses this slug") from None
    catalog_cache.clear()
    fresh = (
        await session.execute(
            select(Product).where(Product.id == product.id).execution_options(populate_existing=True)
        )
    ).scalar_one()
    return {"product": product_out(fresh, admin=True)}


@router.post("/products", status_code=201)
async def create_product(body: ProductIn, session: Session, admin: AdminUser) -> dict:
    product = Product()
    _apply(product, body, await _category_id(session, body.category_slug))
    session.add(product)
    try:
        await session.flush()  # assigns product.id for the stock history
    except IntegrityError:
        await session.rollback()
        raise conflict("Another product already uses this slug") from None
    record(session, product_id=product.id, change=product.stock, stock_after=product.stock, reason="initial",
           at=datetime.now(UTC), actor_user_id=admin.id, note="Added with the product")
    return await _save(session, product)


@router.put("/products/{product_id}")
async def update_product(
    product_id: Annotated[int, Path(gt=0)], body: ProductIn, session: Session, admin: AdminUser
) -> dict:
    # Lock the row: an order placed while this saves cannot be lost or double-counted.
    # (OF products: the category is joined in, and its side of the outer join can't be locked.)
    product = (
        await session.execute(select(Product).where(Product.id == product_id).with_for_update(of=Product))
    ).scalar_one_or_none()
    if product is None:
        raise not_found("Product not found")
    before = product.stock
    if body.expected_stock is not None and body.expected_stock != before:
        raise field_error(
            "stock",
            f"Stock changed while you were editing (an order or another edit): it is now {before}. "
            "Check the number and save again.",
        )
    _apply(product, body, await _category_id(session, body.category_slug))
    record(session, product_id=product.id, change=product.stock - before, stock_after=product.stock,
           reason="adjust", at=datetime.now(UTC), actor_user_id=admin.id, note="Edited in the Studio")
    return await _save(session, product)


@router.get("/products/{product_id}/stock-history")
async def stock_history(product_id: Annotated[int, Path(gt=0)], session: Session, response: Response) -> dict:
    """The latest stock changes for a product: why, by whom, and the level after each."""
    response.headers["Cache-Control"] = "private, no-store"
    rows = (
        await session.execute(
            select(StockMovement, Order.public_id, User.name)
            .outerjoin(Order, Order.id == StockMovement.order_id)
            .outerjoin(User, User.id == StockMovement.actor_user_id)
            .where(StockMovement.product_id == product_id)
            .order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
            .limit(30)
        )
    ).all()
    return {
        "movements": [
            {
                "change": m.change, "stockAfter": m.stock_after, "reason": m.reason, "note": m.note,
                "orderId": order_id, "by": name, "at": int(m.created_at.timestamp() * 1000),
            }
            for m, order_id, name in rows
        ]
    }


@router.delete("/products/{product_id}", status_code=204)
async def archive_product(product_id: Annotated[int, Path(gt=0)], session: Session) -> Response:
    """Products referenced by past orders are archived, never hard-deleted."""
    product = await session.get(Product, product_id)
    if product is None:
        raise not_found("Product not found")
    product.is_active = False
    await session.commit()
    catalog_cache.clear()
    return Response(status_code=204)


def _admin_order(o: Order, email: str | None) -> dict:
    return {**order_out(o), "customerEmail": email, "next": NEXT_STATUS[o.status]}


@router.get("/orders")
async def list_orders(session: Session, response: Response, status: OrderStatus | None = Query(None)) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    query = select(Order, User.email).join(User, User.id == Order.user_id)
    if status:
        query = query.where(Order.status == status)
    rows = (await session.execute(query.order_by(Order.created_at.desc(), Order.id.desc()).limit(200))).all()
    return {"orders": [_admin_order(o, email) for o, email in rows]}


@router.get("/orders/{public_id}")
async def order_detail(public_id: str, session: Session, response: Response) -> dict:
    """Everything needed to fulfil one order: customer, items (with personalisation), timeline, invoice."""
    response.headers["Cache-Control"] = "private, no-store"
    order = (await session.execute(select(Order).where(Order.public_id == public_id))).scalar_one_or_none()
    if order is None:
        raise not_found("Order not found")
    customer = await session.get(User, order.user_id)
    live = Order.status != "cancelled"
    order_count, spent = (
        await session.execute(
            select(func.count(Order.id), func.coalesce(func.sum(Order.total_paise), 0)).where(Order.user_id == order.user_id, live)
        )
    ).one()
    product_ids = {i.product_id for i in order.items}
    products = (await session.execute(select(Product).where(Product.id.in_(product_ids)))).scalars().all() if product_ids else []
    names = {e.actor_user_id for e in order.events if e.actor_user_id}
    people = dict((await session.execute(select(User.id, User.name).where(User.id.in_(names)))).all()) if names else {}
    seller = order.seller or await get_invoice_settings(session)
    return {
        "order": {
            **_admin_order(order, customer.email if customer else None),
            "events": [
                {"status": e.status, "at": int(e.created_at.timestamp() * 1000), "by": e.actor, "byName": people.get(e.actor_user_id)}
                for e in order.events
            ],
        },
        "customer": {
            "name": customer.name if customer else order.ship_name,
            "email": customer.email if customer else None,
            "joinedAt": int(customer.created_at.timestamp() * 1000) if customer else None,
            "orderCount": order_count,
            "totalSpentPaise": int(spent),
        },
        "products": {
            str(p.id): {
                "slug": p.slug, "art": p.art, "palette": p.palette, "imageUrl": p.images[0] if p.images else None,
                "isActive": p.is_active, "stock": p.stock,
            }
            for p in products
        },
        "invoiceMissing": missing_invoice_details(seller),
    }


@router.patch("/orders/{public_id}")
async def update_order_status(
    public_id: str, body: StatusIn, session: Session, admin: AdminUser, background: BackgroundTasks
) -> dict:
    order = (
        await session.execute(select(Order).where(Order.public_id == public_id).with_for_update())
    ).scalar_one_or_none()
    if order is None:
        raise not_found("Order not found")
    if body.status not in NEXT_STATUS[order.status]:
        raise conflict(f"Cannot move an order from {order.status} to {body.status}")
    if body.status == "shipped" and body.shipment is None:
        raise field_error("shipment.courier", "Add the courier the parcel was sent with")
    now = datetime.now(UTC)
    order.status = body.status
    order.updated_at = now
    order.events.append(OrderEvent(status=body.status, actor="admin", actor_user_id=admin.id, created_at=now))
    if body.status == "shipped":
        s = body.shipment
        order.shipments.append(Shipment(
            courier=s.courier, tracking_number=s.tracking_number, tracking_url=s.tracking_url or None,
            shipped_at=now, created_by=admin.id,
        ))
    elif body.status == "delivered":
        if order.shipments:
            order.shipments[-1].delivered_at = now
        if order.payment_method == "cod" and order.paid_at is None:
            order.paid_at = now  # the courier collected the cash
    elif body.status == "cancelled":
        await restock_order(session, order, actor_user_id=admin.id, at=now)
    await session.commit()
    if body.status == "cancelled":
        catalog_cache.clear()
    email, name = (await session.execute(select(User.email, User.name).where(User.id == order.user_id))).one()
    if body.status == "shipped":
        background.add_task(send_email, email, *order_shipped_email(order, name, order.shipments[-1]))
    return {"order": _admin_order(order, email)}


@router.post("/orders/{public_id}/paid")
async def mark_paid(public_id: str, session: Session) -> dict:
    """The money for a UPI order has arrived (checked in the bank or UPI app)."""
    order = (
        await session.execute(select(Order).where(Order.public_id == public_id).with_for_update())
    ).scalar_one_or_none()
    if order is None:
        raise not_found("Order not found")
    if order.status == "cancelled":
        raise conflict("This order is cancelled")
    if order.paid_at is None:
        order.paid_at = order.updated_at = datetime.now(UTC)
        await session.commit()
    email = (await session.execute(select(User.email).where(User.id == order.user_id))).scalar_one_or_none()
    return {"order": _admin_order(order, email)}


@router.put("/orders/{public_id}/shipment")
async def update_shipment(public_id: str, body: ShipmentIn, session: Session) -> dict:
    """Correct the courier or tracking details of an order's latest parcel (typos happen)."""
    order = (
        await session.execute(select(Order).where(Order.public_id == public_id).with_for_update())
    ).scalar_one_or_none()
    if order is None:
        raise not_found("Order not found")
    if not order.shipments:
        raise conflict("This order hasn't been shipped yet")
    latest = order.shipments[-1]
    latest.courier = body.courier
    latest.tracking_number = body.tracking_number
    latest.tracking_url = body.tracking_url or None
    await session.commit()
    email = (await session.execute(select(User.email).where(User.id == order.user_id))).scalar_one_or_none()
    return {"order": _admin_order(order, email)}


@router.get("/settings/invoice")
async def invoice_settings(session: Session, response: Response) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    current = await get_invoice_settings(session)
    return {"settings": current, "missing": missing_invoice_details(current)}


@router.put("/settings/invoice")
async def update_invoice_settings(body: InvoiceSettingsIn, session: Session) -> dict:
    saved = await save_invoice_settings(session, body.model_dump(by_alias=True))
    catalog_cache.clear()  # the policy pages show these details
    return {"settings": saved, "missing": missing_invoice_details(saved)}


@router.get("/settings/checkout")
async def checkout_settings(session: Session, response: Response) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    return {"settings": await get_checkout_settings(session)}


@router.put("/settings/checkout")
async def update_checkout_settings(body: CheckoutSettingsIn, session: Session) -> dict:
    saved = await save_checkout_settings(session, body.model_dump(by_alias=True))
    catalog_cache.clear()
    return {"settings": saved}


@router.get("/settings/storefront")
async def storefront_settings(session: Session, response: Response) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    return {"settings": await get_storefront_settings(session)}


@router.put("/settings/storefront")
async def update_storefront_settings(body: StorefrontSettingsIn, session: Session) -> dict:
    value = body.model_dump(by_alias=True)
    value["promoEndsOn"] = body.promo_ends_on.isoformat() if body.promo_ends_on else ""
    saved = await save_storefront_settings(session, value)
    catalog_cache.clear()
    return {"settings": saved}


@router.get("/settings/support")
async def support_settings(session: Session, response: Response) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    current = await get_support_settings(session)
    return {"settings": current, "missing": missing_support_details(current, await get_invoice_settings(session))}


@router.put("/settings/support")
async def update_support_settings(body: SupportSettingsIn, session: Session) -> dict:
    saved = await save_support_settings(session, body.model_dump(by_alias=True))
    catalog_cache.clear()
    return {"settings": saved, "missing": missing_support_details(saved, await get_invoice_settings(session))}
