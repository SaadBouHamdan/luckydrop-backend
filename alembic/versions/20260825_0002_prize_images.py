"""Add hosted prize image fields.

Revision ID: 20260825_0002
Revises: 20260824_0001
Create Date: 2026-08-25
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260825_0002"
down_revision: Union[str, Sequence[str], None] = "20260824_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("prizes", sa.Column("image_url", sa.String(length=1000), nullable=True))
    op.add_column("prizes", sa.Column("image_public_id", sa.String(length=300), nullable=True))


def downgrade() -> None:
    op.drop_column("prizes", "image_public_id")
    op.drop_column("prizes", "image_url")
