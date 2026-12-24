"""Planes de inversión: una cantidad ficticia repartida entre varios activos, comprada al precio real y guardada.

No son la cuenta de práctica: no llevan límite de pérdida ni los toca ningún bot. Nunca envían órdenes a un exchange.
"""

import asyncio
import itertools
import time
from collections import defaultdict
from decimal import ROUND_DOWN, Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import TF_SECONDS, utcnow
from app.core.errors import Conflict, DartanError, MarketDataUnavailable, NotFound
from app.db.audit import audit
from app.db.models import InvestPlan
from app.market import groups
from app.market.service import MarketService
from app.paper.execution import Fill, simulate_fill
from app.providers.base import Quote, Row
from app.risk.engine import QTY_STEP

D = Decimal
# Comisión de Kraken Pro para quien compra al momento, en su primer nivel (kraken.com/pro/fees, diciembre de 2026).
FEE_TOKENS, FEE_CRYPTO = 0.08, 0.20
SLIPPAGE_BPS = 5.0
MAX_OPEN = 20
YEAR = 365 * 86400
MIN_DAYS = 30
JUMP = 1.9  # un activo que se multiplica o divide por esto de un día a otro suele ser un fallo del histórico

# Ejemplos de reparto, elegidos por tener compraventas a diario en Kraken. No son recomendaciones.
IDEAS = (
    ("mix", "Un poco de todo", "Bolsa de Estados Unidos, oro, empresas conocidas y algo de Bitcoin.",
     {"SPYx": 30, "QQQx": 20, "GLDx": 15, "NVDAx": 10, "SPCXx": 10, "AMZNx": 10, "BTC": 5}),
    ("tech", "Gigantes de la tecnología", "Siete de las empresas más grandes del mundo, a partes casi iguales.",
     {"NVDAx": 15, "AAPLx": 15, "GOOGLx": 14, "MSFTx": 14, "AMZNx": 14, "METAx": 14, "TSLAx": 14}),
    ("space", "Espacio", "Sobre todo SpaceX, con satélites y defensa.", {"SPCXx": 60, "ASTSx": 20, "ITAx": 20}),
    ("ai", "Inteligencia artificial y chips", "Quien fabrica los chips y quien los usa.",
     {"NVDAx": 30, "AVGOx": 15, "TSMx": 15, "AMDx": 15, "MUx": 10, "ANTx": 15}),
    ("calm", "El más tranquilo", "Bolsa, oro y deuda de Estados Unidos. También puede bajar.", {"SPYx": 40, "GLDx": 25, "SGOVx": 35}),
)  # fmt: skip


def fee_pct(symbol: str) -> float:
    return FEE_TOKENS if symbol.split("/")[0].endswith("x") else FEE_CRYPTO


def shares(weights: dict[str, float]) -> dict[str, float]:
    total = sum(weights.values())
    return {s: w / total for s, w in weights.items()}


def broken(rows: list[Row]) -> bool:
    return any(a[4] <= 0 or not 1 / JUMP < b[4] / a[4] < JUMP for a, b in itertools.pairwise(rows))


def combine(rows: dict[str, list[Row]], units: dict[str, float], start: int, cash: float = 0.0) -> list[tuple[int, float]]:
    """Valor del conjunto en cada cierre. El activo que no se movió en una vela conserva su último precio."""
    closes = {s: {int(r[0]): r[4] for r in rs} for s, rs in rows.items()}
    last = {s: next((r[4] for r in reversed(rs) if r[0] < start), None) for s, rs in rows.items()}
    out = []
    for t in sorted({t for c in closes.values() for t in c if t >= start}):
        for s, c in closes.items():
            last[s] = c.get(t, last[s])
        if all(v is not None for v in last.values()):
            out.append((t, cash + sum(units[s] * v for s, v in last.items())))
    return out


def worst_drop(values: list[float]) -> float:
    peak, worst = values[0], 0.0
    for v in values:
        peak = max(peak, v)
        worst = min(worst, v / peak - 1)
    return worst * 100


class PlanService:
    def __init__(self, sessions: async_sessionmaker[AsyncSession], market: MarketService, quote: str) -> None:
        self._sessions, self._market, self._quote = sessions, market, quote
        self._locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def ideas(self) -> list[dict]:
        """Solo los ejemplos cuyos activos se ofrecen todos: un reparto a medias ya no sería ese reparto."""
        offered = await self._market.symbols()
        out = []
        for key, name, about, weights in IDEAS:
            items = [{"symbol": f"{b}/{self._quote}", "name": groups.NAMES.get(b), "weight": w} for b, w in weights.items()]
            if all(i["symbol"] in offered for i in items):
                out.append({"key": key, "name": name, "about": about, "items": items})
        return out

    # ---- comprar -------------------------------------------------------------
    async def _check(self, symbols: list[str]) -> None:
        offered = await self._market.symbols()
        for s in symbols:
            if not s.endswith(f"/{self._quote}"):
                raise DartanError(f"Los planes son en {self._quote}: solo admiten activos con precio en {self._quote}")
            if s not in offered:
                raise NotFound(f"Ningún proveedor activo ofrece {s}")

    async def _buy(self, symbol: str, money: Decimal) -> tuple[str, Decimal, Fill]:
        """Tantas unidades como quepan en `money`, comisión incluida, al precio del libro de órdenes."""
        book = await self._market.order_book(symbol)
        fee = fee_pct(symbol)
        price = D(str(book.asks[0][0])) * (1 + D(str(SLIPPAGE_BPS)) / 10_000)
        for _ in range(4):  # al consumir profundidad el precio sube y caben menos
            qty = (money / (price * (1 + D(str(fee)) / 100))).quantize(QTY_STEP, rounding=ROUND_DOWN)
            if qty <= 0:
                raise DartanError(f"Con {money:.2f} {self._quote} no llega para comprar {symbol}")
            fill = simulate_fill(book, "buy", qty, fee, SLIPPAGE_BPS)
            if qty * fill.price + fill.fee <= money:
                return book.provider, qty, fill
            price = fill.price
        raise DartanError(f"Hay muy poca oferta de {symbol} para esa cantidad")

    async def preview(self, amount: Decimal, weights: dict[str, float]) -> dict:
        await self._check(list(weights))
        items, spent, fees, value = [], D(0), D(0), 0.0
        for s, share in shares(weights).items():
            row = {"symbol": s, "name": groups.name(s), "share": share * 100, "open": await self._market.is_open(s), "error": None}
            try:
                _, qty, f = await self._buy(s, amount * D(str(share)))
                spent, fees = spent + qty * f.price + f.fee, fees + f.fee
                value += float(qty * f.reference)
                items.append(row | {"price": float(f.price), "qty": float(qty)})
            except DartanError as exc:
                items.append(row | {"price": None, "qty": None, "error": exc.message})
        ok = all(i["open"] and not i["error"] for i in items)
        cost = float(spent) - value if ok else None
        return {"ok": ok, "items": items, "fees": float(fees), "entry_cost": cost, "past": await self.past(amount, weights)}

    async def past(self, amount: Decimal, weights: dict[str, float]) -> dict:
        """Cómo habría ido el mismo reparto con los precios guardados, sin tocarlo y sin contar comisiones."""
        rows, skipped = {}, []
        for s in weights:
            try:
                rows[s] = (await self._market.candles(s, "1d", closed_only=True)).rows
            except MarketDataUnavailable:
                rows[s] = []
            if len(rows[s]) < MIN_DAYS or (groups.group(s) != "crypto" and broken(rows[s][-365:])):
                skipped.append(s)
        if skipped:
            return {"ok": False, "skipped": skipped}
        start = int(max(max(r[0][0] for r in rows.values()), time.time() - YEAR))
        first = {s: next(r[4] for r in rs if r[0] >= start) for s, rs in rows.items()}
        units = {s: float(amount) * share / first[s] for s, share in shares(weights).items()}
        curve = combine(rows, units, start)
        if len(curve) < MIN_DAYS:
            return {"ok": False, "skipped": []}
        values = [v for _, v in curve]
        youngest = max(rows, key=lambda s: rows[s][0][0])
        return {
            "ok": True, "skipped": [], "days": round((curve[-1][0] - curve[0][0]) / 86400), "since": curve[0][0],
            "limited_by": youngest if rows[youngest][0][0] > time.time() - YEAR + 86400 else None,
            "final": values[-1], "change_pct": (values[-1] / values[0] - 1) * 100, "worst_drop_pct": worst_drop(values),
            "curve": [{"time": t, "equity": v} for t, v in curve],
        }  # fmt: skip

    async def create(self, user_id: int, key: str, name: str, amount: Decimal, weights: dict[str, float]) -> InvestPlan:
        async with self._locks[user_id], self._sessions() as db:
            mine = InvestPlan.user_id == user_id
            if same := await db.scalar(select(InvestPlan).where(mine, InvestPlan.key == key)):
                return same
            if len((await db.scalars(select(InvestPlan.id).where(mine, InvestPlan.closed_at.is_(None)))).all()) >= MAX_OPEN:
                raise Conflict(f"Puedes tener hasta {MAX_OPEN} planes a la vez. Vende alguno antes de crear otro.")
            await self._check(list(weights))
            for s in weights:
                await self._market.require_open(s)
            items = []
            for s, share in shares(weights).items():  # o se compra todo o no se compra nada
                provider, qty, f = await self._buy(s, amount * D(str(share)))
                items.append({
                    "symbol": s, "provider": provider, "weight": round(share * 100, 4), "qty": str(qty), "price": str(f.price), "fee": str(f.fee),
                })  # fmt: skip
            plan = InvestPlan(user_id=user_id, key=key, name=name, amount=amount, items=items)
            db.add(plan)
            audit(db, user_id, "plan.created", name=name, amount=str(amount), symbols=list(weights))
            await db.commit()
            return plan

    # ---- seguir ---------------------------------------------------------------
    async def _plan(self, db: AsyncSession, user_id: int, plan_id: int) -> InvestPlan:
        plan = await db.get(InvestPlan, plan_id)
        if plan is None or plan.user_id != user_id:
            raise NotFound("Ese plan no existe")
        return plan

    @staticmethod
    def _cash(plan: InvestPlan) -> Decimal:
        """Lo que sobró al redondear las cantidades."""
        return plan.amount - sum((D(i["qty"]) * D(i["price"]) + D(i["fee"]) for i in plan.items), D(0))

    async def _quotes(self, symbols: set[str]) -> dict[str, Quote]:
        """Con precio reciente no se pregunta otra vez; sin él, se enseña el último conocido y se dice."""
        old = [s for s in symbols if (q := self._market.cached_quote(s)) is None or time.time() - q.received_at > 8]
        if old:
            await self._market.refresh_quotes(old)
        return {s: q for s in symbols if (q := self._market.cached_quote(s))}

    def view(self, plan: InvestPlan, quotes: dict[str, Quote]) -> dict:
        items, total, reliable = [], self._cash(plan), True
        for i in plan.items:
            qty, paid = D(i["qty"]), D(i["qty"]) * D(i["price"]) + D(i["fee"])
            if plan.closed_at:
                price, fresh = D(i["exit_price"]), True
                value = qty * price - D(i["exit_fee"])
            else:
                q = quotes.get(i["symbol"])
                fresh = self._market.fresh(q)
                price = D(str(q.bid or q.last)) if q else D(i["price"])  # lo que darían por él ahora
                value = qty * price
            total, reliable = total + value, reliable and fresh
            items.append({
                "symbol": i["symbol"], "name": groups.name(i["symbol"]), "share": i["weight"], "qty": float(qty), "entry_price": float(i["price"]),
                "price": float(price), "paid": float(paid), "value": float(value), "pnl": float(value - paid),
                "pnl_pct": float((value / paid - 1) * 100), "fresh": fresh,
            })  # fmt: skip
        return {
            "id": plan.id, "name": plan.name, "amount": float(plan.amount), "value": float(total), "pnl": float(total - plan.amount),
            "pnl_pct": float((total / plan.amount - 1) * 100), "reliable": reliable, "items": items,
            "created_at": plan.created_at.isoformat(), "closed_at": plan.closed_at.isoformat() if plan.closed_at else None,
        }  # fmt: skip

    async def all(self, user_id: int) -> list[dict]:
        async with self._sessions() as db:
            q = select(InvestPlan).where(InvestPlan.user_id == user_id).order_by(InvestPlan.closed_at.is_not(None), InvestPlan.id.desc())
            plans = (await db.scalars(q.limit(100))).all()
        quotes = await self._quotes({i["symbol"] for p in plans if not p.closed_at for i in p.items})
        return [self.view(p, quotes) for p in plans]

    async def curve(self, user_id: int, plan_id: int) -> list[dict]:
        async with self._sessions() as db:
            plan = await self._plan(db, user_id, plan_id)
        start, end = int(plan.created_at.timestamp()), int((plan.closed_at or utcnow()).timestamp())
        tf = "15m" if end - start < 5 * 86400 else "1h" if end - start < 28 * 86400 else "1d"
        rows = {i["symbol"]: (await self._market.candles(i["symbol"], tf)).rows for i in plan.items}
        size = TF_SECONDS[tf]
        points = combine(rows, {i["symbol"]: float(i["qty"]) for i in plan.items}, start, float(self._cash(plan)))
        out = [{"time": start, "equity": float(plan.amount)}, *({"time": t + size, "equity": v} for t, v in points if t + size < end)]
        if plan.closed_at:
            return [*out, {"time": end, "equity": float(plan.proceeds)}]
        return [*out, {"time": end, "equity": self.view(plan, await self._quotes(set(rows)))["value"]}]

    async def sell(self, user_id: int, plan_id: int) -> InvestPlan:
        async with self._locks[user_id], self._sessions() as db:
            plan = await self._plan(db, user_id, plan_id)
            if plan.closed_at:
                raise Conflict("Este plan ya está vendido")
            for i in plan.items:
                await self._market.require_open(i["symbol"], i["provider"])
            total, items = self._cash(plan), []
            for i in plan.items:
                book = await self._market.order_book(i["symbol"], i["provider"])
                f = simulate_fill(book, "sell", D(i["qty"]), fee_pct(i["symbol"]), SLIPPAGE_BPS)
                total += D(i["qty"]) * f.price - f.fee
                items.append({**i, "exit_price": str(f.price), "exit_fee": str(f.fee)})
            plan.items, plan.proceeds, plan.closed_at = items, total, utcnow()
            audit(db, user_id, "plan.sold", plan_id=plan.id, proceeds=str(total))
            await db.commit()
            return plan
