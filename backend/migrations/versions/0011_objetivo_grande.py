"""bot «objetivo grande», encendido para quien ya tenía cuenta, y lo que vio cada bot al abrir

Revision ID: 0011
Revises: 0010
"""

from datetime import UTC, datetime
from decimal import Decimal

import sqlalchemy as sa
from alembic import op

from app.db.types import Money, UTCDateTime

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "goal_bots",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("budget", Money(), nullable=False),
        sa.Column("daily_loss_pct", sa.Float(), nullable=False),
        sa.Column("leverage", sa.Integer(), nullable=False),
        sa.Column("minute", sa.Boolean(), nullable=False),
        sa.Column("both", sa.Boolean(), nullable=False),
        sa.Column("run", sa.Integer(), nullable=False),
        sa.Column("state", sa.JSON(), nullable=False),
        sa.Column("updated_at", UTCDateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_goal_bots_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_goal_bots")),
    )
    op.create_table(
        "goal_trades",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("run", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("symbol", sa.String(length=30), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("leverage", sa.Integer(), nullable=False),
        sa.Column("qty", Money(), nullable=False),
        sa.Column("entry_price", Money(), nullable=False),
        sa.Column("stop_loss", Money(), nullable=False),
        sa.Column("fees", Money(), nullable=False),
        sa.Column("funding", Money(), nullable=False),
        sa.Column("funded_at", sa.BigInteger(), nullable=False),
        sa.Column("side", sa.Integer(), nullable=False),
        sa.Column("seen", sa.JSON(), nullable=False),
        sa.Column("why", sa.String(length=600), nullable=False),
        sa.Column("opened_at", UTCDateTime(timezone=True), nullable=False),
        sa.Column("exit_price", Money(), nullable=True),
        sa.Column("exit_reason", sa.String(length=20), nullable=True),
        sa.Column("pnl", Money(), nullable=True),
        sa.Column("closed_at", UTCDateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_goal_trades_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_goal_trades")),
        sa.UniqueConstraint("user_id", "key", name=op.f("uq_goal_trades_user_id_key")),
    )
    op.create_index("ix_goal_trades_user_id_run_status", "goal_trades", ["user_id", "run", "status"])
    for table in ("plain_trades", "leverage_trades"):  # los cuatro bots guardan lo mismo, para poder juntar su experiencia
        op.add_column(table, sa.Column("seen", sa.JSON(), nullable=False, server_default="{}"))
        with op.batch_alter_table(table) as batch:
            batch.alter_column("seen", server_default=None)
    # La persona pidió que empezara ya: nace encendido, con 500 ficticios propios.
    db = op.get_bind()
    ids = db.scalars(sa.select(sa.table("users", sa.column("id", sa.Integer)).c.id)).all()
    bots = sa.table(
        "goal_bots", sa.column("user_id", sa.Integer), sa.column("enabled", sa.Boolean), sa.column("budget", Money()),
        sa.column("daily_loss_pct", sa.Float), sa.column("leverage", sa.Integer), sa.column("minute", sa.Boolean), sa.column("both", sa.Boolean), sa.column("run", sa.Integer),
        sa.column("state", sa.JSON), sa.column("updated_at", UTCDateTime(timezone=True)),
    )  # fmt: skip
    base = {"enabled": True, "budget": Decimal(500), "daily_loss_pct": 100.0, "leverage": 5, "minute": True, "both": True, "run": 1, "state": {}}
    if ids:
        op.bulk_insert(bots, [{"user_id": i, **base, "updated_at": datetime.now(UTC)} for i in ids])


def downgrade() -> None:
    for table in ("leverage_trades", "plain_trades"):
        with op.batch_alter_table(table) as batch:
            batch.drop_column("seen")
    op.drop_table("goal_trades")
    op.drop_table("goal_bots")
