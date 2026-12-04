"""Add correspondence assignment and routing history.

Revision ID: 0005_correspondence_workflow
Revises: 0004_org_invitations
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0005_correspondence_workflow"
down_revision = "0004_org_invitations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {c["name"] for c in inspect(bind).get_columns("correspondence")}
    if "assigned_to_department_id" not in columns:
        op.add_column("correspondence", sa.Column("assigned_to_department_id", sa.Uuid(as_uuid=True), sa.ForeignKey("departments.id", ondelete="SET NULL"), nullable=True))
    if "assigned_to_user_id" not in columns:
        op.add_column("correspondence", sa.Column("assigned_to_user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    if "due_at" not in columns:
        op.add_column("correspondence", sa.Column("due_at", sa.DateTime(timezone=True), nullable=True))
    if "correspondence_routes" not in inspect(bind).get_table_names():
        op.create_table(
            "correspondence_routes",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
            sa.Column("organization_id", sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("correspondence_id", sa.Uuid(as_uuid=True), sa.ForeignKey("correspondence.id", ondelete="CASCADE"), nullable=False),
            sa.Column("from_department_id", sa.Uuid(as_uuid=True), sa.ForeignKey("departments.id", ondelete="SET NULL"), nullable=True),
            sa.Column("to_department_id", sa.Uuid(as_uuid=True), sa.ForeignKey("departments.id", ondelete="SET NULL"), nullable=True),
            sa.Column("to_user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("assigned_by_user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("note", sa.String(length=1000), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("(to_department_id IS NOT NULL AND to_user_id IS NULL) OR (to_department_id IS NULL AND to_user_id IS NOT NULL)", name="ck_correspondence_route_one_target"),
        )
        op.create_index("ix_correspondence_routes_org_letter", "correspondence_routes", ["organization_id", "correspondence_id"])


def downgrade() -> None:
    bind = op.get_bind()
    if "correspondence_routes" in inspect(bind).get_table_names():
        op.drop_index("ix_correspondence_routes_org_letter", table_name="correspondence_routes")
        op.drop_table("correspondence_routes")
    columns = {c["name"] for c in inspect(bind).get_columns("correspondence")}
    for name in ("due_at", "assigned_to_user_id", "assigned_to_department_id"):
        if name in columns:
            op.drop_column("correspondence", name)
