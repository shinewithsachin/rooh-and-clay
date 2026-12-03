"""Verified-buyer reviews with photos, Studio moderation, photo clean-up and customer-care settings."""

import io
import os
from datetime import UTC, datetime, timedelta

from PIL import Image
from sqlalchemy import update

from app.db import SessionLocal
from app.models import Media
from app.reviews import purge_unused_review_photos
from test_api import SHIPPING, _admin, _png, register
from test_fulfilment import set_stock

SLUG = "chai-kulhad-set"


def _noisy_jpeg(size=500) -> bytes:
    """A photo-like file larger than the 64 KB JSON limit, so the upload size budget is exercised."""
    buf = io.BytesIO()
    Image.frombytes("RGB", (size, size), os.urandom(size * size * 3)).save(buf, "JPEG", quality=95)
    assert len(buf.getvalue()) > 64 * 1024
    return buf.getvalue()


async def _order(c, slug=SLUG):
    pid = (await c.req("GET", f"/products/{slug}")).json()["product"]["id"]
    r = await c.req("POST", "/orders", {"items": [{"productId": pid, "quantity": 1}], "shipping": SHIPPING, "paymentMethod": "cod"})
    assert r.status_code == 201, r.text
    return r.json()["order"]["id"]


async def _deliver(a, order_id):
    url = f"/admin/orders/{order_id}"
    assert (await a.req("PATCH", url, {"status": "confirmed"})).status_code == 200
    shipped = await a.req("PATCH", url, {"status": "shipped", "shipment": {"courier": "India Post (Speed Post)", "trackingNumber": "EE123456789IN"}})
    assert shipped.status_code == 200, shipped.text
    assert (await a.req("PATCH", url, {"status": "delivered"})).status_code == 200


async def _buyer(client, email, name="Meera Kapoor", deliver=True):
    a = await _admin(client)
    await set_stock(a, SLUG, 50)
    c = client()
    await register(c, email, name=name)
    order_id = await _order(c)
    if deliver:
        await _deliver(a, order_id)
    return c, a, order_id


async def _upload(c, data=None, name="p.jpg"):
    return await c.http.post("/api/reviews/photos", files={"file": (name, data or _noisy_jpeg(), "image/jpeg")})


async def _public(c, query=""):
    return (await c.req("GET", f"/products/{SLUG}/reviews{query}")).json()


async def test_only_delivered_buyers_can_review(client):
    c, a, order_id = await _buyer(client, "early@example.com", deliver=False)

    form = (await c.req("GET", f"/reviews/mine/{SLUG}")).json()
    assert form["canReview"] is False and form["review"] is None
    early = await c.req("PUT", f"/reviews/mine/{SLUG}", {"rating": 5})
    assert early.status_code == 403 and early.json()["error"]["code"] == "NOT_ELIGIBLE"
    assert (await _upload(c)).status_code == 403  # no delivered order, no uploads

    guest = await client().req("PUT", f"/reviews/mine/{SLUG}", {"rating": 5})
    assert guest.status_code == 401

    await _deliver(a, order_id)
    form = (await c.req("GET", f"/reviews/mine/{SLUG}")).json()
    assert form["canReview"] is True and form["orderId"] == order_id
    # A product the customer never bought stays closed even after another order is delivered.
    other = await c.req("PUT", "/reviews/mine/parosa-serving-platter", {"rating": 5})
    assert other.status_code == 403


async def test_review_with_photos_shows_publicly_and_updates_ratings(client):
    c, _, order_id = await _buyer(client, "meera@example.com")
    pending = (await c.req("GET", "/reviews/mine")).json()
    assert [t["product"]["slug"] for t in pending["toReview"]] == [SLUG]
    assert pending["toReview"][0]["orderId"] == order_id

    up = await _upload(c)
    assert up.status_code == 201, up.text
    photo = up.json()["url"]
    assert photo.startswith("/uploads/reviews/") and photo.endswith(".webp")
    served = await c.http.get(photo)
    assert served.status_code == 200 and served.headers["content-type"] == "image/webp"

    saved = await c.req("PUT", f"/reviews/mine/{SLUG}", {
        "rating": 5, "title": "  Smells of rain  ", "body": "Chai tastes better.\r\n\n\n\n\nWill buy again\x07", "images": [photo, photo],
    })
    assert saved.status_code == 201, saved.text
    review = saved.json()["review"]
    assert review["title"] == "Smells of rain" and review["body"] == "Chai tastes better.\n\nWill buy again"
    assert review["images"] == [photo] and review["status"] == "published" and review["editedAt"] is None

    public = await _public(client())
    mine = next(r for r in public["reviews"] if r["id"] == review["id"])
    assert mine["author"] == "Meera K." and mine["verified"] is True
    assert "email" not in mine and "status" not in mine
    assert public["summary"]["count"] >= 1 and public["summary"]["withPhotos"] >= 1
    with_photos = await _public(client(), "?sort=photos")
    assert all(r["images"] for r in with_photos["reviews"])

    product = (await client().req("GET", f"/products/{SLUG}")).json()["product"]
    assert product["rating"]["count"] == public["summary"]["count"]
    listed = (await client().req("GET", "/products?category=mrittika&limit=48")).json()["products"]
    assert next(p for p in listed if p["slug"] == SLUG)["rating"] == product["rating"]

    # One review per product: saving again edits it.
    edited = await c.req("PUT", f"/reviews/mine/{SLUG}", {"rating": 4, "body": "Still lovely", "images": []})
    assert edited.status_code == 200 and edited.json()["review"]["id"] == review["id"]
    assert edited.json()["review"]["editedAt"] is not None
    assert (await _public(client()))["summary"]["count"] == public["summary"]["count"]
    assert (await c.req("GET", "/reviews/mine")).json()["toReview"] == []


async def test_review_input_is_validated(client):
    c, _, _ = await _buyer(client, "strict@example.com")
    photo = (await _upload(c)).json()["url"]

    def put(body):
        return c.req("PUT", f"/reviews/mine/{SLUG}", body)

    zero = await put({"rating": 0})
    assert zero.status_code == 400 and "star rating" in zero.json()["error"]["message"]
    assert (await put({"rating": 5, "body": "x" * 2001})).status_code == 400
    assert (await put({"rating": 5, "verified": True})).status_code == 400  # unknown fields are refused
    foreign = await put({"rating": 5, "images": ["/uploads/products/" + "a" * 32 + ".webp"]})
    assert foreign.status_code == 400
    ghost = await put({"rating": 5, "images": ["/uploads/reviews/" + "b" * 32 + ".webp"]})
    assert ghost.status_code == 400 and ghost.json()["error"]["fields"][0]["path"] == "images"
    many = [(await _upload(c)).json()["url"] for _ in range(4)] + [photo]
    too_many = await put({"rating": 5, "images": many})
    assert too_many.status_code == 400 and "up to 4" in too_many.json()["error"]["message"]

    fake = await _upload(c, b"<script>alert(1)</script>", "evil.jpg")
    assert fake.status_code == 400
    tiny = await c.http.post("/api/reviews/photos", files={"file": ("t.png", _png(50, 50), "image/png")})
    assert tiny.status_code == 400


async def test_studio_can_hide_reply_and_customers_cannot_moderate(client):
    c, a, _ = await _buyer(client, "ravi@example.com", name="Ravi")
    review = (await c.req("PUT", f"/reviews/mine/{SLUG}", {"rating": 2, "body": "Arrived late"})).json()["review"]
    url = f"/admin/reviews/{review['id']}"

    assert (await c.req("PATCH", url, {"status": "hidden"})).status_code == 403
    assert (await c.req("GET", "/admin/reviews")).status_code == 403

    listed = (await a.req("GET", "/admin/reviews")).json()
    row = next(r for r in listed["reviews"] if r["id"] == review["id"])
    assert row["customer"]["email"] == "ravi@example.com" and row["product"]["slug"] == SLUG and row["orderId"]

    before = (await _public(client()))["summary"]["count"]
    hidden = await a.req("PATCH", url, {"status": "hidden"})
    assert hidden.status_code == 200 and hidden.json()["review"]["status"] == "hidden"
    after = await _public(client())
    assert after["summary"]["count"] == before - 1 and all(r["id"] != review["id"] for r in after["reviews"])
    assert (await c.req("GET", f"/reviews/mine/{SLUG}")).json()["review"]["status"] == "hidden"
    assert (await a.req("GET", "/admin/reviews?status=hidden")).json()["summary"]["hidden"] >= 1

    shown = await a.req("PATCH", url, {"status": "published", "reply": "Sorry for the wait, Ravi. We have switched couriers."})
    assert shown.status_code == 200
    public = next(r for r in (await _public(client()))["reviews"] if r["id"] == review["id"])
    assert public["author"] == "Ravi" and public["reply"]["body"].startswith("Sorry for the wait")

    await a.req("PATCH", url, {"reply": ""})
    public = next(r for r in (await _public(client()))["reviews"] if r["id"] == review["id"])
    assert public["reply"] is None


async def test_deleted_reviews_and_unused_photos_are_cleaned_up(client):
    c, _, _ = await _buyer(client, "tidy@example.com")
    kept = (await _upload(c)).json()["url"]
    unused = (await _upload(c)).json()["url"]
    review = (await c.req("PUT", f"/reviews/mine/{SLUG}", {"rating": 5, "images": [kept]})).json()["review"]

    def sizes(url: str) -> list[str]:  # the media keys of a photo's full and small sizes
        stem = url.rsplit("/", 1)[-1].removesuffix(".webp")
        return [f"reviews/{stem}.webp", f"reviews/{stem}-sm.webp"]

    async def stored(url: str) -> list[bool]:
        async with SessionLocal() as session:
            return [await session.get(Media, key) is not None for key in sizes(url)]

    # Make both uploads older than the one-day grace period.
    async with SessionLocal() as session:
        old = datetime.now(UTC) - timedelta(days=2)
        await session.execute(update(Media).where(Media.key.in_(sizes(kept) + sizes(unused))).values(created_at=old))
        await session.commit()
        assert await purge_unused_review_photos(session) >= 1
    assert await stored(kept) == [True, True] and await stored(unused) == [False, False]
    assert (await client().http.get(unused)).status_code == 404

    assert (await c.req("DELETE", f"/reviews/mine/{SLUG}")).status_code == 204
    assert all(r["id"] != review["id"] for r in (await _public(client()))["reviews"])
    async with SessionLocal() as session:
        await purge_unused_review_photos(session)
    assert await stored(kept) == [False, False]  # no review uses it any more


async def test_support_settings_feed_the_public_store_info(client):
    a = await _admin(client)
    bad = await a.req("PUT", "/admin/settings/support", {"whatsapp": "12345", "grievanceOfficer": "", "reportWithinDays": 2})
    assert bad.status_code == 400 and bad.json()["error"]["fields"][0]["path"] == "whatsapp"
    assert (await a.req("PUT", "/admin/settings/support", {"whatsapp": "", "reportWithinDays": 0})).status_code == 400

    saved = await a.req("PUT", "/admin/settings/support", {"whatsapp": "+91 98765-43210", "grievanceOfficer": "Sachin Kumar", "reportWithinDays": 3})
    assert saved.status_code == 200, saved.text
    assert saved.json()["settings"]["whatsapp"] == "9876543210"
    assert "WhatsApp number" not in saved.json()["missing"]

    store = (await client().req("GET", "/store")).json()["store"]
    assert store["whatsapp"] == "9876543210" and store["grievanceOfficer"] == "Sachin Kumar" and store["reportWithinDays"] == 3
    assert store["businessName"]

    customer = client()
    await register(customer, "nosy@example.com")
    assert (await customer.req("GET", "/admin/settings/support")).status_code == 403
