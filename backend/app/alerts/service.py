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
from app.core.errors import MarketDataUnavailable
from app.core.events import EventBus
from app.core.logging import get_logger
from app.db.models import AlertEvent, AlertRule, WatchlistItem
from app.signals import plain

log = get_logger("alerts")


@dataclass(frozen=True)
class Kind:
    label: str
    scope: str  # price | candle | system
    help: str  # qué vigila, para quien crea la alerta
    note: str = ""  # cierra cada aviso: qué no se puede deducir de él
    threshold: bool = False
    events: tuple[str, ...] = ()


_UNSURE = "Es solo un dato: no indica si el movimiento va a continuar."
_PRICE = "Es la cifra que elegiste. No indica si el precio va a seguir en esa dirección."
_SIMULATED = "Es una operación de la cuenta simulada, sin dinero real."

KINDS = {
    "price_above": Kind("El precio sube por encima de", "price", "Avisa cuando el precio supera la cifra que escribas.", _PRICE, True),
    "price_below": Kind("El precio baja por debajo de", "price", "Avisa cuando el precio cae por debajo de la cifra que escribas.", _PRICE, True),
    "rsi_above": Kind(
        "Subida rápida: RSI por encima de", "candle",
        "El RSI va de 0 a 100 y mide lo rápido que sube o baja el precio. A partir de 70 se considera que ha subido muy deprisa.",
        _UNSURE, True,
    ),
    "rsi_below": Kind(
        "Bajada rápida: RSI por debajo de", "candle",
        "El RSI va de 0 a 100 y mide lo rápido que sube o baja el precio. Por debajo de 30 se considera que ha caído muy deprisa.",
        _UNSURE, True,
    ),
    "ema_cross": Kind(
        "Cambio de ritmo (cruce de medias)", "candle",
        "Avisa cuando el precio medio reciente cruza al de un periodo más largo.", _UNSURE,
        events=("ema_cross_up", "ema_cross_down", "golden_cross_up", "golden_cross_down"),
    ),
    "macd_cross": Kind(
        "Cambio de impulso (cruce de MACD)", "candle", "Avisa cuando el impulso del precio gira hacia arriba o hacia abajo.", _UNSURE,
        events=("macd_cross_up", "macd_cross_down"),
    ),
    "breakout_up": Kind(
        "Supera un nivel que lo frenaba (ruptura de resistencia)", "candle",
        "Avisa cuando el precio pasa por encima de un nivel en el que antes se frenaba.", _UNSURE, events=("breakout_up",),
    ),
    "breakout_down": Kind(
        "Pierde un nivel que lo sostenía (ruptura de soporte)", "candle",
        "Avisa cuando el precio cae por debajo de un nivel que antes lo sostenía.", _UNSURE, events=("breakout_down",),
    ),
    "volume_anomaly": Kind(
        "Se negocia mucho más de lo normal (volumen anómalo)", "candle",
        "Avisa cuando se compra y se vende mucho más de lo habitual.", _UNSURE, events=("volume_anomaly",),
    ),
    "trend_change": Kind(
        "El precio cambia de rumbo (cambio de tendencia)", "candle",
        "Avisa cuando el precio pasa a subir, a bajar o a no tener un rumbo claro.", _UNSURE, events=("trend_change",),
    ),
    "signal": Kind(
        "Varias pistas coinciden (señal)", "candle",
        "Avisa cuando el precio hace un cambio reciente y al menos tres de las cinco pistas que mira la aplicación apuntan al mismo lado.", plain.SIGNAL_NOTE,
    ),
    "strong_move": Kind(
        "Subida o bajada fuerte", "system",
        "Avisa cuando una criptomoneda se mueve en 24 horas al menos el triple de lo normal en ella. Vigila cada hora tu lista y las 12 del bot. Si se mueven varias a la vez, llega un solo aviso.",
        "Cuenta algo que ya ha pasado. No es una oportunidad segura ni un consejo de compra.",
    ),
    "stop_loss": Kind(
        "Venta por límite de pérdida (stop-loss)", "system",
        "Avisa cuando una operación simulada se cierra sola al llegar a su límite de pérdida.", _SIMULATED,
    ),
    "take_profit": Kind(
        "Venta al llegar al objetivo (take-profit)", "system",
        "Avisa cuando una operación simulada se cierra sola al llegar a su precio objetivo.", _SIMULATED,
    ),
    "loss_limit": Kind(
        "Límite de pérdidas de la cuenta", "system",
        "Avisa cuando la cuenta simulada pierde más de lo permitido y se bloquean las compras.", "Afecta a la cuenta simulada, sin dinero real.",
    ),
    "bot": Kind("El bot compra, vende o se para", "system", "Avisa de cada operación del bot automático y de cuándo deja de comprar.", _SIMULATED),
    "news": Kind(
        "Noticia que puede mover el mercado", "system",
        "Avisa de noticias sobre sucesos que suelen mover los precios.", "Puede mover el precio, pero no se sabe hacia dónde ni cuánto.",
    ),
    "disconnect": Kind("Fallo en los datos de mercado", "system", "Avisa cuando dejan de llegar precios y cuando vuelven."),
}  # fmt: skip
DEFAULT_RULES = ("signal", "strong_move", "stop_loss", "take_profit", "loss_limit", "disconnect")


class TelegramNotifier:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._from_env = (settings.telegram_bot_token.get_secret_value(), settings.telegram_chat_id)
        self._token, self._chat = self._from_env
        self._transport = transport

    @property
    def configured(self) -> bool:
        return bool(self._token and self._chat)

    def use(self, token: str, chat_id: str) -> None:
        self._token, self._chat = token, chat_id

    def forget(self) -> None:
        """Vuelve a lo que diga el archivo .env, si dice algo."""
        self._token, self._chat = self._from_env

    async def call(self, token: str, method: str, **params) -> dict | list | None:
        """Resultado de un método de la API, o None si Telegram no lo acepta. El error nunca lleva la URL."""
        try:
            async with httpx.AsyncClient(timeout=10, transport=self._transport, trust_env=True) as client:
                r = await client.post(f"https://api.telegram.org/bot{token}/{method}", json=params)
            data = r.json()
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("telegram_failed", method=method, error=type(exc).__name__)
            raise MarketDataUnavailable("No se puede conectar con Telegram. Comprueba tu conexión a Internet.") from None
        if r.status_code == 200 and data.get("ok"):
            return data.get("result", True)
        log.warning("telegram_rejected", method=method, status=r.status_code)
        return None

    async def send(self, text: str) -> str:
        """Devuelve sent, failed o not_configured. Nunca propaga la URL, que contiene el token."""
        if not self.configured:
            return "not_configured"
        try:
            return "failed" if await self.call(self._token, "sendMessage", chat_id=self._chat, text=text) is None else "sent"
        except MarketDataUnavailable:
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
            task = asyncio.create_task(self._deliver(event.id, telegram_text(rule.kind, message)))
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
                    f"{r.symbol} está en {price_text(price)}: ha {'subido por encima' if above else 'bajado por debajo'} "
                    f"de {price_text(r.threshold)}.",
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
                        f"{tag}{symbol}, {plain.chart(tf)}: el RSI está en {_n(value, 1)}, "
                        f"{'por encima' if above else 'por debajo'} de {_n(r.threshold, 0)}.\n"
                        "El RSI va de 0 a 100 y mide lo rápido que sube o baja el precio.",
                        symbol,
                    )
                elif r.kind == "signal":
                    if signal:
                        await self._emit(
                            db,
                            r,
                            plain.signal_message(
                                symbol, tf, signal["side"], signal["trigger"], signal["agree"], signal["score"], tag
                            ),
                            symbol=symbol,
                            dedupe=key,
                        )
                else:
                    hits = [c for c in s.conditions if c.code in KINDS[r.kind].events]
                    if hits:
                        text = plain.EVENT_TEXT[hits[0].code]
                        await self._emit(
                            db,
                            r,
                            f"{tag}{symbol}, {plain.chart(tf)}: {text[0].lower()}{text[1:]}\n"
                            f"Dato técnico: {hits[0].label.lower()}. {hits[0].detail}.",
                            symbol=symbol,
                            dedupe=key,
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


def full_text(kind: str, message: str) -> str:
    """Aviso completo: titular en la primera línea, explicación y, al final, lo que no significa."""
    note = KINDS[kind].note if kind in KINDS else ""
    return "\n".join(filter(None, (plain.modern(message), note)))


def telegram_text(kind: str, message: str) -> str:
    return "DARTAN TRADE\n" + full_text(kind, message).replace("\n", "\n\n")


def event_dict(e: AlertEvent) -> dict:
    headline, _, detail = full_text(e.kind, e.message).partition("\n")
    return {
        "id": e.id,
        "kind": e.kind,
        "label": KINDS[e.kind].label if e.kind in KINDS else e.kind,
        "severity": e.severity,
        "symbol": e.symbol,
        "message": headline,
        "detail": detail,
        "telegram_status": e.telegram_status,
        "read": e.read,
        "created_at": e.created_at.isoformat(),
    }
