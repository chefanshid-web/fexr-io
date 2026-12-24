"""make job_applications.fit_score nullable and add ats_keyword_coverage + score_status

Revision ID: e2f3a4b5c6d7
Revises: d1e2f3a4b5c6
Create Date: 2026-12-25 01:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e2f3a4b5c6d7"
down_revision: Union[str, None] = "d1e2f3a4b5c6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    app_cols = {c["name"] for c in inspector.get_columns("job_applications")}

    with op.batch_alter_table("job_applications") as batch_op:
        batch_op.alter_column(
            "fit_score",
            existing_type=sa.Integer(),
            nullable=True,
        )
        if "ats_keyword_coverage" not in app_cols:
            batch_op.add_column(
                sa.Column("ats_keyword_coverage", sa.Integer(), nullable=True)
            )
        if "score_status" not in app_cols:
            batch_op.add_column(
                sa.Column("score_status", sa.String(length=32), nullable=True)
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    app_cols = {c["name"] for c in inspector.get_columns("job_applications")}

    with op.batch_alter_table("job_applications") as batch_op:
        if "score_status" in app_cols:
            batch_op.drop_column("score_status")
        if "ats_keyword_coverage" in app_cols:
            batch_op.drop_column("ats_keyword_coverage")
        batch_op.execute(sa.text("UPDATE job_applications SET fit_score = 0 WHERE fit_score IS NULL"))
        batch_op.alter_column(
            "fit_score",
            existing_type=sa.Integer(),
            nullable=False,
        )
