"""add recruiter portal tables (profiles, jobs, candidates)

Revision ID: b7c8d9e0f1a2
Revises: f1a2b3c4d5e6
Create Date: 2026-12-13 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "b7c8d9e0f1a2"
down_revision: Union[str, None] = "f1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    is_sqlite = bind.dialect.name == "sqlite"
    uuid_type = sa.String(length=36) if is_sqlite else postgresql.UUID(as_uuid=True)
    json_type = sa.JSON() if is_sqlite else postgresql.JSONB()
    existing = set(inspector.get_table_names())

    if "recruiter_profiles" not in existing:
        op.create_table(
            "recruiter_profiles",
            sa.Column("id", uuid_type, primary_key=True),
            sa.Column("user_id", uuid_type, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("company_name", sa.String(length=255), nullable=False),
            sa.Column("company_website", sa.String(length=512), nullable=True),
            sa.Column("industry", sa.String(length=150), nullable=True),
            sa.Column("company_size", sa.String(length=50), nullable=True),
            sa.Column("location", sa.String(length=150), nullable=True),
            sa.Column("about", sa.Text(), nullable=True),
            sa.Column("logo_url", sa.String(length=1024), nullable=True),
            sa.Column("contact_email", sa.String(length=255), nullable=True),
            sa.Column("contact_phone", sa.String(length=50), nullable=True),
            sa.Column("is_verified", sa.Boolean(), server_default=sa.false(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
            sa.UniqueConstraint("user_id", name="uq_recruiter_profiles_user_id"),
        )

    if "recruiter_jobs" not in existing:
        op.create_table(
            "recruiter_jobs",
            sa.Column("id", uuid_type, primary_key=True),
            sa.Column("recruiter_id", uuid_type, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("company_name", sa.String(length=255), nullable=False),
            sa.Column("location", sa.String(length=150), nullable=True),
            sa.Column("work_mode", sa.String(length=30), server_default="onsite", nullable=False),
            sa.Column("employment_type", sa.String(length=30), server_default="full_time", nullable=False),
            sa.Column("seniority", sa.String(length=30), server_default="mid", nullable=False),
            sa.Column("salary_min_aed", sa.Integer(), nullable=True),
            sa.Column("salary_max_aed", sa.Integer(), nullable=True),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("requirements", json_type, server_default="[]", nullable=False),
            sa.Column(
                "status",
                sa.Enum("DRAFT", "OPEN", "PAUSED", "CLOSED", name="recruiterjobstatus"),
                server_default="DRAFT",
                nullable=False,
            ),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        )
        op.create_index("ix_recruiter_jobs_recruiter_id", "recruiter_jobs", ["recruiter_id"])

    if "recruiter_candidates" not in existing:
        op.create_table(
            "recruiter_candidates",
            sa.Column("id", uuid_type, primary_key=True),
            sa.Column(
                "job_id",
                uuid_type,
                sa.ForeignKey("recruiter_jobs.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("recruiter_id", uuid_type, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("candidate_user_id", uuid_type, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("source", sa.String(length=20), server_default="applied", nullable=False),
            sa.Column(
                "stage",
                sa.Enum(
                    "NEW", "SHORTLISTED", "INTERVIEW", "OFFER", "HIRED", "REJECTED",
                    name="candidatestage",
                ),
                server_default="NEW",
                nullable=False,
            ),
            sa.Column("match_score", sa.Integer(), server_default="0", nullable=False),
            sa.Column("note", sa.Text(), nullable=True),
            sa.Column("unlocked", sa.Boolean(), server_default=sa.false(), nullable=False),
            sa.Column("unlocked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
            sa.UniqueConstraint("job_id", "candidate_user_id", name="uq_recruiter_candidate_job_user"),
        )
        op.create_index("ix_recruiter_candidates_job_id", "recruiter_candidates", ["job_id"])
        op.create_index("ix_recruiter_candidates_recruiter_id", "recruiter_candidates", ["recruiter_id"])
        op.create_index("ix_recruiter_candidates_candidate_user_id", "recruiter_candidates", ["candidate_user_id"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if "recruiter_candidates" in existing:
        op.drop_table("recruiter_candidates")
    if "recruiter_jobs" in existing:
        op.drop_table("recruiter_jobs")
    if "recruiter_profiles" in existing:
        op.drop_table("recruiter_profiles")
