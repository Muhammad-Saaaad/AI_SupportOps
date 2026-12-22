"""Set the first reply outcome default to NULL.

Revision ID: 20261220_02
Revises: 20261220_01
"""

from alembic import op
import sqlalchemy as sa

revision = "20261220_02"
down_revision = "20261220_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("tickets") as batch:
        batch.alter_column(
            "first_reply_route", existing_type=sa.String(16), server_default=sa.text("NULL")
        )


def downgrade() -> None:
    with op.batch_alter_table("tickets") as batch:
        batch.alter_column("first_reply_route", existing_type=sa.String(16), server_default=None)
