"""add lifelong career profile columns

Revision ID: e7f8a9b0c1d2
Revises: d5e6f7a8b9c0
Create Date: 2026-12-10 00:00:00.000000

Adds the Lifelong Career Vault fields consumed by /api/v1/profile:
headline, work_history, education_history, availability,
public_slug and is_public_card.

Kept idempotent so it is safe on databases where
Base.metadata.create_all() already materialised these columns.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'e7f8a9b0c1d2'
down_revision: Union[str, None] = 'd5e6f7a8b9c0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    is_sqlite = bind.dialect.name == "sqlite"
    inspector = sa.inspect(bind)
    existing_cols = {col["name"] for col in inspector.get_columns("profiles")}

    if "headline" not in existing_cols:
        op.add_column("profiles", sa.Column("headline", sa.String(length=255), nullable=True))
    if "availability" not in existing_cols:
        op.add_column("profiles", sa.Column("availability", sa.String(length=100), nullable=True))
    if "is_public_card" not in existing_cols:
        op.add_column(
            "profiles",
            sa.Column("is_public_card", sa.Boolean(), server_default=sa.false(), nullable=False),
        )

    json_type = sa.JSON() if is_sqlite else postgresql.JSONB(astext_type=sa.Text())
    default_json = "'[]'" if is_sqlite else sa.text("'[]'::jsonb")
    for column_name in ("work_history", "education_history"):
        if column_name not in existing_cols:
            op.add_column(
                "profiles",
                sa.Column(column_name, json_type, server_default=default_json, nullable=False),
            )

    if "public_slug" not in existing_cols:
        op.add_column("profiles", sa.Column("public_slug", sa.String(length=100), nullable=True))

    # Default DB-level values should not outlive the migration; the model
    # supplies defaults in Python. Drop the server defaults where supported.
    if not is_sqlite:
        for column_name in ("work_history", "education_history"):
            op.alter_column("profiles", column_name, server_default=None)

    fresh_inspector = sa.inspect(bind)
    existing_indexes = {idx["name"] for idx in fresh_inspector.get_indexes("profiles")}
    if "ix_profiles_public_slug" not in existing_indexes:
        op.create_index("ix_profiles_public_slug", "profiles", ["public_slug"], unique=True)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_cols = {col["name"] for col in inspector.get_columns("profiles")}
    existing_indexes = {idx["name"] for idx in inspector.get_indexes("profiles")}

    if "ix_profiles_public_slug" in existing_indexes:
        op.drop_index("ix_profiles_public_slug", table_name="profiles")

    for column_name in (
        "public_slug",
        "education_history",
        "work_history",
        "is_public_card",
        "availability",
        "headline",
    ):
        if column_name in existing_cols:
            op.drop_column("profiles", column_name)
