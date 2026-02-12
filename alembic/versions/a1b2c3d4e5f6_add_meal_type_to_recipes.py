"""Add meal_type column to recipes table

Revision ID: a1b2c3d4e5f6
Revises: 84e5c65408d8
Create Date: 2026-02-12 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = '84e5c65408d8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add meal_type column to recipes table."""
    op.add_column('recipes', sa.Column('meal_type', sa.String(), nullable=True))


def downgrade() -> None:
    """Remove meal_type column from recipes table."""
    op.drop_column('recipes', 'meal_type')
