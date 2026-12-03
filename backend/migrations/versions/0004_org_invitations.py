"""Add organization invitations.

Revision ID: 0004_org_invitations
Revises: 0003_security_controls
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0004_org_invitations"
down_revision = "0003_security_controls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "organization_invitations" not in inspect(op.get_bind()).get_table_names():
        op.create_table(
            "organization_invitations",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
            sa.Column("organization_id", sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("email", sa.String(length=254), nullable=False),
            sa.Column("role", sa.String(length=40), nullable=False),
            sa.Column("department_id", sa.Uuid(as_uuid=True), sa.ForeignKey("departments.id", ondelete="SET NULL"), nullable=True),
            sa.Column("invited_by_user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_org_invites_org_email", "organization_invitations", ["organization_id", "email"])
        op.create_index("ix_org_invites_expiry", "organization_invitations", ["expires_at"])


def downgrade() -> None:
    if "organization_invitations" in inspect(op.get_bind()).get_table_names():
        op.drop_index("ix_org_invites_expiry", table_name="organization_invitations")
        op.drop_index("ix_org_invites_org_email", table_name="organization_invitations")
        op.drop_table("organization_invitations")
