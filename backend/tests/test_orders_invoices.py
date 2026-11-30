"""Invoices, order timeline, admin order detail and stock limits."""

import asyncio
import io

from pypdf import PdfReader

from test_api import SHIPPING, _admin, register


def pdf_text(data: bytes) -> str:
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(data)).pages)


async def place(c, product_slug="chai-kulhad-set", qty=1, **shipping):
    product = (await c.req("GET", f"/products/{product_slug}")).json()["product"]
    return await c.req("POST", "/orders", {
        "items": [{"productId": product["id"], "quantity": qty}],
        "shipping": {**SHIPPING, **shipping}, "paymentMethod": "cod",
    })


async def test_invoice_numbers_are_unique_and_consecutive_under_load(client):
    shoppers = [client() for _ in range(10)]
    await asyncio.gather(*(register(s, f"inv{i}@example.com") for i, s in enumerate(shoppers)))
    results = await asyncio.gather(*(place(s) for s in shoppers))
    assert all(r.status_code == 201 for r in results), [r.text for r in results if r.status_code != 201]
    numbers = [r.json()["order"]["invoice"]["number"] for r in results]
    assert len(set(numbers)) == 10
    assert len({n.split("/")[1] for n in numbers}) == 1
    assert all(n.startswith("RC/") and len(n) <= 16 for n in numbers)
    seq = sorted(int(n.split("/")[2]) for n in numbers)
    assert seq == list(range(seq[0], seq[0] + 10)), seq  # no gaps, no duplicates


async def test_invoice_pdf_download_and_access(client):
    c = client()
    await register(c, "invoice.owner@example.com", name="Meera Iyer")
    order = (await place(c)).json()["order"]
    url = f"/api/orders/{order['id']}/invoice"

    r = await c.http.get(url)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("attachment;")
    assert "Rooh-and-Clay-Invoice-RC-" in r.headers["content-disposition"]
    text = pdf_text(r.content)
    assert order["invoice"]["number"] in text
    # Bill-to uses the delivery name typed at checkout, plus the account's email.
    assert SHIPPING["name"] in text and "invoice.owner@example.com" in text
    assert "Chai Kulhad" in text and "Rupees" in text

    inline = await c.http.get(url + "?download=false")
    assert inline.headers["content-disposition"].startswith("inline;")

    other = client()
    await register(other, "invoice.snoop@example.com")
    assert (await other.http.get(url)).status_code == 404
    assert (await client().http.get(url)).status_code == 401
    assert (await (await _admin(client)).http.get(url)).status_code == 200


async def test_order_timeline_records_who_and_when(client):
    c = client()
    await register(c, "timeline@example.com")
    order = (await place(c)).json()["order"]
    assert [e["status"] for e in order["events"]] == ["placed"]
    assert order["events"][0]["by"] == "customer"

    a = await _admin(client)
    await a.req("PATCH", f"/admin/orders/{order['id']}", {"status": "confirmed"})
    events = (await a.req("GET", f"/admin/orders/{order['id']}")).json()["order"]["events"]
    assert [e["status"] for e in events] == ["placed", "confirmed"]
    assert events[1]["by"] == "admin" and events[1]["byName"] == "Rooh & Clay Admin"
    assert events[1]["at"] >= events[0]["at"]

    mine = (await c.req("GET", f"/orders/{order['id']}")).json()["order"]
    assert [e["status"] for e in mine["events"]] == ["placed", "confirmed"]


async def test_admin_order_detail(client):
    c = client()
    await register(c, "detail@example.com", name="Detail Shopper")
    await place(c)
    order = (await place(c, "rasoi-handi", 2)).json()["order"]

    a = await _admin(client)
    r = await a.req("GET", f"/admin/orders/{order['id']}")
    assert r.status_code == 200
    body = r.json()
    assert body["customer"]["email"] == "detail@example.com"
    assert body["customer"]["orderCount"] == 2
    assert body["order"]["next"] == ["confirmed", "cancelled"]
    item = body["order"]["items"][0]
    assert item["quantity"] == 2 and str(item["productId"]) in body["products"]
    assert isinstance(body["invoiceMissing"], list)

    assert (await c.req("GET", f"/admin/orders/{order['id']}")).status_code == 403
    assert (await a.req("GET", "/admin/orders/RC-0000000000")).status_code == 404


async def test_invoice_settings_validation_and_snapshot(client):
    a = await _admin(client)
    current = (await a.req("GET", "/admin/settings/invoice")).json()
    assert current["settings"]["businessName"] == "Rooh & Clay"

    bad = await a.req("PUT", "/admin/settings/invoice", {"businessName": "Rooh & Clay", "pincode": "12345"})
    assert bad.status_code == 400 and bad.json()["error"]["fields"][0]["path"] == "pincode"
    bad_state = await a.req("PUT", "/admin/settings/invoice", {"businessName": "Rooh & Clay", "state": "Narnia"})
    assert bad_state.status_code == 400

    first = {
        "businessName": "Rooh & Clay", "addressLine1": "12 Artisans Lane", "city": "New Delhi",
        "state": "nct of delhi", "pincode": "110024", "phone": "+91 98765 43210", "email": "Hello@RoohAndClay.in",
    }
    saved = (await a.req("PUT", "/admin/settings/invoice", first)).json()
    assert saved["settings"]["state"] == "Delhi"
    assert saved["settings"]["email"] == "hello@roohandclay.in"
    assert saved["missing"] == []

    c = client()
    await register(c, "snapshot@example.com")
    order = (await place(c)).json()["order"]

    # Changing the business address later must not rewrite an invoice that was already issued.
    await a.req("PUT", "/admin/settings/invoice", {**first, "addressLine1": "99 New Studio Road"})
    text = pdf_text((await c.http.get(f"/api/orders/{order['id']}/invoice")).content)
    assert "12 Artisans Lane" in text and "99 New Studio Road" not in text

    customer = client()
    await register(customer, "settings.snoop@example.com")
    assert (await customer.req("GET", "/admin/settings/invoice")).status_code == 403


async def test_stock_limits_are_exposed_and_enforced(client):
    a = await _admin(client)
    pillar = (await client().req("GET", "/products/stambh-pillar-candle")).json()["product"]
    assert pillar["maxQuantity"] == 10  # plenty in stock: capped at the per-order limit, real stock not revealed

    products = (await a.req("GET", "/admin/products")).json()["products"]
    p = next(x for x in products if x["slug"] == "stambh-pillar-candle")
    form = {
        "categorySlug": p["category"]["slug"], "name": p["name"], "slug": p["slug"], "short": p["short"],
        "description": p["description"], "pricePaise": p["pricePaise"], "stock": 3, "art": p["art"],
        "palette": p["palette"],
    }
    assert (await a.req("PUT", f"/admin/products/{p['id']}", form)).status_code == 200

    live = (await client().req("GET", f"/stock?ids={p['id']},999999")).json()["products"]
    assert live == [{
        "id": p["id"], "name": p["name"], "available": True, "inStock": True, "maxQuantity": 3,
        "pricePaise": p["pricePaise"], "compareAtPaise": p["compareAtPaise"],
    }]
    assert (await client().req("GET", "/stock?ids=1,2,abc")).status_code == 400

    c = client()
    await register(c, "cap@example.com")
    over = await c.req("POST", "/orders", {
        "items": [{"productId": p["id"], "quantity": 4}], "shipping": SHIPPING, "paymentMethod": "cod",
    })
    assert over.status_code == 409 and "Only 3 left" in over.json()["error"]["message"]

    jar = (await c.req("GET", "/products/signature-lau-jar")).json()["product"]
    custom = {"size": "petite", "scent": "mogra", "waxColour": "ivory", "label": "", "giftWrap": False}
    too_many = await c.req("POST", "/orders", {"items": [
        {"productId": jar["id"], "quantity": 6, "customization": custom},
        {"productId": jar["id"], "quantity": 5, "customization": {**custom, "scent": "chai"}},
    ], "shipping": SHIPPING, "paymentMethod": "cod"})
    assert too_many.status_code == 400 and "up to 10" in too_many.json()["error"]["message"]
