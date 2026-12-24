"""add cv_sessions table for 8-rule HITL ATS CV builder

Revision ID: d1e2f3a4b5c6
Revises: c8d9e0f1a2b3
Create Date: 2026-12-21 02:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "d1e2f3a4b5c6"
down_revision: Union[str, None] = "c8d9e0f1a2b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    is_sqlite = bind.dialect.name == "sqlite"
    uuid_type = sa.String(length=36) if is_sqlite else postgresql.UUID(as_uuid=True)
    json_type = sa.JSON() if is_sqlite else postgresql.JSONB(astext_type=sa.Text())

    if "cv_sessions" not in inspector.get_table_names():
        op.create_table(
            "cv_sessions",
            sa.Column("id", uuid_type, primary_key=True, nullable=False),
            sa.Column("user_id", uuid_type, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("status", sa.String(length=40), nullable=False, server_default="UPLOADED"),
            sa.Column("target_role", sa.String(length=255), nullable=True),
            sa.Column("target_market", sa.String(length=40), nullable=False, server_default="UAE/GCC"),
            sa.Column("page_mode", sa.String(length=20), nullable=False, server_default="1-page"),
            sa.Column("job_description", sa.Text(), nullable=True),
            sa.Column("original_filename", sa.String(length=255), nullable=True),
            sa.Column("raw_text", sa.Text(), nullable=True),
            sa.Column("ocr_rescued", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("page_count", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("words_per_page", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("locked_facts", json_type, nullable=False),
            sa.Column("raw_cv", json_type, nullable=False),
            sa.Column("audit_issues", json_type, nullable=False),
            sa.Column("hitl_questions", json_type, nullable=False),
            sa.Column("user_answers", json_type, nullable=False),
            sa.Column("final_cv", json_type, nullable=False),
            sa.Column("score_breakdown", json_type, nullable=False),
            sa.Column("highlight_test_passed", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("highlight_test_details", json_type, nullable=False),
            sa.Column("ats_extracted_text", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_cv_sessions_user_id", "cv_sessions", ["user_id"])
        op.create_index("ix_cv_sessions_status", "cv_sessions", ["status"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "cv_sessions" in inspector.get_table_names():
        op.drop_index("ix_cv_sessions_status", table_name="cv_sessions")
        op.drop_index("ix_cv_sessions_user_id", table_name="cv_sessions")
        op.drop_table("cv_sessions")
