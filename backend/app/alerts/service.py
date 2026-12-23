"""Reglas de alerta, sucesos y envío a Telegram."""

import asyncio
from dataclasses import dataclass
from datetime import timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analysis.trend import MarketState, _n, price_text
from app.core.clock import utcnow
from app.core.config import Settings
from app.core.events import EventBus
from app.core.logging import get_logger
from app.db.models import AlertEvent, AlertRule, WatchlistItem

log = get_logger("alerts")


@dataclass(frozen=True)
class Kind:
    label: str
    scope: str  # price | candle | system
    threshold: bool = False
    events: tuple[str, ...] = ()


KINDS = {
    "price_above": Kind("Precio por encima de", "price", True),
    "price_below": Kind("Precio por debajo de", "price", True),
    "rsi_above": Kind("RSI por encima de", "candle", True),
    "rsi_below": Kind("RSI por debajo de", "candle", True),
    "ema_cross": Kind(
        "Cruce de medias", "candle", events=("ema_cross_up", "ema_cross_down", "golden_cross_up", "golden_cross_down")
    ),
    "macd_cross": Kind("Cruce de MACD", "candle", events=("macd_cross_up", "macd_cross_down")),
    "breakout_up": Kind("Ruptura de resistencia", "candle", events=("breakout_up",)),
    "breakout_down": Kind("Ruptura de soporte", "candle", events=("breakout_down",)),
    "volume_anomaly": Kind("Volumen anómalo", "candle", events=("volume_anomaly",)),
    "trend_change": Kind("Cambio de tendencia", "candle", events=("trend_change",)),
    "signal": Kind("Señal de trading", "candle"),
    "stop_loss": Kind("Stop-loss ejecutado", "system"),
    "take_profit": Kind("Take-profit ejecutado", "system"),
    "loss_limit": Kind("Límite de pérdidas alcanzado", "system"),
    "news": Kind("Noticia que puede mover el mercado", "system"),
    "disconnect": Kind("Desconexión de datos", "system"),
}
DEFAULT_RULES = ("signal", "stop_loss", "take_profit", "loss_limit", "disconnect")


class TelegramNotifier:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._token = settings.telegram_bot_token.get_secret_value()
        self._chat = settings.telegram_chat_id
        self.configured = settings.telegram_configured
        self._transport = transport

    async def send(self, text: str) -> str:
        """Devuelve sent, failed o not_configured. Nunca propaga la URL, que contiene el token."""
        if not self.configured:
            return "not_configured"
        try:
            async with httpx.AsyncClient(timeout=10, transport=self._transport, trust_env=True) as client:
                r = await client.post(
                    f"https://api.telegram.org/bot{self._token}/sendMessage", json={"chat_id": self._chat, "text": text}
                )
            if r.status_code == 200 and r.json().get("ok"):
                return "sent"
            log.warning("telegram_rejected", status=r.status_code)
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("telegram_failed", error=type(exc).__name__)
        return "failed"


class AlertService:
    def __init__(self, sessions: async_sessionmaker[AsyncSession], bus: EventBus, telegram: TelegramNotifier) -> None:
        self._sessions, self._bus, self.telegram = sessions, bus, telegram
        self._tasks: set[asyncio.Task] = set()

    async def _emit(
        self,
        db: AsyncSession,
        rule: AlertRule,
        message: str,
        *,
        symbol: str | None = None,
        severity: str = "info",
        dedupe: str | None = None,
    ) -> bool:
        now = utcnow()
        if (
            KINDS[rule.kind].threshold
            and rule.last_fired_at
            and now - rule.last_fired_at < timedelta(minutes=rule.cooldown_minutes)
        ):
            return False
        if dedupe and await db.scalar(
            select(AlertEvent.id).where(AlertEvent.rule_id == rule.id, AlertEvent.dedupe_key == dedupe)
        ):
            return False
        event = AlertEvent(
            user_id=rule.user_id,
            rule_id=rule.id,
            kind=rule.kind,
            severity=severity,
            symbol=symbol,
            message=message,
            dedupe_key=dedupe,
            telegram_status="pending" if rule.telegram else None,
            created_at=now,
        )
        rule.last_fired_at = now
        db.add(event)
        await db.commit()
        self._bus.publish("alert", {"user_id": rule.user_id, **event_dict(event)})
        if rule.telegram:
            task = asyncio.create_task(self._deliver(event.id, f"DARTAN TRADE\n{message}"))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
        return True

    async def _deliver(self, event_id: int, text: str) -> None:
        status = await self.telegram.send(text)
        async with self._sessions() as db:
            if event := await db.get(AlertEvent, event_id):
                event.telegram_status = status
                await db.commit()

    async def drain(self) -> None:
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)

    async def _threshold(self, db: AsyncSession, rule: AlertRule, met: bool, message: str, symbol: str) -> None:
        """Avisa una vez por cruce y se rearma cuando la condición deja de cumplirse."""
        if met and not rule.triggered:
            if await self._emit(db, rule, message, symbol=symbol):
                rule.triggered = True
        elif not met and rule.triggered:
            rule.triggered = False
        await db.commit()

    async def on_prices(self, prices: dict[str, float]) -> None:
        if not prices:
            return
        async with self._sessions() as db:
            rules = (
                await db.scalars(
                    select(AlertRule).where(
                        AlertRule.enabled,
                        AlertRule.kind.in_(("price_above", "price_below")),
                        AlertRule.symbol.in_(list(prices)),
                    )
                )
            ).all()
            for r in rules:
                price = prices[r.symbol]
                above = r.kind == "price_above"
                met = price >= r.threshold if above else price <= r.threshold
                await self._threshold(
                    db,
                    r,
                    met,
                    f"{r.symbol} en {price_text(price)}: {'supera' if above else 'cae por debajo de'} "
                    f"{price_text(r.threshold)}",
                    r.symbol,
                )

    async def on_candle(self, symbol: str, tf: str, s: MarketState, signal: dict | None, simulated: bool) -> None:
        tag = "[SIMULADO] " if simulated else ""
        async with self._sessions() as db:
            watching = set(
                (await db.scalars(select(WatchlistItem.user_id).where(WatchlistItem.symbol == symbol))).all()
            )
            rules = (
                await db.scalars(
                    select(AlertRule).where(
                        AlertRule.enabled, AlertRule.kind.in_([k for k, v in KINDS.items() if v.scope == "candle"])
                    )
                )
            ).all()
            for r in rules:
                if (r.symbol and r.symbol != symbol) or (r.timeframe and r.timeframe != tf):
                    continue
                if not r.symbol and r.user_id not in watching:
                    continue
                key = f"{symbol}:{tf}:{s.candle_time}"
                if r.kind in ("rsi_above", "rsi_below"):
                    value, above = s.indicators["rsi"], r.kind == "rsi_above"
                    met = value >= r.threshold if above else value <= r.threshold
                    await self._threshold(
                        db,
                        r,
                        met,
                        f"{tag}{symbol} {tf}: RSI en {_n(value, 1)}, "
                        f"{'por encima' if above else 'por debajo'} de {_n(r.threshold, 0)}",
                        symbol,
                    )
                elif r.kind == "signal":
                    if signal:
                        await self._emit(
                            db,
                            r,
                            f"{tag}{symbol} {tf}: {signal['summary']} Confluencia {signal['score']} de 100.",
                            symbol=symbol,
                            dedupe=key,
                        )
                else:
                    hits = [c for c in s.conditions if c.code in KINDS[r.kind].events]
                    if hits:
                        await self._emit(
                            db, r, f"{tag}{symbol} {tf}: {hits[0].label}. {hits[0].detail}.", symbol=symbol, dedupe=key
                        )

    async def system(
        self,
        kind: str,
        message: str,
        *,
        user_id: int | None = None,
        symbol: str | None = None,
        severity: str = "warning",
        dedupe: str | None = None,
    ) -> None:
        async with self._sessions() as db:
            q = select(AlertRule).where(AlertRule.enabled, AlertRule.kind == kind)
            if user_id is not None:
                q = q.where(AlertRule.user_id == user_id)
            for r in (await db.scalars(q)).all():
                if not r.symbol or r.symbol == symbol:
                    await self._emit(db, r, message, symbol=symbol, severity=severity, dedupe=dedupe)


def event_dict(e: AlertEvent) -> dict:
    return {
        "id": e.id,
        "kind": e.kind,
        "label": KINDS[e.kind].label if e.kind in KINDS else e.kind,
        "severity": e.severity,
        "symbol": e.symbol,
        "message": e.message,
        "telegram_status": e.telegram_status,
        "read": e.read,
        "created_at": e.created_at.isoformat(),
    }
