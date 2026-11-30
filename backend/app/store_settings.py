"""Shop-wide settings kept in the store_settings table (edited in Studio → Settings)."""

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from .config import settings as app_settings
from .models import StoreSetting

IST = timezone(timedelta(hours=5, minutes=30))

INVOICE_KEY = "invoice"
SUPPORT_KEY = "support"
CHECKOUT_KEY = "checkout"
STOREFRONT_KEY = "storefront"

INVOICE_DEFAULTS: dict = {
    "businessName": "Rooh & Clay",
    "legalName": "",
    "addressLine1": "",
    "addressLine2": "",
    "city": "",
    "state": "",
    "pincode": "",
    "phone": "",
    "email": "",
    "website": "",
    "invoiceNote": "Thank you for supporting handmade. Every piece is made by hand, so small variations are part of its character.",
}

# Customer care: where unboxing videos go, who handles complaints, and how long customers have to report a problem.
SUPPORT_DEFAULTS: dict = {
    "whatsapp": "",
    "grievanceOfficer": "",
    "reportWithinDays": 2,
}


# How customers pay and what delivery costs.
CHECKOUT_DEFAULTS: dict = {
    "upiId": "",
    "payeeName": "",
    "codEnabled": True,
    "shippingFeePaise": app_settings.flat_shipping_paise,
    "freeShippingAbovePaise": app_settings.free_shipping_above_paise,
}


# What shoppers see on the home page and in the header and footer (Studio → Settings → Storefront).
STOREFRONT_DEFAULTS: dict = {
    # Empty: the shipping line ("Free shipping across India on orders over ₹1,999 · Handmade in small batches").
    "announcement": "",
    "announcementLink": "",
    "promoEnabled": True,
    "promoEyebrow": "Diwali 2026",
    "promoTitle": "Light up Diwali, by hand",
    "promoText": "Diyas, hand-poured candles and gifts with a name on the label. Order early for delivery before Diwali on 8 November.",
    "promoButton": "Shop Diwali gifts",
    "promoLink": "/collections/lau",
    # The banner hides itself after this day (India time), so it never outstays the festival.
    "promoEndsOn": "2026-11-09",
    "instagramUrl": "",
    "facebookUrl": "",
}


async def _get(session: AsyncSession, key: str, defaults: dict) -> dict:
    row = (await session.execute(select(StoreSetting.value).where(StoreSetting.key == key))).scalar_one_or_none()
    return {**defaults, **(row or {})}


async def _save(session: AsyncSession, key: str, defaults: dict, value: dict) -> dict:
    stmt = insert(StoreSetting).values(key=key, value=value)
    await session.execute(stmt.on_conflict_do_update(index_elements=[StoreSetting.key], set_={"value": stmt.excluded.value}))
    await session.commit()
    return {**defaults, **value}


async def get_invoice_settings(session: AsyncSession) -> dict:
    return await _get(session, INVOICE_KEY, INVOICE_DEFAULTS)


async def save_invoice_settings(session: AsyncSession, value: dict) -> dict:
    return await _save(session, INVOICE_KEY, INVOICE_DEFAULTS, value)


async def get_support_settings(session: AsyncSession) -> dict:
    return await _get(session, SUPPORT_KEY, SUPPORT_DEFAULTS)


async def save_support_settings(session: AsyncSession, value: dict) -> dict:
    return await _save(session, SUPPORT_KEY, SUPPORT_DEFAULTS, value)


async def get_checkout_settings(session: AsyncSession) -> dict:
    return await _get(session, CHECKOUT_KEY, CHECKOUT_DEFAULTS)


async def save_checkout_settings(session: AsyncSession, value: dict) -> dict:
    return await _save(session, CHECKOUT_KEY, CHECKOUT_DEFAULTS, value)


async def get_storefront_settings(session: AsyncSession) -> dict:
    return await _get(session, STOREFRONT_KEY, STOREFRONT_DEFAULTS)


async def save_storefront_settings(session: AsyncSession, value: dict) -> dict:
    return await _save(session, STOREFRONT_KEY, STOREFRONT_DEFAULTS, value)


def public_storefront(s: dict, today: date) -> dict:
    """The storefront settings shoppers see; the banner only while it is switched on and not past its end date."""
    ends = s.get("promoEndsOn") or ""
    live = bool(s.get("promoEnabled")) and bool(s.get("promoTitle")) and (not ends or today.isoformat() <= ends)
    return {
        "announcement": s["announcement"],
        "announcementLink": s["announcementLink"],
        "promo": {
            "eyebrow": s["promoEyebrow"],
            "title": s["promoTitle"],
            "text": s["promoText"],
            "button": s["promoButton"],
            "link": s["promoLink"],
        } if live else None,
        "instagramUrl": s["instagramUrl"],
        "facebookUrl": s["facebookUrl"],
    }


def payment_methods(checkout: dict) -> list[str]:
    """Methods customers can choose: UPI once a UPI ID is set, cash on delivery unless switched off."""
    methods = ["upi"] if checkout.get("upiId") else []
    if checkout.get("codEnabled") or not methods:  # never leave the shop with no way to pay
        methods.append("cod")
    return methods


def shipping_for(checkout: dict, subtotal_paise: int) -> int:
    """Delivery charge for an order, based on its value before any coupon."""
    free_above = checkout.get("freeShippingAbovePaise")
    if free_above is not None and subtotal_paise >= free_above:
        return 0
    return checkout.get("shippingFeePaise", 0)


def missing_invoice_details(settings: dict) -> list[str]:
    """What a printed invoice should have but doesn't yet (shown as a reminder in the Studio)."""
    wanted = {"addressLine1": "business address", "city": "city", "state": "state", "pincode": "PIN code", "phone": "phone number"}
    return [label for key, label in wanted.items() if not str(settings.get(key, "")).strip()]


def missing_support_details(support: dict, invoice: dict) -> list[str]:
    """What the policy pages and order pages need before launch (shown as a reminder in the Studio)."""
    missing = []
    if not support.get("whatsapp"):
        missing.append("WhatsApp number")
    if not str(support.get("grievanceOfficer", "")).strip():
        missing.append("grievance officer")
    if not str(invoice.get("email", "")).strip():
        missing.append("support email (in invoice details)")
    return missing


async def public_store_info(session: AsyncSession) -> dict:
    """Business and customer-care details the storefront shows on policy and order pages."""
    invoice = await get_invoice_settings(session)
    support = await get_support_settings(session)
    checkout = await get_checkout_settings(session)
    storefront = await get_storefront_settings(session)
    place = " ".join(x for x in (invoice["state"], invoice["pincode"]) if x)
    address = ", ".join(x for x in (invoice["addressLine1"], invoice["addressLine2"], invoice["city"], place) if x)
    return {
        "businessName": invoice["businessName"],
        "legalName": invoice["legalName"] or invoice["businessName"],
        "address": address,
        "email": invoice["email"],
        "phone": invoice["phone"],
        "whatsapp": support["whatsapp"],
        "grievanceOfficer": support["grievanceOfficer"],
        "reportWithinDays": support["reportWithinDays"],
        "paymentMethods": payment_methods(checkout),
        "upiId": checkout["upiId"],
        "payeeName": checkout["payeeName"] or invoice["businessName"],
        "shippingFeePaise": checkout["shippingFeePaise"],
        "freeShippingAbovePaise": checkout["freeShippingAbovePaise"],
        "storefront": public_storefront(storefront, datetime.now(IST).date()),
    }
