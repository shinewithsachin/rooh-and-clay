"""Product discounts (MRP), coupons, UPI payments, shipping settings, password reset, emails and SEO files."""

import asyncio
import email
import os
import re
from datetime import UTC, datetime, timedelta
from email import policy
from pathlib import Path

import pytest

from conftest import ADMIN_PASSWORD
from test_api import SHIPPING, _admin, register
from test_fulfilment import set_stock
from test_orders_invoices import pdf_text
from test_reviews import _deliver

SLUG = "parosa-serving-platter"
DEFAULT_CHECKOUT = {"upiId": "", "payeeName": "", "codEnabled": True, "shippingFeePaise": 9900, "freeShippingAbovePaise": 199900}


def outbox(to: str) -> list[email.message.EmailMessage]:
    folder = Path(os.environ["OUTBOX_DIR"])
    msgs = [email.message_from_bytes(p.read_bytes(), policy=policy.default) for p in sorted(folder.glob("*.eml"))]
    return [m for m in msgs if m["To"] == to]


def body_text(msg) -> str:
    return msg.get_body(preferencelist=("plain",)).get_content()


async def _product(c, slug=SLUG):
    return (await c.req("GET", f"/products/{slug}")).json()["product"]


def _bag(pid, qty=1):
    return [{"productId": pid, "quantity": qty}]


async def _order(c, pid, qty=1, **extra):
    return await c.req("POST", "/orders", {"items": _bag(pid, qty), "shipping": SHIPPING, "paymentMethod": "cod", **extra})


async def _coupon(a, **fields):
    body = {"code": "TEST10", "kind": "percent", "value": 10, **fields}
    r = await a.req("POST", "/admin/coupons", body)
    assert r.status_code == 201, r.text
    return r.json()["coupon"]


async def _customer(client, email_addr, name="Neha Shah"):
    c = client()
    assert (await register(c, email_addr, name=name)).status_code == 201
    return c


@pytest.fixture
async def shop(client):
    """Admin client with plenty of stock, and checkout settings put back afterwards."""
    a = await _admin(client)
    await set_stock(a, SLUG, 100)
    yield a
    await a.req("PUT", "/admin/settings/checkout", DEFAULT_CHECKOUT)


# ---------- product discounts ----------

async def test_mrp_shows_a_discount_and_must_be_above_the_price(client, shop):
    a = shop
    p = await _product(client(), "chai-kulhad-set")
    admin_p = next(x for x in (await a.req("GET", "/admin/products")).json()["products"] if x["slug"] == "chai-kulhad-set")
    form = {
        "categorySlug": admin_p["category"]["slug"], "name": admin_p["name"], "slug": admin_p["slug"], "short": admin_p["short"],
        "description": admin_p["description"], "stock": admin_p["stock"], "art": admin_p["art"], "palette": admin_p["palette"],
        "images": admin_p["images"], "customizable": admin_p["customizable"],
    }
    bad = await a.req("PUT", f"/admin/products/{p['id']}", {**form, "pricePaise": 50000, "compareAtPaise": 50000})
    assert bad.status_code == 400 and bad.json()["error"]["fields"][0]["path"] == "compareAtPaise"

    ok = await a.req("PUT", f"/admin/products/{p['id']}", {**form, "pricePaise": 44900, "compareAtPaise": 59900})
    assert ok.status_code == 200, ok.text
    public = await _product(client(), "chai-kulhad-set")
    assert public["compareAtPaise"] == 59900 and public["discountPercent"] == 25  # 150/599 = 25.04% -> 25
    listed = (await client().req("GET", "/products?category=mrittika&limit=48")).json()["products"]
    assert next(x for x in listed if x["slug"] == "chai-kulhad-set")["discountPercent"] == 25
    await a.req("PUT", f"/admin/products/{p['id']}", {**form, "pricePaise": 44900, "compareAtPaise": None})


# ---------- coupons ----------

async def test_coupon_admin_validation_and_access(client, shop):
    a = shop
    assert (await a.req("POST", "/admin/coupons", {"code": "BIG", "kind": "percent", "value": 95})).status_code == 400
    bad_dates = await a.req("POST", "/admin/coupons", {
        "code": "DATES", "kind": "flat", "value": 10000,
        "startsAt": "2026-10-10T00:00:00Z", "endsAt": "2026-10-01T00:00:00Z",
    })
    assert bad_dates.status_code == 400 and bad_dates.json()["error"]["fields"][0]["path"] == "endsAt"
    assert (await a.req("POST", "/admin/coupons", {"code": "no spaces!", "kind": "flat", "value": 100})).status_code == 400

    made = await _coupon(a, code="Diwali15", value=15)
    assert made["code"] == "DIWALI15"  # codes are stored in capitals
    dupe = await a.req("POST", "/admin/coupons", {"code": "diwali15", "kind": "flat", "value": 100})
    assert dupe.status_code == 400 and dupe.json()["error"]["fields"][0]["path"] == "code"

    c = await _customer(client, "nosy-coupons@example.com")
    assert (await c.req("GET", "/admin/coupons")).status_code == 403
    assert (await c.req("POST", "/admin/coupons", {"code": "FREE", "kind": "flat", "value": 100})).status_code == 403


async def test_coupon_discount_rules_and_order_totals(client, shop):
    a = shop
    await _coupon(a, code="SAVE10", value=10, maxDiscountPaise=50000, minOrderPaise=100000, description="10% off orders over ₹1,000")
    c = await _customer(client, "coupon-shopper@example.com")
    p = await _product(c)
    price = p["pricePaise"]

    small = await c.req("POST", "/coupons/check", {"code": "save10", "items": _bag(p["id"], 1)})
    if price < 100000:
        assert small.status_code == 400 and "more to use this code" in small.json()["error"]["message"]

    qty = -(-100000 // price)  # enough for the minimum order
    check = await c.req("POST", "/coupons/check", {"code": "save10", "items": _bag(p["id"], qty)})
    assert check.status_code == 200, check.text
    subtotal = price * qty
    expected = min(subtotal * 10 // 100 // 100 * 100, 50000)  # whole rupees, capped at ₹500
    assert check.json()["discountPaise"] == expected

    placed = await _order(c, p["id"], qty, couponCode=" save10 ")
    assert placed.status_code == 201, placed.text
    order = placed.json()["order"]
    assert order["couponCode"] == "SAVE10" and order["discountPaise"] == expected
    assert order["totalPaise"] == order["subtotalPaise"] + order["shippingPaise"] - expected
    # Shipping is worked out on the value before the coupon.
    assert order["shippingPaise"] == (0 if subtotal >= 199900 else 9900)

    pdf = pdf_text((await c.http.get(f"/api/orders/{order['id']}/invoice")).content)
    assert "Discount (SAVE10)" in pdf

    again = await _order(c, p["id"], qty, couponCode="SAVE10")
    assert again.status_code == 400 and "already used" in again.json()["error"]["message"]
    # Cancelling gives the use back.
    assert (await c.req("POST", f"/orders/{order['id']}/cancel")).status_code == 200
    assert (await c.req("POST", "/coupons/check", {"code": "SAVE10", "items": _bag(p["id"], qty)})).status_code == 200

    listed = next(x for x in (await a.req("GET", "/admin/coupons")).json()["coupons"] if x["code"] == "SAVE10")
    assert listed["used"] == 0 and listed["headline"] == "10% off (up to ₹500)"


async def test_coupon_dates_activity_and_first_order(client, shop):
    a = shop
    now = datetime.now(UTC)
    await _coupon(a, code="LATER", startsAt=(now + timedelta(days=2)).isoformat())
    await _coupon(a, code="OVER", endsAt=(now - timedelta(minutes=1)).isoformat(), startsAt=(now - timedelta(days=3)).isoformat())
    off = await _coupon(a, code="PAUSED", isActive=False)
    await _coupon(a, code="FIRSTBUY", firstOrderOnly=True, kind="flat", value=10000)

    c = await _customer(client, "dates@example.com")
    p = await _product(c)

    async def msg(code):
        r = await c.req("POST", "/coupons/check", {"code": code, "items": _bag(p["id"], 2)})
        return r.status_code, r.json().get("error", {}).get("message", "")

    assert (await msg("LATER")) == (400, "This code isn't active yet.")
    assert (await msg("OVER")) == (400, "This code has expired.")
    assert (await msg("PAUSED"))[0] == 400 and "isn't valid" in (await msg("PAUSED"))[1]
    assert (await msg("NOPE"))[0] == 400
    assert (await msg("FIRSTBUY"))[0] == 200

    assert (await _order(c, p["id"], 1)).status_code == 201
    assert (await msg("FIRSTBUY")) == (400, "This code is for your first order only.")
    assert off["isActive"] is False


async def test_limited_coupon_is_never_overused(client, shop):
    a = shop
    await _coupon(a, code="LASTONE", usageLimit=1, kind="flat", value=5000)
    shoppers = [await _customer(client, f"race{i}@example.com") for i in range(4)]
    pid = (await _product(shoppers[0]))["id"]
    results = await asyncio.gather(*[_order(c, pid, 1, couponCode="LASTONE") for c in shoppers])
    codes = sorted(r.status_code for r in results)
    assert codes == [201, 400, 400, 400], codes
    assert all("fully used" in r.json()["error"]["message"] for r in results if r.status_code == 400)


async def test_public_offers_list_only_live_public_codes(client, shop):
    a = shop
    await _coupon(a, code="WELCOME10", isPublic=True, firstOrderOnly=True, description="10% off your first order")
    await _coupon(a, code="SECRET20", value=20)
    offers = (await client().req("GET", "/offers")).json()["offers"]
    codes = [o["code"] for o in offers]
    assert "WELCOME10" in codes and "SECRET20" not in codes
    welcome = next(o for o in offers if o["code"] == "WELCOME10")
    assert welcome["description"] == "10% off your first order" and welcome["conditions"] == "first order only"


# ---------- payments and shipping ----------

async def test_shipping_and_payment_settings(client, shop):
    a = shop
    no_way = await a.req("PUT", "/admin/settings/checkout", {**DEFAULT_CHECKOUT, "codEnabled": False})
    assert no_way.status_code == 400 and no_way.json()["error"]["fields"][0]["path"] == "upiId"
    bad_upi = await a.req("PUT", "/admin/settings/checkout", {**DEFAULT_CHECKOUT, "upiId": "not a upi id"})
    assert bad_upi.status_code == 400

    c = await _customer(client, "upi-shopper@example.com")
    p = await _product(c)
    early = await c.req("POST", "/orders", {"items": _bag(p["id"]), "shipping": SHIPPING, "paymentMethod": "upi"})
    assert early.status_code == 400 and early.json()["error"]["fields"][0]["path"] == "paymentMethod"

    saved = await a.req("PUT", "/admin/settings/checkout", {
        "upiId": "roohandclay@okaxis", "payeeName": "Rooh & Clay", "codEnabled": False,
        "shippingFeePaise": 14900, "freeShippingAbovePaise": None,
    })
    assert saved.status_code == 200, saved.text
    store = (await client().req("GET", "/store")).json()["store"]
    assert store["paymentMethods"] == ["upi"] and store["shippingFeePaise"] == 14900 and store["freeShippingAbovePaise"] is None

    cod = await _order(c, p["id"])
    assert cod.status_code == 400 and cod.json()["error"]["fields"][0]["path"] == "paymentMethod"
    placed = await c.req("POST", "/orders", {"items": _bag(p["id"], 3), "shipping": SHIPPING, "paymentMethod": "upi"})
    assert placed.status_code == 201, placed.text
    order = placed.json()["order"]
    assert order["shippingPaise"] == 14900 and order["payment"] == {"status": "pending", "paidAt": None, "reference": None}

    upi = await c.req("GET", f"/orders/{order['id']}/upi")
    assert upi.status_code == 200, upi.text
    link = upi.json()["link"]
    assert link.startswith("upi://pay?pa=roohandclay@okaxis&pn=Rooh%20%26%20Clay&am=")
    assert f"am={order['totalPaise'] / 100:.2f}" in link and f"Order%20{order['id']}" in link
    assert upi.json()["qr"].startswith("data:image/svg+xml;base64,")
    stranger = await _customer(client, "not-mine@example.com")
    assert (await stranger.req("GET", f"/orders/{order['id']}/upi")).status_code == 404

    assert (await c.req("POST", f"/orders/{order['id']}/payment", {"reference": "12 34"})).status_code == 400
    reported = await c.req("POST", f"/orders/{order['id']}/payment", {"reference": "412345678901"})
    assert reported.json()["order"]["payment"]["reference"] == "412345678901"

    assert (await c.req("POST", f"/admin/orders/{order['id']}/paid")).status_code == 403
    paid = await a.req("POST", f"/admin/orders/{order['id']}/paid")
    assert paid.json()["order"]["payment"]["status"] == "paid"
    assert (await c.req("GET", f"/orders/{order['id']}/upi")).status_code == 409  # nothing left to pay
    pdf = pdf_text((await c.http.get(f"/api/orders/{order['id']}/invoice")).content)
    assert "UPI (paid)" in pdf and "AMOUNT PAID" in pdf


async def test_cash_on_delivery_counts_as_paid_once_delivered(client, shop):
    a = shop
    c = await _customer(client, "cod-paid@example.com")
    order = (await _order(c, (await _product(c))["id"])).json()["order"]
    assert order["payment"]["status"] == "cod"
    await _deliver(a, order["id"])
    after = (await c.req("GET", f"/orders/{order['id']}")).json()["order"]
    assert after["payment"]["status"] == "paid" and after["payment"]["paidAt"]


# ---------- emails ----------

async def test_order_placed_and_shipped_emails(client, shop):
    a = shop
    c = await _customer(client, "mail-me@example.com", name="Kabir Das")
    order = (await _order(c, (await _product(c))["id"])).json()["order"]
    placed = outbox("mail-me@example.com")
    assert len(placed) == 1 and order["id"] in placed[0]["Subject"]
    assert "Hi Kabir" in body_text(placed[0]) and "record a video" in body_text(placed[0])
    assert f"https://shop.example/account/orders/{order['id']}" in body_text(placed[0])

    url = f"/admin/orders/{order['id']}"
    await a.req("PATCH", url, {"status": "confirmed"})
    await a.req("PATCH", url, {"status": "shipped", "shipment": {"courier": "India Post (Speed Post)", "trackingNumber": "EE111222333IN"}})
    shipped = outbox("mail-me@example.com")[-1]
    assert "on its way" in shipped["Subject"] and "EE111222333IN" in body_text(shipped)


# ---------- password reset ----------

async def test_password_reset_flow(client):
    c = await _customer(client, "forgetful@example.com", name="Ira Sen")
    other_device = client()
    await other_device.req("POST", "/auth/login", {"email": "forgetful@example.com", "password": "mitti1234"})

    unknown = await client().req("POST", "/auth/forgot", {"email": "nobody@example.com"})
    known = await client().req("POST", "/auth/forgot", {"email": "Forgetful@Example.com"})
    assert unknown.status_code == known.status_code == 200 and unknown.json() == known.json()  # no account discovery
    assert outbox("nobody@example.com") == []

    msg = outbox("forgetful@example.com")[-1]
    link = re.search(r"https://shop\.example/reset-password\?token=([A-Za-z0-9_-]+)", body_text(msg))
    assert link, body_text(msg)
    token = link.group(1)

    weak = await client().req("POST", "/auth/reset", {"token": token, "password": "short"})
    assert weak.status_code == 400
    fresh = client()
    done = await fresh.req("POST", "/auth/reset", {"token": token, "password": "newclay2026"})
    assert done.status_code == 200 and done.json()["user"]["email"] == "forgetful@example.com"
    assert (await fresh.req("GET", "/auth/me")).status_code == 200  # signed in straight away

    assert (await client().req("POST", "/auth/reset", {"token": token, "password": "another2026"})).status_code == 400
    assert (await other_device.req("POST", "/auth/refresh")).status_code == 401  # other devices signed out
    assert (await client().req("POST", "/auth/login", {"email": "forgetful@example.com", "password": "mitti1234"})).status_code == 401
    assert (await client().req("POST", "/auth/login", {"email": "forgetful@example.com", "password": "newclay2026"})).status_code == 200


async def test_only_the_newest_reset_link_works(client):
    await _customer(client, "twolinks@example.com")
    await client().req("POST", "/auth/forgot", {"email": "twolinks@example.com"})
    await client().req("POST", "/auth/forgot", {"email": "twolinks@example.com"})
    tokens = [re.search(r"token=([A-Za-z0-9_-]+)", body_text(m)).group(1) for m in outbox("twolinks@example.com")]
    assert len(tokens) == 2
    assert (await client().req("POST", "/auth/reset", {"token": tokens[0], "password": "firstlink1"})).status_code == 400
    assert (await client().req("POST", "/auth/reset", {"token": tokens[1], "password": "secondlink2"})).status_code == 200


# ---------- search engines ----------

async def test_robots_and_sitemap(client):
    robots = await client().http.get("/robots.txt")
    assert robots.status_code == 200 and "Sitemap: https://shop.example/sitemap.xml" in robots.text
    assert "Disallow: /admin" in robots.text
    sitemap = await client().http.get("/sitemap.xml")
    assert sitemap.status_code == 200 and sitemap.headers["content-type"].startswith("application/xml")
    assert "<loc>https://shop.example/product/chai-kulhad-set</loc>" in sitemap.text
    assert "<loc>https://shop.example/collections/lau</loc>" in sitemap.text


def test_link_previews_get_absolute_image_urls():
    from app.seo import with_site_url

    html = with_site_url('<meta property="og:image" content="/brand/og.png" />')
    assert html == '<meta property="og:image" content="https://shop.example/brand/og.png" />'
    _ = ADMIN_PASSWORD  # the admin fixture module must be importable alongside these tests
