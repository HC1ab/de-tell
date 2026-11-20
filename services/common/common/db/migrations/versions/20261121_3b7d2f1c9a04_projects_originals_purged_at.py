"""projects originals_purged_at

원본 24시간 자동 삭제(#21)가 끝난 프로젝트를 표시한다.

Revision ID: 3b7d2f1c9a04
Revises: e85a8c5d9b72
Create Date: 2026-11-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "3b7d2f1c9a04"
down_revision: str | None = "e85a8c5d9b72"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("originals_purged_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("projects", "originals_purged_at")
