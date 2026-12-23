from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.container import Container
from app.core.clock import utcnow
from app.core.errors import Unauthorized
from app.core.security import hash_token
from app.db.models import Session, User

COOKIE = "dartan_session"


def container(request: Request) -> Container:
    return request.app.state.container


Ctx = Annotated[Container, Depends(container)]


async def db_session(ctx: Ctx) -> AsyncIterator[AsyncSession]:
    async with ctx.sessions() as db:
        yield db


Db = Annotated[AsyncSession, Depends(db_session)]


async def user_from_token(db: AsyncSession, token: str | None) -> User | None:
    if not token:
        return None
    return await db.scalar(
        select(User)
        .join(Session, Session.user_id == User.id)
        .where(Session.token_hash == hash_token(token), Session.expires_at > utcnow())
    )


async def current_user(request: Request, db: Db) -> User:
    user = await user_from_token(db, request.cookies.get(COOKIE))
    if user is None:
        raise Unauthorized("Inicia sesión para continuar")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
