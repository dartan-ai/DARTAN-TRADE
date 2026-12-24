"""Construye los servicios una sola vez y en un único lugar."""

import asyncio

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.alerts.service import AlertService, TelegramNotifier
from app.backtest.service import BacktestService
from app.bot.eye import Eye
from app.bot.fast import FastService
from app.bot.forecast import ForecastService
from app.bot.goal import GoalService
from app.bot.leverage import LeverageService, PlainService
from app.bot.practice import PracticeService
from app.core.backup import BackupService
from app.core.config import Settings
from app.core.events import EventBus
from app.core.logging import get_logger
from app.core.store import create_store
from app.core.vault import Vault
from app.db.models import TelegramLink
from app.db.session import create_engine, create_sessionmaker
from app.market.global_stats import GlobalStats
from app.market.history import HistoryService
from app.market.logos import LogoService
from app.market.service import MarketService
from app.ml.service import IntelligenceService
from app.ml.training import TrainingService
from app.moves.service import MoveService
from app.news.service import NewsService
from app.paper.service import PaperService
from app.plans.service import PlanService
from app.providers.base import MarketDataProvider
from app.providers.registry import build_providers
from app.services.analysis import AnalysisService
from app.services.live import LiveService
from app.social.service import SocialService
from app.strategies.runner import StrategyRunner

log = get_logger("container")


class Container:
    def __init__(self, settings: Settings, providers: list[MarketDataProvider] | None = None) -> None:
        self.settings = settings
        self.setup_lock = asyncio.Lock()
        self.vault = Vault(settings.secret_key.get_secret_value(), settings.secret_key_file)
        self.backups = BackupService(settings)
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
        self.plans = PlanService(self.sessions, self.market, settings.quote_currency.upper())
        self.strategies = StrategyRunner(self.sessions, self.market, self.analysis, self.paper)
        quote = settings.quote_currency.upper()
        self.eye = Eye(self.market, quote)
        self.bot = PlainService(self.sessions, self.market, self.alerts, self.eye, quote)
        self.leverage = LeverageService(self.sessions, self.market, self.alerts, self.eye, quote)
        self.practice = PracticeService(self.sessions, self.market, self.alerts, self.eye, quote)
        history = HistoryService(self.market, self.sessions)
        self.goal = GoalService(self.sessions, self.market, self.alerts, self.eye, quote, history)
        self.forecast = ForecastService(self.sessions, self.market, self.goal)
        self.fast = FastService(self.sessions, self.market, self.alerts, self.eye, quote)
        self.backtests = BacktestService(self.sessions, history)
        self.intelligence = IntelligenceService(self.sessions, history)
        self.news = NewsService(self.sessions, self.alerts, self.bus, settings.quote_currency, self._news_off())
        self.social = SocialService(self.sessions, self.market, self.bus, settings.quote_currency, self._social_off())
        for b in (self.bot, self.leverage, self.practice, self.goal, self.fast):
            b.told = self.social.context
        self.training = TrainingService(
            self.sessions, history, settings.quote_currency, "Con precios simulados no hay nada que aprender." if self.market.simulated else None
        )
        self.moves = MoveService(self.sessions, self.market, self.alerts, settings.quote_currency.upper(), lambda: self.live.watched())
        self.live = LiveService(
            self.sessions, self.market, self.analysis, self.paper, self.alerts, self.bus, settings, self.strategies, self.bot,
            self.leverage, self.practice, self.goal, self.fast, self.eye, self.moves, self.forecast,
        )  # fmt: skip

    def _news_off(self) -> str | None:
        if self.market.simulated:
            return "Las noticias son reales y no se mezclan con el mercado simulado."
        return None if self.settings.news_enabled else "Las noticias están desactivadas en la configuración."

    def _social_off(self) -> str | None:
        if self.market.simulated:
            return "Los comentarios son reales y no se mezclan con el mercado simulado."
        return None if self.settings.social_enabled else "La lectura de redes está desactivada en la configuración."

    async def load_telegram(self) -> None:
        try:
            async with self.sessions() as db:
                link = await db.scalar(select(TelegramLink).where(TelegramLink.chat_id.is_not(None)))
        except SQLAlchemyError as exc:  # sin Telegram la aplicación tiene que arrancar igual
            log.warning("telegram_not_loaded", error=type(exc).__name__)
            return
        if link and (token := self.vault.open(link.token)):
            self.telegram.use(token, link.chat_id)

    async def close(self) -> None:
        await self.backups.stop()
        await self.live.stop()
        await self.news.stop()
        await self.social.stop()
        await self.training.stop()
        await self.logos.stop()
        await self.backtests.close()
        await self.intelligence.close()
        await self.analysis.close()
        await self.alerts.drain()
        for p in self.providers:
            await p.close()
        await self.store.close()
        await self.engine.dispose()
