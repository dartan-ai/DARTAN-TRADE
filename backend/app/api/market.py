import asyncio
import math
from dataclasses import asdict
from typing import Literal

import pandas as pd
from fastapi import APIRouter, Path, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from app.analysis.indicators import compute, frame
from app.api.deps import Ctx, CurrentUser, Db
from app.core.clock import TF_SECONDS
from app.core.errors import Conflict, DartanError, NotFound
from app.db.models import PaperAccount, Signal, WatchlistItem
from app.market import groups
from app.market.groups import FIAT, SYMBOL, Group
from app.providers.base import Quote
from app.signals import plain

router = APIRouter(tags=["market"])
Timeframe = Literal["1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w"]
SymbolQ = Query(pattern=SYMBOL)
SERIES = (
    "ema9",
    "ema21",
    "ema50",
    "ema200",
    "sma20",
    "bb_upper",
    "bb_mid",
    "bb_lower",
    "vwap",
    "rsi",
    "macd",
    "macd_signal",
    "macd_hist",
    "adx",
    "plus_di",
    "minus_di",
    "atr",
    "obv",
)
# Monedas estables y fiduciarias: no son subidas ni bajadas de mercado.
STABLE = {
    "USDT",
    "USDC",
    "DAI",
    "USDG",
    "PYUSD",
    "TUSD",
    "FDUSD",
    "USDS",
    "USDE",
    "USD1",
    "USDP",
    "USDQ",
    "USDR",
    "USDD",
    "RLUSD",
    "EURC",
    "EURQ",
    "EURR",
    "EURT",
    "EURI",
    "AEUR",
    "XUSD",
    "BUSD",
    "USDUC",
    *FIAT,
}


@router.get("/market/symbols")
async def symbols(ctx: Ctx, _: CurrentUser) -> list[dict]:
    quote = ctx.settings.quote_currency.upper()
    found = await ctx.market.symbols()
    return [
        {"symbol": s, "providers": p, "group": groups.group(s), "name": groups.name(s)}
        for s, p in sorted(found.items())
        if s.endswith(f"/{quote}")
    ]


@router.get("/market/overview")
async def overview(ctx: Ctx, _: CurrentUser) -> dict:
    quote = ctx.settings.quote_currency.upper()
    stats, quotes = await asyncio.gather(ctx.global_stats.get(), ctx.market.all_quotes())
    rows = [
        q for s, q in quotes.items() if s.endswith(f"/{quote}") and s.split("/")[0] not in STABLE and q.quote_volume
    ]
    liquid = [q for q in rows if q.quote_volume >= 250_000 and q.change_pct is not None and math.isfinite(q.change_pct)]
    by_change = sorted(liquid, key=lambda q: q.change_pct, reverse=True)
    return {
        "global": stats,
        "provider": rows[0].provider if rows else None,
        "simulated": ctx.market.simulated,
        "change_basis": rows[0].change_basis if rows else "24h",
        "min_volume": 250_000,
        "markets": len(rows),
        "provider_volume": sum(q.quote_volume for q in rows),
        "most_traded": [q.as_dict() for q in sorted(rows, key=lambda q: q.quote_volume, reverse=True)[:8]],
        "gainers": [q.as_dict() for q in by_change if q.change_pct > 0][:8],
        "losers": [q.as_dict() for q in reversed(by_change) if q.change_pct < 0][:8],
    }


@router.get("/market/list")
async def market_list(
    ctx: Ctx, _: CurrentUser, search: str = Query("", max_length=20), group: Group | None = None,
    theme: str | None = Query(None, max_length=12), limit: int = Query(100, ge=1, le=500),
) -> dict:
    """Sin `group`, todos: quien busca «Apple» no tiene por qué saber en qué grupo está."""
    quote = ctx.settings.quote_currency.upper()
    found: dict[str, Quote] = {}
    if theme:  # un sector mezcla empresas y fondos
        group = None
    if group not in ("crypto", "forex") and any(not p.crypto for p in ctx.market.providers):
        found |= await ctx.market.all_quotes(crypto=False)
    if not theme and group not in ("stock", "fund"):  # las divisas y el oro digital están entre los mercados de criptomonedas
        found |= await ctx.market.all_quotes()
    rows = [
        q for s, q in found.items() if s.endswith(f"/{quote}") and group in (None, groups.group(s)) and groups.matches(s, search)
        and (theme is None or theme in groups.themes(s))
    ]
    rows.sort(key=lambda q: q.quote_volume or 0, reverse=True)
    closed = frozenset().union(*(p.closed for p in ctx.market.providers))
    return {
        "total": len(rows),
        "rows": [{**q.as_dict(), "name": groups.name(q.symbol), "open": q.symbol not in closed} for q in rows[:limit]],
    }


@router.get("/market/logos")
async def logos(ctx: Ctx, _: CurrentUser) -> list[str]:
    """Activos con logotipo en el servidor. Los más conocidos ya vienen con la interfaz."""
    return ctx.logos.available()


@router.get("/market/logos/{base}")
async def logo(ctx: Ctx, _: CurrentUser, base: str = Path(pattern=r"^[A-Z0-9]{1,15}$")) -> Response:
    image = await ctx.logos.get(base)
    if image is None:
        raise NotFound(f"No hay logotipo de {base}")
    return Response(image.data, media_type=image.type, headers={"Cache-Control": "private, max-age=604800"})


@router.get("/market/candles")
async def candles(ctx: Ctx, _: CurrentUser, symbol: str = SymbolQ, timeframe: Timeframe = "1h") -> dict:
    """Velas con sus indicadores. La última puede seguir abierta; las señales nunca la usan."""
    cs = await ctx.market.candles(symbol, timeframe)
    ctx.live.view(symbol)
    df = await asyncio.to_thread(lambda: compute(frame(cs.rows), TF_SECONDS[timeframe]))

    def column(name: str) -> list[float | None]:
        return [None if pd.isna(v) or not math.isfinite(v) else float(v) for v in df[name]]

    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "provider": cs.provider,
        "market": cs.market,
        "simulated": cs.simulated,
        "from_storage": cs.from_storage,
        "quality": cs.quality.as_dict(),
        "candles": cs.rows,
        "indicators": {k: column(k) for k in SERIES},
    }


@router.get("/analysis")
async def analysis(ctx: Ctx, user: CurrentUser, db: Db, symbol: str = SymbolQ, timeframe: Timeframe = "1h") -> dict:
    fee = await db.scalar(select(PaperAccount.fee_pct).where(PaperAccount.user_id == user.id))
    cs, state, ev = await ctx.analysis.full(symbol, timeframe, fee or 0.8)
    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "provider": cs.provider,
        "market": cs.market,
        "simulated": cs.simulated,
        "quality": cs.quality.as_dict(),
        "from_storage": cs.from_storage,
        "state": state.as_dict() if state else None,
        "evaluation": ev and {**asdict(ev), "evidence": [plain.clue(e, ev.side) for e in ev.evidence]},
        "reason": None if state else "No hay velas suficientes para analizar este mercado.",
    }


@router.get("/signals")
async def signals(
    ctx: Ctx,
    _: CurrentUser,
    db: Db,
    symbol: str | None = Query(None, max_length=30),
    timeframe: Timeframe | None = None,
    direction: Literal["long", "short"] | None = None,
    limit: int = Query(50, ge=1, le=200),
) -> list[dict]:
    q = select(Signal).where(Signal.simulated == ctx.market.simulated)
    if symbol:
        q = q.where(Signal.symbol == symbol)
    if timeframe:
        q = q.where(Signal.timeframe == timeframe)
    if direction:
        q = q.where(Signal.direction == direction)
    found = (await db.scalars(q.order_by(Signal.created_at.desc(), Signal.id.desc()).limit(limit))).all()
    return [
        {
            "id": s.id,
            "symbol": s.symbol,
            "timeframe": s.timeframe,
            "direction": s.direction,
            "score": s.score,
            "price": s.price,
            "provider": s.provider,
            "market": s.market,
            "simulated": s.simulated,
            "candle_time": s.candle_time,
            "closed_at": s.candle_time + TF_SECONDS[s.timeframe],
            "created_at": s.created_at.isoformat(),
            **s.detail,
            "evidence": [plain.clue(e, s.direction) for e in s.detail["evidence"]],
            "plain": plain.explain(s.direction, s.detail["triggers"], s.detail["evidence"], s.score),
        }
        for s in found
    ]


class WatchBody(BaseModel):
    symbol: str = Field(pattern=SYMBOL)


@router.get("/watchlist")
async def watchlist(ctx: Ctx, user: CurrentUser, db: Db, timeframe: Timeframe = "1h") -> list[dict]:
    items = (
        await db.scalars(
            select(WatchlistItem)
            .where(WatchlistItem.user_id == user.id)
            .order_by(WatchlistItem.position, WatchlistItem.id)
        )
    ).all()
    names = [i.symbol for i in items]
    pending = [s for s in names if not ctx.analysis.ready(s, timeframe)]
    if pending:  # no se espera: la tabla muestra "Calculando" y se completa al llegar cada activo
        ctx.analysis.warm(pending, timeframe)

    async def row(symbol: str) -> dict:
        out: dict = {"symbol": symbol, "quote": None, "trend": None, "signal": None, "error": None}
        if symbol in pending:
            out["error"] = ctx.analysis.errors.get((symbol, timeframe))
        else:
            _, state, ev = await ctx.analysis.full(symbol, timeframe)
            if state and ev:
                out["trend"] = {
                    "direction": state.direction, "label": state.label, "strength": state.strength, "phase": state.phase,
                }  # fmt: skip
                out["signal"] = {"direction": ev.direction, "side": ev.side, "score": ev.score, "summary": ev.summary}
            else:
                out["error"] = "No hay velas suficientes para analizar este mercado."
        q = ctx.market.cached_quote(symbol)
        out["quote"] = {**q.as_dict(), "fresh": ctx.market.fresh(q)} if q else None
        return out

    missing = [i.symbol for i in items if not ctx.market.fresh(ctx.market.cached_quote(i.symbol))]
    if missing:
        await ctx.market.refresh_quotes(missing)
    return list(await asyncio.gather(*(row(i.symbol) for i in items)))


@router.post("/watchlist", status_code=201)
async def add_watch(body: WatchBody, ctx: Ctx, user: CurrentUser, db: Db) -> dict:
    await ctx.market.require_symbol(body.symbol)
    mine = WatchlistItem.user_id == user.id
    if await db.scalar(select(WatchlistItem.id).where(mine, WatchlistItem.symbol == body.symbol)):
        raise Conflict(f"{body.symbol} ya está en la lista")
    count = await db.scalar(select(func.count()).select_from(WatchlistItem).where(mine))
    if count >= 30:
        raise DartanError("La lista admite hasta 30 activos")
    last = await db.scalar(select(func.max(WatchlistItem.position)).where(mine))
    db.add(WatchlistItem(user_id=user.id, symbol=body.symbol, position=(last or 0) + 1))
    await db.commit()
    return {"symbol": body.symbol}


@router.delete("/watchlist", status_code=204)
async def remove_watch(user: CurrentUser, db: Db, symbol: str = SymbolQ) -> None:
    r = await db.execute(delete(WatchlistItem).where(WatchlistItem.user_id == user.id, WatchlistItem.symbol == symbol))
    await db.commit()
    if not r.rowcount:
        raise NotFound(f"{symbol} no está en la lista")
