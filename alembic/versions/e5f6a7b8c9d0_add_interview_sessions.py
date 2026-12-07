"""add interview_sessions table

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-12-08 00:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "e5f6a7b8c9d0"
down_revision: Union[str, None] = "d4e5f6a7b8c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "interview_sessions" in inspector.get_table_names():
        return

    is_sqlite = bind.dialect.name == "sqlite"
    uuid_type = sa.String(length=36) if is_sqlite else postgresql.UUID(as_uuid=True)
    json_type = sa.JSON() if is_sqlite else postgresql.JSONB(astext_type=sa.Text())
    default_json = "'[]'" if is_sqlite else sa.text("'[]'::jsonb")

    op.create_table(
        "interview_sessions",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column("user_id", uuid_type, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("application_id", uuid_type, sa.ForeignKey("job_applications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("target_role", sa.String(length=255), nullable=False),
        sa.Column("company_name", sa.String(length=255), nullable=False),
        sa.Column("difficulty", sa.String(length=30), server_default="executive", nullable=False),
        sa.Column("questions", json_type, server_default=default_json, nullable=False),
        sa.Column("evaluations", json_type, server_default=default_json, nullable=False),
        sa.Column("current_index", sa.Integer(), server_default="0", nullable=False),
        sa.Column("overall_score", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=30), server_default="in_progress", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_interview_sessions_user_id", "interview_sessions", ["user_id"])
    op.create_index("ix_interview_sessions_application_id", "interview_sessions", ["application_id"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "interview_sessions" in inspector.get_table_names():
        op.drop_table("interview_sessions")
