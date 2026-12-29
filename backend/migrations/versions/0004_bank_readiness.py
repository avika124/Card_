"""Bank readiness: single sign-on, a sealed audit log, and tenant separation enforced by the database.

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa


revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None

# Tables whose rows belong to one organisation and carry its id.
_BY_ORG = ('users', 'submissions', 'notifications', 'reg_watches', 'library_chunks', 'offers', 'offer_wordings',
           'sso_connections', 'sso_logins')
# Tables that belong to a submission, and so to that submission's organisation.
_BY_SUBMISSION = ('findings', 'conflicts', 'reviews')

# A transaction that is bound to no organisation works in the system scope and sees every row.
# That includes one that never said anything, so a version of the application from before this
# migration keeps working while it is being replaced.
_SYSTEM = "coalesce(current_setting('app.org_id', true), '') IN ('', '*')"
_MINE = f"({_SYSTEM} OR org_id = current_setting('app.org_id', true))"
_MY_SUBMISSION = f"({_SYSTEM} OR EXISTS (SELECT 1 FROM submissions s WHERE s.id = submission_id))"
_APPEND_ONLY = "The audit log is append-only: entries cannot be changed or removed."


def upgrade() -> None:
    with op.batch_alter_table('users') as batch:
        batch.add_column(sa.Column('auth_method', sa.String(length=16), server_default='password', nullable=False))
        batch.add_column(sa.Column('sso_subject', sa.String(length=255), server_default='', nullable=False))
    with op.batch_alter_table('audit_log') as batch:
        batch.add_column(sa.Column('chain', sa.String(length=64), nullable=True))
        batch.add_column(sa.Column('seq', sa.BigInteger(), nullable=True))
        batch.add_column(sa.Column('prev_hash', sa.String(length=64), nullable=True))
        batch.add_column(sa.Column('entry_hash', sa.String(length=64), nullable=True))
        batch.create_unique_constraint('uq_audit_log_chain_seq', ['chain', 'seq'])

    op.create_table('sso_connections',
    sa.Column('org_id', sa.String(length=64), nullable=False),
    sa.Column('issuer', sa.String(length=500), nullable=False),
    sa.Column('client_id', sa.String(length=300), nullable=False),
    sa.Column('client_secret_enc', sa.Text(), server_default='', nullable=False),
    sa.Column('domains', sa.JSON(), nullable=False),
    sa.Column('default_role', sa.String(length=32), server_default='submitter', nullable=False),
    sa.Column('enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('required', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('updated_by', sa.String(length=64), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['org_id'], ['organisations.id'], name=op.f('fk_sso_connections_org_id_organisations')),
    sa.PrimaryKeyConstraint('org_id', name=op.f('pk_sso_connections'))
    )
    op.create_table('sso_logins',
    sa.Column('id', sa.String(length=64), nullable=False),
    sa.Column('org_id', sa.String(length=64), nullable=False),
    sa.Column('nonce', sa.String(length=128), nullable=False),
    sa.Column('code_verifier', sa.String(length=128), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('user_id', sa.String(length=64), nullable=True),
    sa.Column('exchange_hash', sa.String(length=64), nullable=True),
    sa.Column('exchanged_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['org_id'], ['organisations.id'], name=op.f('fk_sso_logins_org_id_organisations')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sso_logins'))
    )
    op.create_index(op.f('ix_sso_logins_org_id'), 'sso_logins', ['org_id'], unique=False)
    op.create_index(op.f('ix_sso_logins_created_at'), 'sso_logins', ['created_at'], unique=False)
    op.create_index(op.f('ix_sso_logins_exchange_hash'), 'sso_logins', ['exchange_hash'], unique=False)

    if op.get_bind().dialect.name == 'postgresql':
        _postgres_protections()
    else:
        for action in ('UPDATE', 'DELETE'):
            op.execute(f"CREATE TRIGGER audit_log_no_{action.lower()} BEFORE {action} ON audit_log "
                       f"BEGIN SELECT RAISE(ABORT, '{_APPEND_ONLY}'); END")


def _postgres_protections() -> None:
    # The audit log can only grow. This holds for every database user, including the application's.
    op.execute(f"""
        CREATE FUNCTION audit_log_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION '{_APPEND_ONLY}';
        END $$""")
    op.execute("CREATE TRIGGER audit_log_append_only BEFORE UPDATE OR DELETE ON audit_log "
               "FOR EACH ROW EXECUTE FUNCTION audit_log_append_only()")

    # Row-level security. The application says, at the start of every transaction, which
    # organisation it is working for (or '*' for work that belongs to none: sign-in, schedules,
    # migrations). Once it has named an organisation, the database shows it no other's rows,
    # whatever the query asks for.
    # FORCE makes the policies apply to the tables' owner too, which is the user the app connects as.
    for table in _BY_ORG:
        _secure(table, f"CREATE POLICY tenant ON {table} USING {_MINE} WITH CHECK {_MINE}")
    for table in _BY_SUBMISSION:
        _secure(table, f"CREATE POLICY tenant ON {table} USING {_MY_SUBMISSION} WITH CHECK {_MY_SUBMISSION}")
    # Anyone may add an audit entry; an organisation reads only its own.
    _secure('audit_log', f"CREATE POLICY tenant_read ON audit_log FOR SELECT USING {_MINE}",
            "CREATE POLICY tenant_write ON audit_log FOR INSERT WITH CHECK (true)")


def _secure(table: str, *policies: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    for policy in policies:
        op.execute(policy)


def downgrade() -> None:
    if op.get_bind().dialect.name == 'postgresql':
        for table in _BY_ORG + _BY_SUBMISSION:
            op.execute(f"DROP POLICY IF EXISTS tenant ON {table}")
            op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
        op.execute("DROP POLICY IF EXISTS tenant_read ON audit_log")
        op.execute("DROP POLICY IF EXISTS tenant_write ON audit_log")
        op.execute("ALTER TABLE audit_log NO FORCE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE audit_log DISABLE ROW LEVEL SECURITY")
        op.execute("DROP TRIGGER IF EXISTS audit_log_append_only ON audit_log")
        op.execute("DROP FUNCTION IF EXISTS audit_log_append_only()")
    else:
        op.execute("DROP TRIGGER IF EXISTS audit_log_no_update")
        op.execute("DROP TRIGGER IF EXISTS audit_log_no_delete")
    op.drop_table('sso_logins')
    op.drop_table('sso_connections')
    with op.batch_alter_table('audit_log') as batch:
        batch.drop_constraint('uq_audit_log_chain_seq', type_='unique')
        for column in ('entry_hash', 'prev_hash', 'seq', 'chain'):
            batch.drop_column(column)
    with op.batch_alter_table('users') as batch:
        batch.drop_column('sso_subject')
        batch.drop_column('auth_method')
