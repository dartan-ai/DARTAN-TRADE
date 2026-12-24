"""los bots apuestan también a la baja, y el primero lleva sus propias cuentas

Revision ID: 0010
Revises: 0009
"""

from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

from app.db.types import Money, UTCDateTime

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

TOLD = "Desde ahora apuesta al alza y a la baja, y puede abrir operaciones en cualquier minuto. Lo puedes cambiar en Ajustes."


def _bots(name: str) -> sa.TableClause:
    return sa.table(
        name, sa.column("user_id", sa.Integer), sa.column("enabled", sa.Boolean), sa.column("budget", Money()), sa.column("daily_loss_pct", sa.Float),
        sa.column("leverage", sa.Integer), sa.column("minute", sa.Boolean), sa.column("both", sa.Boolean), sa.column("run", sa.Integer),
        sa.column("state", sa.JSON), sa.column("updated_at", UTCDateTime(timezone=True)),
    )  # fmt: skip


def _told(state: dict) -> dict:
    """Conserva el diario y quita la última revisión, para que mire el mercado en cuanto arranque."""
    now = datetime.now(UTC).isoformat()
    kept = {k: state[k] for k in ("day", "base", "paused", "liquidated", "headline") if k in state}
    return kept | {"diary": [{"at": now, "kind": "on", "symbol": None, "text": TOLD}, *state.get("diary", [])]}


def upgrade() -> None:
    op.create_table(
        "plain_bots",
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
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_plain_bots_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_plain_bots")),
    )
    op.create_table(
        "plain_trades",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("run", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("symbol", sa.String(length=30), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("leverage", sa.Integer(), nullable=False),
        sa.Column("side", sa.Integer(), nullable=False),
        sa.Column("qty", Money(), nullable=False),
        sa.Column("entry_price", Money(), nullable=False),
        sa.Column("stop_loss", Money(), nullable=False),
        sa.Column("fees", Money(), nullable=False),
        sa.Column("funding", Money(), nullable=False),
        sa.Column("funded_at", sa.BigInteger(), nullable=False),
        sa.Column("why", sa.String(length=600), nullable=False),
        sa.Column("opened_at", UTCDateTime(timezone=True), nullable=False),
        sa.Column("exit_price", Money(), nullable=True),
        sa.Column("exit_reason", sa.String(length=20), nullable=True),
        sa.Column("pnl", Money(), nullable=True),
        sa.Column("closed_at", UTCDateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_plain_trades_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_plain_trades")),
        sa.UniqueConstraint("user_id", "key", name=op.f("uq_plain_trades_user_id_key")),
    )
    op.create_index("ix_plain_trades_user_id_run_status", "plain_trades", ["user_id", "run", "status"])
    for table in ("leverage_bots", "practice_bots"):
        op.add_column(table, sa.Column("both", sa.Boolean(), nullable=False, server_default=sa.true()))
        with op.batch_alter_table(table) as batch:  # el valor por defecto solo hacía falta para las filas que ya existían
            batch.alter_column("both", server_default=None)
    op.add_column("leverage_trades", sa.Column("side", sa.Integer(), nullable=False, server_default="1"))
    with op.batch_alter_table("leverage_trades") as batch:
        batch.alter_column("side", server_default=None)

    db = op.get_bind()
    old, new, leveraged = _bots("bot_configs"), _bots("plain_bots"), _bots("leverage_bots")
    for r in db.execute(sa.select(old.c.user_id, old.c.enabled, old.c.budget, old.c.daily_loss_pct, old.c.state)).all():
        diary = _told({"diary": r.state.get("diary", [])})
        db.execute(
            new.insert().values(
                user_id=r.user_id, enabled=r.enabled, budget=r.budget, daily_loss_pct=r.daily_loss_pct, leverage=1, minute=True, both=True, run=1,
                state=diary, updated_at=datetime.now(UTC),
            )
        )  # fmt: skip
    for r in db.execute(sa.select(leveraged.c.user_id, leveraged.c.state)).all():
        db.execute(leveraged.update().where(leveraged.c.user_id == r.user_id).values(minute=True, state=_told(r.state)))


def downgrade() -> None:
    with op.batch_alter_table("leverage_trades") as batch:
        batch.drop_column("side")
    for table in ("practice_bots", "leverage_bots"):
        with op.batch_alter_table(table) as batch:
            batch.drop_column("both")
    op.drop_table("plain_trades")
    op.drop_table("plain_bots")
