"""Stock: distributors, per-shop product settings, stock events.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-12
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "distributors",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("shop_id", sa.Integer(), sa.ForeignKey("shops.id"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("lead_days", sa.Float(), nullable=False),
    )
    op.create_index("ix_distributors_shop_id", "distributors", ["shop_id"])
    op.create_table(
        "shop_products",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("shop_id", sa.Integer(), sa.ForeignKey("shops.id"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("distributor_id", sa.Integer(), sa.ForeignKey("distributors.id"), nullable=True),
        sa.Column("pack_size", sa.Integer(), nullable=False),
        sa.Column("safety_days", sa.Float(), nullable=False),
        sa.Column("cover_days", sa.Float(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.UniqueConstraint("shop_id", "product_id"),
    )
    op.create_index("ix_shop_products_shop_id", "shop_products", ["shop_id"])
    op.create_table(
        "stock_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("shop_id", sa.Integer(), sa.ForeignKey("shops.id"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("scan_id", sa.Integer(), sa.ForeignKey("scans.id"), nullable=True),
    )
    op.create_index("ix_stock_events_shop_id", "stock_events", ["shop_id"])
    op.create_index("ix_stock_events_product_id", "stock_events", ["product_id"])


def downgrade() -> None:
    op.drop_table("stock_events")
    op.drop_table("shop_products")
    op.drop_table("distributors")
