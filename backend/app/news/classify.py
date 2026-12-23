"""Tema, activos y posibles efectos en la volatilidad, con reglas de palabras explícitas."""

import re

from app.news.sentiment import tokens

TOPICS = {
    "crypto": "Cripto",
    "macro": "Macroeconomía",
    "regulation": "Regulación",
    "central_bank": "Bancos centrales",
    "company": "Empresas",
}

# Los nombres se buscan sin distinguir mayúsculas; las siglas, solo en mayúsculas («link» no es LINK).
_ASSETS: dict[str, tuple[str, str]] = {
    "BTC": (r"bitcoins?", "BTC"), "ETH": (r"ethereum|ether", "ETH"), "SOL": (r"solana", "SOL"), "XRP": (r"ripple", "XRP"),
    "BNB": (r"bnb chain", "BNB"), "ADA": (r"cardano", "ADA"), "DOGE": (r"dogecoin", "DOGE"), "LINK": (r"chainlink", "LINK"),
    "AVAX": (r"avalanche", "AVAX"), "DOT": (r"polkadot", "DOT"), "LTC": (r"litecoin", "LTC"), "TRX": (r"tron", "TRX"),
    "XLM": (r"stellar lumens?", "XLM"), "UNI": (r"uniswap", "UNI"), "AAVE": (r"aave", "AAVE"), "TON": (r"toncoin", "TON"),
    "SUI": (r"sui network", "SUI"), "BCH": (r"bitcoin cash", "BCH"), "HBAR": (r"hedera", "HBAR"), "NEAR": (r"near protocol", "NEAR"),
}  # fmt: skip
_ASSET_RULES = {k: (re.compile(rf"\b(?:{n})\b", re.I), re.compile(rf"(?<![\w-]){t}\b")) for k, (n, t) in _ASSETS.items()}

_TOPIC_RULES = (
    ("central_bank", r"\b(?:fed|fomc|federal reserve|powell|ecb|lagarde|bank of (?:england|japan|canada)|boj|boe|central banks?|rate (?:cuts?|hikes?|decision)|interest rates?)\b"),
    ("macro", r"\b(?:inflation|cpi|ppi|pce|gdp|jobs report|payrolls|unemployment|recession|tariffs?|treasury yields?|bond yields?|dollar index|dxy|economy)\b"),
    ("regulation", r"\b(?:sec|cftc|esma|mica|regulat\w+|lawsuits?|sues?|sued|court|judge|senate|congress|lawmakers?|bill|legislation|ban(?:s|ned)?|sanction\w*|doj|indict\w+|settle(?:s|ment)|licen[cs]es?)\b"),
    ("company", r"\b(?:coinbase|binance|kraken|strategy|microstrategy|blackrock|fidelity|circle|tether|robinhood|metaplanet|grayscale|galaxy|marathon|mara|riot|ipo|earnings|shares?|stocks?|acqui\w+|layoffs?)\b"),
)  # fmt: skip
_TOPIC_RULES = tuple((k, re.compile(p, re.I)) for k, p in _TOPIC_RULES)

_EVENT_RULES = (
    ("rates", "Política monetaria", r"\bfomc statement\b|\bfederal open market committee\b|\bmonetary policy (?:decisions?|statement)\b|\b(?:cuts?|raises?|hikes?|holds?|keeps?|leaves?)\b.{0,30}\b(?:interest |key |policy )?rates?\b|\brate (?:cut|hike|decision)\b"),
    ("inflation", "Dato macroeconómico", r"\b(?:cpi|ppi|pce|jobs report|payrolls)\b|\binflation (?:rises|falls|slows|cools|accelerates|jumps|data|report)\b"),
    ("security", "Ataque o robo", r"\bhack(?:s|ed|ers?)?\b|\bexploit(?:s|ed|er)?\b|\bstolen\b|\bsteals?\b|\bdrain(?:s|ed)\b|\bthefts?\b|\bheist\b|\brug ?pull\b|\bbreach(?:ed)?\b"),
    ("solvency", "Solvencia", r"\bbankruptcy\b|\binsolven\w+\b|\bwithdrawals? (?:halt|freeze|suspen|paus)\w*|\b(?:halts?|freezes?|suspends?|pauses?) withdrawals?\b|\bde-?peg\w*\b"),
    ("legal", "Decisión regulatoria", r"\b(?:sec|cftc|court|judge|senate|house|esma)\b.{0,40}\b(?:approves?|rejects?|denies|passes|charges|sues|bans?|clears)\b|\b(?:court|judge)\b.{0,20}\brules\b|\bjudge rules\b|\betfs? (?:approv|reject|launch)\w*"),
    ("market", "Movimiento brusco", r"\bliquidat(?:ions?|ed)\b|\bflash crash\b|\b(?:crash|plunge|plummet|tumble|surge|soar|jump|skyrocket)(?:s|es|ed|ing)?\b.{0,40}(?:%|percent|\$)"),
    ("listing", "Alta o baja en exchange", r"\bdelist(?:s|ed|ing)?\b|\b(?:binance|coinbase|kraken)\b.{0,20}\blists?\b"),
)  # fmt: skip
_EVENT_RULES = tuple((k, label, re.compile(p, re.I)) for k, label, p in _EVENT_RULES)
EVENTS = {k: label for k, label, _ in _EVENT_RULES}


def assets(title: str) -> list[str]:
    found = [k for k, (name, ticker) in _ASSET_RULES.items() if name.search(title) or ticker.search(title)]
    if "BCH" in found and "BTC" in found and not re.search(r"\bbitcoin\b(?! cash)|\bBTC\b", title, re.I):
        found.remove("BTC")
    return found


def topic(title: str, default: str) -> str:
    return next((k for k, rule in _TOPIC_RULES if rule.search(title)), default)


_CRYPTO = re.compile(r"\b(?:crypto\w*|bitcoin|ether(?:eum)?|digital assets?|tokens?|tokeniz\w+|stablecoins?|etfs?)\b", re.I)


def event(title: str, official: bool = False) -> str | None:
    """Motivo por el que la noticia puede mover el mercado, o None."""
    found = next((k for k, _, rule in _EVENT_RULES if rule.search(title)), None)
    # Un regulador publica sanciones a diario: solo interesan aquí las que tocan a las criptomonedas.
    return None if official and found == "legal" and not _CRYPTO.search(title) else found


_COMMON = frozenset("a an the of to in on for and or as at by with from is are its it after amid over new says say".split())


def fingerprint(title: str) -> frozenset[str]:
    return frozenset(w for w in tokens(title) if w not in _COMMON)


def same_story(a: frozenset[str], b: frozenset[str]) -> bool:
    """Dos titulares cuentan lo mismo si comparten al menos siete de cada diez palabras con contenido."""
    return min(len(a), len(b)) >= 4 and len(a & b) / len(a | b) >= 0.7
