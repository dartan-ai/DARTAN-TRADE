"""500 ficticios para los tres bots pequeños

El dinero añadido no cuenta como ganancia: sube el presupuesto y la base del día. Guarda el anterior en `state.before_money`.

Revision ID: 0015
Revises: 0014
"""

from decimal import Decimal

import sqlalchemy as sa
from alembic import op

from app.db.types import Money

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

BUDGET = Decimal(500)
BOTS = [sa.table(name, sa.column("user_id", sa.Integer), sa.column("budget", Money()), sa.column("state", sa.JSON)) for name in ("plain_bots", "leverage_bots", "practice_bots")]


def _change(db, t, r, budget: Decimal, state: dict) -> None:
    if state.get("base"):
        state["base"] += float(budget - r.budget)
    db.execute(t.update().where(t.c.user_id == r.user_id).values(budget=budget, state=state))


def upgrade() -> None:
    db = op.get_bind()
    for t in BOTS:
        for r in db.execute(sa.select(t).where(t.c.budget < BUDGET)).all():
            _change(db, t, r, BUDGET, {**(r.state or {}), "before_money": str(r.budget)})


def downgrade() -> None:
    db = op.get_bind()
    for t in BOTS:
        for r in db.execute(sa.select(t)).all():
            state = dict(r.state or {})
            if before := state.pop("before_money", None):
                _change(db, t, r, Decimal(before), state)
