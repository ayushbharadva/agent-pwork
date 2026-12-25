"""add actions"""

import sqlalchemy as sa
from alembic import op

revision = '165b9234b52e'
down_revision = '524b9d2e0d34'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('actions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('approval_id', sa.Integer(), nullable=False),
    sa.Column('tool', sa.String(), nullable=False),
    sa.Column('unique_key', sa.String(), nullable=False),
    sa.Column('done_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['approval_id'], ['approvals.id'], name=op.f('fk_actions_approval_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_actions')),
    sa.UniqueConstraint('approval_id', 'tool', name=op.f('uq_actions_approval_id')),
    sa.UniqueConstraint('unique_key', name=op.f('uq_actions_unique_key'))
    )


def downgrade() -> None:
    op.drop_table('actions')
