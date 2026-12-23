"""Lectura de RSS y Atom. El contenido viene de terceros: se trata como texto y nunca como HTML."""

import html
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from xml.etree.ElementTree import ParseError

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import fromstring

_TAG = re.compile(r"<[^>]*>")
_SPACE = re.compile(r"\s+")
MAX_URL = 700


class FeedError(Exception):
    pass


@dataclass(frozen=True)
class Item:
    title: str
    url: str
    summary: str
    published_at: datetime


def plain(raw: str | None, limit: int) -> str:
    """Texto sin etiquetas. Se decodifica dos veces porque muchos canales escapan el HTML."""
    text = _TAG.sub(" ", html.unescape(raw or ""))
    text = _SPACE.sub(" ", html.unescape(text)).strip()
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


def parse_date(raw: str | None) -> datetime | None:
    if not raw:
        return None
    raw = raw.strip()
    try:
        t = parsedate_to_datetime(raw)
    except ValueError:
        try:
            t = datetime.fromisoformat(raw)
        except ValueError:
            return None
    return (t if t.tzinfo else t.replace(tzinfo=UTC)).astimezone(UTC)


def clean_url(raw: str | None, base: str) -> str | None:
    """Enlace absoluto http(s), sin parámetros de seguimiento. None si no es un enlace web."""
    if not raw or not raw.strip():
        return None
    try:
        p = urlsplit(urljoin(base, raw.strip()))
    except ValueError:
        return None
    if p.scheme not in ("http", "https") or not p.hostname or p.username is not None:
        return None
    query = urlencode([(k, v) for k, v in parse_qsl(p.query) if not k.lower().startswith("utm_")])
    url = urlunsplit((p.scheme, p.netloc, p.path, query, ""))
    return url if len(url) <= MAX_URL else None


def _name(tag: object) -> str:
    return tag.rsplit("}", 1)[-1].lower() if isinstance(tag, str) else ""


def parse(body: bytes, base: str) -> tuple[list[Item], int]:
    """Noticias válidas y cuántas se descartan. Sin fecha de publicación o sin enlace no se admiten."""
    try:
        root = fromstring(body)
    except (ParseError, DefusedXmlException, ValueError, LookupError) as exc:
        raise FeedError("El canal no devolvió un RSS válido") from exc
    if _name(root.tag) not in ("rss", "rdf", "feed"):
        raise FeedError("El canal no devolvió un RSS válido")
    items, dropped = [], 0
    for node in root.iter():
        if _name(node.tag) not in ("item", "entry"):
            continue
        text: dict[str, str] = {}
        link = None
        for child in node:
            name = _name(child.tag)
            if name == "link":
                if child.get("href") and child.get("rel", "alternate") == "alternate":
                    link = link or child.get("href")
                elif child.text:
                    link = link or child.text
            elif name not in text:
                text[name] = "".join(child.itertext())
        title = plain(text.get("title"), 300)
        url = clean_url(link, base)
        # «updated» no sirve: una corrección haría pasar por nueva una noticia antigua.
        when = parse_date(text.get("pubdate") or text.get("published") or text.get("date"))
        if not title or not url or not when:
            dropped += 1
            continue
        items.append(Item(title, url, plain(text.get("description") or text.get("summary"), 280), when))
    return items, dropped
