"""Vigila subidas y bajadas fuertes al cerrar cada hora y las explica con lo que se sabe. No compra ni vende nada."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.alerts.service import AlertService
from app.analysis.indicators import frame
from app.analysis.trend import _n, price_text
from app.bot.rules import BASES
from app.core.errors import DartanError
from app.core.logging import get_logger
from app.db.models import NewsItem
from app.market.groups import group
from app.market.service import MarketService
from app.moves import rules
from app.news.sources import BY_KEY
from app.providers.base import Row

log = get_logger("moves")
KEY, HOUR = "strong_move", 3600
LEADER = "BTC"
RECENT = 48  # horas que un movimiento sigue en la pantalla
MANY = 4  # a partir de aquí se cuenta como un movimiento de todo el mercado
QUIET = 12  # horas entre avisos del mismo sentido, salvo los muy fuertes
MARGIN = 5  # segundos para que el exchange publique la vela
RETRY = 60
NEWS_BEFORE, NEWS_AFTER = 24 * HOUR, 2 * HOUR
EVIDENCE = json.loads((Path(__file__).parent / "evidence.json").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Move:
    symbol: str
    time: int  # cierre de la hora en la que se detecta
    change: float  # en 24 horas, como fracción
    times: float  # veces lo normal
    usual: float
    volume: float | None  # veces el volumen normal
    before: float
    price: float

    @property
    def up(self) -> bool:
        return self.change > 0

    @property
    def huge(self) -> bool:
        return self.times >= rules.HUGE

    @property
    def group(self) -> str:
        """Casos parecidos del estudio con los que se compara."""
        return f"{'up' if self.up else 'down'}_{'huge' if self.huge else 'strong'}"


@dataclass(frozen=True)
class Reading:
    """Estado de un activo tras la última hora cerrada."""

    symbol: str
    seen: int
    change: float
    times: float
    usual: float
    moves: tuple[Move, ...]


def read(symbol: str, rows: list[Row]) -> Reading | None:
    """Lectura a partir de velas de 1 hora cerradas, o None si no hay historia para saber qué es normal."""
    if not rows:
        return None
    df = rules.hours(frame(rows))
    if len(df) < rules.NEED:
        return None
    t = rules.table(df)
    last = t.iloc[-1]
    if np.isnan(last["times"]):
        return None
    found = np.flatnonzero(rules.starts(t))
    moves = tuple(
        Move(
            symbol, int(r["time"]) + HOUR, float(r["change"]), float(r["times"]), float(r["usual"]),
            None if np.isnan(r["volume"]) else float(r["volume"]), float(t["close"].iloc[i - rules.SPAN]), float(r["close"]),
        )
        for i in found if len(t) - i <= RECENT for r in [t.iloc[i]]
    )  # fmt: skip
    return Reading(symbol, int(last["time"]) + HOUR, float(last["change"]), float(last["times"]), float(last["usual"]), moves)


def _pct(x: float, d: int = 1) -> str:
    return f"{_n(abs(x) * 100, d)} %"


def headline(m: Move) -> str:
    verb = "sube" if m.up else "baja"
    return f"{m.symbol} {verb} un {_pct(m.change)} en 24 horas, {_n(m.times, 0)} veces lo normal en ella."


def after_text(group: str) -> str:
    """Qué pasó después de casos parecidos, en una frase con números."""
    day, usual = EVIDENCE["after"][group][0], EVIDENCE["after"]["usual"][0]
    return (
        f"En casos parecidos, un día después el precio estaba más alto en {_n(day['up'], 0)} de cada 100. "
        f"En un momento cualquiera, en {_n(usual['up'], 0)} de cada 100."
    )


def alert_text(moves: list[Move], tag: str = "") -> str:
    """Un solo aviso con todo lo que se mueve en el mismo sentido en la misma hora."""
    first, *rest = sorted(moves, key=lambda m: -m.times)
    if not rest:
        return f"{tag}{headline(first)}\nHa pasado de {price_text(first.before)} a {price_text(first.price)}. {after_text(first.group)}"
    sign = "+" if first.up else "−"
    names = ", ".join(f"{m.symbol} ({sign}{_pct(m.change)})" for m in (first, *rest[:3]))
    more = f" y {len(rest) - 3} más" if len(rest) > 3 else ""
    whole = " Cuando se mueven tantas juntas suele ser todo el mercado, no algo de una sola." if len(moves) >= MANY else ""
    return f"{tag}{'Subida' if first.up else 'Bajada'} fuerte en {len(moves)} criptomonedas a la vez.\n{names}{more}.{whole} {after_text(first.group)}"


class MoveService:
    def __init__(
        self, sessions: async_sessionmaker[AsyncSession], market: MarketService, alerts: AlertService, currency: str,
        watched: Callable[[], Awaitable[list[str]]],
    ) -> None:  # fmt: skip
        self._sessions, self._market, self._alerts = sessions, market, alerts
        self._currency, self._watched = currency, watched
        self._readings: dict[str, Reading] = {}
        self._short: set[str] = set()  # sin historia suficiente
        self._done: dict[str, int] = {}  # última hora revisada de cada activo
        self._retry: dict[str, float] = {}
        self._told: dict[bool, int] = {}  # último aviso de subida y de bajada
        self.checked_at: float | None = None

    async def _symbols(self) -> list[str]:
        """Lo que la persona sigue y las criptomonedas del bot."""
        offered = await self._market.symbols()
        # Lo medido sobre qué pasa después son datos de criptomonedas: no vale para acciones ni divisas.
        watched = [s for s in await self._watched() if group(s) == "crypto"]
        return [s for s in dict.fromkeys([*watched, *(f"{b}/{self._currency}" for b in BASES)]) if s in offered]

    async def step(self) -> None:
        now = self._market._clock()
        last = int(now) // HOUR * HOUR
        if now - last < MARGIN:
            return
        symbols = await self._symbols()
        due = [s for s in symbols if self._done.get(s) != last and self._retry.get(s, 0) <= now]
        if not due:
            return
        fresh: list[Move] = []
        for s in due:
            r = await self._read(s, last)
            if r:
                fresh += [m for m in r.moves if m.time == last]
        self._readings = {s: r for s, r in self._readings.items() if s in symbols}
        self.checked_at = self._market._clock()
        await self._tell(fresh, last)

    async def _read(self, symbol: str, last: int) -> Reading | None:
        try:
            cs = await self._market.candles(symbol, "1h", closed_only=True)
        except DartanError as exc:
            log.warning("move_scan_failed", symbol=symbol, error=exc.message)
            self._retry[symbol] = self._market._clock() + RETRY
            return None
        rows = cs.closed(self._market._clock())
        if not cs.quality.usable or not rows or int(rows[-1][0]) + HOUR != last:
            self._retry[symbol] = self._market._clock() + RETRY  # aún no ha llegado la última hora
            return None
        r = await asyncio.to_thread(read, symbol, rows)
        self._done[symbol] = last
        if r is None:
            self._short.add(symbol)
            self._readings.pop(symbol, None)
            return None
        self._short.discard(symbol)
        self._readings[symbol] = r
        return r

    async def _tell(self, fresh: list[Move], last: int) -> None:
        """Avisa de lo que acaba de pasar. Lo ocurrido con el PC apagado se ve en la pantalla.

        Las criptomonedas suelen moverse juntas: tras un aviso, otros del mismo sentido esperan unas horas salvo que sean muy fuertes.
        """
        tag = "[SIMULADO] " if self._market.simulated else ""
        for up in (True, False):
            group = [m for m in fresh if m.up == up]
            if not group or (last - self._told.get(up, 0) < QUIET * HOUR and not any(m.huge for m in group)):
                continue
            self._told[up] = last
            symbol = group[0].symbol if len(group) == 1 else None
            await self._alerts.system(KEY, alert_text(group, tag)[:500], symbol=symbol, dedupe=f"move:{'up' if up else 'down'}:{last}")

    # ---- pantalla ---------------------------------------------------------------------
    async def view(self) -> dict:
        now = self._market._clock()
        readings = list(self._readings.values())
        moves = sorted((m for r in readings for m in r.moves if now - m.time < RECENT * HOUR), key=lambda m: (-m.time, -m.times))
        latest: dict[tuple[str, bool], Move] = {}
        for m in moves:
            latest.setdefault((m.symbol, m.up), m)
        news = await self._news(list(latest.values()))
        return {
            "checked_at": self.checked_at, "watched": len(readings) + len(self._short), "without_history": sorted(self._short),
            "simulated": self._market.simulated, "recent_hours": RECENT,
            "limits": {"strong": rules.STRONG, "huge": rules.HUGE, "min_pct": rules.MIN_PCT, "busy": rules.BUSY},
            "moves": [self._dict(m, readings, news) for m in latest.values()],
            "now": [
                {"symbol": r.symbol, "change_pct": r.change * 100, "times": r.times, "usual_pct": r.usual * 100, "seen": r.seen}
                for r in sorted(readings, key=lambda r: -r.times)
            ],
            "evidence": EVIDENCE,
        }  # fmt: skip

    def _dict(self, m: Move, readings: list[Reading], news: dict[str, list[dict]]) -> dict:
        q = self._market.cached_quote(m.symbol)
        price = q.mark if q and self._market.fresh(q) else None
        return {
            "symbol": m.symbol, "time": m.time, "side": "up" if m.up else "down", "huge": m.huge, "group": m.group, "headline": headline(m),
            "change_pct": m.change * 100, "times": m.times, "usual_pct": m.usual * 100, "before": m.before, "price": m.price, "now": price,
            "since_pct": (price / m.price - 1) * 100 if price else None, "facts": self._facts(m, readings), "news": news.get(m.symbol, []),
        }  # fmt: skip

    @staticmethod
    def _facts(m: Move, readings: list[Reading]) -> list[str]:
        """Lo que se ve, sin decir por qué ha pasado: la causa no se puede saber con estos datos."""
        out = [f"El precio ha pasado de {price_text(m.before)} a {price_text(m.price)} en 24 horas. Lo normal en ella es moverse un {_pct(m.usual)}."]
        if m.volume is not None:
            if m.volume >= rules.BUSY:
                out.append(f"Se ha comprado y vendido {_n(m.volume, 1)} veces lo habitual en 24 horas: hay mucho más dinero en juego que un día normal.")
            else:
                out.append("Se ha comprado y vendido una cantidad parecida a la habitual: el precio se ha movido sin mucho más dinero en juego.")
        near = [o for r in readings if r.symbol != m.symbol for o in r.moves if o.up == m.up and abs(o.time - m.time) <= 6 * HOUR]
        others = len({o.symbol for o in near})
        word = "subido" if m.up else "bajado"
        if others >= MANY - 1:
            out.append(f"Otras {others} criptomonedas de las que vigila la aplicación han {word} con fuerza a la vez. Parece cosa de todo el mercado.")
        elif others == 0 and len(readings) > MANY:
            out.append(f"Ninguna otra de las que vigila la aplicación ha {word} con tanta fuerza a la vez. Parece algo propio de esta.")
        return out

    async def _news(self, moves: list[Move]) -> dict[str, list[dict]]:
        """Titulares sobre el activo desde 24 horas antes del aviso. Coincidir en el tiempo no prueba que sean la causa."""
        if not moves:
            return {}
        start = datetime.fromtimestamp(min(m.time for m in moves) - NEWS_BEFORE, UTC)
        async with self._sessions() as db:
            q = select(NewsItem).where(NewsItem.published_at >= start, NewsItem.story_id.is_(None)).order_by(NewsItem.published_at.desc())
            rows = (await db.scalars(q)).all()
        out: dict[str, list[dict]] = {}
        for m in moves:
            base = m.symbol.split("/")[0]
            near = [n for n in rows if base in n.assets and m.time - NEWS_BEFORE <= n.published_at.timestamp() <= m.time + NEWS_AFTER]
            near.sort(key=lambda n: n.event is None)  # primero las que hablan de un suceso
            out[m.symbol] = [
                {"title": n.title, "url": n.url, "source": BY_KEY[n.source].name if n.source in BY_KEY else n.source, "published_at": n.published_at.isoformat()}
                for n in near[:3]
            ]  # fmt: skip
        return out
