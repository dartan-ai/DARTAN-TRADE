from fastapi import APIRouter

from app.api.deps import Ctx, CurrentUser

router = APIRouter(prefix="/moves", tags=["moves"])


@router.get("")
async def view(ctx: Ctx, _: CurrentUser) -> dict:
    return await ctx.moves.view()
