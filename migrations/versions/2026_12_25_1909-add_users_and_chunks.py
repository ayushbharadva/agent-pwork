"""add users and chunks"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision = '40e4877c5a5f'
down_revision = 'f00b3af8e581'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")  # turns on vector search in PostgreSQL
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('email', sa.String(), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('email', name=op.f('uq_users_email'))
    )
    # The one local user. Papers that are already saved will belong to them.
    op.execute("INSERT INTO users (email) VALUES ('me@localhost')")

    op.create_table('chunks',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('document_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('page', sa.Integer(), nullable=False),
    sa.Column('text', sa.String(), nullable=False),
    sa.Column('embedding', Vector(768), nullable=False),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name=op.f('fk_chunks_document_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_chunks_user_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_chunks'))
    )
    op.create_index(op.f('ix_chunks_document_id'), 'chunks', ['document_id'], unique=False)
    op.create_index(op.f('ix_chunks_user_id'), 'chunks', ['user_id'], unique=False)
    # Add the columns empty, fill them for old papers, and only then make them required.
    op.add_column('documents', sa.Column('user_id', sa.Integer(), nullable=True))
    op.add_column('documents', sa.Column('indexed', sa.Boolean(), nullable=True))
    op.execute("UPDATE documents SET user_id = (SELECT min(id) FROM users), indexed = false")
    op.alter_column('documents', 'user_id', nullable=False)
    op.alter_column('documents', 'indexed', nullable=False)
    op.create_index(op.f('ix_documents_user_id'), 'documents', ['user_id'], unique=False)
    op.create_foreign_key(op.f('fk_documents_user_id'), 'documents', 'users', ['user_id'], ['id'], ondelete='CASCADE')


def downgrade() -> None:
    op.drop_constraint(op.f('fk_documents_user_id'), 'documents', type_='foreignkey')
    op.drop_index(op.f('ix_documents_user_id'), table_name='documents')
    op.drop_column('documents', 'indexed')
    op.drop_column('documents', 'user_id')
    op.drop_index(op.f('ix_chunks_user_id'), table_name='chunks')
    op.drop_index(op.f('ix_chunks_document_id'), table_name='chunks')
    op.drop_table('chunks')
    op.drop_table('users')
