"""Cliente de la API privada de Kraken.

Mientras la ejecución real no se autorice, `KrakenPrivate` se niega a hablar con kraken.com: solo sirve contra un
servidor de pruebas. Tampoco tiene ninguna función para retirar o mover fondos.
"""

import base64
import hashlib
import hmac
import time
from urllib.parse import urlencode, urlsplit

import aiohttp

from app.core.errors import DartanError

# Con cualquiera de estos permisos, quien robe la clave podría llevarse el dinero.
FORBIDDEN = {"withdraw-funds", "add-withdraw-address", "update-withdraw-address"}
NEEDED = {"query-funds", "query-open-trades", "query-closed-trades", "modify-trades"}
# Errores que Kraken puede dar después de haber aceptado la orden: no prueban que no exista.
UNCERTAIN = ("EService:", "EGeneral:Internal error")


class LiveDisabled(DartanError):
    status, code = 403, "live_disabled"


class Rejected(Exception):
    """Kraken ha contestado que no: seguro que la orden no existe."""


class Uncertain(Exception):
    """No se sabe si la petición llegó a hacerse. Hay que preguntar antes de repetirla."""


def sign(path: str, body: str, nonce: str, secret: str) -> str:
    digest = hashlib.sha256((nonce + body).encode()).digest()
    return base64.b64encode(hmac.new(base64.b64decode(secret), path.encode() + digest, hashlib.sha512).digest()).decode()


class KrakenPrivate:
    def __init__(self, url: str, key: str, secret: str, timeout: float = 10) -> None:
        host = (urlsplit(url).hostname or "").rstrip(".").lower()
        if not host or host == "kraken.com" or host.endswith(".kraken.com"):
            raise LiveDisabled("La ejecución con dinero real no está autorizada")
        self._url, self._key, self._secret, self._timeout = url.rstrip("/"), key, secret, timeout
        self._nonce = 0

    def __repr__(self) -> str:
        return "KrakenPrivate(***)"

    async def _call(self, method: str, **params: str) -> dict:
        self._nonce = max(self._nonce + 1, time.time_ns() // 1_000_000)
        path, body = f"/0/private/{method}", urlencode({"nonce": self._nonce, **params})
        headers = {
            "API-Key": self._key, "API-Sign": sign(path, body, str(self._nonce), self._secret),
            "Content-Type": "application/x-www-form-urlencoded",
        }  # fmt: skip
        try:
            async with (
                aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=self._timeout)) as http,
                http.post(self._url + path, data=body, headers=headers, allow_redirects=False) as r,
            ):
                if r.status != 200:
                    raise Uncertain(f"Respuesta {r.status}")
                data = await r.json()
        except (aiohttp.ClientError, TimeoutError, OSError, ValueError) as exc:
            raise Uncertain(type(exc).__name__) from exc
        errors = [str(e) for e in data.get("error") or []]
        if any(e.startswith(UNCERTAIN) for e in errors):
            raise Uncertain(", ".join(errors)[:200])
        if errors:
            raise Rejected(", ".join(errors)[:200])
        return data.get("result") or {}

    async def permissions(self) -> set[str]:
        return set((await self._call("GetApiKeyInfo")).get("permissions") or [])

    async def balances(self) -> dict[str, str]:
        return await self._call("Balance")

    async def add_order(self, **params: str) -> str:
        found = (await self._call("AddOrder", **params)).get("txid") or []
        if not found:
            raise Uncertain("Kraken no devolvió el número de la orden")
        return found[0]

    async def find_order(self, client_id: str) -> tuple[str, dict] | None:
        """Busca por el identificador propio, entre las abiertas y las cerradas."""
        for method, box in (("OpenOrders", "open"), ("ClosedOrders", "closed")):
            orders = (await self._call(method, cl_ord_id=client_id)).get(box) or {}
            for txid, order in orders.items():
                if order.get("cl_ord_id") == client_id:
                    return txid, order
        return None

    async def cancel(self, txid: str) -> None:
        await self._call("CancelOrder", txid=txid)
