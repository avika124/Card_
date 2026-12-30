"""Company sign-in: remember which browser started it.

Revision ID: 0007
Revises: 0006
"""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("sso_logins", sa.Column("browser_hash", sa.String(64)))


def downgrade() -> None:
    op.drop_column("sso_logins", "browser_hash")
