"""Construye los servicios una sola vez y en un único lugar."""

import asyncio

from app.alerts.service import AlertService, TelegramNotifier
from app.backtest.service import BacktestService
from app.bot.service import BotService
from app.core.config import Settings
from app.core.events import EventBus
from app.core.store import create_store
from app.db.session import create_engine, create_sessionmaker
from app.market.global_stats import GlobalStats
from app.market.history import HistoryService
from app.market.logos import LogoService
from app.market.service import MarketService
from app.ml.service import IntelligenceService
from app.news.service import NewsService
from app.paper.service import PaperService
from app.providers.base import MarketDataProvider
from app.providers.registry import build_providers
from app.services.analysis import AnalysisService
from app.services.live import LiveService
from app.strategies.runner import StrategyRunner


class Container:
    def __init__(self, settings: Settings, providers: list[MarketDataProvider] | None = None) -> None:
        self.settings = settings
        self.setup_lock = asyncio.Lock()
        self.engine = create_engine(settings.database_url)
        self.sessions = create_sessionmaker(self.engine)
        self.store = create_store(settings.redis_url)
        self.bus = EventBus()
        self.providers = build_providers(settings) if providers is None else providers
        self.market = MarketService(self.providers, self.sessions, settings.quote_max_age_seconds)
        self.analysis = AnalysisService(self.market)
        self.global_stats = GlobalStats(settings.coingecko_enabled and not self.market.simulated)
        self.logos = LogoService(
            self.market, settings.quote_currency, settings.cache_dir, settings.coingecko_enabled and not self.market.simulated
        )
        self.telegram = TelegramNotifier(settings)
        self.alerts = AlertService(self.sessions, self.bus, self.telegram)
        self.paper = PaperService(self.sessions, self.market, self.analysis, self.alerts, self.bus, settings)
        self.strategies = StrategyRunner(self.sessions, self.market, self.analysis, self.paper)
        self.bot = BotService(self.sessions, self.market, self.paper, self.alerts, settings.quote_currency.upper())
        history = HistoryService(self.market, self.sessions)
        self.backtests = BacktestService(self.sessions, history)
        self.intelligence = IntelligenceService(self.sessions, history)
        self.news = NewsService(self.sessions, self.alerts, self.bus, settings.quote_currency, self._news_off())
        self.live = LiveService(
            self.sessions, self.market, self.analysis, self.paper, self.alerts, self.bus, settings, self.strategies, self.bot
        )

    def _news_off(self) -> str | None:
        if self.market.simulated:
            return "Las noticias son reales y no se mezclan con el mercado simulado."
        return None if self.settings.news_enabled else "Las noticias están desactivadas en la configuración."

    async def close(self) -> None:
        await self.live.stop()
        await self.news.stop()
        await self.logos.stop()
        await self.backtests.close()
        await self.intelligence.close()
        await self.analysis.close()
        await self.alerts.drain()
        for p in self.providers:
            await p.close()
        await self.store.close()
        await self.engine.dispose()
