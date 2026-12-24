"""Qué es cada activo: criptomoneda, acción, fondo o índice, metal o divisa.

Las acciones y los fondos son tokens de Kraken (xStocks) que siguen el precio del original. Conservan la `x` minúscula
del nombre de Kraken, así que `AAPLx/USD` nunca se confunde con una criptomoneda, cuyas siglas van en mayúsculas.
"""

import re
import unicodedata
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
    "TBLLx": "Deuda de EE. UU. a corto plazo (Invesco)", "FLBLx": "Préstamos a empresas (Franklin)", "FAAAx": "Préstamos titulizados (Fidelity)",
    "FLQMx": "Empresas medianas de EE. UU. (Franklin)", "FSMLx": "Empresas pequeñas de EE. UU. (Franklin)", "USPXx": "Bolsa de EE. UU. (Franklin)",
    "IQMx": "Máquinas inteligentes (Franklin)", "YLDEx": "Empresas con dividendo (Franklin)", "VCXx": "Empresas que aún no cotizan (Fundrise)",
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
    "SPCXx": "SpaceX", "ANTx": "Anthropic", "SKHYx": "SK Hynix", "CBRSx": "Cerebras", "TCENTx": "Tencent", "BYDCOx": "BYD", "MEITx": "Meituan",
    "KUAIx": "Kuaishou", "MINIMAXx": "MiniMax", "POPMTx": "Pop Mart", "ASTSx": "AST SpaceMobile", "PLx": "Planet Labs", "NBISx": "Nebius",
    "IRENx": "IREN", "APLDx": "Applied Digital", "AAOIx": "Applied Optoelectronics", "LITEx": "Lumentum", "SHAZx": "SharonAI", "BEx": "Bloom Energy",
    "SMRx": "NuScale Power", "UUUUx": "Energy Fuels", "TEx": "T1 Energy", "USARx": "USA Rare Earth", "ONDSx": "Ondas", "RCATx": "Red Cat",
    "BOTx": "RoboStrategy", "BSPx": "Bending Spoons", "VIDAx": "Vida Global", "FDXFx": "FedEx Freight", "JMKEx": "Jersey Mike's", "ENHAx": "Enhanced Group",
    "QUREx": "uniQure", "TWSTx": "Twist Bioscience", "BMNRx": "BitMine", "SBETx": "SharpLink", "TONXx": "TON Strategy", "DFDVx": "DeFi Development",
    "BTGOx": "BitGo", "BTBTx": "Bit Digital", "HUTx": "Hut 8", "WULFx": "TeraWulf", "AMBRx": "Amber International", "KRAQx": "KRAKacquisition",
    "STRCx": "Strategy (preferente)", "SATAx": "Strive (preferente)",
    "UNHx": "UnitedHealth", "Vx": "Visa", "WBDx": "Warner Bros. Discovery", "WENx": "Wendy's", "XOMx": "ExxonMobil",
}  # fmt: skip

# Sectores de las acciones y los fondos. Un activo puede estar en varios y no todos están en alguno.
THEMES: dict[str, tuple[str, frozenset[str]]] = {
    key: (title, frozenset(f"{b}x" for b in bases.split()))
    for key, title, bases in (
        ("tech", "Tecnología", "AAPL MSFT GOOGL AMZN META NFLX TSLA ORCL CRM ADBE IBM CSCO ACN APP CRWD PANW NET PLTR DELL UBER RBLX TCENT KUAI BSP QQQ TQQQ IQM"),
        ("ai", "IA y chips", "NVDA AMD AVGO TSM ASML ARM MU INTC MRVL AMAT KLAC LRCX TER SNDK SKHY SMCI ANT CBRS CRWV NBIS IREN APLD SHAZ MINIMAX PLTR ANET LITE AAOI VRT SMH SOXX SOXL"),
        ("space", "Espacio y defensa", "SPCX ASTS PL SPCE ITA ONDS RCAT HON"),
        ("energy", "Energía y materias primas", "XOM CVX BKR LNG XLE XOP URA NLR CEG GEV ETN PWR OKLO SMR BE TE UUUU USAR COPX GDX MOO LIN"),
        ("health", "Salud", "LLY NVO JNJ PFE MRK ABBV ABT AZN MRNA UNH TMO DHR MDT HIMS QURE TWST"),
        ("finance", "Bancos y pagos", "JPM BAC GS V BRK.B PYPL HOOD COIN CRCL"),
        ("consumer", "Consumo", "KO PEP MCD PG PM WEN JMKE GME MEIT POPMT BYDCO TSLA AMZN NFLX CMCSA TMUS OPEN FDXF"),
        ("coins", "Ligadas a criptomonedas", "MSTR COIN CRCL MARA RIOT CLSK CORZ HUT WULF BMNR SBET DFDV TONX BTGO BTBT GLXY AMBR STRC SATA BITX"),
    )
}
# Lo que mucha gente escribe al buscar y no está en el nombre.
ALIASES = {
    "SPCXx": "cohetes starlink elon musk", "TSLAx": "coches elon musk", "GOOGLx": "youtube", "METAx": "instagram whatsapp", "ANTx": "claude",
    "NVDAx": "tarjetas graficas", "SPYx": "wall street sp500 indice", "VOOx": "wall street sp500 indice", "QQQx": "wall street indice",
    "XLEx": "petroleo", "XOPx": "petroleo", "XOMx": "petroleo", "CVXx": "petroleo", "BKRx": "petroleo", "LNGx": "gas",
    "SGOVx": "bonos", "TBLLx": "bonos", "SPCEx": "cohetes", "MOOx": "materias primas", "COPXx": "materias primas",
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


def themes(symbol: str) -> list[str]:
    base = split(symbol)[0]
    return [key for key, (_, bases) in THEMES.items() if base in bases]


def _plain(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))


def matches(symbol: str, text: str) -> bool:
    base = split(symbol)[0]
    words = " ".join((base, NAMES.get(base, ""), ALIASES.get(base, ""), *(THEMES[t][0] for t in themes(symbol))))
    return _plain(text.strip()) in _plain(words)
