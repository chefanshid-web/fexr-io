"""add expat moat profile fields, company brief cache, and 30-day revision count

Revision ID: a1b2c3d4e5f7
Revises: f6a7b8c9d0e1
Create Date: 2026-12-08 02:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "a1b2c3d4e5f7"
down_revision: Union[str, None] = "f6a7b8c9d0e1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    is_sqlite = bind.dialect.name == "sqlite"
    uuid_type = sa.String(length=36) if is_sqlite else postgresql.UUID(as_uuid=True)

    profile_cols = {c["name"] for c in inspector.get_columns("profiles")}
    if "target_country" not in profile_cols:
        op.add_column(
            "profiles",
            sa.Column("target_country", sa.String(length=10), server_default="AE", nullable=False),
        )
    if "nationality" not in profile_cols:
        op.add_column(
            "profiles",
            sa.Column("nationality", sa.String(length=100), nullable=True),
        )

    app_cols = {c["name"] for c in inspector.get_columns("job_applications")}
    if "revision_count" not in app_cols:
        op.add_column(
            "job_applications",
            sa.Column("revision_count", sa.Integer(), server_default="0", nullable=False),
        )

    if "company_brief_caches" not in inspector.get_table_names():
        op.create_table(
            "company_brief_caches",
            sa.Column("id", uuid_type, primary_key=True, nullable=False),
            sa.Column("normalized_company", sa.String(length=255), nullable=False),
            sa.Column("country_code", sa.String(length=10), server_default="AE", nullable=False),
            sa.Column("company_name", sa.String(length=255), nullable=False),
            sa.Column("brief_text", sa.Text(), nullable=False),
            sa.Column("cached_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_company_brief_caches_normalized_company", "company_brief_caches", ["normalized_company"])
        op.create_index("ix_company_brief_caches_country_code", "company_brief_caches", ["country_code"])
        op.create_index("ix_company_brief_lookup", "company_brief_caches", ["normalized_company", "country_code"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if "company_brief_caches" in inspector.get_table_names():
        op.drop_table("company_brief_caches")

    app_cols = {c["name"] for c in inspector.get_columns("job_applications")}
    if "revision_count" in app_cols:
        op.drop_column("job_applications", "revision_count")

    profile_cols = {c["name"] for c in inspector.get_columns("profiles")}
    if "nationality" in profile_cols:
        op.drop_column("profiles", "nationality")
    if "target_country" in profile_cols:
        op.drop_column("profiles", "target_country")
