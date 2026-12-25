"""add word search to chunks"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '3b6c2f6f969e'
down_revision = '40e4877c5a5f'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('chunks', sa.Column('words', postgresql.TSVECTOR(), sa.Computed("to_tsvector('english'::regconfig, regexp_replace(regexp_replace(text, '(\\d),(?=\\d)', '\\1', 'g'), '[-/]', ' ', 'g'))", persisted=True), nullable=False))
    op.create_index('ix_chunks_words', 'chunks', ['words'], unique=False, postgresql_using='gin')


def downgrade() -> None:
    op.drop_index('ix_chunks_words', table_name='chunks', postgresql_using='gin')
    op.drop_column('chunks', 'words')
