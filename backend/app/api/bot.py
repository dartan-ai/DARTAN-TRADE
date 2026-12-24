from decimal import Decimal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import Ctx, CurrentUser

router = APIRouter(prefix="/bot", tags=["bot"])


class BotBody(BaseModel):
    enabled: bool
    budget: Decimal = Field(ge=50, le=1_000_000)
    daily_loss_pct: float = Field(ge=0.5, le=20)
    minute: bool | None = None  # sin valor, se queda como esté


def follow(ctx: Ctx, shown: dict) -> dict:
    """Mientras se mira el bot, sus criptomonedas reciben precios en vivo como las del gráfico."""
    for coin in shown["now"]["coins"]:
        ctx.live.view(coin["symbol"])
    return shown


@router.get("")
async def view(ctx: Ctx, user: CurrentUser) -> dict:
    return follow(ctx, await ctx.bot.view(user.id))


@router.put("")
async def save(body: BotBody, ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.bot.configure(user.id, body.enabled, body.budget, body.daily_loss_pct, body.minute)


@router.post("/stop")
async def stop(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.bot.stop(user.id)


class LeverageBody(BaseModel):
    enabled: bool
    budget: Decimal = Field(ge=50, le=1_000_000)
    daily_loss_pct: float = Field(ge=0.5, le=20)
    leverage: int
    minute: bool


@router.get("/leverage")
async def leverage_view(ctx: Ctx, user: CurrentUser) -> dict:
    return follow(ctx, await ctx.leverage.view(user.id))


@router.put("/leverage")
async def leverage_save(body: LeverageBody, ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.leverage.configure(user.id, body.enabled, body.budget, body.daily_loss_pct, body.leverage, body.minute)


@router.post("/leverage/stop")
async def leverage_stop(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.leverage.stop(user.id)


@router.post("/leverage/restart")
async def leverage_restart(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.leverage.restart(user.id)


class PracticeBody(BaseModel):
    enabled: bool
    budget: Decimal = Field(ge=50, le=1_000_000)
    daily_loss_pct: float = Field(ge=0.5, le=20)


@router.get("/practice")
async def practice_view(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.practice.view(user.id)


@router.put("/practice")
async def practice_save(body: PracticeBody, ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.practice.configure(user.id, body.enabled, body.budget, body.daily_loss_pct, 1, True)


@router.post("/practice/stop")
async def practice_stop(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.practice.stop(user.id)


@router.post("/practice/restart")
async def practice_restart(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.practice.restart(user.id)
