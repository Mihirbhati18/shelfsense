"""Link each reference to the scanned packet it came from, so answers can be undone.

References made before this revision keep an empty link: undoing their answer
clears the answer but cannot find the reference.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TABLE = "product_references"
FOREIGN_KEY = "fk_product_references_scan_item"
INDEX = "ix_product_references_scan_item_id"


def upgrade() -> None:
    with op.batch_alter_table(TABLE) as batch:  # SQLite cannot add a constraint in place
        batch.add_column(sa.Column("scan_item_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(FOREIGN_KEY, "scan_items", ["scan_item_id"], ["id"])
        batch.create_index(INDEX, ["scan_item_id"])


def downgrade() -> None:
    with op.batch_alter_table(TABLE) as batch:
        batch.drop_index(INDEX)
        batch.drop_constraint(FOREIGN_KEY, type_="foreignkey")
        batch.drop_column("scan_item_id")
