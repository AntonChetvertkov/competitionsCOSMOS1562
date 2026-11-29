"""contest soft delete: contests.deleted_at

Revision ID: b81d5e3c6a20
Revises: a7c41f2b9e10
Create Date: 2026-11-29
"""
from alembic import op
import sqlalchemy as sa

revision = "b81d5e3c6a20"
down_revision = "a7c41f2b9e10"
branch_labels = None
depends_on = None


def upgrade():
    # A plain ADD COLUMN: SQLite does this in place, so no table rebuild.
    op.add_column("contests", sa.Column("deleted_at", sa.DateTime(), nullable=True))


def downgrade():
    with op.batch_alter_table("contests") as batch_op:
        batch_op.drop_column("deleted_at")
