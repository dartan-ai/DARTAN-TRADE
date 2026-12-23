from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import Ctx, CurrentUser, Db
from app.core.clock import utcnow
from app.core.errors import DartanError, NotFound
from app.db.audit import audit
from app.db.models import PaperPosition, StrategyConfig
from app.strategies.library import STRATEGIES

router = APIRouter(prefix="/strategies", tags=["strategies"])


class ConfigBody(BaseModel):
    params: dict[str, float] = Field(default_factory=dict, max_length=20)
    timeframe: Literal["15m", "30m", "1h", "4h", "1d"]
    symbols: list[str] = Field(default_factory=list, max_length=10)
    enabled: bool = False


def _config(c: StrategyConfig | None) -> dict | None:
    if c is None:
        return None
    return {
        "params": c.params,
        "timeframe": c.timeframe,
        "symbols": c.symbols,
        "enabled": c.enabled,
        "activity": c.state,
    }


@router.get("")
async def catalog(user: CurrentUser, db: Db) -> list[dict]:
    mine = {c.strategy: c for c in await db.scalars(select(StrategyConfig).where(StrategyConfig.user_id == user.id))}
    return [{**s.as_dict(), "config": _config(mine.get(k))} for k, s in STRATEGIES.items()]


@router.put("/{key}")
async def save(key: str, body: ConfigBody, ctx: Ctx, user: CurrentUser, db: Db) -> dict:
    strategy = STRATEGIES.get(key)
    if strategy is None:
        raise NotFound("La estrategia no existe")
    params = strategy.validate(body.params)
    if body.timeframe not in strategy.timeframes:
        raise DartanError(f"{strategy.name} no admite la temporalidad {body.timeframe}")
    symbols = list(dict.fromkeys(body.symbols))
    if body.enabled and not symbols:
        raise DartanError("Elige al menos un activo para activar la estrategia")
    for s in symbols:
        await ctx.market.require_symbol(s)
    c = await db.scalar(select(StrategyConfig).where(StrategyConfig.user_id == user.id, StrategyConfig.strategy == key))
    if c is None:
        c = StrategyConfig(user_id=user.id, strategy=key)
        db.add(c)
    c.params, c.timeframe, c.symbols, c.enabled = params, body.timeframe, symbols, body.enabled
    c.state, c.updated_at = {}, utcnow()
    audit(
        db,
        user.id,
        "strategy.saved",
        strategy=key,
        enabled=body.enabled,
        symbols=symbols,
        timeframe=body.timeframe,
        params=params,
    )
    await db.commit()
    return _config(c)


@router.get("/positions")
async def positions(user: CurrentUser, db: Db) -> dict[str, int]:
    """Posiciones simuladas que ha abierto cada estrategia y siguen abiertas."""
    q = select(PaperPosition.strategy).where(
        PaperPosition.user_id == user.id, PaperPosition.status == "open", PaperPosition.strategy.is_not(None)
    )
    out: dict[str, int] = {}
    for key in await db.scalars(q):
        out[key] = out.get(key, 0) + 1
    return out
