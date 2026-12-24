from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import Ctx, CurrentUser
from app.bot.account import SimService
from app.core.errors import NotFound

router = APIRouter(prefix="/bot", tags=["bot"])


def which(name: str, ctx: Ctx, _: CurrentUser) -> SimService:
    if name not in ctx.bots:
        raise NotFound("Ese bot no existe")
    return ctx.bots[name]


Which = Annotated[SimService, Depends(which)]


class BotBody(BaseModel):
    enabled: bool
    leverage: int | None = None


@router.get("")
async def view_all(ctx: Ctx, user: CurrentUser) -> list[dict]:
    return [await bot.view(user.id) for bot in ctx.bots.values()]


@router.get("/forecast")
async def forecast_view(ctx: Ctx, _: CurrentUser) -> dict:
    return await ctx.forecast.view()


@router.get("/{name}")
async def view(bot: Which, user: CurrentUser) -> dict:
    return await bot.view(user.id)


@router.put("/{name}")
async def save(body: BotBody, bot: Which, user: CurrentUser) -> dict:
    return await bot.switch(user.id, body.enabled, body.leverage)


@router.post("/{name}/stop")
async def stop(bot: Which, user: CurrentUser) -> dict:
    return await bot.stop(user.id)


@router.post("/{name}/restart")
async def restart(bot: Which, user: CurrentUser) -> dict:
    return await bot.restart(user.id)
