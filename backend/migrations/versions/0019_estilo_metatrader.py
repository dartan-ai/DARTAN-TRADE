"""bot «estilo MetaTrader»: jugadas de segundos con hasta 500 veces su dinero

Nace encendido para quien ya tenía encendido «objetivo grande», con 500 ficticios propios.

Revision ID: 0019
Revises: 0018
"""

from datetime import UTC, datetime
from decimal import Decimal

import sqlalchemy as sa
from alembic import op

from app.db.types import Money, UTCDateTime

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "turbo_bots",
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
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_turbo_bots_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_turbo_bots")),
    )
    op.create_table(
        "turbo_trades",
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
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_turbo_trades_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_turbo_trades")),
        sa.UniqueConstraint("user_id", "key", name=op.f("uq_turbo_trades_user_id_key")),
    )
    op.create_index("ix_turbo_trades_user_id_run_status", "turbo_trades", ["user_id", "run", "status"])
    db = op.get_bind()
    goal = sa.table("goal_bots", sa.column("user_id", sa.Integer), sa.column("enabled", sa.Boolean))
    turbo = sa.table(
        "turbo_bots", sa.column("user_id", sa.Integer), sa.column("enabled", sa.Boolean), sa.column("budget", Money()), sa.column("daily_loss_pct", sa.Float),
        sa.column("leverage", sa.Integer), sa.column("minute", sa.Boolean), sa.column("both", sa.Boolean), sa.column("run", sa.Integer), sa.column("state", sa.JSON),
        sa.column("updated_at", UTCDateTime(timezone=True)),
    )  # fmt: skip
    for user_id in db.scalars(sa.select(goal.c.user_id).where(goal.c.enabled)).all():
        db.execute(
            turbo.insert().values(
                user_id=user_id, enabled=True, budget=Decimal(500), daily_loss_pct=100, leverage=500, minute=True, both=True, run=1, state={}, updated_at=datetime.now(UTC)
            )
        )


def downgrade() -> None:
    op.drop_table("turbo_trades")
    op.drop_table("turbo_bots")
