"""Construye los servicios una sola vez y en un único lugar."""

import asyncio

from app.alerts.service import AlertService, TelegramNotifier
from app.backtest.service import BacktestService
from app.core.config import Settings
from app.core.events import EventBus
from app.core.store import create_store
from app.db.session import create_engine, create_sessionmaker
from app.market.global_stats import GlobalStats
from app.market.history import HistoryService
from app.market.service import MarketService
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
        self.telegram = TelegramNotifier(settings)
        self.alerts = AlertService(self.sessions, self.bus, self.telegram)
        self.paper = PaperService(self.sessions, self.market, self.analysis, self.alerts, self.bus, settings)
        self.strategies = StrategyRunner(self.sessions, self.market, self.analysis, self.paper)
        self.backtests = BacktestService(self.sessions, HistoryService(self.market, self.sessions))
        self.live = LiveService(
            self.sessions, self.market, self.analysis, self.paper, self.alerts, self.bus, settings, self.strategies
        )

    async def close(self) -> None:
        await self.live.stop()
        await self.backtests.close()
        await self.analysis.close()
        await self.alerts.drain()
        for p in self.providers:
            await p.close()
        await self.store.close()
        await self.engine.dispose()
