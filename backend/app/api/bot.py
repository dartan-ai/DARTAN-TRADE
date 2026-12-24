from decimal import Decimal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import Ctx, CurrentUser

router = APIRouter(prefix="/bot", tags=["bot"])


def follow(ctx: Ctx, shown: dict) -> dict:
    """Mientras se mira el bot, sus criptomonedas reciben precios en vivo como las del gráfico."""
    for coin in shown["now"]["coins"]:
        ctx.live.view(coin["symbol"])
    return shown


class DailyBody(BaseModel):
    enabled: bool
    budget: Decimal = Field(ge=50, le=1_000_000)
    daily_loss_pct: float = Field(ge=0.5, le=100)  # 100: sin tope
    minute: bool  # opera en cualquier segundo y no solo al cierre
    both: bool  # apuesta también a la baja


class LeverageBody(DailyBody):
    leverage: int


@router.get("")
async def view(ctx: Ctx, user: CurrentUser) -> dict:
    return follow(ctx, await ctx.bot.view(user.id))


@router.put("")
async def save(body: DailyBody, ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.bot.configure(user.id, body.enabled, body.budget, body.daily_loss_pct, 1, body.minute, body.both)


@router.post("/stop")
async def stop(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.bot.stop(user.id)


@router.post("/restart")
async def restart(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.bot.restart(user.id)


@router.get("/leverage")
async def leverage_view(ctx: Ctx, user: CurrentUser) -> dict:
    return follow(ctx, await ctx.leverage.view(user.id))


@router.put("/leverage")
async def leverage_save(body: LeverageBody, ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.leverage.configure(user.id, body.enabled, body.budget, body.daily_loss_pct, body.leverage, body.minute, body.both)


@router.post("/leverage/stop")
async def leverage_stop(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.leverage.stop(user.id)


@router.post("/leverage/restart")
async def leverage_restart(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.leverage.restart(user.id)


class PracticeBody(BaseModel):
    enabled: bool
    budget: Decimal = Field(ge=50, le=1_000_000)
    daily_loss_pct: float = Field(ge=0.5, le=100)  # 100: sin tope


@router.get("/practice")
async def practice_view(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.practice.view(user.id)


@router.put("/practice")
async def practice_save(body: PracticeBody, ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.practice.configure(user.id, body.enabled, body.budget, body.daily_loss_pct, 1, True, True)


@router.post("/practice/stop")
async def practice_stop(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.practice.stop(user.id)


@router.post("/practice/restart")
async def practice_restart(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.practice.restart(user.id)


class GoalBody(BaseModel):
    enabled: bool


@router.get("/goal")
async def goal_view(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.goal.view(user.id)


@router.put("/goal")
async def goal_save(body: GoalBody, ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.goal.switch(user.id, body.enabled)


@router.post("/goal/stop")
async def goal_stop(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.goal.stop(user.id)


@router.post("/goal/restart")
async def goal_restart(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.goal.restart(user.id)


class FastBody(BaseModel):
    enabled: bool
    leverage: int


@router.get("/forecast")
async def forecast_view(ctx: Ctx, _: CurrentUser) -> dict:
    return await ctx.forecast.view()


@router.get("/fast")
async def fast_view(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.fast.view(user.id)


@router.put("/fast")
async def fast_save(body: FastBody, ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.fast.switch(user.id, body.enabled, body.leverage)


@router.post("/fast/stop")
async def fast_stop(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.fast.stop(user.id)


@router.post("/fast/restart")
async def fast_restart(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.fast.restart(user.id)
