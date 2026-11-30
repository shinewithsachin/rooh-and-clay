"""Duplicate-order protection, shipments, stock history and database-level integrity."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal
from app.models import Order, RefreshToken, User
from app.security import purge_expired_sessions
from test_api import SHIPPING, _admin, register


async def product(c, slug):
    return (await c.req("GET", f"/products/{slug}")).json()["product"]


async def admin_product(a, slug):
    return next(p for p in (await a.req("GET", "/admin/products")).json()["products"] if p["slug"] == slug)


def order_body(product_id, qty=1, token=None):
    body = {"items": [{"productId": product_id, "quantity": qty}], "shipping": SHIPPING, "paymentMethod": "cod"}
    if token:
        body["checkoutToken"] = token
    return body


async def set_stock(a, slug, stock, expected=None):
    p = await admin_product(a, slug)
    form = {
        "categorySlug": p["category"]["slug"], "name": p["name"], "slug": p["slug"], "short": p["short"],
        "description": p["description"], "pricePaise": p["pricePaise"], "stock": stock, "art": p["art"],
        "palette": p["palette"], "images": p["images"], "customizable": p["customizable"],
    }
    if expected is not None:
        form["expectedStock"] = expected
    return await a.req("PUT", f"/admin/products/{p['id']}", form)


# ---------- duplicate-order protection ----------

async def test_retrying_checkout_returns_the_same_order(client):
    a = await _admin(client)
    await set_stock(a, "parosa-serving-platter", 10)
    c = client()
    await register(c, "retry@example.com")
    p = await product(c, "parosa-serving-platter")
    token = str(uuid.uuid4())

    first = await c.req("POST", "/orders", order_body(p["id"], 2, token))
    again = await c.req("POST", "/orders", order_body(p["id"], 2, token))
    assert first.status_code == 201 and again.status_code == 200
    assert first.json()["order"]["id"] == again.json()["order"]["id"]
    assert first.json()["order"]["invoice"] == again.json()["order"]["invoice"]
    assert (await admin_product(a, "parosa-serving-platter"))["stock"] == 8  # charged once, not twice


async def test_simultaneous_identical_submissions_create_one_order(client):
    a = await _admin(client)
    await set_stock(a, "mitti-tawa", 10)
    c = client()
    await register(c, "doubletap@example.com")
    p = await product(c, "mitti-tawa")
    token = str(uuid.uuid4())

    results = await asyncio.gather(*(c.req("POST", "/orders", order_body(p["id"], 1, token)) for _ in range(5)))
    assert all(r.status_code in (200, 201) for r in results), [r.text for r in results]
    assert len({r.json()["order"]["id"] for r in results}) == 1
    async with SessionLocal() as s:
        assert (await s.execute(select(func.count()).where(Order.checkout_token == token))).scalar_one() == 1
    assert (await admin_product(a, "mitti-tawa"))["stock"] == 9


async def test_another_customers_checkout_token_is_rejected(client):
    owner = client()
    await register(owner, "token.owner@example.com")
    p = await product(owner, "chai-kulhad-set")
    token = str(uuid.uuid4())
    placed = (await owner.req("POST", "/orders", order_body(p["id"], 1, token))).json()["order"]

    thief = client()
    await register(thief, "token.thief@example.com")
    r = await thief.req("POST", "/orders", order_body(p["id"], 1, token))
    assert r.status_code == 409 and placed["id"] not in r.text  # nothing about the owner's order leaks


# ---------- shipments ----------

async def test_shipping_records_courier_and_tracking(client):
    c = client()
    await register(c, "parcel@example.com")
    p = await product(c, "chai-kulhad-set")
    order = (await c.req("POST", "/orders", order_body(p["id"]))).json()["order"]
    a = await _admin(client)
    url = f"/admin/orders/{order['id']}"
    await a.req("PATCH", url, {"status": "confirmed"})

    no_courier = await a.req("PATCH", url, {"status": "shipped"})
    assert no_courier.status_code == 400 and no_courier.json()["error"]["fields"][0]["path"] == "shipment.courier"
    bad_link = await a.req("PATCH", url, {"status": "shipped", "shipment": {"courier": "Delhivery", "trackingUrl": "javascript:alert(1)"}})
    assert bad_link.status_code == 400

    shipped = await a.req("PATCH", url, {"status": "shipped", "shipment": {
        "courier": "Delhivery", "trackingNumber": "1234567890123", "trackingUrl": "https://www.delhivery.com/"}})
    assert shipped.status_code == 200, shipped.text
    s = shipped.json()["order"]["shipments"][0]
    assert (s["courier"], s["trackingNumber"]) == ("Delhivery", "1234567890123") and s["deliveredAt"] is None

    fixed = await a.req("PUT", f"{url}/shipment", {"courier": "Delhivery", "trackingNumber": "1234567890999"})
    assert fixed.json()["order"]["shipments"][0]["trackingNumber"] == "1234567890999"

    await a.req("PATCH", url, {"status": "delivered"})
    mine = (await c.req("GET", f"/orders/{order['id']}")).json()["order"]
    assert mine["shipments"][0]["trackingNumber"] == "1234567890999"
    assert mine["shipments"][0]["deliveredAt"] is not None


# ---------- stock history ----------

async def test_stock_history_explains_every_change(client):
    a = await _admin(client)
    await set_stock(a, "reti-incense-dish", 20)
    c = client()
    await register(c, "ledger@example.com")
    p = await product(c, "reti-incense-dish")
    order = (await c.req("POST", "/orders", order_body(p["id"], 3))).json()["order"]
    await c.req("POST", f"/orders/{order['id']}/cancel")

    history = (await a.req("GET", f"/admin/products/{p['id']}/stock-history")).json()["movements"]
    latest = [(m["reason"], m["change"], m["stockAfter"]) for m in history[:3]]
    assert latest == [("cancel", 3, 20), ("order", -3, 17), ("adjust", history[2]["change"], 20)]
    assert history[0]["orderId"] == order["id"] and history[1]["orderId"] == order["id"]
    assert history[2]["by"] == "Rooh & Clay Admin"


async def test_stale_stock_edit_is_refused(client):
    a = await _admin(client)
    await set_stock(a, "kali-bud-vase", 5)
    c = client()
    await register(c, "stale@example.com")
    p = await product(c, "kali-bud-vase")
    await c.req("POST", "/orders", order_body(p["id"], 1))  # sold while the admin's form was open

    stale = await set_stock(a, "kali-bud-vase", 5, expected=5)
    assert stale.status_code == 400 and "it is now 4" in stale.json()["error"]["message"]
    assert (await admin_product(a, "kali-bud-vase"))["stock"] == 4  # the sale was not undone
    assert (await set_stock(a, "kali-bud-vase", 6, expected=4)).status_code == 200


# ---------- database-level integrity & housekeeping ----------

async def test_database_rejects_inconsistent_order_totals():
    async with SessionLocal() as s:
        user_id = (await s.execute(select(User.id).limit(1))).scalar_one()
        s.add(Order(
            public_id="RC-FFFFFFFFFF", user_id=user_id, status="placed", subtotal_paise=1000, shipping_paise=99,
            total_paise=1, ship_name="x", ship_phone="9876543210", ship_line1="x", ship_city="x", ship_state="Delhi",
            ship_pincode="110003",
        ))
        with pytest.raises(IntegrityError, match="ck_orders_total_matches"):
            await s.commit()


async def test_expired_sessions_are_purged(client):
    c = client()
    await register(c, "sessions@example.com")
    async with SessionLocal() as s:
        user_id = (await s.execute(select(User.id).where(User.email == "sessions@example.com"))).scalar_one()
        s.add(RefreshToken(user_id=user_id, token_hash=uuid.uuid4().hex * 2, family=str(uuid.uuid4()),
                           expires_at=datetime.now(UTC) - timedelta(days=3)))
        await s.commit()
        removed = await purge_expired_sessions(s)
        assert removed >= 1
        live = (await s.execute(select(func.count()).where(RefreshToken.user_id == user_id))).scalar_one()
        assert live == 1  # the current (unexpired) session survives
    assert (await c.req("GET", "/auth/me")).status_code == 200
