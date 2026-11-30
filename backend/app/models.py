from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('customer', 'admin')", name="ck_users_role"),
        Index("uq_users_email_lower", text("lower(email)"), unique=True),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, server_default="customer")
    failed_logins: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RefreshToken(TimestampMixin, Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    family: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    # Indexed for the periodic clean-up of expired sessions.
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    subtitle: Mapped[str] = mapped_column(String(80), nullable=False)
    tagline: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    sort: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")


class Product(TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("price_paise > 0", name="ck_products_price_positive"),
        CheckConstraint("stock >= 0", name="ck_products_stock_non_negative"),
        Index("ix_products_category_active", "category_id", "is_active"),
        Index("ix_products_featured_active", "featured", "is_active"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    short: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    compare_at_paise: Mapped[int | None] = mapped_column(Integer)
    stock: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    material: Mapped[str] = mapped_column(String(120), nullable=False, server_default="")
    dimensions: Mapped[str] = mapped_column(String(120), nullable=False, server_default="")
    care: Mapped[str] = mapped_column(String(300), nullable=False, server_default="")
    art: Mapped[str] = mapped_column(String(20), nullable=False, server_default="jar")
    palette: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    # Ordered photo URLs; the first is the cover. Uploaded files live under /uploads/products/.
    images: Mapped[list[str]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    badge: Mapped[str | None] = mapped_column(String(24))
    customizable: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    featured: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    category: Mapped[Category] = relationship(lazy="joined")


class Order(TimestampMixin, Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('placed', 'confirmed', 'shipped', 'delivered', 'cancelled')", name="ck_orders_status"
        ),
        # Money integrity is guaranteed by the database itself, not just the application.
        CheckConstraint("subtotal_paise >= 0", name="ck_orders_subtotal_non_negative"),
        CheckConstraint("shipping_paise >= 0", name="ck_orders_shipping_non_negative"),
        CheckConstraint("total_paise = subtotal_paise + shipping_paise - discount_paise", name="ck_orders_total_matches"),
        CheckConstraint("discount_paise >= 0 AND discount_paise <= subtotal_paise", name="ck_orders_discount_valid"),
        CheckConstraint("payment_method IN ('cod', 'upi')", name="ck_orders_payment_method"),
        Index("ix_orders_user_created", "user_id", "created_at"),
        Index("ix_orders_status_created", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    public_id: Mapped[str] = mapped_column(String(16), nullable=False, unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="placed")
    subtotal_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    shipping_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    total_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    # Coupon savings, taken off the subtotal. The code is copied so the order still shows it if the coupon is deleted.
    discount_paise: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    coupon_id: Mapped[int | None] = mapped_column(ForeignKey("coupons.id", ondelete="SET NULL"), index=True)
    coupon_code: Mapped[str | None] = mapped_column(String(24))
    payment_method: Mapped[str] = mapped_column(String(16), nullable=False, server_default="cod")
    # UPI: the reference (UTR) the customer reports, and when the shop confirmed the money arrived.
    # Cash on delivery: paid_at is set when the order is marked delivered.
    payment_ref: Mapped[str | None] = mapped_column(String(40))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ship_name: Mapped[str] = mapped_column(String(80), nullable=False)
    ship_phone: Mapped[str] = mapped_column(String(10), nullable=False)
    ship_line1: Mapped[str] = mapped_column(String(120), nullable=False)
    ship_line2: Mapped[str] = mapped_column(String(120), nullable=False, server_default="")
    ship_city: Mapped[str] = mapped_column(String(60), nullable=False)
    ship_state: Mapped[str] = mapped_column(String(60), nullable=False)
    ship_pincode: Mapped[str] = mapped_column(String(6), nullable=False)
    notes: Mapped[str] = mapped_column(String(300), nullable=False, server_default="")
    # Sequential per Indian financial year, e.g. RC/26-27/00001 (max 16 chars, as GST rules require).
    invoice_number: Mapped[str | None] = mapped_column(String(16), unique=True)
    invoice_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Business details frozen at order time, so later settings changes never alter an issued invoice.
    seller: Mapped[dict | None] = mapped_column(JSONB)
    # Random id the checkout page sends with "Place order": a retried request returns the same
    # order instead of creating a duplicate (e.g. a double tap on a slow mobile connection).
    checkout_token: Mapped[str | None] = mapped_column(String(36), unique=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user: Mapped[User] = relationship(lazy="raise")
    items: Mapped[list["OrderItem"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="OrderItem.id"
    )
    events: Mapped[list["OrderEvent"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="OrderEvent.id"
    )
    shipments: Mapped[list["Shipment"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="Shipment.id"
    )


class Shipment(Base):
    """A parcel sent for an order: courier, tracking (AWB) number and dates."""

    __tablename__ = "shipments"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    courier: Mapped[str] = mapped_column(String(60), nullable=False)
    tracking_number: Mapped[str] = mapped_column(String(40), nullable=False, server_default="")
    tracking_url: Mapped[str | None] = mapped_column(String(500))
    shipped_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)


class StockMovement(Base):
    """
    Inventory history: every change to a product's stock, why it happened and the level after it.
    Lets you answer "why is this at 0?" and reconcile stock against orders.
    """

    __tablename__ = "stock_movements"
    __table_args__ = (
        CheckConstraint("change <> 0", name="ck_stock_movements_change_non_zero"),
        CheckConstraint("stock_after >= 0", name="ck_stock_movements_stock_after_non_negative"),
        CheckConstraint("reason IN ('initial', 'order', 'cancel', 'adjust')", name="ck_stock_movements_reason"),
        Index("ix_stock_movements_product_created", "product_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False)
    change: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(16), nullable=False)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id", ondelete="SET NULL"), index=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    note: Mapped[str] = mapped_column(String(200), nullable=False, server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class OrderEvent(Base):
    """One entry per status change: who did it and when (powers the order timeline)."""

    __tablename__ = "order_events"
    __table_args__ = (
        CheckConstraint("actor IN ('customer', 'admin', 'system')", name="ck_order_events_actor"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    actor: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class InvoiceCounter(Base):
    """Last invoice number issued per financial year ('26-27'). Row lock keeps numbers gapless."""

    __tablename__ = "invoice_counters"

    fy: Mapped[str] = mapped_column(String(5), primary_key=True)
    last_number: Mapped[int] = mapped_column(Integer, nullable=False)


class StoreSetting(Base):
    """Small key/value store for shop-wide settings edited in the Studio (e.g. invoice details)."""

    __tablename__ = "store_settings"

    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_order_items_quantity_positive"),
        CheckConstraint("unit_price_paise >= 0", name="ck_order_items_price_non_negative"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    unit_price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    customization: Mapped[dict | None] = mapped_column(JSONB)


class Review(Base):
    """
    A verified buyer's rating of a product (one per customer per product), with optional
    photos and the shop's public reply. Published straight away; the Studio can hide it.
    """

    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint("rating BETWEEN 1 AND 5", name="ck_reviews_rating"),
        CheckConstraint("status IN ('published', 'hidden')", name="ck_reviews_status"),
        UniqueConstraint("user_id", "product_id", name="uq_reviews_user_product"),
        Index("ix_reviews_product_status_created", "product_id", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # The delivered order that makes this a verified purchase.
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id", ondelete="SET NULL"), index=True)
    rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    title: Mapped[str] = mapped_column(String(80), nullable=False, server_default="")
    body: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    # Photo URLs under /uploads/reviews/ (at most 4).
    images: Mapped[list[str]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="published")
    reply: Mapped[str | None] = mapped_column(Text)
    reply_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reply_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    # Set only when the customer changes their review (not when the shop hides it or replies).
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Coupon(Base):
    """A discount code made in the Studio. Usage is counted from orders, under a row lock, at checkout."""

    __tablename__ = "coupons"
    __table_args__ = (
        CheckConstraint("kind IN ('percent', 'flat')", name="ck_coupons_kind"),
        CheckConstraint("value > 0 AND (kind <> 'percent' OR value <= 90)", name="ck_coupons_value"),
        CheckConstraint("min_order_paise >= 0", name="ck_coupons_min_order"),
        CheckConstraint("per_customer_limit >= 1", name="ck_coupons_per_customer"),
        Index("uq_coupons_code_upper", text("upper(code)"), unique=True),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    code: Mapped[str] = mapped_column(String(24), nullable=False)
    # Shown to shoppers, e.g. "10% off your first order".
    description: Mapped[str] = mapped_column(String(120), nullable=False, server_default="")
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    # Percent (1 to 90) or a flat amount in paise.
    value: Mapped[int] = mapped_column(Integer, nullable=False)
    min_order_paise: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    max_discount_paise: Mapped[int | None] = mapped_column(Integer)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    usage_limit: Mapped[int | None] = mapped_column(Integer)
    per_customer_limit: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    first_order_only: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    # Advertised in the welcome pop-up and at checkout. Private codes work only if typed.
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class PasswordResetToken(Base):
    """A single-use "reset your password" link. Only a hash is stored; links expire after 30 minutes."""

    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Media(Base):
    """
    An uploaded photo (product or review), stored in the database rather than on disk so it
    survives hosts with no persistent disk (Render free) and is backed up with everything else.
    `key` is the path under /uploads, e.g. "products/<32 hex>.webp" or ".../<32 hex>-sm.webp".
    """

    __tablename__ = "media"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    content_type: Mapped[str] = mapped_column(String(40), nullable=False, server_default="image/webp")
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
