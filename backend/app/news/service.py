"""Recoge noticias, las clasifica, las guarda y avisa de las que pueden mover el mercado."""

import asyncio
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.alerts.service import AlertService
from app.core.clock import utcnow
from app.core.events import EventBus
from app.core.logging import get_logger
from app.db.models import NewsItem
from app.db.session import upsert_ignore
from app.news import classify
from app.news.feed import FeedError, Item, parse
from app.news.sentiment import model
from app.news.sources import BY_KEY, SOURCES, Source

log = get_logger("news")
FRESH = timedelta(hours=24)  # más allá, una noticia se muestra como antigua y no cuenta en el resumen
ALERT_AGE = timedelta(hours=2)
KEEP = timedelta(days=90)
EVERY = 600
MAX_BYTES = 5_000_000
MIN_STORIES = 5
AGENT = "DartanTrade RSS reader"


@dataclass
class Health:
    ok: bool | None = None
    error: str | None = None
    last_success: float | None = None
    items: int = 0
    dropped: int = 0
    failures: int = 0
    next_try: float = 0.0
    headers: dict[str, str] = field(default_factory=dict)  # validadores para no descargar dos veces lo mismo


class NewsService:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        alerts: AlertService,
        bus: EventBus,
        quote: str,
        disabled: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        sources: tuple[Source, ...] = SOURCES,
    ) -> None:
        self._sessions, self._alerts, self._bus = sessions, alerts, bus
        self._quote, self.disabled, self._transport, self._sources = quote.upper(), disabled, transport, sources
        self.health = {s.key: Health() for s in sources}
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        if not self.disabled:
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    async def _loop(self) -> None:
        while True:
            try:
                await self.refresh()
            except (SQLAlchemyError, OSError) as exc:
                log.warning("news_failed", error=str(exc)[:300])
            except Exception:
                log.exception("news_crash")
            await asyncio.sleep(30)

    async def refresh(self) -> int:
        """Consulta las fuentes a las que les toca. Devuelve cuántas noticias nuevas se guardan."""
        due = [s for s in self._sources if time.time() >= self.health[s.key].next_try]
        if not due:
            return 0
        async with httpx.AsyncClient(
            timeout=20, transport=self._transport, follow_redirects=True, max_redirects=3, headers={"User-Agent": AGENT}
        ) as client:
            batches = await asyncio.gather(*(self._fetch(client, s) for s in due))
        added = 0
        for source, items in zip(due, batches, strict=True):
            added += await self._save(source, items)
        async with self._sessions() as db:
            await db.execute(delete(NewsItem).where(NewsItem.published_at < utcnow() - KEEP))
            await db.commit()
        if added:
            self._bus.publish("news", {"added": added})
        return added

    async def _fetch(self, client: httpx.AsyncClient, source: Source) -> list[Item]:
        h = self.health[source.key]
        try:
            async with client.stream("GET", source.url, headers=h.headers) as r:
                if r.status_code == 304:
                    items = []
                else:
                    r.raise_for_status()
                    if r.url.scheme != "https":
                        raise FeedError("El canal redirige a una dirección sin cifrar")
                    body = bytearray()
                    async for chunk in r.aiter_bytes():
                        body += chunk
                        if len(body) > MAX_BYTES:
                            raise FeedError("El canal es demasiado grande")
                    items, h.dropped = parse(bytes(body), str(r.url))
                    if not items:
                        raise FeedError("El canal no trae noticias con fecha y enlace")
                    h.items = len(items)
                    pairs = (("etag", "If-None-Match"), ("last-modified", "If-Modified-Since"))
                    h.headers = {out: r.headers[k] for k, out in pairs if k in r.headers}
        except (httpx.HTTPError, httpx.InvalidURL, FeedError) as exc:
            h.failures += 1
            h.ok, h.next_try = False, time.time() + min(3600, 60 * 2**h.failures)
            if isinstance(exc, FeedError):
                h.error = str(exc)
            elif isinstance(exc, httpx.HTTPStatusError):
                h.error = f"Respondió con el error {exc.response.status_code}"
            else:
                h.error = "No responde"
            log.warning("feed_failed", source=source.key, error=f"{type(exc).__name__}: {exc}"[:200])
            return []
        h.ok, h.error, h.failures, h.last_success, h.next_try = True, None, 0, time.time(), time.time() + EVERY
        return items

    async def _save(self, source: Source, items: list[Item]) -> int:
        now = utcnow()
        # Una fecha futura es un error de la fuente: la noticia se ignora hasta que llegue su hora.
        items = [i for i in items if now - KEEP < i.published_at <= now + timedelta(minutes=5)]
        if not items:
            return 0
        n, fresh = NewsItem, []
        async with self._sessions() as db:
            known = set((await db.scalars(select(n.url).where(n.url.in_([i.url for i in items])))).all())
            oldest = min(i.published_at for i in items) - timedelta(days=2)
            q = select(n.id, n.story_id, n.title, n.published_at).where(n.published_at >= oldest)
            stories = [(r.story_id or r.id, classify.fingerprint(r.title), r.published_at) for r in (await db.execute(q)).all()]
            for i in sorted(items, key=lambda i: i.published_at):
                if i.url in known:
                    continue
                known.add(i.url)
                mark = classify.fingerprint(i.title)
                same = (
                    s for s, other, at in stories
                    if abs(at - i.published_at) <= timedelta(days=2) and classify.same_story(mark, other)
                )  # fmt: skip
                story = next(same, None)
                await db.execute(upsert_ignore(db, n, [self._row(source, i, story, now)]))
                row = await db.scalar(select(n).where(n.url == i.url))
                stories.append((story or row.id, mark, i.published_at))
                fresh.append(row)
            await db.commit()
        for row in fresh:
            if row.event and now - row.published_at <= ALERT_AGE:
                await self._alert(row)
        return len(fresh)

    def _row(self, source: Source, i: Item, story: int | None, now: datetime) -> dict:
        mood = None if source.official else model().classify(i.title)
        return {
            "source": source.key, "title": i.title, "url": i.url, "summary": i.summary, "published_at": i.published_at, "fetched_at": now,
            "topic": classify.topic(i.title, source.topic) if not source.official else source.topic, "assets": classify.assets(i.title),
            "event": classify.event(i.title, source.official), "sentiment": mood and mood["label"], "score": mood and mood["score"],
            "words": mood["words"] if mood else [], "story_id": story,
        }  # fmt: skip

    async def _alert(self, n: NewsItem) -> None:
        text = f"{classify.EVENTS[n.event]}: {n.title} ({BY_KEY[n.source].name if n.source in BY_KEY else n.source})"
        for symbol in [f"{a}/{self._quote}" for a in n.assets] or [None]:
            # La clave es la historia: el mismo suceso contado por otro medio no vuelve a avisar.
            await self._alerts.system(
                "news", text[:500], symbol=symbol, severity="warning" if n.sentiment == "negative" else "info",
                dedupe=f"news:{n.story_id or n.id}",
            )  # fmt: skip

    # ---- consultas -----------------------------------------------------------------
    async def recent(
        self,
        hours: int,
        *,
        topic: str | None = None,
        asset: str | None = None,
        sentiment: str | None = None,
        events: bool = False,
        limit: int = 100,
    ) -> list[dict]:
        n, now = NewsItem, utcnow()
        q = select(n).where(n.published_at >= now - timedelta(hours=hours)).order_by(n.published_at.desc(), n.id.desc())
        if topic:
            q = q.where(n.topic == topic)
        if sentiment:
            q = q.where(n.sentiment == sentiment)
        if events:
            q = q.where(n.event.is_not(None))
        async with self._sessions() as db:
            rows = (await db.scalars(q if asset else q.limit(limit))).all()
        # La lista de activos es JSON; filtrarla aquí evita depender de cada base de datos.
        return [self.describe(r, now) for r in rows if not asset or asset in r.assets][:limit]

    async def mood(self) -> dict:
        """Balance de las últimas 24 horas. Cada historia cuenta una vez, aunque la publiquen varios medios."""
        n, now = NewsItem, utcnow()
        q = select(n).where(n.published_at >= now - FRESH, n.sentiment.is_not(None)).order_by(n.published_at, n.id)
        async with self._sessions() as db:
            rows = (await db.scalars(q)).all()
            total = await db.scalar(select(func.count()).select_from(n))
        stories: dict[int, NewsItem] = {}
        for r in rows:
            stories.setdefault(r.story_id or r.id, r)
        groups: dict[str, list[NewsItem]] = {"": list(stories.values())}
        for r in stories.values():
            for a in r.assets:
                groups.setdefault(a, []).append(r)
        overall = balance(groups.pop(""))
        by_asset = [{"asset": a, **balance(g)} for a, g in groups.items()]
        return {
            "overall": overall, "assets": sorted(by_asset, key=lambda x: (-x["stories"], x["asset"])), "stored": total,
            "min_stories": MIN_STORIES, "hours": int(FRESH.total_seconds() // 3600),
        }  # fmt: skip

    def sources(self) -> list[dict]:
        return [
            {
                "key": s.key, "name": s.name, "official": s.official, "ok": h.ok, "error": h.error, "last_success": h.last_success,
                "items": h.items, "dropped": h.dropped,
            }
            for s in self._sources for h in [self.health[s.key]]
        ]  # fmt: skip

    @staticmethod
    def describe(n: NewsItem, now: datetime) -> dict:
        source = BY_KEY.get(n.source)
        return {
            "id": n.id, "title": n.title, "url": n.url, "summary": n.summary, "source": source.name if source else n.source,
            "official": bool(source and source.official), "published_at": n.published_at.isoformat(), "old": now - n.published_at > FRESH,
            "topic": n.topic, "assets": n.assets, "event": classify.EVENTS.get(n.event) if n.event else None,
            "sentiment": n.sentiment, "score": n.score, "words": n.words, "repeated": n.story_id is not None,
        }  # fmt: skip


def balance(rows: list[NewsItem]) -> dict:
    """Positivas menos negativas sobre el total. Con pocas historias no se resume en un número."""
    count = {k: sum(r.sentiment == k for r in rows) for k in ("positive", "neutral", "negative")}
    enough = len(rows) >= MIN_STORIES
    return {"stories": len(rows), **count, "balance": (count["positive"] - count["negative"]) / len(rows) if enough else None}
