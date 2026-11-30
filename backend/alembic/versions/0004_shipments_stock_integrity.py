"""shipments (courier + tracking), stock movements (inventory history), duplicate-order
protection (orders.checkout_token), missing foreign-key indexes, money integrity checks

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "shipments",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("order_id", sa.BigInteger(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("courier", sa.String(length=60), nullable=False),
        sa.Column("tracking_number", sa.String(length=40), server_default="", nullable=False),
        sa.Column("tracking_url", sa.String(length=500), nullable=True),
        sa.Column("shipped_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index(op.f("ix_shipments_order_id"), "shipments", ["order_id"])
    op.create_index(op.f("ix_shipments_created_by"), "shipments", ["created_by"])

    op.create_table(
        "stock_movements",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("change", sa.Integer(), nullable=False),
        sa.Column("stock_after", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=16), nullable=False),
        sa.Column("order_id", sa.BigInteger(), sa.ForeignKey("orders.id", ondelete="SET NULL"), nullable=True),
        sa.Column("actor_user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("note", sa.String(length=200), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("change <> 0", name="ck_stock_movements_change_non_zero"),
        sa.CheckConstraint("stock_after >= 0", name="ck_stock_movements_stock_after_non_negative"),
        sa.CheckConstraint("reason IN ('initial', 'order', 'cancel', 'adjust')", name="ck_stock_movements_reason"),
    )
    op.create_index("ix_stock_movements_product_created", "stock_movements", ["product_id", "created_at"])
    op.create_index(op.f("ix_stock_movements_order_id"), "stock_movements", ["order_id"])
    op.create_index(op.f("ix_stock_movements_actor_user_id"), "stock_movements", ["actor_user_id"])

    # Duplicate-order protection.
    op.add_column("orders", sa.Column("checkout_token", sa.String(length=36), nullable=True))
    op.create_unique_constraint("orders_checkout_token_key", "orders", ["checkout_token"])

    # Foreign keys that had no index (joins and deletes scan the whole table without one).
    op.create_index(op.f("ix_order_items_product_id"), "order_items", ["product_id"])
    op.create_index(op.f("ix_order_events_actor_user_id"), "order_events", ["actor_user_id"])
    op.create_index(op.f("ix_refresh_tokens_expires_at"), "refresh_tokens", ["expires_at"])

    # Money integrity, enforced by the database itself (existing rows already satisfy these).
    op.create_check_constraint("ck_orders_subtotal_non_negative", "orders", "subtotal_paise >= 0")
    op.create_check_constraint("ck_orders_shipping_non_negative", "orders", "shipping_paise >= 0")
    op.create_check_constraint("ck_orders_total_matches", "orders", "total_paise = subtotal_paise + shipping_paise")
    op.create_check_constraint("ck_order_items_price_non_negative", "order_items", "unit_price_paise >= 0")

    # Inventory history starts from today's stock levels.
    op.execute(
        "INSERT INTO stock_movements (product_id, change, stock_after, reason, note) "
        "SELECT id, stock, stock, 'initial', 'Opening stock when stock history began' FROM products WHERE stock > 0"
    )


def downgrade() -> None:
    op.drop_constraint("ck_order_items_price_non_negative", "order_items", type_="check")
    op.drop_constraint("ck_orders_total_matches", "orders", type_="check")
    op.drop_constraint("ck_orders_shipping_non_negative", "orders", type_="check")
    op.drop_constraint("ck_orders_subtotal_non_negative", "orders", type_="check")
    op.drop_index(op.f("ix_refresh_tokens_expires_at"), table_name="refresh_tokens")
    op.drop_index(op.f("ix_order_events_actor_user_id"), table_name="order_events")
    op.drop_index(op.f("ix_order_items_product_id"), table_name="order_items")
    op.drop_constraint("orders_checkout_token_key", "orders", type_="unique")
    op.drop_column("orders", "checkout_token")
    op.drop_table("stock_movements")
    op.drop_table("shipments")
