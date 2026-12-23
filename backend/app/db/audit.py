from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.models import AuditLog

log = get_logger("audit")


def audit(db: AsyncSession, user_id: int | None, action: str, **detail) -> None:
    db.add(AuditLog(user_id=user_id, action=action, detail=detail))
    log.info("audit", action=action, user_id=user_id)
