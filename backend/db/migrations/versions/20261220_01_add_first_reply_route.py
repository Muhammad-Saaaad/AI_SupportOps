"""Add first reply tracking to tickets.

Revision ID: 20261220_01
Revises: None
"""

from alembic import op
import sqlalchemy as sa

revision = "20261220_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    column = sa.Column("first_reply_route", sa.String(length=16), nullable=True)
    context = op.get_context()
    if context.dialect.name == "postgresql":
        op.add_column("tickets", column, if_not_exists=True)
        return

    if not context.as_sql:
        columns = sa.inspect(op.get_bind()).get_columns("tickets")
        if any(existing["name"] == column.name for existing in columns):
            return
    op.add_column("tickets", column)


def downgrade() -> None:
    op.drop_column("tickets", "first_reply_route")
