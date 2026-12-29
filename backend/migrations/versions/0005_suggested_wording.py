"""Findings can carry a draft of replacement wording, shown as a redline on the review screen.

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A new column with a default: findings written before this keep working and read as "no draft".
    with op.batch_alter_table('findings', schema=None) as batch_op:
        batch_op.add_column(sa.Column('suggested_wording', sa.Text(), server_default='', nullable=False))


def downgrade() -> None:
    with op.batch_alter_table('findings', schema=None) as batch_op:
        batch_op.drop_column('suggested_wording')
