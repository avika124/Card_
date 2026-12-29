"""Market intelligence: the list of cards to read, saved page copies, every priced term,
the wording library, daily statistics and detected changes.

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('market_sources',
    sa.Column('card_key', sa.String(length=64), nullable=False),
    sa.Column('issuer', sa.String(length=100), nullable=False),
    sa.Column('card_name', sa.String(length=200), nullable=False),
    sa.Column('tier', sa.String(length=32), nullable=False),
    sa.Column('marketing_url', sa.Text(), nullable=False),
    sa.Column('terms_url', sa.Text(), server_default='', nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('(true)'), nullable=False),
    sa.Column('is_builtin', sa.Boolean(), server_default=sa.text('(false)'), nullable=False),
    sa.Column('position', sa.Integer(), server_default='0', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('card_key', name=op.f('pk_market_sources'))
    )
    op.create_table('market_page_copies',
    sa.Column('content_hash', sa.String(length=64), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('first_seen_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('content_hash', name=op.f('pk_market_page_copies'))
    )
    op.create_table('market_pages',
    sa.Column('id', sa.String(length=64), nullable=False),
    sa.Column('run_id', sa.String(length=64), nullable=False),
    sa.Column('card_key', sa.String(length=64), nullable=False),
    sa.Column('kind', sa.String(length=16), nullable=False),
    sa.Column('url', sa.Text(), nullable=False),
    sa.Column('fetched_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('error', sa.Text(), server_default='', nullable=False),
    sa.Column('content_hash', sa.String(length=64), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_market_pages'))
    )
    with op.batch_alter_table('market_pages', schema=None) as batch_op:
        batch_op.create_index('ix_market_pages_card_key_kind_fetched_at', ['card_key', 'kind', 'fetched_at'], unique=False)

    op.create_table('market_terms',
    sa.Column('id', sa.String(length=64), nullable=False),
    sa.Column('run_id', sa.String(length=64), nullable=False),
    sa.Column('card_key', sa.String(length=64), nullable=False),
    sa.Column('issuer', sa.String(length=100), nullable=False),
    sa.Column('card_name', sa.String(length=200), nullable=False),
    sa.Column('tier', sa.String(length=32), nullable=False),
    sa.Column('term', sa.String(length=48), nullable=False),
    sa.Column('value', sa.Float(), nullable=False),
    sa.Column('evidence', sa.Text(), server_default='', nullable=False),
    sa.Column('source_kind', sa.String(length=16), nullable=False),
    sa.Column('source_url', sa.Text(), nullable=False),
    sa.Column('status', sa.String(length=8), server_default='ok', nullable=False),
    sa.Column('held_reason', sa.Text(), server_default='', nullable=False),
    sa.Column('fetched_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_market_terms'))
    )
    with op.batch_alter_table('market_terms', schema=None) as batch_op:
        batch_op.create_index('ix_market_terms_card_key_term_fetched_at', ['card_key', 'term', 'fetched_at'], unique=False)
        batch_op.create_index('ix_market_terms_run_id', ['run_id'], unique=False)

    op.create_table('market_clauses',
    sa.Column('id', sa.String(length=64), nullable=False),
    sa.Column('card_key', sa.String(length=64), nullable=False),
    sa.Column('issuer', sa.String(length=100), nullable=False),
    sa.Column('card_name', sa.String(length=200), nullable=False),
    sa.Column('clause_type', sa.String(length=48), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('pattern', sa.Text(), nullable=False),
    sa.Column('pattern_hash', sa.String(length=40), nullable=False),
    sa.Column('source_kind', sa.String(length=16), nullable=False),
    sa.Column('source_url', sa.Text(), nullable=False),
    sa.Column('is_current', sa.Boolean(), server_default=sa.text('(true)'), nullable=False),
    sa.Column('first_seen_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_market_clauses')),
    sa.UniqueConstraint('card_key', 'clause_type', 'pattern_hash', name='uq_market_clauses_card_type_pattern')
    )
    with op.batch_alter_table('market_clauses', schema=None) as batch_op:
        batch_op.create_index('ix_market_clauses_clause_type_is_current', ['clause_type', 'is_current'], unique=False)

    op.create_table('market_stats_daily',
    sa.Column('observed_on', sa.Date(), nullable=False),
    sa.Column('tier', sa.String(length=32), nullable=False),
    sa.Column('term', sa.String(length=48), nullable=False),
    sa.Column('cards', sa.Integer(), nullable=False),
    sa.Column('median', sa.Float(), nullable=False),
    sa.Column('mean', sa.Float(), nullable=False),
    sa.Column('low', sa.Float(), nullable=False),
    sa.Column('high', sa.Float(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('observed_on', 'tier', 'term', name=op.f('pk_market_stats_daily'))
    )
    op.create_table('market_changes',
    sa.Column('id', sa.String(length=64), nullable=False),
    sa.Column('run_id', sa.String(length=64), nullable=False),
    sa.Column('detected_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('card_key', sa.String(length=64), nullable=False),
    sa.Column('issuer', sa.String(length=100), nullable=False),
    sa.Column('card_name', sa.String(length=200), nullable=False),
    sa.Column('kind', sa.String(length=16), nullable=False),
    sa.Column('subject', sa.String(length=48), nullable=False),
    sa.Column('old_value', sa.Text(), nullable=False),
    sa.Column('new_value', sa.Text(), nullable=False),
    sa.Column('source_url', sa.Text(), server_default='', nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_market_changes'))
    )
    with op.batch_alter_table('market_changes', schema=None) as batch_op:
        batch_op.create_index('ix_market_changes_detected_at', ['detected_at'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('market_changes', schema=None) as batch_op:
        batch_op.drop_index('ix_market_changes_detected_at')

    op.drop_table('market_changes')
    op.drop_table('market_stats_daily')
    with op.batch_alter_table('market_clauses', schema=None) as batch_op:
        batch_op.drop_index('ix_market_clauses_clause_type_is_current')

    op.drop_table('market_clauses')
    with op.batch_alter_table('market_terms', schema=None) as batch_op:
        batch_op.drop_index('ix_market_terms_run_id')
        batch_op.drop_index('ix_market_terms_card_key_term_fetched_at')

    op.drop_table('market_terms')
    with op.batch_alter_table('market_pages', schema=None) as batch_op:
        batch_op.drop_index('ix_market_pages_card_key_kind_fetched_at')

    op.drop_table('market_pages')
    op.drop_table('market_page_copies')
    op.drop_table('market_sources')
