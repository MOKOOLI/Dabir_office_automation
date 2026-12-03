"""Add rate-limit buckets and password-reset tokens.

Revision ID: 0003_security_controls
Revises: 0002_auth_sessions
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0003_security_controls"
down_revision = "0002_auth_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = set(inspect(op.get_bind()).get_table_names())
    if "password_reset_tokens" not in tables:
        op.create_table(
            "password_reset_tokens",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
            sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_password_reset_user_expiry", "password_reset_tokens", ["user_id", "expires_at"])
    if "rate_limit_buckets" not in tables:
        op.create_table(
            "rate_limit_buckets",
            sa.Column("key_hash", sa.String(length=64), primary_key=True, nullable=False),
            sa.Column("window_start", sa.Integer(), nullable=False),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )


def downgrade() -> None:
    tables = set(inspect(op.get_bind()).get_table_names())
    if "rate_limit_buckets" in tables:
        op.drop_table("rate_limit_buckets")
    if "password_reset_tokens" in tables:
        op.drop_index("ix_password_reset_user_expiry", table_name="password_reset_tokens")
        op.drop_table("password_reset_tokens")
