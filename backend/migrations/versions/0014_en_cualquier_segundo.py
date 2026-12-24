"""los bots operan en cualquier segundo y sin tope diario

Guarda en `state.before_live` los ajustes que tenía cada bot, para poder volver.

Revision ID: 0014
Revises: 0013
"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

BOTS = [
    sa.table(name, sa.column("user_id", sa.Integer), sa.column("daily_loss_pct", sa.Float), sa.column("minute", sa.Boolean), sa.column("state", sa.JSON))
    for name in ("plain_bots", "leverage_bots", "practice_bots", "goal_bots")
]


def upgrade() -> None:
    db = op.get_bind()
    for t in BOTS:
        for r in db.execute(sa.select(t)).all():
            before = {"daily_loss_pct": r.daily_loss_pct, "minute": bool(r.minute)}
            db.execute(t.update().where(t.c.user_id == r.user_id).values(daily_loss_pct=100, minute=True, state={**(r.state or {}), "before_live": before}))


def downgrade() -> None:
    db = op.get_bind()
    for t in BOTS:
        for r in db.execute(sa.select(t)).all():
            state = dict(r.state or {})
            if before := state.pop("before_live", None):
                db.execute(t.update().where(t.c.user_id == r.user_id).values(state=state, **before))
