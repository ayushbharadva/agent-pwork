"""add login"""

import sqlalchemy as sa
from alembic import op

revision = '1e61d2cf061b'
down_revision = '165b9234b52e'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The one local user from before the login. If it owns papers, we keep it, but nobody can sign in as it.
    op.execute("""
        DELETE FROM users WHERE email = 'me@localhost'
        AND NOT EXISTS (SELECT 1 FROM documents WHERE documents.user_id = users.id)
    """)
    op.create_table('logins',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('token_hash', sa.String(), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_logins_user_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_logins')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_logins_token_hash'))
    )
    op.create_index(op.f('ix_logins_user_id'), 'logins', ['user_id'], unique=False)
    op.add_column('users', sa.Column('password_hash', sa.String(), nullable=False, server_default='-'))
    op.alter_column('users', 'password_hash', server_default=None)
    op.add_column('users', sa.Column('wrong_tries', sa.Integer(), server_default='0', nullable=False))
    op.add_column('users', sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'locked_until')
    op.drop_column('users', 'wrong_tries')
    op.drop_column('users', 'password_hash')
    op.drop_index(op.f('ix_logins_user_id'), table_name='logins')
    op.drop_table('logins')
