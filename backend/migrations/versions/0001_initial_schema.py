"""Initial schema for organizations, memberships, correspondence and audit.

Revision ID: 0001_initial
Revises:
"""
from alembic import op

from app.models import Base

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Bootstrap migration from reviewed SQLAlchemy metadata.
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
