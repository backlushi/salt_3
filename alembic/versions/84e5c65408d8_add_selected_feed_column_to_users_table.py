"""Add selected_feed column to users table

Revision ID: 84e5c65408d8
Revises: e443d9e49e13
Create Date: 2025-12-30 18:45:32.423426

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '84e5c65408d8'
down_revision: Union[str, Sequence[str], None] = 'e443d9e49e13'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Add selected_feed column to users table
    op.add_column('users', sa.Column('selected_feed', sa.String(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    # Remove selected_feed column from users table
    op.drop_column('users', 'selected_feed')
