import csv
import io
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, Query
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field

from app.api.deps import Ctx, CurrentUser, Db
from app.backtest.report import render
from app.core.clock import utcnow
from app.core.errors import DartanError
from app.db.models import Backtest, PaperAccount, RiskSettings
from app.market.groups import SYMBOL
from app.paper.service import PaperService
from app.strategies.library import STRATEGIES

router = APIRouter(prefix="/backtests", tags=["backtests"])


class RunBody(BaseModel):
    symbol: str = Field(pattern=SYMBOL)
    timeframe: Literal["15m", "30m", "1h", "4h", "1d"]
    method: Literal["fixed", "oos", "walk_forward"] = "walk_forward"
    start: date
    end: date | None = None
    strategies: dict[str, dict[str, float]] = Field(min_length=1, max_length=len(STRATEGIES))
    capital: float = Field(default=10_000, ge=100, le=1e8)
    fee_pct: float | None = Field(default=None, ge=0, le=5)
    slippage_bps: float | None = Field(default=None, ge=0, le=500)
    spread_bps: float = Field(default=5, ge=0, le=500)
    risk_per_trade_pct: float | None = Field(default=None, gt=0, le=5)
    max_exposure_pct: float | None = Field(default=None, gt=0, le=100)


@router.post("", status_code=201)
async def create(body: RunBody, ctx: Ctx, user: CurrentUser, db: Db) -> dict:
    """Comisión, deslizamiento y límites salen de la cuenta simulada si no se indican otros."""
    if unknown := body.strategies.keys() - STRATEGIES.keys():
        raise DartanError(f"Estrategia desconocida: {', '.join(sorted(unknown))}")
    strategies = {k: STRATEGIES[k].validate(p) for k, p in body.strategies.items()}
    now = utcnow()
    end = datetime.combine(body.end + timedelta(days=1), time.min, UTC) if body.end else now
    start = datetime.combine(body.start, time.min, UTC)
    # Se corta en el último día completo: así repetir la prueba el mismo día da el mismo resultado.
    end = min(end, now.replace(hour=0, minute=0, second=0, microsecond=0))
    if start >= end:
        raise DartanError("La fecha inicial debe ser anterior a la final")
    await ctx.market.require_symbol(body.symbol)
    account, risk = await db.get(PaperAccount, user.id), await db.get(RiskSettings, user.id)
    limits = dict(vars(PaperService.limits(risk)))
    if body.risk_per_trade_pct:
        limits["risk_per_trade_pct"] = body.risk_per_trade_pct
    if body.max_exposure_pct:
        limits |= dict.fromkeys(
            ("max_asset_exposure_pct", "max_total_exposure_pct", "max_correlated_exposure_pct"), body.max_exposure_pct
        )
    row = await ctx.backtests.create(
        user.id,
        {
            "symbol": body.symbol, "timeframe": body.timeframe, "method": body.method, "start": int(start.timestamp()),
            "end": int(end.timestamp()), "strategies": strategies, "capital": body.capital, "limits": limits,
            "costs": {
                "fee_pct": account.fee_pct if body.fee_pct is None else body.fee_pct,
                "slippage_bps": account.slippage_bps if body.slippage_bps is None else body.slippage_bps,
                "spread_bps": body.spread_bps,
            },
        },
    )  # fmt: skip
    return {"id": row.id}


@router.get("")
async def recent(ctx: Ctx, user: CurrentUser, limit: int = Query(50, ge=1, le=200)) -> list[dict]:
    return await ctx.backtests.recent(user.id, limit)


@router.get("/{run_id}")
async def detail(run_id: int, ctx: Ctx, user: CurrentUser) -> dict:
    row = await ctx.backtests.get(user.id, run_id)
    out = ctx.backtests.describe(row)
    if row.result:
        # La tabla de la pantalla lleva las últimas operaciones; el CSV, todas.
        strategies = {k: {**r, "trades": r["trades"][-200:]} for k, r in row.result["strategies"].items()}
        out["result"] = {**row.result, "strategies": strategies}
    return out


@router.post("/{run_id}/cancel", status_code=204)
async def cancel(run_id: int, ctx: Ctx, user: CurrentUser) -> None:
    await ctx.backtests.cancel(user.id, run_id)


async def _done(ctx: Ctx, user_id: int, run_id: int) -> Backtest:
    row = await ctx.backtests.get(user_id, run_id)
    if row.status != "done":
        raise DartanError("La prueba no tiene resultados que exportar")
    return row


@router.get("/{run_id}/trades.csv")
async def trades_csv(run_id: int, ctx: Ctx, user: CurrentUser) -> Response:
    row = await _done(ctx, user.id, run_id)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(
        ["prueba", "estrategia", "datos", "mercado", "temporalidad", "entrada_utc", "salida_utc", "precio_entrada", "precio_salida",
         "cantidad", "resultado_neto", "comisiones", "deslizamiento", "resultado_r", "motivo_salida"]
    )  # fmt: skip
    iso = lambda t: datetime.fromtimestamp(t, UTC).isoformat()  # noqa: E731
    data = row.result["data"]
    for key, r in row.result["strategies"].items():
        for t in r["trades"]:
            w.writerow(
                [row.id, key, "simulados" if data["simulated"] else "reales", data["market"], row.timeframe, iso(t["entry_time"]),
                 iso(t["exit_time"]), t["entry"], t["exit"], t["qty"], t["pnl"], t["fees"], t["slippage"], t["r"], t["reason"]]
            )  # fmt: skip
    return Response(
        "\ufeff" + out.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="dartan-backtest-{row.id}.csv"'},
    )


@router.get("/{run_id}/report")
async def report(run_id: int, ctx: Ctx, user: CurrentUser) -> HTMLResponse:
    row = await _done(ctx, user.id, run_id)
    return HTMLResponse(
        render(row),
        headers={
            "Content-Disposition": f'attachment; filename="dartan-backtest-{row.id}.html"',
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
        },
    )
