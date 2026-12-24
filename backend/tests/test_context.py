"""Cada operación apunta qué se decía y qué venía al abrirla."""

from sqlalchemy import select
from test_bot import market  # noqa: F401
from test_goal import bars4  # noqa: F401
from test_leverage import ON as LEVERAGE_ON
from test_leverage import URL, lev  # noqa: F401
from test_practice import hours  # noqa: F401

from app.db.models import GoalTrade, LeverageTrade, PracticeTrade

ON = {"enabled": True}


async def noted(ctx, table) -> list[dict]:
    async with ctx.sessions() as db:
        return [t.seen["context"] for t in (await db.scalars(select(table))).all()]


async def test_practice_writes_it_down(client, ctx, hours):  # noqa: F811
    assert ctx.practice.told == ctx.goal.told == ctx.leverage.told == ctx.bot.told == ctx.social.context

    async def told(symbol):
        return {"tone": 0.2, "of": symbol}

    ctx.practice.told = told
    await client.put("/api/bot/practice", json=ON | {"budget": 200, "daily_loss_pct": 5})
    await hours()
    assert sorted(c["of"] for c in await noted(ctx, PracticeTrade)) == ["BTC/USD", "ETH/USD"]


async def test_goal_writes_it_down(client, ctx, bars4):  # noqa: F811
    await client.put("/api/bot/goal", json=ON)
    await bars4()
    assert [set(c) for c in await noted(ctx, GoalTrade)] == [{"events"}]  # sin comentarios leídos, solo la agenda


async def test_leverage_writes_it_down(client, ctx, lev):  # noqa: F811
    await client.put(URL, json=LEVERAGE_ON)
    await lev()
    assert await noted(ctx, LeverageTrade) and all(set(c) == {"events"} for c in await noted(ctx, LeverageTrade))
