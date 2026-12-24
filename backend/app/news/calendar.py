"""Acontecimientos con fecha conocida, copiados de los calendarios oficiales. No incluyen previsiones."""

import calendar
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

CHECKED = date(2026, 12, 23)
SOURCES = {
    "fed": ("Reserva Federal (Estados Unidos)", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"),
    "ecb": ("Banco Central Europeo", "https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html"),
}
# Día en que se publica la decisión: el último de cada reunión.
DATES = {
    "fed": ("2027-01-27", "2027-03-17", "2027-04-28", "2027-06-09", "2027-07-28", "2027-09-15", "2027-10-27", "2027-11-17"),
    "ecb": ("2027-02-04", "2027-03-18", "2027-04-29", "2027-06-10", "2027-07-22", "2027-09-09", "2027-10-28", "2027-12-16"),
}  # fmt: skip


def upcoming(today: date, limit: int = 4) -> dict:
    events = sorted(
        (d, SOURCES[k][0], SOURCES[k][1]) for k, days in DATES.items() for d in days if date.fromisoformat(d) >= today
    )
    return {
        "checked": CHECKED.isoformat(),
        "events": [
            {"date": d, "days": (date.fromisoformat(d) - today).days, "bank": bank, "url": url} for d, bank, url in events[:limit]
        ],
    }


_YORK, _BERLIN = ZoneInfo("America/New_York"), ZoneInfo("Europe/Berlin")
_BLS = "https://www.bls.gov/schedule/2027/home.htm"
_DATA = {
    "inflation": ("Dato de inflación de Estados Unidos (IPC)", ("2027-01-13", "2027-02-11", "2027-03-10", "2027-04-13", "2027-05-12", "2027-06-10", "2027-07-14", "2027-08-11", "2027-09-14", "2027-10-14", "2027-11-10", "2027-12-10")),
    "jobs": ("Dato de empleo de Estados Unidos", ("2027-01-08", "2027-02-05", "2027-03-05", "2027-04-02", "2027-05-07", "2027-06-04", "2027-07-02", "2027-08-06", "2027-09-03", "2027-10-08", "2027-11-05", "2027-12-03")),
}  # fmt: skip
_HOURS = {"fed": (time(14), _YORK), "ecb": (time(14, 15), _BERLIN)}
# Actualizaciones de red: (día, título, moneda, página, si la fecha es definitiva).
_UPGRADES = (("2027-01-26", "Actualización Glamsterdam de Ethereum", "ETH", "https://ethereum.org/roadmap/glamsterdam/", False),)


def _last_friday(year: int, month: int) -> date:
    last = date(year, month, calendar.monthrange(year, month)[1])
    return last - timedelta(days=(last.weekday() - calendar.FRIDAY) % 7)


def agenda(now: datetime, days: int = 14) -> list[dict]:
    """Lo que viene, por orden. `asset` es nulo si afecta a todo el mercado; sin `sure`, la fecha puede cambiar."""
    out = []

    def add(at: datetime, kind: str, title: str, url: str | None, asset: str | None = None, sure: bool = True) -> None:
        if now <= at <= now + timedelta(days=days):
            out.append({"at": int(at.timestamp()), "kind": kind, "title": title, "url": url, "asset": asset, "sure": sure})

    for key, dates in DATES.items():
        hour, zone = _HOURS[key]
        for d in dates:
            add(datetime.combine(date.fromisoformat(d), hour, zone), "rates", f"Decisión de tipos: {SOURCES[key][0]}", SOURCES[key][1])
    for kind, (title, dates) in _DATA.items():
        for d in dates:
            add(datetime.combine(date.fromisoformat(d), time(8, 30), _YORK), kind, title, _BLS)
    for k in range(days // 28 + 2):
        year, month = now.year + (now.month - 1 + k) // 12, (now.month - 1 + k) % 12 + 1
        add(datetime.combine(_last_friday(year, month), time(8), UTC), "options", "Vencimiento mensual de opciones de Bitcoin y Ethereum", None)
    for d, title, asset, url, sure in _UPGRADES:
        # No hay hora publicada: vale hasta el final de ese día.
        add(datetime.combine(date.fromisoformat(d), time(23, 59), UTC), "upgrade", title, url, asset, sure)
    return sorted(out, key=lambda e: e["at"])
