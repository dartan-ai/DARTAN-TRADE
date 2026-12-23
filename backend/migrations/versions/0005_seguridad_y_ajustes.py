"""verificación en dos pasos, Telegram desde la aplicación y modo de trabajo

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

import app.db.types

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("totp_secret", sa.String(length=255), nullable=True))
    op.add_column("users", sa.Column("totp_step", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("recovery_codes", sa.JSON(), nullable=True))
    op.add_column("risk_settings", sa.Column("mode", sa.String(length=10), nullable=False, server_default="paper"))
    op.create_table(
        "telegram_links",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token", sa.String(length=400), nullable=False),
        sa.Column("bot_username", sa.String(length=64), nullable=False),
        sa.Column("chat_id", sa.String(length=40), nullable=True),
        sa.Column("chat_name", sa.String(length=120), nullable=True),
        sa.Column("updated_at", app.db.types.UTCDateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_telegram_links_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_telegram_links")),
    )


def downgrade() -> None:
    op.drop_table("telegram_links")
    op.drop_column("risk_settings", "mode")
    for c in ("recovery_codes", "totp_step", "totp_secret"):
        op.drop_column("users", c)
