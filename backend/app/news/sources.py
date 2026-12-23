"""Fuentes de noticias: canales RSS que cada medio u organismo publica para este uso."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Source:
    key: str
    name: str
    url: str
    topic: str  # tema por defecto si el titular no indica otro
    # Los comunicados oficiales no se valoran: el clasificador se entrenó con titulares de prensa cripto.
    official: bool = False


SOURCES = (
    Source("coindesk", "CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/", "crypto"),
    Source("cointelegraph", "Cointelegraph", "https://cointelegraph.com/rss", "crypto"),
    Source("decrypt", "Decrypt", "https://decrypt.co/feed", "crypto"),
    Source("fed", "Reserva Federal", "https://www.federalreserve.gov/feeds/press_all.xml", "central_bank", True),
    Source("ecb", "Banco Central Europeo", "https://www.ecb.europa.eu/rss/press.html", "central_bank", True),
    Source("sec", "SEC (Estados Unidos)", "https://www.sec.gov/news/pressreleases.rss", "regulation", True),
)
BY_KEY = {s.key: s for s in SOURCES}
