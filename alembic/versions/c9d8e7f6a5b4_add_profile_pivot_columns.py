"""add profile pivot columns

Revision ID: c9d8e7f6a5b4
Revises: a5a6b412866b
Create Date: 2026-11-28 08:53:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'c9d8e7f6a5b4'
down_revision: Union[str, None] = 'a5a6b412866b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    is_sqlite = bind.dialect.name == "sqlite"
    inspector = sa.inspect(bind)
    existing_cols = {col["name"] for col in inspector.get_columns("profiles")}

    if "target_job_title" not in existing_cols:
        op.add_column("profiles", sa.Column("target_job_title", sa.String(length=150), nullable=True))
    if "target_company_type" not in existing_cols:
        op.add_column("profiles", sa.Column("target_company_type", sa.String(length=100), nullable=True))
    if "target_industry" not in existing_cols:
        op.add_column("profiles", sa.Column("target_industry", sa.String(length=100), nullable=True))
    if "transferable_skills" not in existing_cols:
        default_json = "'[]'" if is_sqlite else sa.text("'[]'::jsonb")
        json_type = sa.JSON() if is_sqlite else postgresql.JSONB(astext_type=sa.Text())
        op.add_column(
            "profiles",
            sa.Column("transferable_skills", json_type, server_default=default_json, nullable=False),
        )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    existing_cols = {col["name"] for col in inspector.get_columns("profiles")}

    if "transferable_skills" in existing_cols:
        op.drop_column("profiles", "transferable_skills")
    if "target_industry" in existing_cols:
        op.drop_column("profiles", "target_industry")
    if "target_company_type" in existing_cols:
        op.drop_column("profiles", "target_company_type")
    if "target_job_title" in existing_cols:
        op.drop_column("profiles", "target_job_title")
