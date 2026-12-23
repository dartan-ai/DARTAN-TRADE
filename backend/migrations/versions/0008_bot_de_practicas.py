"""bot de prácticas, encendido para quien ya tenía cuenta

Revision ID: 0008
Revises: 0007
"""

from datetime import UTC, datetime
from decimal import Decimal

import sqlalchemy as sa
from alembic import op

from app.db.types import Money, UTCDateTime

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "practice_bots",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("budget", Money(), nullable=False),
        sa.Column("daily_loss_pct", sa.Float(), nullable=False),
        sa.Column("leverage", sa.Integer(), nullable=False),
        sa.Column("minute", sa.Boolean(), nullable=False),
        sa.Column("run", sa.Integer(), nullable=False),
        sa.Column("state", sa.JSON(), nullable=False),
        sa.Column("updated_at", UTCDateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_practice_bots_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_practice_bots")),
    )
    op.create_table(
        "practice_trades",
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
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_practice_trades_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_practice_trades")),
        sa.UniqueConstraint("user_id", "key", name=op.f("uq_practice_trades_user_id_key")),
    )
    op.create_index("ix_practice_trades_user_id_run_status", "practice_trades", ["user_id", "run", "status"])
    # La persona pidió que empezara a operar ya: nace encendido, con dinero ficticio propio.
    db = op.get_bind()
    ids = db.scalars(sa.select(sa.table("users", sa.column("id", sa.Integer)).c.id)).all()
    bots = sa.table(
        "practice_bots", sa.column("user_id", sa.Integer), sa.column("enabled", sa.Boolean), sa.column("budget", Money()),
        sa.column("daily_loss_pct", sa.Float), sa.column("leverage", sa.Integer), sa.column("minute", sa.Boolean), sa.column("run", sa.Integer),
        sa.column("state", sa.JSON), sa.column("updated_at", UTCDateTime(timezone=True)),
    )  # fmt: skip
    base = {"enabled": True, "budget": Decimal(200), "daily_loss_pct": 5.0, "leverage": 1, "minute": True, "run": 1, "state": {}}
    if ids:
        op.bulk_insert(bots, [{"user_id": i, **base, "updated_at": datetime.now(UTC)} for i in ids])


def downgrade() -> None:
    op.drop_table("practice_trades")
    op.drop_table("practice_bots")
