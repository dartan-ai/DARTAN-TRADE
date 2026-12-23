"""crea el aviso de subidas y bajadas fuertes a quien ya tenía cuenta

Revision ID: 0006
Revises: 0005
"""

from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

import app.db.types

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

KIND = "strong_move"
users = sa.table("users", sa.column("id", sa.Integer))
rules = sa.table(
    "alert_rules",
    sa.column("user_id", sa.Integer),
    sa.column("kind", sa.String),
    sa.column("telegram", sa.Boolean),
    sa.column("enabled", sa.Boolean),
    sa.column("cooldown_minutes", sa.Integer),
    sa.column("triggered", sa.Boolean),
    sa.column("created_at", app.db.types.UTCDateTime(timezone=True)),
)


def upgrade() -> None:
    db = op.get_bind()
    has = sa.select(rules.c.user_id).where(rules.c.kind == KIND)
    ids = db.scalars(sa.select(users.c.id).where(users.c.id.not_in(has))).all()
    now = datetime.now(UTC)
    if ids:
        op.bulk_insert(
            rules,
            [{"user_id": i, "kind": KIND, "telegram": False, "enabled": True, "cooldown_minutes": 0, "triggered": False, "created_at": now} for i in ids],
        )


def downgrade() -> None:
    op.execute(rules.delete().where(rules.c.kind == KIND))
