"""product photo gallery: replace image_url with an ordered images list

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column("images", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
    )
    # Carry any existing single photo URL into the new list.
    op.execute("UPDATE products SET images = jsonb_build_array(image_url) WHERE image_url IS NOT NULL AND image_url <> ''")
    op.drop_column("products", "image_url")


def downgrade() -> None:
    op.add_column("products", sa.Column("image_url", sa.String(length=500), nullable=True))
    op.execute("UPDATE products SET image_url = images->>0 WHERE jsonb_array_length(images) > 0")
    op.drop_column("products", "images")
