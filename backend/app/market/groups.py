"""Qué es cada activo: criptomoneda, acción, fondo o índice, metal o divisa.

Las acciones y los fondos son tokens de Kraken (xStocks) que siguen el precio del original. Conservan la `x` minúscula
del nombre de Kraken, así que `AAPLx/USD` nunca se confunde con una criptomoneda, cuyas siglas van en mayúsculas.
"""

import re
from typing import Literal

Group = Literal["crypto", "stock", "fund", "metal", "forex"]
SYMBOL = r"^[A-Z0-9.]{1,14}[A-Z0-9x]/[A-Z0-9]{2,6}$"

FIAT = {
    "EUR": "Euro", "GBP": "Libra esterlina", "AUD": "Dólar australiano", "USD": "Dólar estadounidense",
    "CAD": "Dólar canadiense", "CHF": "Franco suizo", "JPY": "Yen japonés", "TRY": "Lira turca", "BRL": "Real brasileño",
}  # fmt: skip

METALS = {
    "PAXG": "Oro (PAX Gold)", "XAUT": "Oro (Tether Gold)", "GLDx": "Oro (fondo SPDR)", "SLVx": "Plata (fondo iShares)",
    "PPLTx": "Platino (fondo abrdn)", "PALLx": "Paladio (fondo abrdn)",
    "FGDLx": "Oro (fondo Franklin)",
}  # fmt: skip

FUNDS = {
    "SPYx": "S&P 500 (SPDR)", "VOOx": "S&P 500 (Vanguard)", "QQQx": "Nasdaq 100 (Invesco)", "IWMx": "Russell 2000 (iShares)",
    "IJRx": "Empresas pequeñas de EE. UU. (iShares)", "VTIx": "Toda la bolsa de EE. UU. (Vanguard)",
    "VTx": "Bolsa mundial (Vanguard)", "VUGx": "Empresas de crecimiento de EE. UU. (Vanguard)",
    "VXUSx": "Bolsa mundial sin EE. UU. (Vanguard)", "VGKx": "Bolsa europea (Vanguard)", "FEZx": "Euro Stoxx 50 (SPDR)",
    "EWGx": "Bolsa alemana (iShares)", "EWQx": "Bolsa francesa (iShares)", "EWUx": "Bolsa británica (iShares)",
    "EWYx": "Bolsa surcoreana (iShares)", "IEMGx": "Mercados emergentes (iShares)", "SCHFx": "Países desarrollados sin EE. UU. (Schwab)",
    "SMHx": "Fabricantes de chips (VanEck)", "SOXXx": "Fabricantes de chips (iShares)", "XLEx": "Energía (SPDR)",
    "XOPx": "Petróleo y gas (SPDR)", "GDXx": "Mineras de oro (VanEck)", "COPXx": "Mineras de cobre (Global X)",
    "URAx": "Uranio (Global X)", "ITAx": "Defensa y aeroespacial (iShares)", "SGOVx": "Deuda de EE. UU. a corto plazo (iShares)",
    "DAXx": "Bolsa alemana (Global X)", "MOOx": "Agricultura (VanEck)", "NLRx": "Energía nuclear (VanEck)",
    "JPSTx": "Deuda a corto plazo (JPMorgan)", "JAAAx": "Préstamos titulizados (Janus Henderson)",
    "TQQQx": "Nasdaq 100 multiplicado por 3, muy arriesgado", "SOXLx": "Chips multiplicado por 3, muy arriesgado",
    "BITXx": "Bitcoin multiplicado por 2, muy arriesgado",
}  # fmt: skip

STOCKS = {
    "AAPLx": "Apple", "ABBVx": "AbbVie", "ABTx": "Abbott", "ACNx": "Accenture", "ADBEx": "Adobe", "AMATx": "Applied Materials",
    "AMDx": "AMD", "AMZNx": "Amazon", "ANETx": "Arista Networks", "APPx": "AppLovin", "ARMx": "Arm", "ASMLx": "ASML",
    "AVGOx": "Broadcom", "AZNx": "AstraZeneca", "BACx": "Bank of America", "BRK.Bx": "Berkshire Hathaway",
    "CMCSAx": "Comcast", "COINx": "Coinbase", "CRCLx": "Circle", "CRMx": "Salesforce", "CRWDx": "CrowdStrike",
    "CRWVx": "CoreWeave", "CSCOx": "Cisco", "CVXx": "Chevron", "DELLx": "Dell", "DHRx": "Danaher", "GMEx": "GameStop",
    "GOOGLx": "Alphabet (Google)", "GSx": "Goldman Sachs", "HONx": "Honeywell", "HOODx": "Robinhood", "IBMx": "IBM",
    "INTCx": "Intel", "JNJx": "Johnson & Johnson", "JPMx": "JPMorgan Chase", "KOx": "Coca-Cola", "LINx": "Linde",
    "LLYx": "Eli Lilly", "MARAx": "MARA Holdings", "MCDx": "McDonald's", "MDTx": "Medtronic", "METAx": "Meta (Facebook)",
    "MRKx": "Merck", "MRNAx": "Moderna", "MRVLx": "Marvell", "MSFTx": "Microsoft", "MSTRx": "Strategy (MicroStrategy)",
    "MUx": "Micron", "NETx": "Cloudflare", "NFLXx": "Netflix", "NVDAx": "Nvidia", "NVOx": "Novo Nordisk", "ORCLx": "Oracle",
    "PANWx": "Palo Alto Networks", "PEPx": "PepsiCo", "PFEx": "Pfizer", "PGx": "Procter & Gamble", "PLTRx": "Palantir",
    "PMx": "Philip Morris", "PYPLx": "PayPal", "RBLXx": "Roblox", "RIOTx": "Riot Platforms", "SMCIx": "Supermicro",
    "TMOx": "Thermo Fisher", "TMUSx": "T-Mobile US", "TSLAx": "Tesla", "TSMx": "TSMC", "UBERx": "Uber",
    "KLACx": "KLA", "LRCXx": "Lam Research", "GEVx": "GE Vernova", "VRTx": "Vertiv", "CEGx": "Constellation Energy",
    "ETNx": "Eaton", "TERx": "Teradyne", "SNDKx": "Sandisk", "OKLOx": "Oklo", "HIMSx": "Hims & Hers", "OPENx": "Opendoor",
    "PWRx": "Quanta Services", "SPCEx": "Virgin Galactic", "GLXYx": "Galaxy Digital", "CLSKx": "CleanSpark",
    "CORZx": "Core Scientific", "BKRx": "Baker Hughes", "LNGx": "Cheniere Energy",
    "UNHx": "UnitedHealth", "Vx": "Visa", "WBDx": "Warner Bros. Discovery", "WENx": "Wendy's", "XOMx": "ExxonMobil",
}  # fmt: skip
NAMES = {**FIAT, **METALS, **FUNDS, **STOCKS}


def split(symbol: str) -> tuple[str, str]:
    base, _, quote = symbol.partition("/")
    return base, quote


def group(symbol: str) -> Group:
    base, quote = split(symbol)
    if base in METALS:
        return "metal"
    if base in FUNDS:
        return "fund"
    if re.search(r"x$", base):
        return "stock"
    return "forex" if base in FIAT and quote in FIAT else "crypto"


def name(symbol: str) -> str | None:
    """Nombre conocido del activo. None si no está en la lista: no se inventa."""
    return NAMES.get(split(symbol)[0])


def matches(symbol: str, text: str) -> bool:
    text = text.casefold()
    return text in split(symbol)[0].casefold() or text in (name(symbol) or "").casefold()
