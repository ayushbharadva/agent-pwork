"""add error to tasks"""

import sqlalchemy as sa
from alembic import op

revision = '744f1ae2bf78'
down_revision = 'd6a4bed0b637'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('tasks', sa.Column('error', sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column('tasks', 'error')
