"""invoices (sequential numbers per financial year), order status events, store settings

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Nullable so a server still running the previous version can keep taking orders until it
    # is restarted; the app always fills these in, and existing orders are back-filled below.
    op.add_column("orders", sa.Column("invoice_number", sa.String(length=16), nullable=True))
    op.add_column("orders", sa.Column("invoice_date", sa.DateTime(timezone=True), nullable=True))
    op.add_column("orders", sa.Column("seller", postgresql.JSONB(), nullable=True))
    op.create_unique_constraint("orders_invoice_number_key", "orders", ["invoice_number"])

    op.create_table(
        "invoice_counters",
        sa.Column("fy", sa.String(length=5), primary_key=True),
        sa.Column("last_number", sa.Integer(), nullable=False),
    )
    op.create_table(
        "order_events",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("order_id", sa.BigInteger(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("actor", sa.String(length=16), nullable=False),
        sa.Column("actor_user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("actor IN ('customer', 'admin', 'system')", name="ck_order_events_actor"),
    )
    op.create_index(op.f("ix_order_events_order_id"), "order_events", ["order_id"])
    op.create_table(
        "store_settings",
        sa.Column("key", sa.String(length=40), primary_key=True),
        sa.Column("value", postgresql.JSONB(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    # Back-fill: number existing orders in date order within each Indian financial year (April-March, IST).
    op.execute("""
        WITH ist AS (
            SELECT id, created_at,
                   EXTRACT(YEAR FROM created_at AT TIME ZONE 'Asia/Kolkata')::int AS y,
                   EXTRACT(MONTH FROM created_at AT TIME ZONE 'Asia/Kolkata')::int AS m
            FROM orders WHERE invoice_number IS NULL
        ), fy AS (
            SELECT id, created_at, CASE WHEN m >= 4 THEN y ELSE y - 1 END AS start_year FROM ist
        ), numbered AS (
            SELECT id,
                   lpad((start_year % 100)::text, 2, '0') || '-' || lpad(((start_year + 1) % 100)::text, 2, '0') AS fy,
                   row_number() OVER (PARTITION BY start_year ORDER BY created_at, id) AS rn
            FROM fy
        )
        UPDATE orders o
        SET invoice_number = 'RC/' || n.fy || '/' || lpad(n.rn::text, 5, '0'), invoice_date = o.created_at
        FROM numbered n WHERE o.id = n.id
    """)
    op.execute("""
        INSERT INTO invoice_counters (fy, last_number)
        SELECT split_part(invoice_number, '/', 2), max(split_part(invoice_number, '/', 3)::int)
        FROM orders WHERE invoice_number IS NOT NULL GROUP BY 1
    """)
    # Timeline for existing orders: when they were placed, and their current status if it moved on.
    op.execute("INSERT INTO order_events (order_id, status, actor, actor_user_id, created_at) "
               "SELECT id, 'placed', 'customer', user_id, created_at FROM orders")
    op.execute("INSERT INTO order_events (order_id, status, actor, created_at) "
               "SELECT id, status, 'system', updated_at FROM orders WHERE status <> 'placed'")


def downgrade() -> None:
    op.drop_table("store_settings")
    op.drop_index(op.f("ix_order_events_order_id"), table_name="order_events")
    op.drop_table("order_events")
    op.drop_table("invoice_counters")
    op.drop_constraint("orders_invoice_number_key", "orders", type_="unique")
    op.drop_column("orders", "seller")
    op.drop_column("orders", "invoice_date")
    op.drop_column("orders", "invoice_number")
