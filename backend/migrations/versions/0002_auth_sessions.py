"""Add persisted authentication refresh sessions.

Revision ID: 0002_auth_sessions
Revises: 0001_initial
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0002_auth_sessions"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 0001 is a metadata-driven bootstrap migration. On a fresh database it
    # may already have created this table; existing installations need it now.
    if "auth_sessions" not in inspect(op.get_bind()).get_table_names():
        op.create_table(
            "auth_sessions",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
            sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("replaced_by_id", sa.Uuid(as_uuid=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_auth_sessions_user_expiry", "auth_sessions", ["user_id", "expires_at"])
        op.create_index("ix_auth_sessions_expiry", "auth_sessions", ["expires_at"])


def downgrade() -> None:
    if "auth_sessions" in inspect(op.get_bind()).get_table_names():
        op.drop_index("ix_auth_sessions_expiry", table_name="auth_sessions")
        op.drop_index("ix_auth_sessions_user_expiry", table_name="auth_sessions")
        op.drop_table("auth_sessions")
