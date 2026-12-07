"""add application pipeline tracker and referral wallet columns

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-12-08 01:25:00.000000

"""
from typing import Sequence, Union
import secrets

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "f6a7b8c9d0e1"
down_revision: Union[str, None] = "e5f6a7b8c9d0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    is_sqlite = bind.dialect.name == "sqlite"
    uuid_type = sa.String(length=36) if is_sqlite else postgresql.UUID(as_uuid=True)

    user_cols = {c["name"] for c in inspector.get_columns("users")}
    user_indexes = {idx["name"] for idx in inspector.get_indexes("users")}

    if "referral_code" not in user_cols:
        op.add_column("users", sa.Column("referral_code", sa.String(length=16), nullable=True))
        rows = bind.execute(sa.text("SELECT id FROM users")).fetchall()
        for row in rows:
            code = f"FX{secrets.token_hex(3).upper()}"
            bind.execute(
                sa.text("UPDATE users SET referral_code = :code WHERE id = :uid"),
                {"code": code, "uid": row[0]},
            )
    if "ix_users_referral_code" not in user_indexes:
        op.create_index("ix_users_referral_code", "users", ["referral_code"], unique=True)

    if "referred_by_user_id" not in user_cols:
        op.add_column("users", sa.Column("referred_by_user_id", uuid_type, nullable=True))
    if "ix_users_referred_by_user_id" not in user_indexes:
        op.create_index("ix_users_referred_by_user_id", "users", ["referred_by_user_id"])

    if "referral_rewarded" not in user_cols:
        op.add_column(
            "users",
            sa.Column("referral_rewarded", sa.Boolean(), server_default=sa.false(), nullable=False),
        )

    app_cols = {c["name"] for c in inspector.get_columns("job_applications")}
    if "application_status" not in app_cols:
        op.add_column(
            "job_applications",
            sa.Column("application_status", sa.String(length=30), server_default="unlocked", nullable=False),
        )
    if "applied_at" not in app_cols:
        op.add_column(
            "job_applications",
            sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    app_cols = {c["name"] for c in inspector.get_columns("job_applications")}
    if "applied_at" in app_cols:
        op.drop_column("job_applications", "applied_at")
    if "application_status" in app_cols:
        op.drop_column("job_applications", "application_status")

    user_cols = {c["name"] for c in inspector.get_columns("users")}
    user_indexes = {idx["name"] for idx in inspector.get_indexes("users")}
    if "ix_users_referred_by_user_id" in user_indexes:
        op.drop_index("ix_users_referred_by_user_id", table_name="users")
    if "ix_users_referral_code" in user_indexes:
        op.drop_index("ix_users_referral_code", table_name="users")
    if "referral_rewarded" in user_cols:
        op.drop_column("users", "referral_rewarded")
    if "referred_by_user_id" in user_cols:
        op.drop_column("users", "referred_by_user_id")
    if "referral_code" in user_cols:
        op.drop_column("users", "referral_code")
