import base64
import io
import re
import secrets
from datetime import UTC, datetime
from urllib.parse import quote

import segno
from fastapi import APIRouter, BackgroundTasks, Depends, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from ..cache import catalog_cache
from ..config import settings
from ..coupons import apply_coupon
from ..deps import CurrentUser, Session
from ..errors import conflict, field_error, not_found
from ..inventory import record, restock_order, take_stock
from ..invoices import ensure_invoice, invoice_filename, next_invoice_number, render_invoice
from ..mailer import order_placed_email, send_email
from ..models import Order, OrderEvent, OrderItem, Product, User
from ..pincodes import lookup as lookup_pincode
from ..pricing import price_items
from ..ratelimit import FixedWindowLimiter, limit_dependency
from ..schemas import OrderIn, PaymentReportIn
from ..serializers import order_out
from ..store_settings import get_checkout_settings, get_invoice_settings, payment_methods, shipping_for

router = APIRouter(prefix="/orders", tags=["orders"])

order_limiter = FixedWindowLimiter(settings.order_rate_limit, 60)
# Rendering a PDF costs ~0.3 s of CPU, so downloads get their own budget.
invoice_limiter = FixedWindowLimiter(30, 60)
PUBLIC_ID = re.compile(r"^RC-[0-9A-F]{10}$")


def new_public_id() -> str:
    return f"RC-{secrets.token_hex(5).upper()}"


async def _order_for_token(session, user_id: int, token: str) -> Order | None:
    order = (await session.execute(select(Order).where(Order.checkout_token == token))).scalar_one_or_none()
    if order is not None and order.user_id != user_id:
        # Never reveal someone else's order, even if a token were guessed.
        raise conflict("This checkout has expired. Please refresh the page and try again.")
    return order


@router.post("", status_code=201, dependencies=[Depends(limit_dependency(order_limiter))])
async def place_order(
    body: OrderIn, user: CurrentUser, session: Session, response: Response, background: BackgroundTasks
) -> dict:
    # Same checkout submitted again (double tap, network retry): return the order already placed.
    if body.checkout_token and (existing := await _order_for_token(session, user.id, body.checkout_token)):
        response.status_code = 200
        return {"order": order_out(existing)}

    # Catch PIN/state typos before they become failed deliveries. Unknown (e.g. brand-new)
    # PIN codes are accepted, so a gap in the postal data never blocks a real customer.
    pin = lookup_pincode(body.shipping.pincode)
    if pin and body.shipping.state not in pin.states:
        raise field_error(
            "shipping.state",
            f"PIN code {pin.pincode} is in {pin.state}. Please check the state or the PIN code.",
        )

    checkout = await get_checkout_settings(session)
    if body.payment_method not in payment_methods(checkout):
        raise field_error("paymentMethod", "This way to pay isn't available right now. Please choose another.")

    bag = await price_items(session, body.items)
    seller = await get_invoice_settings(session)  # frozen onto the order for its invoice
    now = datetime.now(UTC)

    # The coupon row stays locked until this order commits, so a limited code can't be overused.
    # Locks are always taken in the same order (coupon, products, invoice counter) to avoid deadlocks.
    coupon_id, coupon_code, discount = None, None, 0
    if body.coupon_code:
        coupon, discount = await apply_coupon(
            session, body.coupon_code, user_id=user.id, subtotal_paise=bag.subtotal_paise, at=now, lock=True
        )
        coupon_id, coupon_code = coupon.id, coupon.code

    # Reserve stock with a guarded UPDATE, in a fixed id order to avoid deadlocks between
    # concurrent checkouts. Postgres row locks guarantee the last piece is never sold twice.
    stock_after: dict[int, int] = {}
    for product_id in sorted(bag.needed):
        left = await take_stock(session, product_id, bag.needed[product_id])
        if left is None:
            await session.rollback()
            left_now = (await session.execute(select(Product.stock).where(Product.id == product_id))).scalar_one()
            name = bag.names[product_id]
            raise conflict(
                f"Only {left_now} left of {name}. Please update the quantity in your bag." if left_now > 0
                else f"{name} just sold out. Please remove it from your bag."
            )
        stock_after[product_id] = left

    # Taken last, so the counter row is locked only for the final insert (numbers stay gapless).
    invoice_number = await next_invoice_number(session, now)

    subtotal = bag.subtotal_paise
    shipping = shipping_for(checkout, subtotal)
    s = body.shipping
    order = Order(
        public_id=new_public_id(),
        user_id=user.id,
        status="placed",
        subtotal_paise=subtotal,
        shipping_paise=shipping,
        discount_paise=discount,
        coupon_id=coupon_id,
        coupon_code=coupon_code,
        total_paise=subtotal + shipping - discount,
        payment_method=body.payment_method,
        ship_name=s.name,
        ship_phone=s.phone,
        ship_line1=s.line1,
        ship_line2=s.line2,
        ship_city=s.city,
        ship_state=s.state,
        ship_pincode=s.pincode,
        notes=body.notes,
        invoice_number=invoice_number,
        invoice_date=now,
        seller=seller,
        checkout_token=body.checkout_token,
        created_at=now,
        updated_at=now,
        items=[
            OrderItem(product_id=line.product.id, name=line.product.name, unit_price_paise=line.unit_paise,
                      quantity=line.quantity, customization=line.customization)
            for line in bag.lines
        ],
        events=[OrderEvent(status="placed", actor="customer", actor_user_id=user.id, created_at=now)],
        shipments=[],  # set explicitly: an unset relationship would lazy-load later, which async can't do
    )
    session.add(order)
    try:
        await session.flush()  # assigns order.id for the stock history
        for product_id in sorted(bag.needed):
            record(
                session, product_id=product_id, change=-bag.needed[product_id], stock_after=stock_after[product_id],
                reason="order", at=now, order_id=order.id, actor_user_id=user.id, note=f"Sold in {order.public_id}",
            )
        await session.commit()
    except IntegrityError:
        # Two identical submissions raced: the first one won. Everything here (stock, invoice
        # number) rolls back, and the shopper gets the order that was actually placed.
        await session.rollback()
        if body.checkout_token and (existing := await _order_for_token(session, user.id, body.checkout_token)):
            response.status_code = 200
            return {"order": order_out(existing)}
        raise
    catalog_cache.clear()
    email, name = (await session.execute(select(User.email, User.name).where(User.id == user.id))).one()
    background.add_task(send_email, email, *order_placed_email(order, name))
    return {"order": order_out(order)}


@router.get("")
async def my_orders(user: CurrentUser, session: Session, response: Response) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    rows = (
        await session.execute(
            select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc(), Order.id.desc()).limit(50)
        )
    ).scalars()
    return {"orders": [order_out(o) for o in rows]}


async def load_own_order(session, user: CurrentUser, public_id: str, *, lock: bool = False) -> Order:
    if not PUBLIC_ID.match(public_id):
        raise not_found("Order not found")
    query = select(Order).where(Order.public_id == public_id)
    if lock:
        query = query.with_for_update()
    order = (await session.execute(query)).scalar_one_or_none()
    if order is None:
        raise not_found("Order not found")
    if order.user_id != user.id:
        role = (await session.execute(select(User.role).where(User.id == user.id))).scalar_one_or_none()
        if role != "admin":
            # 404 rather than 403 so order IDs cannot be probed.
            raise not_found("Order not found")
    return order


@router.get("/{public_id}")
async def order_detail(public_id: str, user: CurrentUser, session: Session, response: Response) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    return {"order": order_out(await load_own_order(session, user, public_id))}


@router.get("/{public_id}/invoice", dependencies=[Depends(limit_dependency(invoice_limiter))])
async def invoice_pdf(public_id: str, user: CurrentUser, session: Session, download: bool = True) -> Response:
    """The order's invoice as a PDF. Customers get their own orders only; admins get any order."""
    order = await load_own_order(session, user, public_id)
    await ensure_invoice(session, order)
    customer_email = (await session.execute(select(User.email).where(User.id == order.user_id))).scalar_one_or_none()
    seller = order.seller or await get_invoice_settings(session)
    pdf = await run_in_threadpool(render_invoice, order, seller, customer_email or "")
    disposition = "attachment" if download else "inline"
    return Response(
        pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="{invoice_filename(order)}"',
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/{public_id}/cancel")
async def cancel_order(public_id: str, user: CurrentUser, session: Session) -> dict:
    order = await load_own_order(session, user, public_id, lock=True)
    if order.status != "placed":
        raise conflict("This order can no longer be cancelled")
    now = datetime.now(UTC)
    order.status = "cancelled"
    order.updated_at = now
    order.events.append(OrderEvent(
        status="cancelled",
        actor="customer" if order.user_id == user.id else "admin",
        actor_user_id=user.id,
        created_at=now,
    ))
    await restock_order(session, order, actor_user_id=user.id, at=now)
    await session.commit()
    catalog_cache.clear()
    return {"order": order_out(order)}


def upi_link(upi_id: str, payee: str, order: Order) -> str:
    """A UPI payment link (opens GPay, PhonePe, Paytm and others) with the amount and order number filled in."""
    params = {"pa": upi_id, "pn": payee, "am": f"{order.total_paise / 100:.2f}", "cu": "INR", "tn": f"Order {order.public_id}"}
    return "upi://pay?" + "&".join(f"{k}={quote(v, safe='@.')}" for k, v in params.items())


@router.get("/{public_id}/upi")
async def upi_payment(public_id: str, user: CurrentUser, session: Session, response: Response) -> dict:
    """How to pay a UPI order: a link for phones and a QR code to scan from a computer screen."""
    response.headers["Cache-Control"] = "private, no-store"
    order = await load_own_order(session, user, public_id)
    if order.payment_method != "upi" or order.paid_at or order.status == "cancelled":
        raise conflict("This order doesn't need a UPI payment")
    checkout = await get_checkout_settings(session)
    if not checkout["upiId"]:
        raise conflict("UPI payments aren't set up yet. Please contact us to pay.")
    payee = checkout["payeeName"] or (await get_invoice_settings(session))["businessName"]
    link = upi_link(checkout["upiId"], payee, order)
    svg = io.BytesIO()
    segno.make(link, error="m").save(svg, kind="svg", scale=6, border=2, dark="#2B211B", xmldecl=False)
    return {
        "link": link,
        "qr": "data:image/svg+xml;base64," + base64.b64encode(svg.getvalue()).decode(),
        "upiId": checkout["upiId"],
        "payeeName": payee,
        "amountPaise": order.total_paise,
    }


@router.post("/{public_id}/payment")
async def report_payment(public_id: str, body: PaymentReportIn, user: CurrentUser, session: Session) -> dict:
    """The customer says they paid by UPI and gives the reference (UTR) so the shop can match it."""
    order = await load_own_order(session, user, public_id, lock=True)
    if order.payment_method != "upi" or order.status == "cancelled":
        raise conflict("This order doesn't need a UPI payment")
    if order.paid_at:
        raise conflict("We've already received the payment for this order")
    order.payment_ref = body.reference.upper()
    order.updated_at = datetime.now(UTC)  # set here: a database-side update time would need a reload, which async can't do lazily
    await session.commit()
    return {"order": order_out(order)}
