"""Offer builder: offers built from the template, and an organisation's own approved wording.

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('offers',
    sa.Column('id', sa.String(length=64), nullable=False),
    sa.Column('org_id', sa.String(length=64), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('created_by', sa.String(length=64), nullable=False),
    sa.Column('status', sa.String(length=32), server_default='draft', nullable=False),
    sa.Column('data', sa.JSON(), nullable=False),
    sa.Column('template_version', sa.String(length=32), nullable=False),
    sa.Column('rules_version', sa.String(length=32), nullable=False),
    sa.Column('submission_id', sa.String(length=64), nullable=True),
    sa.Column('submitted_text', sa.Text(), nullable=True),
    sa.Column('submitted_document', sa.JSON(), nullable=True),
    sa.Column('submitted_checks', sa.JSON(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_offers_created_by_users')),
    sa.ForeignKeyConstraint(['org_id'], ['organisations.id'], name=op.f('fk_offers_org_id_organisations')),
    sa.ForeignKeyConstraint(['submission_id'], ['submissions.id'], name=op.f('fk_offers_submission_id_submissions'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_offers'))
    )
    with op.batch_alter_table('offers', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_offers_created_by'), ['created_by'], unique=False)
        batch_op.create_index(batch_op.f('ix_offers_org_id'), ['org_id'], unique=False)

    op.create_table('offer_wordings',
    sa.Column('id', sa.String(length=64), nullable=False),
    sa.Column('org_id', sa.String(length=64), nullable=False),
    sa.Column('block_key', sa.String(length=64), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('created_by', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_offer_wordings_created_by_users')),
    sa.ForeignKeyConstraint(['org_id'], ['organisations.id'], name=op.f('fk_offer_wordings_org_id_organisations')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_offer_wordings'))
    )
    with op.batch_alter_table('offer_wordings', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_offer_wordings_org_id'), ['org_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('offer_wordings', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_offer_wordings_org_id'))

    op.drop_table('offer_wordings')
    with op.batch_alter_table('offers', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_offers_org_id'))
        batch_op.drop_index(batch_op.f('ix_offers_created_by'))

    op.drop_table('offers')
