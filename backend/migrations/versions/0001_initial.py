"""Initial schema: shops, products, references, scans.

Revision ID: 0001
Revises:
Create Date: 2026-12-11
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "shops",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "products",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("barcode", sa.String(14), nullable=True),
        sa.Column("key", sa.String(400), nullable=False, unique=True),
        sa.Column("brand", sa.String(120), nullable=False),
        sa.Column("product", sa.String(200), nullable=False),
        sa.Column("variant", sa.String(120), nullable=True),
        sa.Column("size", sa.String(60), nullable=True),
        sa.Column("mrp", sa.Float(), nullable=True),
        sa.Column("pack_type", sa.String(20), nullable=False),
        sa.Column("units_per_pack", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(120), nullable=True),
        sa.Column("source", sa.String(60), nullable=True),
    )
    op.create_index("ix_products_barcode", "products", ["barcode"], unique=True)
    op.create_table(
        "product_references",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("shop_id", sa.Integer(), sa.ForeignKey("shops.id"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("confirmations", sa.Integer(), nullable=False),
        sa.Column("model", sa.String(60), nullable=False),
        sa.Column("dim", sa.Integer(), nullable=False),
        sa.Column("embedding", sa.LargeBinary(), nullable=False),
        sa.Column("image_path", sa.String(300), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_product_references_shop_id", "product_references", ["shop_id"])
    op.create_index("ix_product_references_product_id", "product_references", ["product_id"])
    op.create_table(
        "scans",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("shop_id", sa.Integer(), sa.ForeignKey("shops.id"), nullable=False),
        sa.Column("image_path", sa.String(300), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("duration_ms", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_scans_shop_id", "scans", ["shop_id"])
    op.create_table(
        "scan_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("scan_id", sa.Integer(), sa.ForeignKey("scans.id"), nullable=False),
        sa.Column("x1", sa.Float(), nullable=False),
        sa.Column("y1", sa.Float(), nullable=False),
        sa.Column("x2", sa.Float(), nullable=False),
        sa.Column("y2", sa.Float(), nullable=False),
        sa.Column("level", sa.String(10), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=True),
        sa.Column("similarity", sa.Float(), nullable=False),
        sa.Column("options", sa.JSON(), nullable=False),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.Column(
            "confirmed_product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=True
        ),
    )
    op.create_index("ix_scan_items_scan_id", "scan_items", ["scan_id"])


def downgrade() -> None:
    op.drop_table("scan_items")
    op.drop_table("scans")
    op.drop_table("product_references")
    op.drop_table("products")
    op.drop_table("shops")
