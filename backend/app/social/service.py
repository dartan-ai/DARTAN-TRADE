"""Lee las redes, aparta lo que no cuenta, y cada día guarda sus conclusiones.

El texto de un comentario nunca se interpreta como una orden: solo se cuentan sus palabras.
"""

import asyncio
import hashlib
import time
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import utcnow
from app.core.errors import DartanError
from app.core.events import EventBus
from app.core.logging import get_logger
from app.db.models import DailyDigest, NewsItem, SocialPost, SocialReview
from app.db.session import upsert_ignore
from app.market.service import BACKGROUND, MarketService
from app.news import classify
from app.news.calendar import agenda
from app.news.service import balance as news_balance
from app.social import digest, fear, quality, trends
from app.social.sources import NAMES, Post, SocialError, default_sources
from app.social.tone import model

log = get_logger("social")
EVERY = 600
KEEP = timedelta(days=14)  # los comentarios se borran pronto; de cada día queda solo el recuento
AGENT = "DartanTrade social reader"
HISTORY = 400
CLOSE_AFTER = timedelta(minutes=20)  # margen para que lleguen los últimos comentarios y la vela del día
REVIEW = timedelta(hours=4)
REVIEW_AFTER = timedelta(minutes=2)
REVIEW_FLAT = 0.4  # % de Bitcoin en cuatro horas por debajo del cual se dice que apenas se movió
ASSET_POSTS, ASSET_STORIES = 10, 3  # mínimos para dar el tono de una sola moneda
PULSE_AGE = 3600
CAMPAIGN = 8  # mensajes casi iguales sobre un mismo activo en un día


def _tone(labels: list[str], least: int) -> float | None:
    return round((labels.count("positive") - labels.count("negative")) / len(labels), 3) if len(labels) >= least else None


@dataclass
class Health:
    ok: bool | None = None
    error: str | None = None
    last_success: float | None = None
    failures: int = 0
    next_try: float = 0.0


class SocialService:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        market: MarketService,
        bus: EventBus,
        quote: str,
        disabled: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        sources: tuple | None = None,
    ) -> None:
        self._sessions, self._market, self._bus, self._quote = sessions, market, bus, quote.upper()
        self.disabled, self._transport = disabled, transport
        self._sources = default_sources() if sources is None else sources
        self.health = {s.key: Health() for s in self._sources}
        self._fear: dict[str, dict] = {}  # por día
        self._fear_try = 0.0
        self._pulse: dict | None = None  # lo último que se sabe, para apuntarlo en cada operación
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        if not self.disabled:
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    async def _loop(self) -> None:
        BACKGROUND.set(True)
        while True:
            try:
                await self.refresh()
                await self.close_days()
                await self.take_pulse()
                await self.review()
            except (SQLAlchemyError, DartanError, OSError) as exc:
                log.warning("social_failed", error=str(exc)[:300])
            except Exception:
                log.exception("social_crash")
            await asyncio.sleep(30)

    # ---- lectura --------------------------------------------------------------------
    async def refresh(self) -> int:
        due = [s for s in self._sources if time.time() >= self.health[s.key].next_try]
        if not due and time.time() < self._fear_try:
            return 0
        async with httpx.AsyncClient(timeout=20, transport=self._transport, headers={"User-Agent": AGENT}) as client:
            batches = await asyncio.gather(*(self._read(client, s) for s in due))
            await self._read_fear(client)
        added = 0
        for posts in batches:
            added += await self._save(posts)
        if due:
            async with self._sessions() as db:
                await db.execute(delete(SocialPost).where(SocialPost.published_at < utcnow() - KEEP))
                await db.commit()
        if added:
            self._bus.publish("social", {"added": added})
        return added

    async def _read(self, client: httpx.AsyncClient, source) -> list[Post]:
        h = self.health[source.key]
        try:
            posts = await source.read(client)
        except (httpx.HTTPError, httpx.InvalidURL, SocialError) as exc:
            h.failures += 1
            h.ok, h.next_try = False, time.time() + min(3600, 60 * 2**h.failures)
            h.error = str(exc) if isinstance(exc, SocialError) else f"Respondió con el error {exc.response.status_code}" if isinstance(exc, httpx.HTTPStatusError) else "No responde"
            log.warning("social_source_failed", source=source.key, error=f"{type(exc).__name__}: {exc}"[:200])
            return []
        h.ok, h.error, h.failures, h.last_success, h.next_try = True, None, 0, time.time(), time.time() + EVERY
        return posts

    async def _read_fear(self, client: httpx.AsyncClient) -> None:
        if time.time() < self._fear_try:
            return
        self._fear_try = time.time() + 3600
        try:
            self._fear = await fear.read(client)
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            self._fear_try = time.time() + 900
            log.warning("fear_failed", error=f"{type(exc).__name__}: {exc}"[:200])

    async def _save(self, posts: list[Post]) -> int:
        now, p = utcnow(), SocialPost
        posts = [x for x in posts if now - timedelta(days=2) < x.published_at <= now + timedelta(minutes=5)]
        if not posts:
            return 0
        source = posts[0].source
        async with self._sessions() as db:
            known = set((await db.scalars(select(p.ext_id).where(p.source == source, p.ext_id.in_([x.ext_id for x in posts])))).all())
            fresh = sorted((x for x in posts if x.ext_id not in known), key=lambda x: x.published_at)
            if not fresh:
                return 0
            since = min(x.published_at for x in fresh) - timedelta(days=1)
            q = select(p.author, p.mark, p.published_at, p.skipped).where(p.source == source, p.published_at >= since)
            recent = (await db.execute(q)).all()
            marks = {r.mark for r in recent if r.mark}
            counted = Counter((r.author, r.published_at.date()) for r in recent if r.skipped is None)
            rows = []
            for x in fresh:
                # La cuenta se guarda como huella: basta para saber si es la misma, sin apuntar quién es.
                author = hashlib.blake2b(f"{source}:{x.author}".encode(), digest_size=12).hexdigest()
                mark = quality.fingerprint(x.text)
                skipped = quality.reject(x.text, x.links)
                if skipped is None and mark in marks:
                    skipped = "repeated"
                if skipped is None and counted[(author, x.published_at.date())] >= quality.PER_AUTHOR:
                    skipped = "flood"
                if skipped is None:
                    counted[(author, x.published_at.date())] += 1
                marks.add(mark)
                tone = model().classify(x.text)
                rows.append(
                    {
                        "source": source, "ext_id": x.ext_id, "author": author, "text": x.text, "url": x.url, "published_at": x.published_at,
                        "assets": classify.assets(x.text), "mark": mark, "skipped": skipped, "tone": tone["label"], "score": tone["score"],
                    }
                )  # fmt: skip
            for i in range(0, len(rows), 200):
                await db.execute(upsert_ignore(db, p, rows[i : i + 200]))
            await db.commit()
        return len(rows)

    # ---- conclusiones ------------------------------------------------------------------
    async def facts(self, day: date) -> dict:
        """Lo que pasó en un día UTC, contado. Vale también para el día en curso."""
        start = datetime(day.year, day.month, day.day, tzinfo=UTC)
        return {
            "day": day.isoformat(), "next": (day + timedelta(days=1)).isoformat(), **await self._count(start, start + timedelta(days=1)),
            "btc_pct": await self._change("BTC", int(start.timestamp())), "fear": self._fear.get(day.isoformat()),
        }  # fmt: skip

    async def _count(self, start: datetime, end: datetime) -> dict:
        p, n = SocialPost, NewsItem
        async with self._sessions() as db:
            posts = (await db.execute(select(p.source, p.tone, p.assets, p.skipped, p.mark).where(p.published_at >= start, p.published_at < end))).all()
            first = await db.scalar(select(func.min(p.published_at)))
            news = (await db.scalars(select(n).where(n.published_at >= start, n.published_at < end).order_by(n.published_at))).all()
        good = [r for r in posts if r.skipped is None]
        tones, assets = Counter(r.tone for r in good), Counter(a for r in good for a in r.assets)
        copies: dict[str, Counter] = {}
        for r in posts:
            for a in r.assets if r.mark else ():
                copies.setdefault(a, Counter())[r.mark] += 1
        stories: dict[int, NewsItem] = {}
        for r in news:
            stories.setdefault(r.story_id or r.id, r)
        rated = [r for r in stories.values() if r.sentiment]
        return {
            # Un periodo cuenta como completo si ya se leía desde su comienzo.
            "complete": bool(first and first <= start + timedelta(hours=1)) and utcnow() >= end,
            "social": {
                "posts": len(good), "discarded": len(posts) - len(good), "sources": dict(Counter(r.source for r in good)),
                **{k: tones[k] for k in ("positive", "neutral", "negative")},
                "balance": (tones["positive"] - tones["negative"]) / len(good) if len(good) >= digest.MIN_POSTS else None,
                "assets": [{"asset": a, "posts": c} for a, c in assets.most_common(8)],
                "campaigns": sorted(a for a, c in copies.items() if c.most_common(1)[0][1] >= CAMPAIGN),
            },
            "news": {
                **news_balance(rated),
                "events": [{"kind": classify.EVENTS[r.event], "title": r.title, "url": r.url} for r in stories.values() if r.event in classify.EVENTS][-5:],
            },
        }  # fmt: skip

    async def _change(self, base: str, start: int, timeframe: str = "1d") -> float | None:
        try:
            cs = await self._market.candles(f"{base}/{self._quote}", timeframe)
        except DartanError:
            return None
        rows = {int(r[0]): r for r in cs.rows}
        now, before = rows.get(start), rows.get(start - (86400 if timeframe == "1d" else 14400))
        return (now[4] / before[4] - 1) * 100 if now and before and before[4] else None

    # ---- lo que crece y lo que viene ---------------------------------------------------
    async def take_pulse(self) -> None:
        """Recuenta el último día frente a los anteriores. Solo cuando ha podido cambiar, cada diez minutos."""
        now, p, n = utcnow(), SocialPost, NewsItem
        if self._pulse and (now - self._pulse["at"]).total_seconds() < EVERY:
            return
        async with self._sessions() as db:
            q = select(p.source, p.published_at, p.author, p.assets, p.text, p.url, p.tone).where(p.skipped.is_(None), p.published_at > now - (trends.USUAL_DAYS + 1) * trends.DAY)
            rows = (await db.execute(q.where(p.published_at <= now).order_by(p.published_at))).all()
            news = (await db.execute(select(n.id, n.story_id, n.assets, n.sentiment).where(n.published_at > now - trends.DAY, n.published_at <= now))).all()
        today = [r for r in rows if r.published_at > now - trends.DAY]
        # Se compara una red consigo misma: si otra falla unos días, el cambio de mezcla parecería un tema nuevo.
        main = Counter(r.source for r in today).most_common(1)
        seen = [trends.Seen(r.published_at, r.author, r.assets, r.text, r.url) for r in rows if main and r.source == main[0][0]]
        stories = {r.story_id or r.id: r for r in news if r.sentiment}.values()
        buzz, growing = await asyncio.to_thread(lambda: (trends.buzz(seen, now), trends.growing(seen, now)))
        self._pulse = {
            "at": now, "buzz": buzz, "growing": growing, "mood": _tone([r.tone for r in today], digest.MIN_POSTS),
            "posts": Counter(a for r in today for a in r.assets),
            "tone": {a: _tone([r.tone for r in today if a in r.assets], ASSET_POSTS) for a in {a for r in today for a in r.assets}},
            "news": {a: _tone([r.sentiment for r in stories if a in r.assets], ASSET_STORIES) for a in {a for r in stories for a in r.assets}},
        }  # fmt: skip

    async def context(self, symbol: str) -> dict:
        """Lo que se sabía de una moneda en este momento, para apuntarlo en una operación. No falla ni decide nada."""
        try:
            now, base, k = utcnow(), symbol.split("/")[0], self._pulse
            out: dict = {
                "events": [{"at": e["at"], "title": e["title"], "kind": e["kind"]} for e in agenda(now, 7) if e["asset"] in (None, base)]
            }
            if k and (now - k["at"]).total_seconds() < PULSE_AGE:
                out |= {
                    "tone": k["tone"].get(base), "posts": k["posts"][base], "tone_at": int(k["at"].timestamp()), "mood": k["mood"],
                    "buzz": k["buzz"].get(base), "news": k["news"].get(base),
                }  # fmt: skip
            return out
        except Exception:
            log.exception("social_context_failed")
            return {}

    async def review(self) -> bool:
        """Cada cuatro horas guarda qué se dice, qué crece y qué viene. Si el equipo estaba apagado, solo la última."""
        now = utcnow()
        end = datetime.fromtimestamp(now.timestamp() // REVIEW.total_seconds() * REVIEW.total_seconds(), UTC)
        if now < end + REVIEW_AFTER or not self._pulse:
            return False
        async with self._sessions() as db:
            if await db.get(SocialReview, end):
                return False
        f = {
            "day": end.isoformat(), "next": (end + REVIEW).isoformat(), "from": int((end - REVIEW).timestamp()), "until": int(end.timestamp()),
            **await self._count(end - REVIEW, end), "btc_pct": await self._change("BTC", int((end - REVIEW).timestamp()), "4h"),
            "fear": self._fear.get(end.date().isoformat()), "growing": self._pulse["growing"], "agenda": agenda(end, 7),
        }  # fmt: skip
        if f["btc_pct"] is None and now < end + timedelta(minutes=15):
            return False  # sin precio todavía: se reintenta
        async with self._sessions() as db:
            await db.execute(upsert_ignore(db, SocialReview, [{"at": end, "facts": f}]))
            await db.commit()
        self._bus.publish("social", {"review": f["until"]})
        return True

    async def close_days(self) -> int:
        """Guarda las conclusiones de cada día terminado, también de los que se leyeron con el equipo encendido a ratos."""
        now, done = utcnow(), 0
        async with self._sessions() as db:
            first = await db.scalar(select(func.min(SocialPost.published_at)))
            have = set((await db.scalars(select(DailyDigest.day))).all())
        if first is None:
            return 0
        day = first.date()
        while datetime(day.year, day.month, day.day, tzinfo=UTC) + timedelta(days=1) + CLOSE_AFTER <= now:
            if day.isoformat() not in have:
                f = await self.facts(day)
                if f["btc_pct"] is None and now < datetime(day.year, day.month, day.day, tzinfo=UTC) + timedelta(days=2):
                    return done  # sin precio todavía: se reintenta
                if f["social"]["posts"] or f["news"]["stories"]:
                    async with self._sessions() as db:
                        await db.execute(upsert_ignore(db, DailyDigest, [{"day": day.isoformat(), "facts": f, "created_at": now}]))
                        await db.commit()
                    done += 1
            day += timedelta(days=1)
        return done

    async def view(self) -> dict:
        today = await self.facts(utcnow().date())
        async with self._sessions() as db:
            saved = [r.facts for r in (await db.scalars(select(DailyDigest).order_by(DailyDigest.day.desc()).limit(HISTORY))).all()]
            reviews = [r.facts for r in (await db.scalars(select(SocialReview).order_by(SocialReview.at.desc()).limit(HISTORY))).all()]
        days = [today, *(f for f in saved if f["day"] != today["day"])]
        shown = [{**f, "conclusions": digest.conclude(f, days[i + 1 : i + 15])} for i, f in enumerate(days[:30])]
        return {
            "disabled": self.disabled, "days": shown, "track": digest.track([f for f in reversed(days) if f["day"] != today["day"]]),
            "reviews": [{**f, "conclusions": digest.conclude(f, reviews[i + 1 : i + 15])} for i, f in enumerate(reviews[:42])],
            "review_track": digest.track(reviews[::-1], REVIEW_FLAT), "agenda": agenda(utcnow(), 30), "growing": self._pulse["growing"] if self._pulse else [],
            "sources": [
                {"key": s.key, "name": s.name, "ok": h.ok, "error": h.error, "last_success": h.last_success}
                for s in self._sources for h in [self.health[s.key]]
            ],
            "model": model().meta, "keep_days": KEEP.days, "min_posts": digest.MIN_POSTS,
        }  # fmt: skip

    async def posts(self, *, asset: str | None = None, tone: str | None = None, skipped: bool = False, limit: int = 60) -> list[dict]:
        p = SocialPost
        q = select(p).where(p.skipped.is_not(None) if skipped else p.skipped.is_(None)).order_by(p.published_at.desc(), p.id.desc())
        if tone:
            q = q.where(p.tone == tone)
        async with self._sessions() as db:
            rows = (await db.scalars(q.limit(3000 if asset else limit))).all()
        return [
            {
                "id": r.id, "source": NAMES.get(r.source, r.source), "text": r.text, "url": r.url, "published_at": r.published_at.isoformat(),
                "assets": r.assets, "tone": r.tone, "skipped": quality.REASONS.get(r.skipped) if r.skipped else None,
            }
            for r in rows if not asset or asset in r.assets
        ][:limit]  # fmt: skip
