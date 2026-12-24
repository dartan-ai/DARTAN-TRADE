import re
import secrets
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field, SecretStr, model_validator
from sqlalchemy import func, select, update

from app.alerts.service import KINDS, event_dict
from app.api.deps import Ctx, CurrentUser, Db
from app.core.clock import utcnow
from app.core.errors import Conflict, DartanError, NotFound, TooManyRequests
from app.db.audit import audit
from app.db.models import AlertEvent, AlertRule, TelegramLink
from app.market.groups import SYMBOL

router = APIRouter(prefix="/alerts", tags=["alerts"])


class RuleBody(BaseModel):
    kind: str
    symbol: str | None = Field(default=None, pattern=SYMBOL)
    timeframe: Literal["1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w"] | None = None
    threshold: float | None = Field(default=None, gt=0, le=1e12, allow_inf_nan=False)
    telegram: bool = False
    cooldown_minutes: int = Field(default=60, ge=0, le=10080)

    @model_validator(mode="after")
    def _coherent(self):
        kind = KINDS.get(self.kind)
        if kind is None:
            raise ValueError("Tipo de alerta desconocido")
        if kind.threshold and (self.threshold is None or self.symbol is None):
            raise ValueError("Esta alerta necesita un activo y un valor")
        if self.kind.startswith("rsi_") and (self.timeframe is None or not 0 < self.threshold < 100):
            raise ValueError("La alerta de RSI necesita temporalidad y un valor entre 0 y 100")
        if not kind.threshold:
            self.threshold = None
        if kind.scope != "candle":
            self.timeframe = None
        if kind.scope == "system" and self.kind in ("loss_limit", "disconnect", "strong_move"):
            self.symbol = None
        return self


class RulePatch(BaseModel):
    enabled: bool | None = None
    telegram: bool | None = None
    threshold: float | None = Field(default=None, gt=0, le=1e12, allow_inf_nan=False)
    cooldown_minutes: int | None = Field(default=None, ge=0, le=10080)


class TokenBody(BaseModel):
    token: SecretStr = Field(max_length=100)


def _rule(r: AlertRule) -> dict:
    return {
        "id": r.id,
        "kind": r.kind,
        "label": KINDS[r.kind].label,
        "scope": KINDS[r.kind].scope,
        "symbol": r.symbol,
        "timeframe": r.timeframe,
        "threshold": r.threshold,
        "telegram": r.telegram,
        "enabled": r.enabled,
        "cooldown_minutes": r.cooldown_minutes,
        "last_fired_at": r.last_fired_at.isoformat() if r.last_fired_at else None,
    }


async def _own(db: Db, user_id: int, rule_id: int) -> AlertRule:
    r = await db.get(AlertRule, rule_id)
    if r is None or r.user_id != user_id:
        raise NotFound("La alerta no existe")
    return r


@router.get("/kinds")
async def kinds(_: CurrentUser) -> list[dict]:
    return [{"kind": k, "label": v.label, "help": v.help, "scope": v.scope, "threshold": v.threshold} for k, v in KINDS.items()]


@router.get("/rules")
async def rules(user: CurrentUser, db: Db) -> list[dict]:
    return [
        _rule(r)
        for r in (await db.scalars(select(AlertRule).where(AlertRule.user_id == user.id).order_by(AlertRule.id))).all()
    ]


@router.post("/rules", status_code=201)
async def create(body: RuleBody, ctx: Ctx, user: CurrentUser, db: Db) -> dict:
    if body.symbol:
        await ctx.market.require_symbol(body.symbol)
    if await db.scalar(select(func.count()).select_from(AlertRule).where(AlertRule.user_id == user.id)) >= 100:
        raise DartanError("Se admiten hasta 100 alertas")
    r = AlertRule(user_id=user.id, **body.model_dump())
    db.add(r)
    await db.commit()
    return _rule(r)


@router.patch("/rules/{rule_id}")
async def patch(rule_id: int, body: RulePatch, user: CurrentUser, db: Db) -> dict:
    r = await _own(db, user.id, rule_id)
    if body.threshold is not None:
        if not KINDS[r.kind].threshold:
            raise DartanError("Esta alerta no usa ningún valor")
        if r.kind.startswith("rsi_") and body.threshold >= 100:
            raise DartanError("El RSI va de 0 a 100")
        if body.threshold != r.threshold:
            r.triggered, r.last_fired_at = False, None  # con otro valor es una alerta nueva
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(r, k, v)
    await db.commit()
    return _rule(r)


@router.delete("/rules/{rule_id}", status_code=204)
async def remove(rule_id: int, user: CurrentUser, db: Db) -> None:
    await db.delete(await _own(db, user.id, rule_id))
    await db.commit()


@router.get("/events")
async def events(user: CurrentUser, db: Db, limit: int = Query(50, ge=1, le=200)) -> dict:
    mine = AlertEvent.user_id == user.id
    found = (
        await db.scalars(
            select(AlertEvent).where(mine).order_by(AlertEvent.created_at.desc(), AlertEvent.id.desc()).limit(limit)
        )
    ).all()
    unread = await db.scalar(select(func.count()).select_from(AlertEvent).where(mine, AlertEvent.read.is_(False)))
    return {"unread": unread, "events": [event_dict(e) for e in found]}


@router.post("/events/read", status_code=204)
async def mark_read(user: CurrentUser, db: Db) -> None:
    await db.execute(
        update(AlertEvent).where(AlertEvent.user_id == user.id, AlertEvent.read.is_(False)).values(read=True)
    )
    await db.commit()


# Al conectar se envían a Telegram los avisos de la cuenta y del bot. Los del mercado son muchos: los elige la persona.
ON_CONNECT = ("bot", "stop_loss", "take_profit", "loss_limit", "disconnect")


@router.post("/telegram/connect")
async def telegram_connect(body: TokenBody, ctx: Ctx, user: CurrentUser, db: Db) -> dict:
    """Guarda el token cifrado y devuelve el enlace que la persona abre para enlazar su chat."""
    if await ctx.store.incr(f"telegram-connect:{user.id}", 60) > 10:
        raise TooManyRequests("Espera un minuto antes de volver a probar")
    token = body.token.get_secret_value().strip()
    if not re.fullmatch(r"\d{5,15}:[A-Za-z0-9_-]{30,60}", token):
        raise DartanError("Eso no parece un token de BotFather. Es un número, dos puntos y unas 35 letras y cifras.")
    me = await ctx.telegram.call(token, "getMe")
    if not me:
        raise DartanError("Telegram no reconoce ese token. Cópialo entero desde BotFather.")
    link = await db.get(TelegramLink, user.id)
    if link is None:
        link = TelegramLink(user_id=user.id)
        db.add(link)
    link.token, link.bot_username = ctx.vault.seal(token), me["username"][:64]
    link.chat_id = link.chat_name = None
    link.updated_at = utcnow()
    await db.commit()
    code = secrets.token_hex(8)
    await ctx.store.set(f"telegram-code:{user.id}", code, 30 * 60)
    return {"bot": link.bot_username, "url": f"https://t.me/{link.bot_username}?start={code}", "code": code}


@router.post("/telegram/detect")
async def telegram_detect(ctx: Ctx, user: CurrentUser, db: Db) -> dict:
    """Busca el mensaje con el código. Sin él no se enlaza ningún chat: a un bot puede escribirle cualquiera."""
    if await ctx.store.incr(f"telegram-detect:{user.id}", 60) > 40:
        raise TooManyRequests("Espera un minuto antes de volver a probar")
    link = await db.get(TelegramLink, user.id)
    code = await ctx.store.get(f"telegram-code:{user.id}")
    token = ctx.vault.open(link.token) if link else None
    if not code or not token:
        raise Conflict("El enlace ha caducado. Pega el token otra vez.")
    for u in await ctx.telegram.call(token, "getUpdates", allowed_updates=["message"]) or []:
        m = u.get("message") or {}
        chat = m.get("chat") or {}
        if chat.get("type") != "private" or code not in (m.get("text") or ""):
            continue
        link.chat_id = str(chat["id"])
        link.chat_name = (chat.get("first_name") or chat.get("username") or "tu chat")[:120]
        await db.execute(update(AlertRule).where(AlertRule.user_id == user.id, AlertRule.kind.in_(ON_CONNECT)).values(telegram=True))
        audit(db, user.id, "telegram.connected")
        await db.commit()
        await ctx.store.delete(f"telegram-code:{user.id}")
        ctx.telegram.use(token, link.chat_id)
        await ctx.telegram.send("DARTAN TRADE\nConectado. Aquí llegarán tus avisos.")
        return {"connected": True, "chat": link.chat_name}
    return {"connected": False, "chat": None}


@router.delete("/telegram", status_code=204)
async def telegram_forget(ctx: Ctx, user: CurrentUser, db: Db) -> None:
    if link := await db.get(TelegramLink, user.id):
        await db.delete(link)
        audit(db, user.id, "telegram.disconnected")
        await db.commit()
    ctx.telegram.forget()


@router.post("/telegram/test")
async def telegram_test(ctx: Ctx, user: CurrentUser) -> dict:
    if await ctx.store.incr(f"telegram-test:{user.id}", 60) > 3:
        raise TooManyRequests("Espera un minuto antes de volver a probar")
    return {"status": await ctx.telegram.send("DARTAN TRADE\nMensaje de prueba: las alertas llegarán a este chat.")}
