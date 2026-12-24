"""revisión de redes y acontecimientos cada cuatro horas

Revision ID: 0012
Revises: 0011
"""

import sqlalchemy as sa
from alembic import op

import app.db.types

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "social_reviews",
        sa.Column("at", app.db.types.UTCDateTime(timezone=True), nullable=False),
        sa.Column("facts", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("at", name=op.f("pk_social_reviews")),
    )


def downgrade() -> None:
    op.drop_table("social_reviews")
