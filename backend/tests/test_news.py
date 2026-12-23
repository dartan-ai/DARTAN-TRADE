from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx
import pytest

from app.core.clock import utcnow
from app.db.models import AlertEvent, NewsItem
from app.news import classify
from app.news.feed import FeedError, parse
from app.news.sentiment import SentimentModel, model
from app.news.service import NewsService
from app.news.sources import Source

URL = "https://medio.test/rss"
PRESS = Source("coindesk", "CoinDesk", URL, "crypto")
OTHER = Source("decrypt", "Decrypt", "https://otro.test/rss", "crypto")
OFFICIAL = Source("fed", "Reserva Federal", "https://fed.test/rss", "central_bank", True)


def rss(*items: tuple[str, str, datetime | None], extra: str = "") -> bytes:
    body = "".join(
        f"<item><title>{t}</title><link>{u}</link>{f'<pubDate>{format_datetime(d)}</pubDate>' if d else ''}</item>" for t, u, d in items
    )
    return f'<?xml version="1.0"?>{extra}<rss><channel>{body}</channel></rss>'.encode()


def service(ctx, answers: dict, *sources: Source) -> NewsService:
    def answer(request: httpx.Request) -> httpx.Response:
        found = answers[str(request.url)]
        return found(request) if callable(found) else httpx.Response(200, content=found)

    return NewsService(ctx.sessions, ctx.alerts, ctx.bus, "USD", transport=httpx.MockTransport(answer), sources=sources or (PRESS,))


def ago(**k) -> datetime:
    return utcnow().replace(microsecond=0) - timedelta(**k)


# ---- lectura del canal -------------------------------------------------------------
def test_feed_text_is_plain_and_links_are_web_links():
    when = datetime(2026, 12, 1, 9, tzinfo=UTC)
    items, dropped = parse(
        rss(
            ("&lt;b&gt;Bitcoin&lt;/b&gt; &amp;amp; Ether", "/nota?id=3&amp;utm_source=rss", when),
            ("Con código", "javascript:alert(1)", when),
            ("Sin fecha", "https://medio.test/2", None),
        ),
        URL,
    )
    assert [(i.title, i.url, i.published_at) for i in items] == [("Bitcoin & Ether", "https://medio.test/nota?id=3", when)]
    assert dropped == 2


def test_atom_uses_the_publication_date_and_never_the_update():
    atom = """<feed xmlns="http://www.w3.org/2005/Atom">
      <entry><title>A</title><link rel="alternate" href="https://x.test/a"/><published>2026-12-01T10:00:00Z</published><updated>2026-12-20T10:00:00Z</updated></entry>
      <entry><title>B</title><link href="https://x.test/b"/><updated>2026-12-20T10:00:00Z</updated></entry></feed>"""
    items, dropped = parse(atom.encode(), URL)
    assert [i.published_at for i in items] == [datetime(2026, 12, 1, 10, tzinfo=UTC)]
    assert dropped == 1


@pytest.mark.parametrize(
    "body",
    [
        b"<html><body>Acceso denegado</body></html>",
        b"no es xml",
        rss(("&x;", "https://x.test/1", utcnow()), extra='<!DOCTYPE r [<!ENTITY x "xxxx">]>'),
    ],
)
def test_hostile_or_broken_feeds_are_rejected(body):
    with pytest.raises(FeedError):
        parse(body, URL)


# ---- clasificación -------------------------------------------------------------------
@pytest.mark.parametrize(
    ("title", "assets"),
    [
        ("Bitcoin and Ether slide", ["BTC", "ETH"]),
        ("Click this link for more on SOL", ["SOL"]),
        ("Bitcoin Cash halving nears", ["BCH"]),
        ("Whether markets recover", []),
        ("LINK jumps after Chainlink news", ["LINK"]),
    ],
)
def test_assets(title, assets):
    assert classify.assets(title) == assets


@pytest.mark.parametrize(
    ("title", "event"),
    [
        ("Hackers steal $40M from DeFi protocol", "security"),
        ("Fed holds interest rates steady", "rates"),
        ("Federal Reserve issues FOMC statement", "rates"),
        ("Bitcoin plunges 8% in an hour", "market"),
        ("SEC approves spot Solana ETF", "legal"),
        ("Five wallets for beginners", None),
        ("Hackathon winners announced", None),
    ],
)
def test_events(title, event):
    assert classify.event(title) == event


def test_routine_regulator_releases_are_not_market_events():
    assert classify.event("SEC Charges Broad Street Capital Markets", official=True) is None
    assert classify.event("SEC Charges Founder of Crypto Lender Foo", official=True) == "legal"
    assert classify.event("SEC Rescinds Regulation NMS Rules 611 and 610(e)") is None


def test_sentiment_reads_clear_headlines_and_explains_them():
    bad = model().classify("Hackers steal $40M from DeFi protocol")
    good = model().classify("SEC approves spot Solana ETF")
    assert (bad["label"], good["label"]) == ("negative", "positive")
    assert bad["words"][0] == {"text": "hackers", "weight": bad["words"][0]["weight"]}
    assert bad["words"][0]["weight"] < 0 < good["words"][0]["weight"]


def test_unknown_words_are_neutral_not_a_guess():
    assert model().classify("Zxqv wklm")["label"] == "neutral"
    empty = SentimentModel({"meta": {}, "bias": [0, 0, 5], "weights": {}})
    assert empty.classify("Anything") == {"label": "neutral", "score": 0.0, "confidence": 0.0066, "words": []}


def test_published_accuracy_comes_from_later_headlines():
    meta = model().meta
    assert meta["train_until"] < meta["test_from"]
    assert meta["test"]["accuracy"] > meta["test"]["baseline_accuracy"] + 0.2


def test_similar_sentences_about_different_companies_are_different_stories():
    a, b = (classify.fingerprint(f"SEC charges {n} with fraud") for n in ("Foo", "Bar"))
    assert not classify.same_story(a, b)


# ---- servicio ---------------------------------------------------------------------------
async def test_news_are_stored_once_with_source_date_and_link(ctx, client):
    news = service(ctx, {URL: rss(("Bitcoin rallies to record high", "https://medio.test/1", ago(hours=1)))})
    assert await news.refresh() == 1
    news.health["coindesk"].next_try = 0
    assert await news.refresh() == 0
    (row,) = await news.recent(24)
    assert (row["source"], row["url"], row["old"], row["assets"]) == ("CoinDesk", "https://medio.test/1", False, ["BTC"])


async def test_old_and_future_news_never_look_current(ctx, client):
    body = rss(
        ("Bitcoin story from last week", "https://medio.test/old", ago(days=5)),
        ("Bitcoin story from last year", "https://medio.test/older", ago(days=300)),
        ("Bitcoin story from tomorrow", "https://medio.test/future", ago(days=-1)),
    )
    news = service(ctx, {URL: body})
    assert await news.refresh() == 1
    assert await news.recent(24) == []
    (row,) = await news.recent(24 * 30)
    assert row["old"] is True
    assert (await news.mood())["overall"]["stories"] == 0


async def test_the_same_story_counts_once(ctx, client):
    title = "Bitcoin exchange Foo halts withdrawals after breach"
    news = service(
        ctx,
        {URL: rss((title, "https://medio.test/1", ago(hours=2))), OTHER.url: rss((title + " overnight", "https://otro.test/1", ago(hours=1)))},
        PRESS,
        OTHER,
    )
    assert await news.refresh() == 2
    assert [r["repeated"] for r in await news.recent(24)] == [True, False]
    assert (await news.mood())["overall"]["stories"] == 1


async def test_official_releases_are_not_scored(ctx, client):
    news = service(ctx, {OFFICIAL.url: rss(("Federal Reserve issues FOMC statement", "https://fed.test/1", ago(hours=1)))}, OFFICIAL)
    await news.refresh()
    (row,) = await news.recent(24)
    assert row["sentiment"] is None and row["event"] == "Política monetaria"


async def test_mood_needs_enough_stories(ctx, client):
    titles = (
        "Hackers steal funds from lending protocol", "Bitcoin tumbles as miners dump coins", "Exchange files for bankruptcy",
        "Regulator sues crypto broker over scam", "Ether plunges on liquidation fears",
    )  # fmt: skip
    many = [(t, f"https://medio.test/{i}", ago(hours=1)) for i, t in enumerate(titles)]
    news = service(ctx, {URL: rss(*many[:4])})
    await news.refresh()
    assert (await news.mood())["overall"]["balance"] is None
    news = service(ctx, {URL: rss(*many)})
    await news.refresh()
    assert (await news.mood())["overall"]["balance"] == -1


async def test_alert_fires_once_per_story_and_not_for_old_news(ctx, client):
    r = await client.post("/api/alerts/rules", json={"kind": "news", "symbol": None, "timeframe": None, "threshold": None, "telegram": False})
    assert r.status_code == 201, r.text
    title = "Hackers drain Bitcoin and Ethereum bridge Foo"
    news = service(
        ctx,
        {
            URL: rss((title, "https://medio.test/1", ago(minutes=20)), ("Hackers steal funds from old exchange Bar", "https://medio.test/2", ago(hours=9))),
            OTHER.url: rss((title, "https://otro.test/1", ago(minutes=10))),
        },
        PRESS,
        OTHER,
    )
    await news.refresh()
    async with ctx.sessions() as db:
        from sqlalchemy import select

        events = (await db.scalars(select(AlertEvent).where(AlertEvent.kind == "news"))).all()
    assert [e.message for e in events] == [f"Ataque o robo: {title} (CoinDesk)"]


async def test_failing_source_does_not_stop_the_others(ctx, client):
    good = rss(("Bitcoin rises", "https://otro.test/1", ago(hours=1)))
    news = service(ctx, {URL: lambda _: httpx.Response(403), OTHER.url: good}, PRESS, OTHER)
    assert await news.refresh() == 1
    down, up = news.sources()
    assert (down["ok"], down["error"], up["ok"]) == (False, "Respondió con el error 403", True)
    assert await news.refresh() == 0  # espera antes de insistir


async def test_unchanged_feed_is_not_downloaded_again(ctx, client):
    seen = []

    def answer(request):
        seen.append(request.headers.get("if-none-match"))
        if seen[-1]:
            return httpx.Response(304)
        return httpx.Response(200, content=rss(("Bitcoin rises", "https://medio.test/1", ago(hours=1))), headers={"etag": '"v1"'})

    news = service(ctx, {URL: answer})
    await news.refresh()
    news.health["coindesk"].next_try = 0
    await news.refresh()
    assert seen == [None, '"v1"'] and news.sources()[0]["ok"] is True


async def test_redirect_to_plain_http_is_refused(ctx, client):
    answers = {URL: lambda _: httpx.Response(302, headers={"location": "http://medio.test/rss"}), "http://medio.test/rss": rss()}
    news = service(ctx, answers)
    assert await news.refresh() == 0
    assert "sin cifrar" in news.sources()[0]["error"]


async def test_news_older_than_the_limit_are_deleted(ctx, client):
    async with ctx.sessions() as db:
        db.add(NewsItem(source="coindesk", title="x", url="https://medio.test/x", published_at=ago(days=91), topic="crypto"))
        await db.commit()
    news = service(ctx, {URL: rss(("Bitcoin rises", "https://medio.test/1", ago(hours=1)))})
    await news.refresh()
    assert (await news.mood())["stored"] == 1


async def test_api_filters(ctx, client):
    ctx.news = service(
        ctx, {URL: rss(("Bitcoin rallies to record high", "https://medio.test/1", ago(hours=1)), ("Ether tumbles on hack", "https://medio.test/2", ago(hours=2)))}
    )
    await ctx.news.refresh()
    assert [n["assets"] for n in (await client.get("/api/news?asset=ETH")).json()] == [["ETH"]]
    assert [n["assets"] for n in (await client.get("/api/news?sentiment=positive")).json()] == [["BTC"]]
    assert (await client.get("/api/news?hours=0")).status_code == 422
    summary = (await client.get("/api/news/summary")).json()
    assert summary["disabled"] is None and summary["mood"]["overall"]["stories"] == 2
