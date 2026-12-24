"""Lo que ven los bots: la lectura del último cierre diario y, cada minuto, la de hoy tal como va hasta ahora.

La comparten el bot sin apalancar y el apalancado, para pedir cada precio una sola vez.
"""

import asyncio

from app.analysis.indicators import frame
from app.bot import rules
from app.bot.rules import Reading
from app.core.clock import TF_SECONDS
from app.core.errors import DartanError
from app.market.service import MarketService

DAY = TF_SECONDS["1d"]
EVERY = 60
OLD = 180  # con más edad ya no sirve para comprar
VIEWED = 90  # la pantalla abierta pide datos cada 5 segundos


class Eye:
    def __init__(self, market: MarketService, currency: str) -> None:
        self._market, self._currency = market, currency
        self._closed: dict[str, tuple[int, Reading | None]] = {}
        self._lock = asyncio.Lock()
        self._tried = self._seen_at = 0.0
        self.at = 0.0  # última mirada completa
        self.now: dict[str, Reading] = {}

    @property
    def leader(self) -> str:
        return f"{rules.LEADER}/{self._currency}"

    @property
    def today(self) -> int:
        return int(self._market._clock()) // DAY

    async def _symbols(self) -> list[str]:
        offered = await self._market.symbols()
        return [s for s in (f"{b}/{self._currency}" for b in rules.BASES) if s in offered]

    async def closed(self) -> tuple[dict[str, Reading | None], list[str]]:
        """Lecturas del último cierre. None: no hay historia suficiente. La lista son los que no han respondido bien."""
        out, failed, last = {}, [], (self.today - 1) * DAY
        for symbol in await self._symbols():
            if (known := self._closed.get(symbol)) and known[0] == last:
                out[symbol] = known[1]
                continue
            try:
                cs = await self._market.candles(symbol, "1d", closed_only=True)
            except DartanError:
                failed.append(symbol)
                continue
            rows = cs.closed(self._market._clock())
            if not cs.quality.usable or not rows or int(rows[-1][0]) != last:
                failed.append(symbol)
                continue
            out[symbol] = await asyncio.to_thread(rules.read, frame(rows))
            self._closed[symbol] = (last, out[symbol])
        return out, failed

    def watching(self) -> bool:
        return self._market._clock() - self._seen_at < VIEWED

    async def refresh(self) -> None:
        """Vuelve a mirar si ha pasado un minuto. Si falla un activo, conserva los demás."""
        clock = self._market._clock()
        if clock - self._tried < EVERY or clock % DAY < 5:
            return
        self._tried = clock
        async with self._lock:
            base, _ = await self.closed()
            found = {}
            for symbol, r in base.items():
                if r is None:
                    continue
                try:
                    cs = await self._market.candles(symbol, "1d")
                except DartanError:
                    continue
                if not cs.quality.usable or int(cs.rows[-1][0]) != self.today * DAY:
                    continue
                found[symbol] = await asyncio.to_thread(rules.read_now, frame(cs.rows), r)
            if self.leader in found:
                self.now, self.at = found, self._market._clock()

    def current(self) -> dict[str, Reading]:
        """Lecturas de ahora mismo, o nada si se han quedado viejas o son de otro día."""
        clock = self._market._clock()
        return self.now if clock - self.at < OLD and int(self.at) // DAY == self.today else {}

    def view(self, both: bool) -> dict:
        self._seen_at = self._market._clock()
        now = self.current()
        top = now.get(self.leader)
        coins = [(s, r, r.side(both)) for s, r in now.items()]
        return {
            "at": int(self.at) if now else None, "every": EVERY, "leader_needed": rules.LEADER_MIN,
            "leader": {"up": top.count(1), "down": top.count(-1)} if top else None,
            "coins": [
                {"symbol": s, "side": side, "score": r.count(side), "price": r.close, "checks": explained(r, side)}
                for s, r, side in sorted(coins, key=lambda i: strength(i[1], i[2]))
            ],
        }  # fmt: skip


def strength(r: Reading, side: int) -> tuple[float, float]:
    """Para ordenar de más fuerte a menos."""
    return -r.count(side), -side * r.momentum


def explained(r: Reading | None, side: int) -> list[dict]:
    if r is None:
        return []
    names, checks = (rules.CHECKS, r.checks) if side > 0 else (rules.FALLS, r.falls)
    return [{"key": k, "ok": ok, "text": names[k][1 if ok else 2]} for k, ok in checks.items()]
