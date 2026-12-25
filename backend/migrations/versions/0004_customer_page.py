"""The shop's page for customers: link, WhatsApp number, hidden products.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-25
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "shops", sa.Column("page_open", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.add_column("shops", sa.Column("page_code", sa.String(20), nullable=True))
    op.add_column("shops", sa.Column("whatsapp", sa.String(15), nullable=True))
    op.create_index("ix_shops_page_code", "shops", ["page_code"], unique=True)
    op.add_column(
        "shop_products",
        sa.Column("hidden", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("shop_products", "hidden")
    op.drop_index("ix_shops_page_code", "shops")
    op.drop_column("shops", "whatsapp")
    op.drop_column("shops", "page_code")
    op.drop_column("shops", "page_open")
