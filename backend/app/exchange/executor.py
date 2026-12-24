"""Envío de órdenes con tres garantías: ninguna sin permiso, ninguna sin límite de pérdida y ninguna repetida."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from app.core.clock import utcnow
from app.exchange.kraken import FORBIDDEN, NEEDED, KrakenPrivate, Rejected, Uncertain
from app.risk.engine import Check

DEADLINE = 5  # segundos: Kraken descarta la orden que le llegue más tarde
MARGIN = 2  # de más, por si los relojes no coinciden


@dataclass(frozen=True)
class Intent:
    client_id: str  # UUID: identifica la orden aquí y en Kraken
    pair: str  # nombre de Kraken, p. ej. XBTUSD
    qty: Decimal
    limit: Decimal  # precio máximo de compra
    stop: Decimal
    state: str = "pending"  # pending, sent, rejected, not_sent o unknown
    txid: str | None = None
    reason: str | None = None
    deadline: datetime | None = None


class Journal(Protocol):
    """Registro duradero de órdenes. Se escribe antes de enviar, para no olvidar una orden si el programa se cierra."""

    async def save(self, intent: Intent) -> None: ...
    async def get(self, client_id: str) -> Intent | None: ...
    async def unsettled(self) -> list[Intent]: ...


@dataclass(frozen=True)
class Authorization:
    """Lo que la persona ha aceptado de forma expresa."""

    enabled: bool
    max_order: Decimal  # importe máximo de una orden, en la divisa de la cuenta
    currency: str = "ZUSD"  # nombre de la divisa en los saldos de Kraken


async def preflight(broker: KrakenPrivate, auth: Authorization, need: Decimal) -> list[str]:
    """Motivos para no operar. Lista vacía: todo en orden."""
    if not auth.enabled:
        return ["La ejecución real no está autorizada"]
    try:
        permissions, balances = await broker.permissions(), await broker.balances()
    except Rejected as exc:
        return [f"Kraken no acepta la clave: {exc}"]
    except Uncertain as exc:
        return [f"Sin conexión con Kraken: {exc}"]
    out = []
    if bad := permissions & FORBIDDEN:
        out.append(f"La clave permite retirar fondos ({', '.join(sorted(bad))}). Crea otra sin ese permiso")
    if missing := NEEDED - permissions:
        out.append(f"A la clave le faltan permisos: {', '.join(sorted(missing))}")
    if Decimal(balances.get(auth.currency, "0")) < need:
        out.append("No hay saldo suficiente")
    return out


class Executor:
    def __init__(self, broker: KrakenPrivate, journal: Journal, auth: Authorization, now: Callable[[], datetime] = utcnow) -> None:
        self._broker, self._journal, self._auth, self._now = broker, journal, auth, now
        self._lock = asyncio.Lock()

    async def buy(self, intent: Intent, checks: list[Check], fee_pct: float) -> Intent:
        """`checks` es el resultado del motor de riesgo. Repetir la llamada con el mismo identificador no repite la compra."""
        async with self._lock:
            if known := await self._journal.get(intent.client_id):
                return known
            if reasons := await self._reasons(intent, checks, fee_pct):
                refused = replace(intent, state="rejected", reason=". ".join(reasons))
                await self._journal.save(refused)
                return refused
            pending = replace(intent, state="pending", deadline=self._now() + timedelta(seconds=DEADLINE))
            await self._journal.save(pending)
            try:
                txid = await self._broker.add_order(
                    pair=intent.pair, type="buy", ordertype="limit", timeinforce="IOC", volume=str(intent.qty),
                    price=str(intent.limit), cl_ord_id=intent.client_id,
                    # Kraken crea el límite de pérdida al ejecutarse la compra, aunque este programa se cierre.
                    **{"close[ordertype]": "stop-loss", "close[price]": str(intent.stop)},
                    deadline=pending.deadline.strftime("%Y-%m-%dT%H:%M:%SZ"),
                )  # fmt: skip
                done = replace(pending, state="sent", txid=txid)
            except Rejected as exc:
                done = replace(pending, state="rejected", reason=str(exc))
            except Uncertain as exc:
                done = replace(pending, state="unknown", reason=str(exc))
            await self._journal.save(done)
            return done

    async def _reasons(self, i: Intent, checks: list[Check], fee_pct: float) -> list[str]:
        try:
            UUID(i.client_id)
        except ValueError:
            return ["El identificador de la orden no es válido"]
        out = [f"{c.label}: {c.detail}" for c in checks if not c.ok]
        if not checks:
            out.append("Falta la comprobación de riesgo")
        if not (i.qty > 0 and 0 < i.stop < i.limit):
            out.append("La orden necesita cantidad y un límite de pérdida por debajo del precio")
        cost = i.qty * i.limit * (1 + Decimal(str(fee_pct)) / 100)
        if cost > self._auth.max_order:
            out.append(f"Supera el máximo autorizado por orden ({self._auth.max_order})")
        if await self._journal.unsettled():
            out.append("Hay una orden anterior sin confirmar")
        return out or await preflight(self._broker, self._auth, cost)

    async def reconcile(self) -> list[Intent]:
        """Pregunta a Kraken por cada orden dudosa. Nunca la vuelve a enviar."""
        settled = []
        async with self._lock:
            for i in await self._journal.unsettled():
                if i.deadline and self._now() < i.deadline + timedelta(seconds=MARGIN):
                    continue  # todavía podría llegar a Kraken
                try:
                    found = await self._broker.find_order(i.client_id)
                except (Rejected, Uncertain):
                    continue
                done = replace(i, state="sent", txid=found[0], reason=None) if found else replace(i, state="not_sent")
                await self._journal.save(done)
                settled.append(done)
        return settled
