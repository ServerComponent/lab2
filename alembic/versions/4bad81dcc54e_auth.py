"""auth

Revision ID: 4bad81dcc54e
Revises: 0001
Create Date: 2026-12-02 21:28:56.568056
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "4bad81dcc54e"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("categories", sa.Column("owner_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "categories_owner_id_fkey", "categories", "users",
        ["owner_id"], ["id"], ondelete="CASCADE",
    )
    op.add_column("users", sa.Column("username", sa.String(length=50), nullable=False))
    op.add_column("users", sa.Column("password_hash", sa.String(length=255), nullable=False))
    op.add_column(
        "users",
        sa.Column("role", sa.String(length=20), server_default="user", nullable=False),
    )
    op.create_unique_constraint("users_username_key", "users", ["username"])


def downgrade() -> None:
    op.drop_constraint("users_username_key", "users", type_="unique")
    op.drop_column("users", "role")
    op.drop_column("users", "password_hash")
    op.drop_column("users", "username")
    op.drop_constraint("categories_owner_id_fkey", "categories", type_="foreignkey")
    op.drop_column("categories", "owner_id")