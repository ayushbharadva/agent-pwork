"""add unsafe score to documents"""

import sqlalchemy as sa
from alembic import op

revision = 'e2e2211c22bd'
down_revision = 'f9d84b5bc276'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('documents', sa.Column('unsafe_score', sa.Double(), nullable=True))


def downgrade() -> None:
    op.drop_column('documents', 'unsafe_score')
