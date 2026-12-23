from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select, update

from app.alerts.service import KINDS, event_dict
from app.api.deps import Ctx, CurrentUser, Db
from app.core.errors import DartanError, NotFound, TooManyRequests
from app.db.models import AlertEvent, AlertRule

router = APIRouter(prefix="/alerts", tags=["alerts"])


class RuleBody(BaseModel):
    kind: str
    symbol: str | None = Field(default=None, pattern=r"^[A-Z0-9]{1,15}/[A-Z0-9]{2,6}$")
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
        if kind.scope == "system" and self.kind in ("loss_limit", "disconnect"):
            self.symbol = None
        return self


class RulePatch(BaseModel):
    enabled: bool | None = None
    telegram: bool | None = None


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


@router.post("/telegram/test")
async def telegram_test(ctx: Ctx, user: CurrentUser) -> dict:
    if await ctx.store.incr(f"telegram-test:{user.id}", 60) > 3:
        raise TooManyRequests("Espera un minuto antes de volver a probar")
    return {"status": await ctx.telegram.send("DARTAN TRADE\nMensaje de prueba: las alertas llegarán a este chat.")}
