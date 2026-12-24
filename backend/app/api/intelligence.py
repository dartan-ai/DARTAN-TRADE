from typing import Literal

from fastapi import APIRouter
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from app.api.deps import Ctx, CurrentUser, Db
from app.backtest.engine import Costs
from app.core.errors import DartanError
from app.db.models import PaperAccount
from app.market.groups import SYMBOL
from app.ml.report import render

router = APIRouter(prefix="/intelligence", tags=["intelligence"])
SPREAD_BPS = 5.0  # el histórico no incluye el spread: el mismo supuesto que en Backtesting


class RunBody(BaseModel):
    symbol: str = Field(pattern=SYMBOL)
    timeframe: Literal["15m", "1h", "4h", "1d"] = "4h"


@router.post("", status_code=201)
async def create(body: RunBody, ctx: Ctx, user: CurrentUser, db: Db) -> dict:
    await ctx.market.require_symbol(body.symbol)
    account = await db.get(PaperAccount, user.id)
    costs = Costs(account.fee_pct, account.slippage_bps, SPREAD_BPS)
    return {"id": await ctx.intelligence.create(user.id, body.symbol, body.timeframe, costs)}


@router.get("")
async def recent(ctx: Ctx, user: CurrentUser) -> list[dict]:
    return await ctx.intelligence.recent(user.id)


@router.get("/{run_id}")
async def detail(run_id: int, ctx: Ctx, user: CurrentUser) -> dict:
    row = await ctx.intelligence.get(user.id, run_id)
    return {**ctx.intelligence.describe(row), "result": row.result}


@router.post("/{run_id}/cancel", status_code=204)
async def cancel(run_id: int, ctx: Ctx, user: CurrentUser) -> None:
    await ctx.intelligence.cancel(user.id, run_id)


@router.get("/{run_id}/report")
async def report(run_id: int, ctx: Ctx, user: CurrentUser) -> HTMLResponse:
    row = await ctx.intelligence.get(user.id, run_id)
    if row.status != "done":
        raise DartanError("El análisis no tiene resultados que exportar")
    return HTMLResponse(
        render(row),
        headers={
            "Content-Disposition": f'attachment; filename="dartan-analisis-{row.id}.html"',
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
        },
    )
