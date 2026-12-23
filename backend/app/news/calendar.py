"""Próximas decisiones de tipos de interés. Fechas copiadas de los calendarios oficiales, sin horas ni previsiones."""

from datetime import date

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
