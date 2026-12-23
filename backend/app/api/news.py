from typing import Literal

from fastapi import APIRouter, Query

from app.api.deps import Ctx, CurrentUser
from app.core.clock import utcnow
from app.news.calendar import upcoming
from app.news.classify import TOPICS
from app.news.sentiment import model

router = APIRouter(prefix="/news", tags=["news"])


@router.get("")
async def recent(
    ctx: Ctx,
    _: CurrentUser,
    hours: int = Query(24, ge=1, le=24 * 90),
    topic: Literal["crypto", "macro", "regulation", "central_bank", "company"] | None = None,
    asset: str | None = Query(None, pattern=r"^[A-Z0-9]{1,15}$"),
    sentiment: Literal["positive", "neutral", "negative"] | None = None,
    events: bool = False,
    limit: int = Query(100, ge=1, le=300),
) -> list[dict]:
    return await ctx.news.recent(hours, topic=topic, asset=asset, sentiment=sentiment, events=events, limit=limit)


@router.get("/summary")
async def summary(ctx: Ctx, _: CurrentUser) -> dict:
    return {
        "disabled": ctx.news.disabled,
        "mood": await ctx.news.mood(),
        "sources": ctx.news.sources(),
        "topics": TOPICS,
        "calendar": upcoming(utcnow().date()),
        "model": model().meta,
    }
