"""De qué se habla más de lo normal. Funciones puras: comparan el último día con los anteriores.

Se cuentan cuentas distintas, no mensajes, para que una sola no pueda fabricar un tema. Que algo crezca no dice hacia
dónde irá el precio: lo medido con el pasado está en docs/ACONTECIMIENTOS.md.
"""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

DAY = timedelta(days=1)
USUAL_DAYS, MIN_DAYS = 7, 3  # días anteriores con los que se compara, y los que hacen falta
MIN_DAY_POSTS = 30
MIN_AUTHORS = 8
GROWS, NEW_WORD = 2.0, 3.0  # veces más que lo habitual
_LINK = re.compile(r"https?://\S+|\b[\w-]+\.(?:com|net|org|io|xyz|app)\S*|[@$]\w+", re.I)
_WORD = re.compile(r"[a-z][a-z'-]{3,24}")
# Palabras corrientes: en una muestra pequeña crecen por casualidad y no nombran ningún tema.
_COMMON = frozenset(
    """about above after again against almost already also always another anything around asked away back because been before being
    best better between both came cannot can't come could couldn't didn't different does doesn't doing don't done down during each
    either else enough even ever every everyone everything exactly fact feel find first four from full gets getting give given goes
    going gone good great hard have haven't having here high himself however i'll i'm i've idea into isn't it's itself just keep kind
    know last later least less let's like likely little long look looking lots made make makes making many matter maybe mean might
    more most much must myself need needs never next none nothing often once only other others over part people person perhaps place
    please point pretty probably quite rather real really right said same says seem seems seen self several should show similar since
    some someone something sometimes soon still such sure take than thank thanks that that's their them themselves then there there's
    these they they're thing things think this those though thought three through time times today together told took toward tried
    trying turn under until upon used useful using usually very want wanted wasn't week well went were what what's when where whether
    which while whole will with within without won't work works world would wouldn't year years yesterday you'd you'll you're your
    yourself account buying check click coin coins comments follow invest investing link live market markets money news post posts price
    prices read selling share story today's trade trading update updates video watch yourself bitcoin crypto cryptocurrency ethereum https http www""".split()
)


@dataclass(frozen=True)
class Seen:
    at: datetime
    author: str
    assets: list[str]
    text: str
    url: str


def words(text: str) -> set[str]:
    return set(_WORD.findall(_LINK.sub(" ", text.lower().replace("’", "'")))) - _COMMON


def _split(posts: list[Seen], now: datetime) -> tuple[list[Seen], list[list[Seen]]]:
    days: dict[int, list[Seen]] = defaultdict(list)
    for p in posts:
        if p.at <= now:
            days[(now - p.at) // DAY].append(p)
    return days[0], [d for k, d in days.items() if 1 <= k <= USUAL_DAYS and len(d) >= MIN_DAY_POSTS]


def _authors(posts: list[Seen], keys) -> dict[str, set[str]]:
    out: dict[str, set[str]] = defaultdict(set)
    for p in posts:
        for k in keys(p):
            out[k].add(p.author)
    return out


def _times(posts: list[Seen], now: datetime, keys) -> dict[str, tuple[int, float]]:
    """Por clave: cuentas que la nombran hoy y cuántas veces más que lo habitual, según su parte del total."""
    today, before = _split(posts, now)
    if len(today) < MIN_DAY_POSTS or len(before) < MIN_DAYS:
        return {}
    usual: Counter[str] = Counter()
    for d in before:
        for k, who in _authors(d, keys).items():
            usual[k] += len(who) / len(d) / len(before)
    # Lo que nunca se había nombrado cuenta como nombrado una vez en un día, para no dividir entre cero.
    floor = 1 / max(len(d) for d in before)
    return {k: (len(who), len(who) / len(today) / max(usual[k], floor)) for k, who in _authors(today, keys).items()}


def buzz(posts: list[Seen], now: datetime) -> dict[str, float]:
    return {k: round(x, 2) for k, (_, x) in _times(posts, now, lambda p: p.assets).items()}


def growing(posts: list[Seen], now: datetime, limit: int = 5) -> list[dict]:
    """Monedas y palabras que crecen de golpe, de más a menos."""
    out = [
        {"kind": "asset", "name": k, "accounts": n, "times": round(x, 1)}
        for k, (n, x) in _times(posts, now, lambda p: p.assets).items() if n >= MIN_AUTHORS and x >= GROWS
    ]  # fmt: skip
    today, _ = _split(posts, now)
    taken: list[set[str]] = []
    found = _times(posts, now, lambda p: words(p.text))
    for k, (n, x) in sorted(found.items(), key=lambda i: (-i[1][0], -i[1][1])):
        if n < MIN_AUTHORS or x < NEW_WORD:
            continue
        inside = [p for p in today if k in words(p.text)]
        urls = {p.url for p in inside}
        # Las palabras de una misma historia salen juntas: basta con la más repetida.
        if any(len(urls & t) >= len(urls) / 2 for t in taken):
            continue
        taken.append(urls)
        out.append({"kind": "word", "name": k, "accounts": n, "times": round(x, 1), "example": inside[-1].text, "url": inside[-1].url})
    return sorted(out, key=lambda i: -i["accounts"])[:limit]
