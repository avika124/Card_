"""Results of the accuracy check: labelled test documents run through the analysis.

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa


revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None

_SYSTEM = "coalesce(current_setting('app.org_id', true), '') IN ('', '*')"
_MINE = f"({_SYSTEM} OR org_id = current_setting('app.org_id', true))"


def upgrade() -> None:
    op.create_table(
        'accuracy_runs',
        sa.Column('id', sa.String(length=64), nullable=False),
        sa.Column('org_id', sa.String(length=64), nullable=False),
        sa.Column('started_by', sa.String(length=64), nullable=False),
        sa.Column('status', sa.String(length=16), server_default='running', nullable=False),
        sa.Column('set_version', sa.String(length=32), nullable=False),
        sa.Column('model', sa.String(length=100), nullable=False),
        sa.Column('library_loaded', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('summary', sa.JSON(), nullable=True),
        sa.Column('results', sa.JSON(), nullable=False),
        sa.Column('error', sa.Text(), server_default='', nullable=False),
        sa.ForeignKeyConstraint(['org_id'], ['organisations.id'], name=op.f('fk_accuracy_runs_org_id_organisations')),
        sa.ForeignKeyConstraint(['started_by'], ['users.id'], name=op.f('fk_accuracy_runs_started_by_users')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_accuracy_runs')),
    )
    op.create_index(op.f('ix_accuracy_runs_org_id'), 'accuracy_runs', ['org_id'], unique=False)
    op.create_index(op.f('ix_accuracy_runs_started_at'), 'accuracy_runs', ['started_at'], unique=False)
    if op.get_bind().dialect.name == 'postgresql':
        # The same rule as every other organisation-owned table (see 0004).
        op.execute("ALTER TABLE accuracy_runs ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE accuracy_runs FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant ON accuracy_runs USING {_MINE} WITH CHECK {_MINE}")


def downgrade() -> None:
    op.drop_table('accuracy_runs')
