"""Logotipos de las criptomonedas, tomados de CoinGecko y guardados en disco.

Hay monedas distintas con las mismas siglas. Un logotipo solo se acepta si la moneda de CoinGecko
tiene además el mismo precio que el mercado que se muestra; en caso de duda, no hay logotipo.
"""

import asyncio
import json
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from app.core.errors import DartanError
from app.core.logging import get_logger
from app.market.service import MarketService

log = get_logger("logos")

SEED = Path(__file__).with_name("logos.json")  # ya comprobados: el primer arranque no depende del cupo de CoinGecko
API = "https://api.coingecko.com/api/v3/coins/markets"
CHUNK = 50  # máximo de siglas por petición en CoinGecko
PAUSE = 30.0  # sin clave admite pocas peticiones por minuto, y las comparte con la capitalización
COOLDOWN = 65.0  # tras agotar el cupo por minuto
START_DELAY = 300.0  # al arrancar, el cupo es para la capitalización y la dominancia
REFRESH = 7 * 86400
RETRY = 1800
TOLERANCE = 0.15
MAX_BYTES = 300_000
# SVG queda fuera a propósito: puede llevar código.
SIGNATURES = {b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg", b"GIF8": "image/gif"}


@dataclass(frozen=True)
class Logo:
    data: bytes
    type: str


def image_type(data: bytes) -> str | None:
    """El tipo sale del contenido, no de lo que diga el servidor de origen."""
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return next((t for sign, t in SIGNATURES.items() if data.startswith(sign)), None)


def trusted(url: str) -> bool:
    u = urlsplit(url)
    return u.scheme == "https" and (u.hostname or "").endswith(".coingecko.com")


def match(coins: list[dict], prices: dict[str, float]) -> dict[str, str]:
    """Activo → imagen. CoinGecko ordena por capitalización: gana la mayor cuyo precio coincida."""
    out: dict[str, str] = {}
    for c in coins:
        base, price, image = str(c.get("symbol", "")).upper(), c.get("current_price"), c.get("image")
        ours = prices.get(base)
        if base in out or not ours or not isinstance(price, int | float) or price <= 0 or not isinstance(image, str):
            continue
        if abs(ours / price - 1) <= TOLERANCE and trusted(image):
            out[base] = image.replace("/large/", "/small/")
    return out


class LogoService:
    def __init__(
        self,
        market: MarketService,
        quote: str,
        cache_dir: str,
        enabled: bool,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._market, self._quote, self._enabled, self._transport = market, quote.upper(), enabled, transport
        self._dir = Path(cache_dir) / "logos"
        self._urls: dict[str, str] = {}
        self._updated = 0.0
        self._memory: dict[str, Logo] = {}
        self._failed: dict[str, float] = {}
        self._downloads = asyncio.Semaphore(4)
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        if self._enabled:
            self._task = asyncio.create_task(self._loop(), name="logos")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    def available(self) -> list[str]:
        return sorted(self._urls)

    async def _loop(self) -> None:
        await asyncio.to_thread(self._load)
        await asyncio.sleep(START_DELAY)
        while True:
            wait = self._updated + REFRESH - time.time()
            if wait <= 0:
                try:
                    await self.refresh()
                    continue
                except (DartanError, httpx.HTTPError, ValueError) as exc:
                    log.warning("logos_failed", error=type(exc).__name__)
                except Exception:
                    log.exception("logos_crash")
                wait = RETRY
            await asyncio.sleep(wait)

    async def refresh(self) -> None:
        """Lo que se va encontrando se puede usar al momento, sin esperar al resto."""
        quotes = await self._market.all_quotes()
        ranked = sorted(quotes.values(), key=lambda q: q.quote_volume or 0, reverse=True)
        prices = {b: q.mark for q in ranked for b, quote in [q.symbol.split("/")] if quote == self._quote}
        names = list(prices)
        async with self._client() as c:
            for i in range(0, len(names), CHUNK):
                if i:
                    await asyncio.sleep(PAUSE)
                coins = await self._coins(c, names[i : i + CHUNK])
                if not isinstance(coins, list):
                    raise ValueError("respuesta inesperada de CoinGecko")
                self._urls |= match(coins, prices)
        self._updated = time.time()
        await asyncio.to_thread(self._save)
        log.info("logos_updated", found=len(self._urls), markets=len(names))

    async def _coins(self, client: httpx.AsyncClient, names: list[str]) -> object:
        params = {"vs_currency": "usd", "per_page": 250, "symbols": ",".join(names).lower()}
        for attempt in range(4):
            r = await client.get(API, params=params)
            if r.status_code != 429 or attempt == 3:
                break
            await asyncio.sleep(COOLDOWN)
        r.raise_for_status()
        return r.json()

    async def get(self, base: str) -> Logo | None:
        if base in self._memory:
            return self._memory[base]
        url = self._urls.get(base)
        if url is None or self._failed.get(base, 0) > time.time():
            return None
        async with self._downloads:
            if base in self._memory:
                return self._memory[base]
            data = await asyncio.to_thread(self._read, base)
            if data is None:
                data = await self._download(url)
                if data is None:
                    self._failed[base] = time.time() + 600
                    return None
                await asyncio.to_thread(self._write, base, data)
        logo = self._memory[base] = Logo(data, image_type(data) or "application/octet-stream")
        return logo

    async def _download(self, url: str) -> bytes | None:
        try:
            async with self._client() as c, c.stream("GET", url) as r:
                r.raise_for_status()
                data = b""
                async for part in r.aiter_bytes():
                    data += part
                    if len(data) > MAX_BYTES:
                        return None
        except httpx.HTTPError as exc:
            log.warning("logo_failed", url=url, error=type(exc).__name__)
            return None
        return data if image_type(data) else None

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=15, transport=self._transport, trust_env=True)

    # El prefijo evita nombres que Windows reserva, como CON o AUX.
    # ---- disco: si no se puede escribir, todo sigue funcionando en memoria ----------------
    def _load(self) -> None:
        self._urls = json.loads(SEED.read_text("utf-8"))
        try:
            saved = json.loads((self._dir / "index.json").read_text("utf-8"))
            self._urls |= {b: u for b, u in saved["urls"].items() if trusted(u)}
            self._updated = float(saved["updated"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass

    def _save(self) -> None:
        self._write_file("index.json", json.dumps({"updated": self._updated, "urls": self._urls}).encode())

    def _read(self, base: str) -> bytes | None:
        try:
            data = (self._dir / f"logo-{base}.img").read_bytes()
        except OSError:
            return None
        return data if image_type(data) else None

    def _write(self, base: str, data: bytes) -> None:
        self._write_file(f"logo-{base}.img", data)

    def _write_file(self, name: str, data: bytes) -> None:
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
            tmp = self._dir / f"{name}.tmp"
            tmp.write_bytes(data)
            tmp.replace(self._dir / name)
        except OSError as exc:
            log.warning("logos_not_saved", error=type(exc).__name__)
