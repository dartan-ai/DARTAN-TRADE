"""Redes que se pueden leer sin cuenta y cuyas normas lo permiten. Todo lo que devuelven es texto de desconocidos.

Se quedan fuera X (de pago), Reddit (exige contrato o permiso) y mastodon.social (prohíbe la recogida automática).
"""

import asyncio
import re
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx

from app.news.feed import clean_url, parse_date, plain

MAX_TEXT = 300
MENTION = re.compile(
    r"\b(?:bitcoins?|btc|ethereum|cryptos?|cryptocurrenc\w+|blockchains?|stablecoins?|altcoins?|nfts?|coinbase|binance|dogecoin|solana|tether|ripple|litecoin|usdt|xrp|defi)\b",
    re.I,
)


class SocialError(Exception):
    pass


@dataclass(frozen=True)
class Post:
    source: str
    ext_id: str
    author: str
    text: str
    url: str
    published_at: datetime
    links: int = 0


def around(text: str) -> str | None:
    """El trozo que rodea a la mención: un comentario largo puede tratar de otra cosa. None si no hay mención."""
    m = MENTION.search(text)
    if m is None:
        return None
    if len(text) <= MAX_TEXT:
        return text
    start = max(0, m.start() - 120)
    return ("…" if start else "") + text[start : start + MAX_TEXT - 2].strip() + "…"


async def _json(client: httpx.AsyncClient, url: str, **params) -> object:
    r = await client.get(url, params=params or None)
    r.raise_for_status()
    try:
        return r.json()
    except ValueError as exc:
        raise SocialError("La respuesta no es válida") from exc


class Bluesky:
    key, name, home = "bluesky", "Bluesky", "https://bsky.app"
    URL = "https://api.bsky.app/xrpc/app.bsky.feed.searchPosts"
    QUERIES = ("bitcoin", "ethereum", "crypto")

    async def read(self, client: httpx.AsyncClient) -> list[Post]:
        found: dict[str, Post] = {}
        for q in self.QUERIES:
            data = await _json(client, self.URL, q=q, sort="latest", lang="en", limit=100)
            posts = data.get("posts") if isinstance(data, dict) else None
            if not isinstance(posts, list):
                raise SocialError("La respuesta no es válida")
            for raw in posts:
                if p := self.parse(raw):
                    found[p.ext_id] = p
        return list(found.values())

    def parse(self, raw: object) -> Post | None:
        try:
            author, record, uri = raw["author"], raw["record"], raw["uri"]
            # Quien pide que su cuenta no se vea sin iniciar sesión tampoco se lee aquí.
            if any(x.get("val") == "!no-unauthenticated" for x in author.get("labels") or []):
                return None
            did, handle, key = author["did"], author["handle"], uri.rsplit("/", 1)[1]
            when, text = parse_date(record["createdAt"]), around(plain(record["text"], 3000))
            links = sum(f.get("$type", "").endswith("#link") for x in record.get("facets") or [] for f in x.get("features") or [])
        except (KeyError, TypeError, AttributeError, IndexError):
            return None
        url = clean_url(f"{self.home}/profile/{handle}/post/{key}", self.home)
        return Post(self.key, uri[:200], did, text, url, when, links) if when and text and url else None


class HackerNews:
    key, name, home = "hackernews", "Hacker News", "https://news.ycombinator.com"
    URL = "https://hacker-news.firebaseio.com/v0"
    STEP = 500  # unos 45 minutos de actividad: es lo que se recupera como mucho en cada consulta

    def __init__(self) -> None:
        self._seen: int | None = None

    async def read(self, client: httpx.AsyncClient) -> list[Post]:
        last = await _json(client, f"{self.URL}/maxitem.json")
        if not isinstance(last, int):
            raise SocialError("La respuesta no es válida")
        first = max(last - self.STEP, self._seen or 0) + 1
        gate = asyncio.Semaphore(10)

        async def one(n: int) -> object:
            async with gate:
                return await _json(client, f"{self.URL}/item/{n}.json")

        items = await asyncio.gather(*(one(n) for n in range(first, last + 1)))
        self._seen = last
        return [p for i in items if (p := self.parse(i))]

    def parse(self, raw: object) -> Post | None:
        if not isinstance(raw, dict) or raw.get("type") not in ("comment", "story") or raw.get("dead") or raw.get("deleted"):
            return None
        try:
            n, author, when = int(raw["id"]), str(raw["by"]), datetime.fromtimestamp(int(raw["time"]), UTC)
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            return None
        body = str(raw.get("text") or "")
        text = around(plain(f"{raw.get('title') or ''} {body}", 6000))
        return Post(self.key, str(n), author, text, f"{self.home}/item?id={n}", when, body.count("<a ")) if text else None


def default_sources() -> tuple:
    return Bluesky(), HackerNews()


NAMES = {s.key: s.name for s in (Bluesky, HackerNews)}
