from typing import Literal

from fastapi import APIRouter, Query

from app.api.deps import Ctx, CurrentUser

router = APIRouter(prefix="/social", tags=["social"])


@router.get("")
async def view(ctx: Ctx, _: CurrentUser) -> dict:
    return await ctx.social.view()


@router.get("/posts")
async def posts(
    ctx: Ctx,
    _: CurrentUser,
    asset: str | None = Query(None, pattern=r"^[A-Z0-9]{1,15}$"),
    tone: Literal["positive", "neutral", "negative"] | None = None,
    skipped: bool = False,
    limit: int = Query(60, ge=1, le=200),
) -> list[dict]:
    return await ctx.social.posts(asset=asset, tone=tone, skipped=skipped, limit=limit)


@router.get("/training")
async def training(ctx: Ctx, _: CurrentUser) -> dict:
    return await ctx.training.view()
