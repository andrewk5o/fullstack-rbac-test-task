"""add role replace superuser

Revision ID: 55214cf8c6df
Revises: fe56fa70289e
Create Date: 2026-06-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '55214cf8c6df'
down_revision = 'fe56fa70289e'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "user",
        sa.Column(
            "role",
            sa.String(length=16),
            nullable=False,
            server_default="member",
        ),
    )
    op.execute("UPDATE \"user\" SET role = 'admin' WHERE is_superuser = TRUE")
    op.drop_column("user", "is_superuser")
    op.alter_column("user", "role", server_default=None)


def downgrade():
    op.add_column(
        "user",
        sa.Column(
            "is_superuser",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.execute("UPDATE \"user\" SET is_superuser = TRUE WHERE role = 'admin'")
    op.drop_column("user", "role")
    op.alter_column("user", "is_superuser", server_default=None)
