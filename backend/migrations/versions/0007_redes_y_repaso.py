"""comentarios de redes, conclusiones diarias y repaso de la IA

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from alembic import op

import app.db.types

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "social_posts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("ext_id", sa.String(length=200), nullable=False),
        sa.Column("author", sa.String(length=24), nullable=False),
        sa.Column("text", sa.String(length=300), nullable=False),
        sa.Column("url", sa.String(length=700), nullable=False),
        sa.Column("published_at", app.db.types.UTCDateTime(timezone=True), nullable=False),
        sa.Column("assets", sa.JSON(), nullable=False),
        sa.Column("mark", sa.String(length=200), nullable=False),
        sa.Column("skipped", sa.String(length=12), nullable=True),
        sa.Column("tone", sa.String(length=10), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_social_posts")),
        sa.UniqueConstraint("source", "ext_id", name=op.f("uq_social_posts_source_ext_id")),
    )
    op.create_index("ix_social_posts_published_at", "social_posts", ["published_at"])
    op.create_table(
        "daily_digests",
        sa.Column("day", sa.String(length=10), nullable=False),
        sa.Column("facts", sa.JSON(), nullable=False),
        sa.Column("created_at", app.db.types.UTCDateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("day", name=op.f("pk_daily_digests")),
    )
    op.create_table(
        "trainings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("created_at", app.db.types.UTCDateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trainings")),
    )


def downgrade() -> None:
    op.drop_table("trainings")
    op.drop_table("daily_digests")
    op.drop_index("ix_social_posts_published_at", table_name="social_posts")
    op.drop_table("social_posts")
