"""los cinco bots cambian de reglas: niveles de apalancamiento nuevos

Revision ID: 0018
Revises: 0017
"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

LEVELS = {"plain_bots": (1,), "practice_bots": (1,), "goal_bots": (3,), "fast_bots": (1,), "leverage_bots": (2, 3, 5)}


def upgrade() -> None:
    for table, levels in LEVELS.items():
        bots = sa.table(table, sa.column("leverage", sa.Integer()))
        op.execute(bots.update().where(bots.c.leverage.not_in(levels)).values(leverage=levels[0]))


def downgrade() -> None:
    """Los niveles de antes no se recuperan: cada bot los vuelve a elegir en su pantalla."""
