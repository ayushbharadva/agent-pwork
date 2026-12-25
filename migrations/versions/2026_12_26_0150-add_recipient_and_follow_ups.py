"""add recipient and follow ups"""

import sqlalchemy as sa
from alembic import op

revision = '524b9d2e0d34'
down_revision = '744f1ae2bf78'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('follow_ups',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('approval_id', sa.Integer(), nullable=False),
    sa.Column('run_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('done', sa.Boolean(), nullable=False),
    sa.ForeignKeyConstraint(['approval_id'], ['approvals.id'], name=op.f('fk_follow_ups_approval_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_follow_ups')),
    sa.UniqueConstraint('approval_id', name=op.f('uq_follow_ups_approval_id'))
    )
    op.create_index(op.f('ix_follow_ups_run_at'), 'follow_ups', ['run_at'], unique=False)
    op.add_column('approvals', sa.Column('recipient', sa.String(), nullable=False))
    op.drop_constraint(op.f('uq_approvals_task_id'), 'approvals', type_='unique')
    op.create_unique_constraint(op.f('uq_approvals_task_id'), 'approvals', ['task_id', 'draft_version'])


def downgrade() -> None:
    op.drop_constraint(op.f('uq_approvals_task_id'), 'approvals', type_='unique')
    op.create_unique_constraint(op.f('uq_approvals_task_id'), 'approvals', ['task_id'], postgresql_nulls_not_distinct=False)
    op.drop_column('approvals', 'recipient')
    op.drop_index(op.f('ix_follow_ups_run_at'), table_name='follow_ups')
    op.drop_table('follow_ups')
