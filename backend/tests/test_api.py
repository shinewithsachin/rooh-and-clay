import asyncio

from conftest import ADMIN_PASSWORD

SHIPPING = {
    "name": "Asha Verma", "phone": "9876543210", "line1": "12 Lodhi Road",
    "city": "New Delhi", "state": "Delhi", "pincode": "110003",
}


async def register(c, email, password="mitti1234", name="Shopper"):
    return await c.req("POST", "/auth/register", {"name": name, "email": email, "password": password})


# ---------- catalogue ----------

async def test_health(client):
    r = await client().req("GET", "/health")
    assert r.status_code == 200 and r.json()["ok"] is True


async def test_collections_and_security_headers(client):
    r = await client().req("GET", "/categories")
    assert r.status_code == 200
    assert [c["slug"] for c in r.json()["categories"]] == ["shila", "lau", "mrittika"]
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-frame-options"] == "DENY"


async def test_filter_search_and_no_stock_leak(client):
    c = client()
    r = await c.req("GET", "/products?category=lau")
    products = r.json()["products"]
    assert len(products) == 6
    assert all(p["category"]["slug"] == "lau" and "stock" not in p for p in products)

    s = await c.req("GET", "/products?q=kulhad")
    assert s.json()["products"][0]["slug"] == "chai-kulhad-set"
    # LIKE wildcards are escaped, so "%" is a literal search, not "match everything".
    assert (await c.req("GET", "/products?q=%25")).json()["total"] == 0
    assert (await c.req("GET", "/products?sort=DROP TABLE")).status_code == 400


async def test_product_detail_and_404(client):
    c = client()
    assert (await c.req("GET", "/products/rasoi-handi")).status_code == 200
    r = await c.req("GET", "/products/does-not-exist")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


# ---------- authentication ----------

async def test_register_me_logout(client):
    c = client()
    r = await register(c, "Asha@Example.com", name="Asha")
    assert r.status_code == 201
    assert r.json()["user"] == {**r.json()["user"], "email": "asha@example.com", "role": "customer"}
    assert {"rc_at", "rc_rt"} <= set(c.http.cookies.keys())

    assert (await c.req("GET", "/auth/me")).status_code == 200
    assert (await c.req("POST", "/auth/logout")).status_code == 204
    assert (await c.req("GET", "/auth/me")).status_code == 401


async def test_weak_password_and_duplicate_email(client):
    weak = await register(client(), "ravi@example.com", password="short")
    assert weak.status_code == 400 and weak.json()["error"]["code"] == "VALIDATION_FAILED"
    assert weak.json()["error"]["fields"][0]["path"] == "password"
    assert (await register(client(), "ASHA@example.com")).status_code == 409


async def test_wrong_password_is_generic_then_locks(client):
    await register(client(), "lock@example.com")
    for _ in range(5):
        r = await client().req("POST", "/auth/login", {"email": "lock@example.com", "password": "wrongpass1"})
        assert r.json()["error"]["code"] == "INVALID_CREDENTIALS"
    locked = await client().req("POST", "/auth/login", {"email": "lock@example.com", "password": "mitti1234"})
    assert locked.json()["error"]["code"] == "ACCOUNT_LOCKED"


async def test_refresh_rotation_and_reuse_detection(client):
    c = client()
    await register(c, "rotate@example.com")
    stolen = c.http.cookies.get("rc_rt")

    assert (await c.req("POST", "/auth/refresh")).status_code == 200
    assert c.http.cookies.get("rc_rt") != stolen

    attacker = client()
    attacker.http.cookies.set("rc_rt", stolen, path="/api/auth")
    assert (await attacker.req("POST", "/auth/refresh")).status_code == 401
    # Replaying the stolen token revoked the whole family, so the real session is gone too.
    assert (await c.req("POST", "/auth/refresh")).status_code == 401


async def test_csrf_guard(client):
    no_header = await client().req("POST", "/auth/logout", headers={"x-requested-with": ""})
    assert no_header.status_code == 403
    evil = await client().req("POST", "/auth/logout", headers={"origin": "https://evil.example"})
    assert evil.status_code == 403


# ---------- orders & authorisation ----------

async def _login_customer(client):
    c = client()
    r = await c.req("POST", "/auth/login", {"email": "cust@example.com", "password": "mitti1234"})
    if r.status_code != 200:
        await register(c, "cust@example.com", name="Cust")
    return c


async def test_guests_cannot_order_customers_cannot_admin(client):
    assert (await client().req("POST", "/orders", {})).status_code == 401
    c = await _login_customer(client)
    assert (await c.req("GET", "/admin/stats")).status_code == 403


async def test_server_prices_order_and_rejects_client_prices(client):
    c = await _login_customer(client)
    jar = (await c.req("GET", "/products/signature-lau-jar")).json()["product"]
    handi = (await c.req("GET", "/products/rasoi-handi")).json()["product"]

    r = await c.req("POST", "/orders", {
        "items": [
            {"productId": jar["id"], "quantity": 2, "customization": {
                "size": "classic", "scent": "gulab-oud", "waxColour": "sage", "label": "Asha ♥ Ravi", "giftWrap": True}},
            {"productId": handi["id"], "quantity": 1},
        ],
        "shipping": SHIPPING, "paymentMethod": "cod",
    })
    assert r.status_code == 201, r.text
    order = r.json()["order"]
    unit = 89900 + 30000 + 15000 + 14900
    assert order["items"][0]["unitPricePaise"] == unit
    assert order["subtotalPaise"] == unit * 2 + 129900
    assert order["shippingPaise"] == 0
    assert order["items"][0]["customization"]["label"] == "Asha ♥ Ravi"

    tampered = await c.req("POST", "/orders", {
        "items": [{"productId": handi["id"], "quantity": 1, "pricePaise": 1}], "shipping": SHIPPING, "paymentMethod": "cod",
    })
    assert tampered.status_code == 400


async def test_friendly_field_errors(client):
    c = await _login_customer(client)
    r = await c.req("POST", "/orders", {
        "items": [{"productId": 1, "quantity": 1}], "shipping": {**SHIPPING, "phone": "12345"}, "paymentMethod": "cod",
    })
    assert r.status_code == 400
    assert r.json()["error"]["fields"][0] == {"path": "shipping.phone", "message": "Enter a valid 10-digit mobile number"}


async def test_never_oversells_and_cancel_restocks(client):
    c = await _login_customer(client)
    dahi = (await c.req("GET", "/products/dahi-handi")).json()["product"]  # seeded stock: 2
    order = lambda q: c.req("POST", "/orders", {  # noqa: E731
        "items": [{"productId": dahi["id"], "quantity": q}], "shipping": SHIPPING, "paymentMethod": "cod"})

    assert (await order(3)).status_code == 409
    ok = await order(2)
    assert ok.status_code == 201
    assert (await order(1)).status_code == 409

    cancel = await c.req("POST", f"/orders/{ok.json()['order']['id']}/cancel")
    assert cancel.json()["order"]["status"] == "cancelled"
    assert (await order(1)).status_code == 201


async def test_concurrent_buyers_never_oversell(client):
    """Ten shoppers race for the last 3 tapers at once; Postgres row locks must allow exactly 3."""
    admin = client()
    await admin.req("POST", "/auth/login", {"email": "admin@example.com", "password": ADMIN_PASSWORD})
    taper = (await admin.req("GET", "/products/jodi-ribbed-tapers")).json()["product"]  # seeded stock: 3

    shoppers = [client() for _ in range(10)]
    await asyncio.gather(*(register(s, f"racer{i}@example.com") for i, s in enumerate(shoppers)))
    results = await asyncio.gather(*(
        s.req("POST", "/orders", {"items": [{"productId": taper["id"], "quantity": 1}],
                                  "shipping": SHIPPING, "paymentMethod": "cod"})
        for s in shoppers
    ))
    codes = sorted(r.status_code for r in results)
    assert codes.count(201) == 3 and codes.count(409) == 7, codes

    stock = next(p["stock"] for p in (await admin.req("GET", "/admin/products")).json()["products"] if p["id"] == taper["id"])
    assert stock == 0


async def test_customers_cannot_read_others_orders(client):
    owner = await _login_customer(client)
    order_id = (await owner.req("GET", "/orders")).json()["orders"][0]["id"]
    other = client()
    await register(other, "other@example.com")
    assert (await other.req("GET", f"/orders/{order_id}")).status_code == 404


async def test_admin_products_and_order_flow(client):
    a = client()
    login = await a.req("POST", "/auth/login", {"email": "admin@example.com", "password": ADMIN_PASSWORD})
    assert login.json()["user"]["role"] == "admin"

    stats = (await a.req("GET", "/admin/stats")).json()
    assert stats["revenuePaise"] > 0 and len(stats["byCategory"]) == 3

    created = await a.req("POST", "/admin/products", {
        "categorySlug": "shila", "name": "Test Tray", "slug": "test-tray", "short": "A test",
        "description": "A test tray", "pricePaise": 50000, "stock": 5,
    })
    assert created.status_code == 201, created.text
    pid = created.json()["product"]["id"]
    assert (await client().req("GET", "/products/test-tray")).status_code == 200

    dup = await a.req("POST", "/admin/products", {
        "categorySlug": "shila", "name": "Dup", "slug": "test-tray", "short": "Duplicate", "description": "dup",
        "pricePaise": 50000, "stock": 1,
    })
    assert dup.status_code == 409

    assert (await a.req("DELETE", f"/admin/products/{pid}")).status_code == 204
    assert (await client().req("GET", "/products/test-tray")).status_code == 404

    placed = (await a.req("GET", "/admin/orders?status=placed")).json()["orders"]
    oid = placed[0]["id"]
    assert (await a.req("PATCH", f"/admin/orders/{oid}", {"status": "delivered"})).status_code == 409
    moved = await a.req("PATCH", f"/admin/orders/{oid}", {"status": "confirmed"})
    assert moved.json()["order"]["status"] == "confirmed"
    assert moved.json()["order"]["next"] == ["shipped", "cancelled"]


# ---------- product photos ----------

def _png(width=800, height=600, colour=(196, 106, 69)) -> bytes:
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (width, height), colour).save(buf, "PNG")
    return buf.getvalue()


async def _admin(client):
    a = client()
    await a.req("POST", "/auth/login", {"email": "admin@example.com", "password": ADMIN_PASSWORD})
    return a


async def test_photo_upload_is_reencoded_and_served(client):
    from app.db import SessionLocal
    from app.models import Media

    a = await _admin(client)
    r = await a.http.post("/api/admin/uploads", files={"file": ("vase.png", _png(), "image/png")})
    assert r.status_code == 201, r.text
    url = r.json()["url"]
    assert url.startswith("/uploads/products/") and url.endswith(".webp")
    assert r.json()["width"] == 800

    # Both sizes are stored in the database (hosts like Render free have no persistent disk).
    name = url.rsplit("/", 1)[-1]
    async with SessionLocal() as session:
        full = await session.get(Media, f"products/{name}")
        small = await session.get(Media, f"products/{name.replace('.webp', '-sm.webp')}")
    assert full is not None and full.data[8:12] == b"WEBP" and small is not None

    served = await a.http.get(url)
    assert served.status_code == 200 and served.headers["content-type"] == "image/webp"
    assert "immutable" in served.headers["cache-control"]
    assert served.headers["cdn-cache-control"] == served.headers["cache-control"]  # lets Vercel's CDN keep it
    assert (await a.http.get(url.replace(".webp", "-sm.webp"))).status_code == 200
    for bad in ("/uploads/products/" + "0" * 32 + ".webp", "/uploads/products/vase.html", "/uploads/secrets/" + "a" * 32 + ".webp"):
        assert (await a.http.get(bad)).status_code == 404

    # Attach it (plus an external link) to a product and read it back from the public API.
    created = await a.req("POST", "/admin/products", {
        "categorySlug": "shila", "name": "Photo Vase", "slug": "photo-vase", "short": "With photos",
        "description": "A vase with real photos", "pricePaise": 99900, "stock": 3,
        "images": [url, "https://images.example.com/vase-side.jpg"],
    })
    assert created.status_code == 201, created.text
    public = (await client().req("GET", "/products/photo-vase")).json()["product"]
    assert public["imageUrl"] == url and len(public["images"]) == 2


async def test_photo_upload_rejects_bad_input(client):
    a = await _admin(client)
    fake = await a.http.post("/api/admin/uploads", files={"file": ("evil.png", b"<script>alert(1)</script>", "image/png")})
    assert fake.status_code == 400 and "image" in fake.json()["error"]["message"]

    tiny = await a.http.post("/api/admin/uploads", files={"file": ("tiny.png", _png(50, 50), "image/png")})
    assert tiny.status_code == 400

    huge = await a.http.post("/api/admin/uploads", files={"file": ("big.bin", b"0" * (11 * 1024 * 1024), "image/png")})
    assert huge.status_code == 413

    bad_link = await a.req("POST", "/admin/products", {
        "categorySlug": "shila", "name": "Bad", "slug": "bad-photo", "short": "Bad link", "description": "x y",
        "pricePaise": 1000, "stock": 1, "images": ["javascript:alert(1)"],
    })
    assert bad_link.status_code == 400


async def test_customers_cannot_upload(client):
    c = await _login_customer(client)
    r = await c.http.post("/api/admin/uploads", files={"file": ("p.png", _png(), "image/png")})
    assert r.status_code == 403


async def test_oversized_json_body_rejected(client):
    r = await client().req("POST", "/auth/login", {"email": "a@example.com", "password": "x" * 100_000})
    assert r.status_code == 413


async def test_streamed_body_without_length_is_capped(client):
    async def chunks():
        for _ in range(200):
            yield b"x" * 1024  # 200 KB, streamed with no Content-Length header

    c = client()
    r = await c.http.post("/api/auth/login", content=chunks(), headers={"content-type": "application/json"})
    assert "content-length" not in {k.lower() for k in r.request.headers}
    assert r.status_code == 413


# ---------- PIN code lookup ----------

async def test_pincode_lookup(client):
    c = client()
    r = await c.req("GET", "/pincodes/110003")
    assert r.status_code == 200 and "max-age" in r.headers["cache-control"]
    body = r.json()
    assert body["found"] is True and body["state"] == "Delhi" and body["city"] == "Delhi"
    assert "Lodi Road" in body["localities"]

    mumbai = (await c.req("GET", "/pincodes/400050")).json()
    assert (mumbai["city"], mumbai["state"]) == ("Mumbai", "Maharashtra")

    # India Post's internal test office is excluded, so 999999 is simply unknown (not an error).
    unknown = await c.req("GET", "/pincodes/999999")
    assert unknown.status_code == 200 and unknown.json() == {"pincode": "999999", "found": False}

    for bad in ["12345", "011000", "abcdef", "1100031"]:
        assert (await c.req("GET", f"/pincodes/{bad}")).status_code == 400, bad


async def test_order_rejects_pin_state_mismatch(client):
    c = await _login_customer(client)
    handi = (await c.req("GET", "/products/rasoi-handi")).json()["product"]
    r = await c.req("POST", "/orders", {
        "items": [{"productId": handi["id"], "quantity": 1}],
        "shipping": {**SHIPPING, "pincode": "110003", "state": "Maharashtra"}, "paymentMethod": "cod",
    })
    assert r.status_code == 400
    assert r.json()["error"]["fields"][0]["path"] == "shipping.state"
    assert "is in Delhi" in r.json()["error"]["message"]


async def test_order_state_names_are_normalised(client):
    c = await _login_customer(client)
    handi = (await c.req("GET", "/products/rasoi-handi")).json()["product"]
    ok = await c.req("POST", "/orders", {
        "items": [{"productId": handi["id"], "quantity": 1}],
        "shipping": {**SHIPPING, "state": "NCT of Delhi"}, "paymentMethod": "cod",
    })
    assert ok.status_code == 201, ok.text
    assert ok.json()["order"]["shipping"]["state"] == "Delhi"

    bad = await c.req("POST", "/orders", {
        "items": [{"productId": handi["id"], "quantity": 1}],
        "shipping": {**SHIPPING, "state": "Narnia"}, "paymentMethod": "cod",
    })
    assert bad.status_code == 400 and bad.json()["error"]["fields"][0]["path"] == "shipping.state"


async def test_unknown_pin_never_blocks_an_order(client):
    c = await _login_customer(client)
    handi = (await c.req("GET", "/products/rasoi-handi")).json()["product"]
    r = await c.req("POST", "/orders", {
        "items": [{"productId": handi["id"], "quantity": 1}],
        "shipping": {**SHIPPING, "pincode": "999999", "state": "Goa"}, "paymentMethod": "cod",
    })
    assert r.status_code == 201, r.text
