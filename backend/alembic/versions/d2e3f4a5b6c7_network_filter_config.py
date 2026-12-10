"""Persist the filter channel of a network's view (ADR 0054).

Revision ID: d2e3f4a5b6c7
Revises: c1d2e3f4a5b6
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d2e3f4a5b6c7"
down_revision: Union[str, Sequence[str], None] = "c1d2e3f4a5b6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("networks", sa.Column("last_filter_config", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("networks", "last_filter_config")
