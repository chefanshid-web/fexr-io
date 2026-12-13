"""add default cv download entitlement

Revision ID: f1a2b3c4d5e6
Revises: e7f8a9b0c1d2
Create Date: 2026-12-13 00:00:00.000000

Adds the one-time CV download entitlement consumed by /api/v1/profile/me/cv:

  * cv_download_unlocked - becomes true after the 10 AED CV export purchase
  * cv_unlocked_at       - audit timestamp for that purchase

Kept idempotent so it is safe on databases where create_all() already ran.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "f1a2b3c4d5e6"
down_revision: Union[str, None] = "e7f8a9b0c1d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    is_sqlite = bind.dialect.name == "sqlite"
    inspector = sa.inspect(bind)
    existing_cols = {col["name"] for col in inspector.get_columns("profiles")}

    if "cv_download_unlocked" not in existing_cols:
        op.add_column(
            "profiles",
            sa.Column(
                "cv_download_unlocked",
                sa.Boolean(),
                server_default=sa.false(),
                nullable=False,
            ),
        )
    if "cv_unlocked_at" not in existing_cols:
        op.add_column(
            "profiles",
            sa.Column("cv_unlocked_at", sa.DateTime(timezone=True), nullable=True),
        )

    # The model supplies the Python default; the DB default is only needed to
    # backfill existing rows during the migration.
    if not is_sqlite and "cv_download_unlocked" not in existing_cols:
        op.alter_column("profiles", "cv_download_unlocked", server_default=None)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_cols = {col["name"] for col in inspector.get_columns("profiles")}

    for column_name in ("cv_unlocked_at", "cv_download_unlocked"):
        if column_name in existing_cols:
            op.drop_column("profiles", column_name)
