from app.core.config import Settings
from app.providers.base import MarketDataProvider
from app.providers.ccxt_provider import SPECS, CcxtProvider
from app.providers.kraken_tokens import KrakenTokens
from app.providers.simulated import SimulatedProvider


def build_providers(settings: Settings) -> list[MarketDataProvider]:
    providers: list[MarketDataProvider] = []
    for name in settings.provider_names:
        if name == "simulated":
            providers.append(SimulatedProvider(settings.quote_currency.upper()))
        elif name == KrakenTokens.name:
            providers.append(KrakenTokens())
        elif name in SPECS:
            providers.append(CcxtProvider(SPECS[name]))
        else:
            raise ValueError(f"Proveedor desconocido: {name}. Disponibles: {', '.join([*SPECS, KrakenTokens.name, 'simulated'])}")
    return providers
