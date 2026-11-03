"""add_dual_wallet_system

Revision ID: e1a7b4c8d9e0
Revises: 0cce2c5d6bc0
Create Date: 2026-11-03 06:21:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e1a7b4c8d9e0'
down_revision: Union[str, None] = '0cce2c5d6bc0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. users dual-wallet columns
    op.add_column('users', sa.Column('vacancy_credits', sa.Integer(), nullable=False, server_default='1'))
    op.add_column('users', sa.Column('contact_credits', sa.Integer(), nullable=False, server_default='0'))
    
    # 2. credit_ledger wallet_type
    op.add_column('credit_ledger', sa.Column('wallet_type', sa.String(length=20), nullable=False, server_default='vacancy'))
    
    # 3. payment_transactions tier and package fields
    op.add_column('payment_transactions', sa.Column('purchase_tier', sa.String(length=50), nullable=True))
    op.add_column('payment_transactions', sa.Column('vacancy_credits_granted', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('payment_transactions', sa.Column('contact_credits_granted', sa.Integer(), nullable=False, server_default='0'))


def downgrade() -> None:
    op.drop_column('payment_transactions', 'contact_credits_granted')
    op.drop_column('payment_transactions', 'vacancy_credits_granted')
    op.drop_column('payment_transactions', 'purchase_tier')
    op.drop_column('credit_ledger', 'wallet_type')
    op.drop_column('users', 'contact_credits')
    op.drop_column('users', 'vacancy_credits')
