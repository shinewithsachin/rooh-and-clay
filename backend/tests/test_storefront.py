"""Storefront settings (announcement, seasonal banner, social links), collection photos and review highlights."""

from datetime import date, timedelta

from test_api import _admin, register
from test_fulfilment import set_stock
from test_reviews import _deliver, _order

BANNER = {
    "announcement": "Diwali orders: order by 28 October", "announcementLink": "/collections/lau",
    "promoEnabled": True, "promoEyebrow": "Diwali", "promoTitle": "Light up Diwali, by hand", "promoText": "Diyas and candles.",
    "promoButton": "Shop Diwali gifts", "promoLink": "/collections/lau",
    "instagramUrl": "", "facebookUrl": "",
}


async def _store(client):
    return (await client().req("GET", "/store")).json()["store"]["storefront"]


async def test_banner_shows_until_its_end_date(client):
    a = await _admin(client)
    tomorrow = (date.today() + timedelta(days=2)).isoformat()
    saved = await a.req("PUT", "/admin/settings/storefront", {**BANNER, "promoEndsOn": tomorrow})
    assert saved.status_code == 200, saved.text
    shown = await _store(client)
    assert shown["announcement"] == "Diwali orders: order by 28 October" and shown["announcementLink"] == "/collections/lau"
    assert shown["promo"]["title"] == "Light up Diwali, by hand" and shown["promo"]["link"] == "/collections/lau"

    await a.req("PUT", "/admin/settings/storefront", {**BANNER, "promoEndsOn": (date.today() - timedelta(days=2)).isoformat()})
    assert (await _store(client))["promo"] is None  # festival over: the banner hides itself
    await a.req("PUT", "/admin/settings/storefront", {**BANNER, "promoEnabled": False})
    assert (await _store(client))["promo"] is None


async def test_storefront_settings_are_validated(client):
    a = await _admin(client)

    async def put(**changes):
        return await a.req("PUT", "/admin/settings/storefront", {**BANNER, **changes})

    no_title = await put(promoTitle="")
    assert no_title.status_code == 400 and no_title.json()["error"]["fields"][0]["path"] == "promoTitle"
    for bad in ("javascript:alert(1)", "//evil.example/x", "http://plain-http.example"):
        r = await put(promoLink=bad)
        assert r.status_code == 400 and r.json()["error"]["fields"][0]["path"] == "promoLink", bad
    assert (await put(facebookUrl="https://evil.example/roohandclay")).status_code == 400

    ok = await put(instagramUrl="@roohandclay", facebookUrl="facebook.com/roohandclay", promoLink="https://example.com/diwali")
    assert ok.status_code == 200, ok.text
    s = ok.json()["settings"]
    assert s["instagramUrl"] == "https://www.instagram.com/roohandclay"
    assert s["facebookUrl"] == "https://facebook.com/roohandclay"
    assert (await _store(client))["instagramUrl"] == "https://www.instagram.com/roohandclay"

    customer = client()
    await register(customer, "storefront-nosy@example.com")
    assert (await customer.req("PUT", "/admin/settings/storefront", BANNER)).status_code == 403


async def test_collections_show_a_product_photo_once_there_is_one(client):
    a = await _admin(client)
    products = (await a.req("GET", "/admin/products")).json()["products"]
    p = next(x for x in products if x["category"]["slug"] == "lau" and x["isActive"] and not x["images"])
    form = {
        "categorySlug": "lau", "name": p["name"], "slug": p["slug"], "short": p["short"], "description": p["description"],
        "pricePaise": p["pricePaise"], "stock": p["stock"], "art": p["art"], "palette": p["palette"],
        "customizable": p["customizable"], "featured": True, "isActive": True,
    }
    before = {c["slug"]: c["imageUrl"] for c in (await client().req("GET", "/categories")).json()["categories"]}
    assert set(before) == {"shila", "lau", "mrittika"}
    photo = "https://images.example.com/lau-candle.jpg"
    assert (await a.req("PUT", f"/admin/products/{p['id']}", {**form, "images": [photo]})).status_code == 200
    after = {c["slug"]: c["imageUrl"] for c in (await client().req("GET", "/categories")).json()["categories"]}
    assert after["lau"] == photo  # featured products with photos lead their collection
    await a.req("PUT", f"/admin/products/{p['id']}", {**form, "images": [], "featured": p["featured"]})


async def test_home_page_review_highlights(client):
    a = await _admin(client)
    await set_stock(a, "chai-kulhad-set", 50)
    happy, unhappy = client(), client()
    await register(happy, "highlight-happy@example.com", name="Tara Bose")
    await register(unhappy, "highlight-meh@example.com", name="Om Rao")
    for c in (happy, unhappy):
        await _deliver(a, await _order(c))
    await happy.req("PUT", "/reviews/mine/chai-kulhad-set", {"rating": 5, "body": "Chai tastes better in these."})
    await unhappy.req("PUT", "/reviews/mine/chai-kulhad-set", {"rating": 3, "body": "Fine, a bit small."})

    highlights = (await client().req("GET", "/reviews/highlights")).json()["reviews"]
    bodies = [r["body"] for r in highlights]
    assert "Chai tastes better in these." in bodies and "Fine, a bit small." not in bodies
    mine = next(r for r in highlights if r["body"] == "Chai tastes better in these.")
    assert mine["author"] == "Tara B." and mine["product"]["slug"] == "chai-kulhad-set" and "email" not in mine
