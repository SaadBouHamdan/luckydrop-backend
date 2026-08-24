"""Create the initial LuckyDrop schema.

Revision ID: 20260824_0001
Revises:
Create Date: 2026-08-24
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260824_0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(length=500), nullable=False),
        sa.Column("role", sa.String(length=20), server_default=sa.text("'user'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('user', 'admin')", name="ck_users_role"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_role", "users", ["role"], unique=False)

    op.create_table(
        "prizes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("subtitle", sa.String(length=300), server_default=sa.text("''"), nullable=False),
        sa.Column("price_per_entry", sa.Numeric(precision=10, scale=2), server_default=sa.text("1.00"), nullable=False),
        sa.Column("total_entries", sa.Integer(), server_default=sa.text("200"), nullable=False),
        sa.Column("sold_entries", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("status", sa.String(length=30), server_default=sa.text("'active'"), nullable=False),
        sa.Column("winning_entry_number", sa.Integer(), nullable=True),
        sa.Column("winner_user_id", sa.Integer(), nullable=True),
        sa.Column("winner_email", sa.String(length=320), nullable=True),
        sa.Column("winner_name", sa.String(length=200), nullable=True),
        sa.Column("winner_selected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reveal_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reveal_duration_seconds", sa.Integer(), nullable=True),
        sa.CheckConstraint("price_per_entry > 0", name="ck_prizes_positive_price"),
        sa.CheckConstraint("total_entries > 0", name="ck_prizes_positive_total_entries"),
        sa.CheckConstraint("sold_entries >= 0 AND sold_entries <= total_entries", name="ck_prizes_sold_entries_range"),
        sa.CheckConstraint("status IN ('active', 'sold_out', 'ready', 'drawing', 'revealing', 'completed', 'archived')", name="ck_prizes_status"),
        sa.CheckConstraint("winning_entry_number IS NULL OR winning_entry_number > 0", name="ck_prizes_winning_entry_positive"),
        sa.CheckConstraint("reveal_duration_seconds IS NULL OR reveal_duration_seconds > 0", name="ck_prizes_reveal_duration_positive"),
        sa.ForeignKeyConstraint(["winner_user_id"], ["users.id"], name="fk_prizes_winner_user_id_users"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_prizes_slug", "prizes", ["slug"], unique=True)

    op.create_table(
        "entries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("prize_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("user_email", sa.String(length=320), nullable=False),
        sa.Column("entry_number", sa.Integer(), nullable=False),
        sa.CheckConstraint("entry_number > 0", name="ck_entries_positive_entry_number"),
        sa.ForeignKeyConstraint(["prize_id"], ["prizes.id"], name="fk_entries_prize_id_prizes"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_entries_user_id_users"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("prize_id", "entry_number", name="uq_prize_entry_number"),
    )
    op.create_index("ix_entries_prize_id", "entries", ["prize_id"], unique=False)
    op.create_index("ix_entries_user_email", "entries", ["user_email"], unique=False)
    op.create_index("ix_entries_user_id", "entries", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_entries_user_id", table_name="entries")
    op.drop_index("ix_entries_user_email", table_name="entries")
    op.drop_index("ix_entries_prize_id", table_name="entries")
    op.drop_table("entries")
    op.drop_index("ix_prizes_slug", table_name="prizes")
    op.drop_table("prizes")
    op.drop_index("ix_users_role", table_name="users")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
