"""add_original_value_to_recipe_ingredients

Revision ID: e443d9e49e13
Revises: 
Create Date: 2025-12-30 12:32:54.897334

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e443d9e49e13'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Добавить колонку original_value в recipe_ingredients
    op.add_column('recipe_ingredients', sa.Column('original_value', sa.String(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    # Удалить колонку original_value из recipe_ingredients
    op.drop_column('recipe_ingredients', 'original_value')
