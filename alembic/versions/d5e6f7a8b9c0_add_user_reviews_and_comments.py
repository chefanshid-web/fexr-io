"""add user_reviews and review_comments tables

Revision ID: d5e6f7a8b9c0
Revises: c3d4e5f6a7b8
Create Date: 2026-12-09 13:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "d5e6f7a8b9c0"
down_revision: Union[str, None] = "c3d4e5f6a7b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    is_sqlite = bind.dialect.name == "sqlite"
    uuid_type = sa.String(length=36) if is_sqlite else postgresql.UUID(as_uuid=True)

    if "user_reviews" not in existing_tables:
        op.create_table(
            "user_reviews",
            sa.Column("id", uuid_type, primary_key=True, nullable=False),
            sa.Column("user_id", uuid_type, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("display_name", sa.String(length=120), nullable=False),
            sa.Column("target_role", sa.String(length=150), nullable=False),
            sa.Column("city", sa.String(length=100), server_default="Dubai, UAE", nullable=False),
            sa.Column("rating", sa.Integer(), nullable=False),
            sa.Column("comment_text", sa.Text(), nullable=False),
            sa.Column("is_featured", sa.Boolean(), server_default=sa.text("0" if is_sqlite else "false"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_user_reviews_user_id", "user_reviews", ["user_id"])

    if "review_comments" not in existing_tables:
        op.create_table(
            "review_comments",
            sa.Column("id", uuid_type, primary_key=True, nullable=False),
            sa.Column("review_id", uuid_type, sa.ForeignKey("user_reviews.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", uuid_type, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("display_name", sa.String(length=120), nullable=False),
            sa.Column("role_badge", sa.String(length=120), nullable=True),
            sa.Column("comment_text", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_review_comments_review_id", "review_comments", ["review_id"])
        op.create_index("ix_review_comments_user_id", "review_comments", ["user_id"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    if "review_comments" in existing_tables:
        op.drop_table("review_comments")
    if "user_reviews" in existing_tables:
        op.drop_table("user_reviews")
