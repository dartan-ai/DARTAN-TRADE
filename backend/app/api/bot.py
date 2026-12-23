from decimal import Decimal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import Ctx, CurrentUser

router = APIRouter(prefix="/bot", tags=["bot"])


class BotBody(BaseModel):
    enabled: bool
    budget: Decimal = Field(ge=50, le=1_000_000)
    daily_loss_pct: float = Field(ge=0.5, le=20)


@router.get("")
async def view(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.bot.view(user.id)


@router.put("")
async def save(body: BotBody, ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.bot.configure(user.id, body.enabled, body.budget, body.daily_loss_pct)


@router.post("/stop")
async def stop(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.bot.stop(user.id)
