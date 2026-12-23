from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import Ctx, CurrentUser, Db
from app.db.audit import audit
from app.db.models import RiskSettings

router = APIRouter(prefix="/risk", tags=["risk"])


class RiskBody(BaseModel):
    risk_per_trade_pct: float = Field(gt=0, le=5)
    max_open_positions: int = Field(ge=1, le=50)
    max_total_exposure_pct: float = Field(gt=0, le=100)
    max_asset_exposure_pct: float = Field(gt=0, le=100)
    max_correlated_exposure_pct: float = Field(gt=0, le=100)
    correlation_threshold: float = Field(ge=0, le=1)
    daily_loss_limit_pct: float = Field(gt=0, le=20)
    max_drawdown_pct: float = Field(gt=0, le=50)


class ModeBody(BaseModel):
    # El modo real no existe todavía: por eso no es un valor admitido.
    mode: Literal["analysis", "paper"]


async def _view(ctx: Ctx, db: Db, user_id: int) -> dict:
    r = await db.get(RiskSettings, user_id, populate_existing=True)
    s = await ctx.paper.summary(user_id)
    return {
        "settings": {k: getattr(r, k) for k in RiskBody.model_fields},
        "mode": r.mode,
        "kill_switch": r.kill_switch,
        "breaker_reason": r.breaker_reason,
        "breaker_until": r.breaker_until.isoformat() if r.breaker_until else None,
        "usage": {
            "daily_loss_pct": s["daily_loss_pct"],
            "drawdown_pct": s["drawdown_pct"],
            "exposure_pct": s["exposure_pct"],
            "open_positions": len(s["positions"]),
            "prices_reliable": s["prices_reliable"],
            "equity": s["equity"],
        },
    }


@router.get("")
async def get_risk(ctx: Ctx, user: CurrentUser, db: Db) -> dict:
    return await _view(ctx, db, user.id)


@router.put("")
async def put_risk(body: RiskBody, ctx: Ctx, user: CurrentUser, db: Db) -> dict:
    r = await db.get(RiskSettings, user.id)
    changes = {k: [getattr(r, k), v] for k, v in body.model_dump().items() if getattr(r, k) != v}
    for k, (_, v) in changes.items():
        setattr(r, k, v)
    if changes:
        audit(db, user.id, "risk.settings_changed", changes=changes)
        await db.commit()
    return await _view(ctx, db, user.id)


@router.put("/mode")
async def put_mode(body: ModeBody, ctx: Ctx, user: CurrentUser, db: Db) -> dict:
    r = await db.get(RiskSettings, user.id)
    if r.mode != body.mode:
        r.mode = body.mode
        audit(db, user.id, "risk.mode_changed", mode=body.mode)
        await db.commit()
    return await _view(ctx, db, user.id)


@router.post("/emergency-stop")
async def emergency(ctx: Ctx, user: CurrentUser) -> dict:
    try:
        await ctx.leverage.stop(user.id)  # la parada de emergencia lo para todo, también el bot apalancado
    finally:
        out = await ctx.paper.emergency(user.id)
    return out


@router.post("/resume")
async def resume(ctx: Ctx, user: CurrentUser, db: Db) -> dict:
    r = await db.get(RiskSettings, user.id)
    if r.kill_switch:
        r.kill_switch = False
        audit(db, user.id, "risk.emergency_released")
        await db.commit()
    return await _view(ctx, db, user.id)


@router.post("/rearm")
async def rearm(ctx: Ctx, user: CurrentUser, db: Db) -> dict:
    await ctx.paper.rearm(user.id)
    return await _view(ctx, db, user.id)
