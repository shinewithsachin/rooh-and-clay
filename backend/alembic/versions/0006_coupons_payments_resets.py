"""coupons, coupon discounts and UPI payment on orders, password reset links

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "coupons",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("code", sa.String(length=24), nullable=False),
        sa.Column("description", sa.String(length=120), server_default="", nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("value", sa.Integer(), nullable=False),
        sa.Column("min_order_paise", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_discount_paise", sa.Integer(), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("usage_limit", sa.Integer(), nullable=True),
        sa.Column("per_customer_limit", sa.Integer(), server_default="1", nullable=False),
        sa.Column("first_order_only", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("is_public", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("kind IN ('percent', 'flat')", name="ck_coupons_kind"),
        sa.CheckConstraint("value > 0 AND (kind <> 'percent' OR value <= 90)", name="ck_coupons_value"),
        sa.CheckConstraint("min_order_paise >= 0", name="ck_coupons_min_order"),
        sa.CheckConstraint("per_customer_limit >= 1", name="ck_coupons_per_customer"),
    )
    op.create_index("uq_coupons_code_upper", "coupons", [sa.text("upper(code)")], unique=True)

    op.add_column("orders", sa.Column("discount_paise", sa.Integer(), server_default="0", nullable=False))
    op.add_column("orders", sa.Column("coupon_id", sa.BigInteger(), sa.ForeignKey("coupons.id", ondelete="SET NULL"), nullable=True))
    op.add_column("orders", sa.Column("coupon_code", sa.String(length=24), nullable=True))
    op.add_column("orders", sa.Column("payment_ref", sa.String(length=40), nullable=True))
    op.add_column("orders", sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(op.f("ix_orders_coupon_id"), "orders", ["coupon_id"])
    op.drop_constraint("ck_orders_total_matches", "orders", type_="check")
    op.create_check_constraint("ck_orders_total_matches", "orders", "total_paise = subtotal_paise + shipping_paise - discount_paise")
    op.create_check_constraint("ck_orders_discount_valid", "orders", "discount_paise >= 0 AND discount_paise <= subtotal_paise")
    op.create_check_constraint("ck_orders_payment_method", "orders", "payment_method IN ('cod', 'upi')")
    # Cash-on-delivery orders already delivered have been paid.
    op.execute(
        "UPDATE orders SET paid_at = s.delivered_at FROM shipments s "
        "WHERE s.order_id = orders.id AND orders.status = 'delivered' AND s.delivered_at IS NOT NULL AND orders.paid_at IS NULL"
    )

    op.create_table(
        "password_reset_tokens",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index(op.f("ix_password_reset_tokens_user_id"), "password_reset_tokens", ["user_id"])
    op.create_index(op.f("ix_password_reset_tokens_expires_at"), "password_reset_tokens", ["expires_at"])


def downgrade() -> None:
    op.drop_table("password_reset_tokens")
    op.drop_constraint("ck_orders_payment_method", "orders", type_="check")
    op.drop_constraint("ck_orders_discount_valid", "orders", type_="check")
    op.drop_constraint("ck_orders_total_matches", "orders", type_="check")
    op.create_check_constraint("ck_orders_total_matches", "orders", "total_paise = subtotal_paise + shipping_paise")
    op.drop_index(op.f("ix_orders_coupon_id"), table_name="orders")
    for column in ("paid_at", "payment_ref", "coupon_code", "coupon_id", "discount_paise"):
        op.drop_column("orders", column)
    op.drop_table("coupons")
