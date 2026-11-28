"""add_pivot_workflow_columns

Revision ID: a5a6b412866b
Revises: e1a7b4c8d9e0
Create Date: 2026-11-28 07:31:26.157294

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a5a6b412866b'
down_revision: Union[str, None] = 'e1a7b4c8d9e0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. users table: add role & free_unlocks_used
    op.add_column('users', sa.Column('role', sa.String(length=20), server_default='user', nullable=False))
    op.add_column('users', sa.Column('free_unlocks_used', sa.Integer(), server_default='0', nullable=False))

    # 2. profiles table: add photo_data
    op.add_column('profiles', sa.Column('photo_data', sa.Text(), nullable=True))

    # 3. job_applications table: add is_unlocked, unlocked_at, has_manager_addon, apply_url
    op.add_column('job_applications', sa.Column('is_unlocked', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('job_applications', sa.Column('unlocked_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('job_applications', sa.Column('has_manager_addon', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('job_applications', sa.Column('apply_url', sa.String(length=1024), nullable=True))


def downgrade() -> None:
    # 3. job_applications table
    op.drop_column('job_applications', 'apply_url')
    op.drop_column('job_applications', 'has_manager_addon')
    op.drop_column('job_applications', 'unlocked_at')
    op.drop_column('job_applications', 'is_unlocked')

    # 2. profiles table
    op.drop_column('profiles', 'photo_data')

    # 1. users table
    op.drop_column('users', 'free_unlocks_used')
    op.drop_column('users', 'role')

