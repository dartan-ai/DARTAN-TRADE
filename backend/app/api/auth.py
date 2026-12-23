import hmac
from datetime import timedelta

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field, SecretStr, field_validator
from sqlalchemy import delete, func, select
from starlette.concurrency import run_in_threadpool

from app.alerts.service import DEFAULT_RULES
from app.api.deps import COOKIE, Ctx, CurrentUser, Db
from app.container import Container
from app.core.clock import utcnow
from app.core.errors import Conflict, Forbidden, TooManyRequests, Unauthorized
from app.core.security import hash_password, hash_token, new_session_token, verify_password
from app.db.audit import audit
from app.db.models import AlertRule, Session, User, WatchlistItem

router = APIRouter(prefix="/auth", tags=["auth"])
MAX_ATTEMPTS, WINDOW = 5, 15 * 60


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.@+-]+$")
    password: SecretStr = Field(min_length=1, max_length=256)

    @field_validator("username")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class SetupRequest(Credentials):
    password: SecretStr = Field(min_length=12, max_length=256)
    setup_token: SecretStr = SecretStr("")


class PasswordChange(BaseModel):
    current: SecretStr = Field(max_length=256)
    new: SecretStr = Field(min_length=12, max_length=256)


async def _open_session(ctx: Container, db: Db, user: User, response: Response) -> None:
    token, token_hash = new_session_token()
    life = timedelta(hours=ctx.settings.session_hours)
    await db.execute(delete(Session).where(Session.expires_at <= utcnow()))
    db.add(Session(token_hash=token_hash, user_id=user.id, expires_at=utcnow() + life))
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(life.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=ctx.settings.cookie_secure,
        path="/",
    )


@router.get("/state")
async def state(ctx: Ctx, db: Db) -> dict:
    exists = bool(await db.scalar(select(func.count()).select_from(User)))
    return {"setup_required": not exists, "setup_token_required": bool(ctx.settings.setup_token.get_secret_value())}


@router.post("/setup", status_code=201)
async def setup(body: SetupRequest, ctx: Ctx, db: Db, response: Response) -> dict:
    """Crea al propietario. Solo funciona mientras no exista ningún usuario."""
    expected = ctx.settings.setup_token.get_secret_value()
    async with ctx.setup_lock:
        if await db.scalar(select(func.count()).select_from(User)):
            raise Conflict("La cuenta de propietario ya existe")
        if expected and not hmac.compare_digest(expected.encode(), body.setup_token.get_secret_value().encode()):
            raise Forbidden("El código de instalación no es correcto")
        user = User(
            username=body.username,
            password_hash=await run_in_threadpool(hash_password, body.password.get_secret_value()),
        )
        db.add(user)
        await db.flush()
        await ctx.paper.bootstrap(db, user.id)
        for i, s in enumerate(ctx.settings.default_symbols):
            db.add(WatchlistItem(user_id=user.id, symbol=s, position=i))
        for kind in DEFAULT_RULES:
            db.add(AlertRule(user_id=user.id, kind=kind))
        await _open_session(ctx, db, user, response)
        audit(db, user.id, "auth.setup")
        await db.commit()
    return {"username": user.username}


@router.post("/login")
async def login(body: Credentials, request: Request, response: Response, ctx: Ctx, db: Db) -> dict:
    key = f"login:{request.client.host if request.client else '-'}:{body.username}"
    if await ctx.store.incr(key, WINDOW) > MAX_ATTEMPTS:
        raise TooManyRequests("Demasiados intentos. Espera 15 minutos.")
    user = await db.scalar(select(User).where(User.username == body.username))
    ok = await run_in_threadpool(
        verify_password, body.password.get_secret_value(), user.password_hash if user else None
    )
    if not ok or user is None:
        audit(db, user.id if user else None, "auth.login_failed")
        await db.commit()
        raise Unauthorized("Usuario o contraseña incorrectos")
    await ctx.store.delete(key)
    await _open_session(ctx, db, user, response)
    audit(db, user.id, "auth.login")
    await db.commit()
    return {"username": user.username}


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response, db: Db) -> None:
    if token := request.cookies.get(COOKIE):
        await db.execute(delete(Session).where(Session.token_hash == hash_token(token)))
        await db.commit()
    response.delete_cookie(COOKIE, path="/")


@router.get("/me")
async def me(user: CurrentUser) -> dict:
    return {"username": user.username}


@router.post("/password", status_code=204)
async def change_password(body: PasswordChange, user: CurrentUser, ctx: Ctx, db: Db, response: Response) -> None:
    if await ctx.store.incr(f"password:{user.id}", WINDOW) > MAX_ATTEMPTS:
        raise TooManyRequests("Demasiados intentos. Espera 15 minutos.")
    if not await run_in_threadpool(verify_password, body.current.get_secret_value(), user.password_hash):
        raise Forbidden("La contraseña actual no es correcta")
    user.password_hash = await run_in_threadpool(hash_password, body.new.get_secret_value())
    await db.execute(delete(Session).where(Session.user_id == user.id))  # cierra las demás sesiones
    await _open_session(ctx, db, user, response)
    audit(db, user.id, "auth.password_changed")
    await db.commit()
