"""restyles signal_scores

안별 신호 점수 전후 (#114).

Revision ID: 5c1e9a7b2d40
Revises: 946086f6d1fb
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "5c1e9a7b2d40"
down_revision: str | None = "946086f6d1fb"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "restyles", sa.Column("signal_scores", postgresql.JSONB(astext_type=sa.Text()), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("restyles", "signal_scores")
