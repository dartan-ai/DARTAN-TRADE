import csv
import io
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field, model_validator

from app.api.deps import Ctx, CurrentUser, Db
from app.market.groups import SYMBOL
from app.paper.service import OrderRequest, Prepared
from app.paper.stats import max_drawdown, trade_stats

router = APIRouter(prefix="/paper", tags=["paper"])
Positive = Field(gt=0, le=Decimal("1e12"), allow_inf_nan=False)


class OrderBody(BaseModel):
    client_order_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9-]+$")
    symbol: str = Field(pattern=SYMBOL)
    stop_loss: Decimal = Positive
    take_profit: Decimal | None = Field(default=None, gt=0, le=Decimal("1e12"))
    trailing_pct: float | None = Field(default=None, ge=0.1, le=50)
    qty: Decimal | None = Field(default=None, gt=0, le=Decimal("1e12"))
    amount: Decimal | None = Field(default=None, gt=0, le=Decimal("1e12"))
    signal_id: int | None = None

    @model_validator(mode="after")
    def _one_size(self):
        if self.qty is not None and self.amount is not None:
            raise ValueError("Indica la cantidad o el importe, no los dos")
        return self

    def to_request(self) -> OrderRequest:
        return OrderRequest(**self.model_dump())


class ModifyBody(BaseModel):
    stop_loss: Decimal | None = Field(default=None, gt=0, le=Decimal("1e12"))
    take_profit: Decimal | None = Field(default=None, gt=0, le=Decimal("1e12"))
    trailing_pct: float | None = Field(default=None, ge=0.1, le=50)


class ResetBody(BaseModel):
    initial_capital: Decimal = Field(ge=100, le=Decimal("100000000"))
    fee_pct: float = Field(ge=0, le=5)
    slippage_bps: float = Field(ge=0, le=500)


def _prepared(p: Prepared) -> dict:
    f = p.fill
    return {
        "ok": p.ok,
        "error": p.error,
        "qty": float(p.qty),
        "sized_by": p.sized_by,
        "provider": p.provider,
        "market": p.market,
        "simulated_data": p.simulated,
        "risk_amount": float(p.risk_amount),
        "breakeven": float(p.breakeven),
        "target_profit": None if p.target_profit is None else float(p.target_profit),
        "checks": [c.as_dict() for c in p.checks],
        "fill": {
            "price": float(f.price),
            "reference": float(f.reference),
            "fee": float(f.fee),
            "notional": float(f.price * p.qty),
            "cost_pct": f.cost_pct(),
            "levels": f.levels,
        }
        if f
        else None,
    }


@router.get("/account")
async def account(ctx: Ctx, user: CurrentUser) -> dict:
    return await ctx.paper.summary(user.id)


@router.get("/equity")
async def equity(ctx: Ctx, user: CurrentUser) -> list[dict]:
    return await ctx.paper.equity_curve(user.id)


@router.post("/orders/preview")
async def preview(body: OrderBody, ctx: Ctx, user: CurrentUser) -> dict:
    await ctx.market.require_symbol(body.symbol)
    return _prepared(await ctx.paper.preview(user.id, body.to_request()))


@router.post("/orders", status_code=201)
async def place(body: OrderBody, ctx: Ctx, user: CurrentUser) -> dict:
    await ctx.market.require_symbol(body.symbol)
    return ctx.paper.position_dict(await ctx.paper.place(user.id, body.to_request()))


@router.post("/positions/{position_id}/close")
async def close(position_id: int, ctx: Ctx, user: CurrentUser) -> dict:
    return ctx.paper.position_dict(await ctx.paper.close(user.id, position_id))


@router.patch("/positions/{position_id}")
async def modify(position_id: int, body: ModifyBody, ctx: Ctx, user: CurrentUser) -> dict:
    p = await ctx.paper.modify(
        user.id, position_id, body.stop_loss, body.take_profit, body.trailing_pct, body.model_fields_set
    )
    return ctx.paper.position_dict(p)


@router.post("/reset", status_code=204)
async def reset(body: ResetBody, ctx: Ctx, user: CurrentUser) -> None:
    await ctx.paper.reset(user.id, body.initial_capital, body.fee_pct, body.slippage_bps)


def _bounds(start: date | None, end: date | None) -> tuple[datetime | None, datetime | None]:
    return (
        datetime.combine(start, time.min, UTC) if start else None,
        datetime.combine(end + timedelta(days=1), time.min, UTC) if end else None,  # incluye el día final completo
    )


SymbolF = Query(None, max_length=30)


@router.get("/trades")
async def trades(
    ctx: Ctx,
    user: CurrentUser,
    db: Db,
    symbol: str | None = SymbolF,
    strategy: str | None = Query(None, max_length=30),
    start: date | None = None,
    end: date | None = None,
) -> dict:
    found = await ctx.paper.closed_trades(db, user.id, symbol, *_bounds(start, end), strategy)
    curve = await ctx.paper.equity_curve(user.id, max_points=1_000_000)
    return {
        "stats": {**trade_stats(found), "max_drawdown": max_drawdown([p["equity"] for p in curve])},
        "trades": [ctx.paper.position_dict(p) for p in found[:500]],
        "total": len(found),
    }


@router.get("/trades.csv")
async def trades_csv(
    ctx: Ctx,
    user: CurrentUser,
    db: Db,
    symbol: str | None = SymbolF,
    strategy: str | None = Query(None, max_length=30),
    start: date | None = None,
    end: date | None = None,
) -> Response:
    found = await ctx.paper.closed_trades(db, user.id, symbol, *_bounds(start, end), strategy)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(
        [
            "id",
            "cuenta",
            "datos",
            "activo",
            "proveedor",
            "mercado",
            "abierta_utc",
            "cerrada_utc",
            "cantidad",
            "precio_entrada",
            "precio_salida",
            "stop_loss",
            "take_profit",
            "comision_entrada",
            "comision_salida",
            "resultado_neto",
            "motivo_salida",
            "estrategia",
        ]
    )
    for p in found:
        w.writerow(
            [
                p.id,
                "simulada",
                "simulados" if p.simulated_data else "reales",
                p.symbol,
                p.provider,
                p.market,
                p.opened_at.isoformat(),
                p.closed_at.isoformat(),
                p.qty,
                p.entry_price,
                p.exit_price,
                p.stop_loss,
                p.take_profit or "",
                p.entry_fee,
                p.exit_fee,
                p.realized_pnl,
                p.exit_reason,
                p.strategy or "manual",
            ]
        )
    name = f"dartan-paper-{datetime.now(UTC):%Y%m%d}.csv"
    return Response(
        "\ufeff" + out.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
