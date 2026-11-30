"""Request bodies. Every model forbids unknown fields, so a client cannot smuggle in e.g. a price."""

import re
from typing import Annotated, Literal

from datetime import date, datetime

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator, model_validator
from pydantic.alias_generators import to_camel

from .candles import CANDLE_OPTIONS, LABEL_PATTERN
from .india import canonical_state
from .serializers import MAX_PER_ORDER


class Body(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


def Text(min_length: int = 0, max_length: int = 120):  # noqa: N802 - reads like a type
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length)]


def _lower(v: str) -> str:
    return v.lower()


Email = Annotated[EmailStr, Field(max_length=254), AfterValidator(_lower)]


def _password_rules(v: str) -> str:
    if not re.search(r"[A-Za-z]", v):
        raise ValueError("Password must include a letter")
    if not re.search(r"\d", v):
        raise ValueError("Password must include a number")
    return v


class RegisterIn(Body):
    name: Text(2, 80)
    email: Email
    password: Annotated[str, Field(min_length=8, max_length=128), AfterValidator(_password_rules)]


class LoginIn(Body):
    email: Email
    password: Annotated[str, Field(min_length=1, max_length=128)]


class CustomizationIn(Body):
    size: Text(1, 20)
    scent: Text(1, 20)
    wax_colour: Text(1, 20)
    label: Text(0, CANDLE_OPTIONS["labelMaxLength"]) = ""
    gift_wrap: bool = False

    @field_validator("label")
    @classmethod
    def _label_chars(cls, v: str) -> str:
        if not LABEL_PATTERN.match(v):
            raise ValueError("Label can only contain letters, numbers and basic punctuation")
        return v


class OrderItemIn(Body):
    product_id: Annotated[int, Field(gt=0)]
    quantity: Annotated[int, Field(ge=1, le=MAX_PER_ORDER)]
    customization: CustomizationIn | None = None


class ShippingIn(Body):
    name: Text(1, 80)
    phone: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[6-9]\d{9}$")]
    line1: Text(1, 120)
    line2: Text(0, 120) = ""
    city: Text(1, 60)
    state: Text(1, 60)
    pincode: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[1-9]\d{5}$")]

    @field_validator("state")
    @classmethod
    def _known_state(cls, v: str) -> str:
        state = canonical_state(v)
        if state is None:
            raise ValueError("Choose a state or union territory from the list")
        return state


UUID = Annotated[str, StringConstraints(pattern=r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")]


def _coupon_code(v: str) -> str:
    v = v.strip().upper()
    if v and not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{2,23}", v):
        raise ValueError("Coupon codes use 3 to 24 letters, numbers, - and _")
    return v


CouponCode = Annotated[str, StringConstraints(max_length=40), AfterValidator(_coupon_code)]


class OrderIn(Body):
    items: Annotated[list[OrderItemIn], Field(min_length=1, max_length=30)]
    shipping: ShippingIn
    payment_method: Literal["cod", "upi"]
    coupon_code: CouponCode = ""
    notes: Text(0, 300) = ""
    # Generated once per checkout page: retrying the same request can never create a second order.
    checkout_token: UUID | None = None


ART = Literal[
    "tray", "coaster", "vase", "bookend", "bowl", "jar", "pillar", "cube",
    "diya", "taper", "handi", "matka", "kulhad", "tawa", "platter",
]
Hex = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]


UPLOADED_PHOTO = re.compile(r"/uploads/products/[0-9a-f]{32}\.webp")
EXTERNAL_PHOTO = re.compile(r"https://[^\s\"'<>()]+")


def _photo_url(v: str) -> str:
    if UPLOADED_PHOTO.fullmatch(v) or EXTERNAL_PHOTO.fullmatch(v):
        return v
    raise ValueError("Photos must be uploaded here or be an https:// link")


class ProductIn(Body):
    category_slug: Text(1, 40)
    name: Text(2, 80)
    slug: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")]
    short: Text(2, 140)
    description: Text(2, 2000)
    price_paise: Annotated[int, Field(ge=100, le=10_000_000)]
    compare_at_paise: Annotated[int, Field(ge=100, le=10_000_000)] | None = None
    stock: Annotated[int, Field(ge=0, le=100_000)]
    material: Text(0, 120) = ""
    dimensions: Text(0, 120) = ""
    care: Text(0, 300) = ""
    art: ART = "jar"
    palette: Annotated[list[Hex], Field(min_length=3, max_length=3)] = ["#d9c7b0", "#a9744f", "#3b2a20"]
    images: Annotated[
        list[Annotated[Text(1, 500), AfterValidator(_photo_url)]], Field(max_length=8)
    ] = []
    badge: Text(0, 24) | None = None
    customizable: bool = False
    featured: bool = False
    is_active: bool = True
    # The stock level the editor showed when it opened. If an order changed stock meanwhile,
    # saving is refused instead of silently overwriting (and so "un-selling") that order.
    expected_stock: Annotated[int, Field(ge=0, le=100_000)] | None = None

    @model_validator(mode="after")
    def _mrp_above_price(self) -> "ProductIn":
        # compare_at_paise is the MRP; a "discount" only makes sense if the MRP is higher than the price.
        if self.compare_at_paise is not None and self.compare_at_paise <= self.price_paise:
            raise ValueError("compareAtPaise: The MRP must be higher than the selling price, or left empty")
        return self


OrderStatus = Literal["placed", "confirmed", "shipped", "delivered", "cancelled"]


def _tracking_number(v: str) -> str:
    if v and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 /-]{2,39}", v):
        raise ValueError("Tracking numbers use letters, numbers, spaces, - and /")
    return v


def _https_link(v: str) -> str:
    if v and not EXTERNAL_PHOTO.fullmatch(v):
        raise ValueError("The tracking link must start with https://")
    return v


class ShipmentIn(Body):
    courier: Text(2, 60)
    tracking_number: Annotated[Text(0, 40), AfterValidator(_tracking_number)] = ""
    tracking_url: Annotated[Text(0, 500), AfterValidator(_https_link)] = ""


class StatusIn(Body):
    status: OrderStatus
    # Required when marking an order shipped: which courier and the tracking (AWB) number.
    shipment: ShipmentIn | None = None


def _optional_state(v: str) -> str:
    if not v:
        return ""
    state = canonical_state(v)
    if state is None:
        raise ValueError("Choose a state or union territory from the list")
    return state


def _optional_pincode(v: str) -> str:
    if v and not re.fullmatch(r"[1-9]\d{5}", v):
        raise ValueError("Enter a valid 6-digit PIN code")
    return v


def _optional_phone(v: str) -> str:
    if v and not re.fullmatch(r"[+\d][\d\s-]{7,18}", v):
        raise ValueError("Enter a valid phone number")
    return v


def _optional_email(v: str) -> str:
    if v and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}", v):
        raise ValueError("Enter a valid email address")
    return v.lower()


class InvoiceSettingsIn(Body):
    """Business details printed on every invoice (Studio → Settings)."""

    business_name: Text(2, 80)
    legal_name: Text(0, 120) = ""
    address_line1: Text(0, 120) = ""
    address_line2: Text(0, 120) = ""
    city: Text(0, 60) = ""
    state: Annotated[Text(0, 60), AfterValidator(_optional_state)] = ""
    pincode: Annotated[Text(0, 6), AfterValidator(_optional_pincode)] = ""
    phone: Annotated[Text(0, 20), AfterValidator(_optional_phone)] = ""
    email: Annotated[Text(0, 254), AfterValidator(_optional_email)] = ""
    website: Text(0, 80) = ""
    invoice_note: Text(0, 300) = ""


def _whatsapp(v: str) -> str:
    """Accepts '98765 43210', '+91 98765 43210' or '098765 43210'; stores the 10 digits."""
    digits = re.sub(r"\D", "", v)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if digits and not re.fullmatch(r"[6-9]\d{9}", digits):
        raise ValueError("Enter a 10-digit Indian mobile number that has WhatsApp")
    return digits


class SupportSettingsIn(Body):
    """Customer care details shown on order pages and the policy pages (Studio → Settings)."""

    whatsapp: Annotated[Text(0, 20), AfterValidator(_whatsapp)] = ""
    grievance_officer: Text(0, 80) = ""
    report_within_days: Annotated[int, Field(ge=1, le=30)] = 2


# ---------- reviews ----------

REVIEW_PHOTO_URL = re.compile(r"/uploads/reviews/[0-9a-f]{32}\.webp")
MAX_REVIEW_PHOTOS = 4
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def _review_text(v: str) -> str:
    """Plain text only: drop control characters and squeeze runs of blank lines."""
    v = _CONTROL_CHARS.sub("", v.replace("\r\n", "\n"))
    return re.sub(r"\n{3,}", "\n\n", v).strip()


def _review_photos(v: list[str]) -> list[str]:
    for url in v:
        if not REVIEW_PHOTO_URL.fullmatch(url):
            raise ValueError("Add photos with the upload button")
    unique = list(dict.fromkeys(v))
    if len(unique) > MAX_REVIEW_PHOTOS:
        raise ValueError(f"You can add up to {MAX_REVIEW_PHOTOS} photos")
    return unique


def _star_rating(v: int) -> int:
    if not 1 <= v <= 5:
        raise ValueError("Choose a star rating from 1 to 5")
    return v


class ReviewIn(Body):
    rating: Annotated[int, AfterValidator(_star_rating)]
    title: Annotated[Text(0, 80), AfterValidator(_review_text)] = ""
    body: Annotated[Text(0, 2000), AfterValidator(_review_text)] = ""
    images: Annotated[list[Annotated[str, Field(max_length=80)]], Field(max_length=10), AfterValidator(_review_photos)] = []


class ReviewModerationIn(Body):
    """Studio actions on a review: show or hide it, and add, change or remove ("") the public reply."""

    status: Literal["published", "hidden"] | None = None
    reply: Annotated[Text(0, 1000), AfterValidator(_review_text)] | None = None


# ---------- coupons ----------

class CouponIn(Body):
    """A discount code (Studio → Coupons)."""

    code: Annotated[CouponCode, Field(min_length=3)]
    description: Text(0, 120) = ""
    kind: Literal["percent", "flat"]
    value: Annotated[int, Field(gt=0, le=10_000_000)]
    min_order_paise: Annotated[int, Field(ge=0, le=10_000_000)] = 0
    max_discount_paise: Annotated[int, Field(gt=0, le=10_000_000)] | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    usage_limit: Annotated[int, Field(ge=1, le=1_000_000)] | None = None
    per_customer_limit: Annotated[int, Field(ge=1, le=100)] = 1
    first_order_only: bool = False
    is_public: bool = False
    is_active: bool = True

    @model_validator(mode="after")
    def _sensible(self) -> "CouponIn":
        if not self.code:
            raise ValueError("code: Enter a code")
        if self.kind == "percent" and self.value > 90:
            raise ValueError("value: A percentage discount can be at most 90%")
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValueError("endsAt: The end date must be after the start date")
        return self


class CouponCheckIn(Body):
    code: CouponCode
    items: Annotated[list[OrderItemIn], Field(min_length=1, max_length=30)]


# ---------- payments & shipping (Studio → Settings) ----------

UPI_ID = re.compile(r"[a-zA-Z0-9.\-_]{2,256}@[a-zA-Z][a-zA-Z0-9]{1,63}")


def _upi_id(v: str) -> str:
    v = v.strip()
    if v and not UPI_ID.fullmatch(v):
        raise ValueError("Enter a UPI ID like yourname@okaxis or 9876543210@ybl")
    return v


class CheckoutSettingsIn(Body):
    upi_id: Annotated[Text(0, 100), AfterValidator(_upi_id)] = ""
    payee_name: Text(0, 60) = ""
    cod_enabled: bool = True
    shipping_fee_paise: Annotated[int, Field(ge=0, le=1_000_000)] = 9_900
    # None: never free. 0: always free.
    free_shipping_above_paise: Annotated[int, Field(ge=0, le=10_000_000)] | None = 199_900

    @model_validator(mode="after")
    def _a_way_to_pay(self) -> "CheckoutSettingsIn":
        if not self.cod_enabled and not self.upi_id:
            raise ValueError("upiId: Add a UPI ID before switching off cash on delivery, so customers can still pay")
        return self


class PaymentReportIn(Body):
    """The customer's UPI transaction reference (UTR), so the shop can match the payment."""

    reference: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9]{6,30}$")]


# ---------- password reset ----------

class ForgotPasswordIn(Body):
    email: Email


class ResetPasswordIn(Body):
    token: Annotated[str, StringConstraints(min_length=20, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")]
    password: Annotated[str, Field(min_length=8, max_length=128), AfterValidator(_password_rules)]


# ---------- storefront (Studio → Settings) ----------

def _site_link(v: str) -> str:
    """A page on this site ("/collections/lau") or a full https:// address."""
    v = v.strip()
    on_site = re.fullmatch(r"/[A-Za-z0-9/_\-?=&#.%]*", v) and not v.startswith("//")  # "//x.com" is another site
    if v and not (on_site or EXTERNAL_PHOTO.fullmatch(v)):
        raise ValueError("Use a page on this site, like /collections/lau, or a link starting with https://")
    return v


def _social(domain: str, label: str):
    def check(v: str) -> str:
        v = v.strip()
        if not v:
            return ""
        handle = v.lstrip("@")
        if re.fullmatch(r"[A-Za-z0-9._-]{1,60}", handle):  # "@roohandclay" or "roohandclay"
            return f"https://www.{domain}/{handle}"
        if not v.startswith("http"):
            v = "https://" + v
        if not re.fullmatch(rf"https://(www\.|m\.)?{re.escape(domain)}/[^\s\"'<>()]+", v):
            raise ValueError(f"Paste your {label} page address, like https://www.{domain}/roohandclay")
        return v
    return check


class StorefrontSettingsIn(Body):
    announcement: Text(0, 140) = ""
    announcement_link: Annotated[Text(0, 300), AfterValidator(_site_link)] = ""
    promo_enabled: bool = False
    promo_eyebrow: Text(0, 40) = ""
    promo_title: Text(0, 80) = ""
    promo_text: Text(0, 240) = ""
    promo_button: Text(0, 30) = ""
    promo_link: Annotated[Text(0, 300), AfterValidator(_site_link)] = ""
    promo_ends_on: date | None = None
    instagram_url: Annotated[Text(0, 200), AfterValidator(_social("instagram.com", "Instagram"))] = ""
    facebook_url: Annotated[Text(0, 200), AfterValidator(_social("facebook.com", "Facebook"))] = ""

    @model_validator(mode="after")
    def _complete_banner(self) -> "StorefrontSettingsIn":
        if self.promo_enabled and not self.promo_title:
            raise ValueError("promoTitle: Give the banner a title, or switch it off")
        if self.promo_enabled and self.promo_button and not self.promo_link:
            raise ValueError("promoLink: Add the page the button opens")
        return self
