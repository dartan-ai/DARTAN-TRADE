import hmac
from datetime import timedelta
from pathlib import Path

import segno
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field, SecretStr, field_validator
from sqlalchemy import delete, func, select
from starlette.concurrency import run_in_threadpool

from app.alerts.service import DEFAULT_RULES
from app.api.deps import COOKIE, Ctx, CurrentUser, Db
from app.container import Container
from app.core import reset, totp
from app.core.clock import utcnow
from app.core.errors import CodeRequired, Conflict, Forbidden, TooManyRequests, Unauthorized
from app.core.security import hash_password, hash_token, new_session_token, verify_password
from app.db.audit import audit
from app.db.models import AlertRule, Session, User, WatchlistItem

router = APIRouter(prefix="/auth", tags=["auth"])
MAX_ATTEMPTS, WINDOW = 5, 15 * 60
REMEMBER_DAYS = 30
PENDING = 10 * 60


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.@+-]+$")
    password: SecretStr = Field(min_length=1, max_length=256)

    @field_validator("username")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class LoginRequest(Credentials):
    code: str = Field(default="", max_length=20)  # del segundo paso, o uno de recuperación
    remember: bool = False


class SetupRequest(Credentials):
    password: SecretStr = Field(min_length=12, max_length=256)
    setup_token: SecretStr = SecretStr("")


class PasswordChange(BaseModel):
    current: SecretStr = Field(max_length=256)
    new: SecretStr = Field(min_length=12, max_length=256)


class ResetRequest(BaseModel):
    reset_code: str = Field(min_length=8, max_length=20)
    new: SecretStr = Field(min_length=12, max_length=256)
    code: str = Field(default="", max_length=20)  # del segundo paso, si está activado


class PasswordBody(BaseModel):
    password: SecretStr = Field(max_length=256)


class CodeBody(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


class DisableBody(PasswordBody):
    code: str = Field(max_length=20)


async def _open_session(ctx: Container, db: Db, user: User, response: Response, remember: bool = False) -> None:
    token, token_hash = new_session_token()
    life = timedelta(days=REMEMBER_DAYS) if remember else timedelta(hours=ctx.settings.session_hours)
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


def _second_step(ctx: Container, user: User, code: str) -> bool:
    """Comprueba el código y lo gasta: ni el del móvil ni el de recuperación valen dos veces."""
    code = code.strip().replace(" ", "")
    secret = ctx.vault.open(user.totp_secret or "")
    if secret and (step := totp.matching_step(secret, code, user.totp_step)):
        user.totp_step = step
        return True
    left = user.recovery_codes or []
    if (used := totp.hash_recovery(code)) in left:
        user.recovery_codes = [h for h in left if h != used]
        return True
    return False


async def _check_password(ctx: Container, user: User, password: SecretStr) -> None:
    if await ctx.store.incr(f"password:{user.id}", WINDOW) > MAX_ATTEMPTS:
        raise TooManyRequests("Demasiados intentos. Espera 15 minutos.")
    if not await run_in_threadpool(verify_password, password.get_secret_value(), user.password_hash):
        raise Forbidden("La contraseña no es correcta")


@router.post("/login")
async def login(body: LoginRequest, request: Request, response: Response, ctx: Ctx, db: Db) -> dict:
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
    if user.totp_secret:
        if not body.code:
            raise CodeRequired("Escribe el código de tu aplicación de verificación")
        if not _second_step(ctx, user, body.code):
            audit(db, user.id, "auth.code_failed")
            await db.commit()
            raise CodeRequired("Ese código no es válido o ya se ha usado. Espera al siguiente.")
    await ctx.store.delete(key)
    await _open_session(ctx, db, user, response, body.remember)
    audit(db, user.id, "auth.login")
    await db.commit()
    return {"username": user.username}


@router.post("/reset")
async def reset_password(body: ResetRequest, ctx: Ctx, db: Db, response: Response) -> dict:
    """Pone otra contraseña con el código creado en el equipo, cierra las demás sesiones y abre una."""
    if await ctx.store.incr("reset", WINDOW) > MAX_ATTEMPTS:
        raise TooManyRequests("Demasiados intentos. Espera 15 minutos.")
    path = Path(ctx.settings.reset_file)
    user = await db.scalar(select(User).order_by(User.id).limit(1))
    if user is None or not reset.matches(path, body.reset_code):
        audit(db, user.id if user else None, "auth.reset_failed")
        await db.commit()
        raise Forbidden("Ese código no es válido o ha caducado")
    if user.totp_secret:
        if not body.code:
            raise CodeRequired("Escribe el código de tu aplicación de verificación")
        if not _second_step(ctx, user, body.code):
            raise CodeRequired("Ese código no es válido o ya se ha usado. Espera al siguiente.")
    hashed = await run_in_threadpool(hash_password, body.new.get_secret_value())
    if not reset.spend(path):
        raise Forbidden("Ese código ya se ha usado")
    user.password_hash = hashed
    await db.execute(delete(Session).where(Session.user_id == user.id))
    await _open_session(ctx, db, user, response, remember=True)
    audit(db, user.id, "auth.password_reset")
    await db.commit()
    await ctx.store.delete("reset")
    # Los fallos con la contraseña olvidada no deben impedir entrar con la nueva en otro dispositivo.
    await ctx.store.delete(f"password:{user.id}")
    return {"username": user.username}


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response, db: Db) -> None:
    if token := request.cookies.get(COOKIE):
        await db.execute(delete(Session).where(Session.token_hash == hash_token(token)))
        await db.commit()
    response.delete_cookie(COOKIE, path="/")


@router.get("/me")
async def me(user: CurrentUser) -> dict:
    return {
        "username": user.username,
        "two_steps": user.totp_secret is not None,
        "recovery_left": len(user.recovery_codes or []),
    }


@router.post("/two-steps/start")
async def two_steps_start(body: PasswordBody, user: CurrentUser, ctx: Ctx) -> dict:
    """Prepara el segundo paso. No se activa hasta que la persona demuestra que su móvil da el código correcto."""
    if user.totp_secret:
        raise Conflict("La verificación en dos pasos ya está activada")
    await _check_password(ctx, user, body.password)
    secret = totp.new_secret()
    await ctx.store.set(f"two-steps:{user.id}", ctx.vault.seal(secret), PENDING)
    qr = segno.make(totp.uri(secret, user.username), error="m")
    return {"secret": secret, "qr": ["".join("1" if c else "0" for c in row) for row in qr.matrix]}


@router.post("/two-steps/confirm")
async def two_steps_confirm(body: CodeBody, user: CurrentUser, ctx: Ctx, db: Db) -> dict:
    if await ctx.store.incr(f"two-steps-tries:{user.id}", WINDOW) > MAX_ATTEMPTS * 2:
        raise TooManyRequests("Demasiados intentos. Espera 15 minutos.")
    sealed = await ctx.store.get(f"two-steps:{user.id}")
    secret = ctx.vault.open(sealed) if sealed else None
    if secret is None:
        raise Conflict("Ha pasado demasiado tiempo. Empieza otra vez.")
    step = totp.matching_step(secret, body.code)
    if step is None:
        raise Forbidden("El código no coincide. Comprueba que la hora del móvil está en automático y prueba con el siguiente.")
    codes = totp.recovery_codes()
    user.totp_secret, user.totp_step = sealed, step
    user.recovery_codes = [totp.hash_recovery(c) for c in codes]
    audit(db, user.id, "auth.two_steps_on")
    await db.commit()
    await ctx.store.delete(f"two-steps:{user.id}")
    return {"recovery_codes": codes}


@router.post("/two-steps/disable", status_code=204)
async def two_steps_disable(body: DisableBody, user: CurrentUser, ctx: Ctx, db: Db) -> None:
    if not user.totp_secret:
        return
    await _check_password(ctx, user, body.password)
    if not _second_step(ctx, user, body.code):
        raise Forbidden("El código no es válido o ya se ha usado")
    user.totp_secret = user.recovery_codes = None
    audit(db, user.id, "auth.two_steps_off")
    await db.commit()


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
