from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.clock import utcnow
from app.db.types import Money, UTCDateTime


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    totp_secret: Mapped[str | None] = mapped_column(String(255))  # cifrado; nulo = sin segundo paso
    totp_step: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # último código usado: no se repite
    recovery_codes: Mapped[list | None] = mapped_column(JSON)  # hashes de los que quedan
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Session(Base):
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)


class Candle(Base):
    """Velas cerradas. El proveedor forma parte de la clave: nunca se mezclan series de dos mercados."""

    __tablename__ = "candles"
    provider: Mapped[str] = mapped_column(String(20), primary_key=True)
    market: Mapped[str] = mapped_column(String(30), primary_key=True)
    timeframe: Mapped[str] = mapped_column(String(4), primary_key=True)
    open_time: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # segundos Unix, UTC
    open: Mapped[float] = mapped_column(Float)
    high: Mapped[float] = mapped_column(Float)
    low: Mapped[float] = mapped_column(Float)
    close: Mapped[float] = mapped_column(Float)
    volume: Mapped[float] = mapped_column(Float)


class WatchlistItem(Base):
    __tablename__ = "watchlist"
    __table_args__ = (UniqueConstraint("user_id", "symbol"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    symbol: Mapped[str] = mapped_column(String(30))
    position: Mapped[int] = mapped_column(Integer, default=0)


class Signal(Base):
    __tablename__ = "signals"
    __table_args__ = (
        UniqueConstraint("provider", "symbol", "timeframe", "candle_time", "direction"),
        Index("ix_signals_created_at", "created_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(20))
    market: Mapped[str] = mapped_column(String(30))
    symbol: Mapped[str] = mapped_column(String(30), index=True)
    timeframe: Mapped[str] = mapped_column(String(4))
    candle_time: Mapped[int] = mapped_column(BigInteger)
    direction: Mapped[str] = mapped_column(String(8))
    score: Mapped[int] = mapped_column(Integer)
    price: Mapped[float] = mapped_column(Float)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    detail: Mapped[dict] = mapped_column(JSON)  # evidencias, contexto, riesgos y niveles
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class RiskSettings(Base):
    __tablename__ = "risk_settings"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    risk_per_trade_pct: Mapped[float] = mapped_column(Float, default=0.5)
    max_open_positions: Mapped[int] = mapped_column(Integer, default=5)
    max_total_exposure_pct: Mapped[float] = mapped_column(Float, default=60)
    max_asset_exposure_pct: Mapped[float] = mapped_column(Float, default=25)
    max_correlated_exposure_pct: Mapped[float] = mapped_column(Float, default=40)
    correlation_threshold: Mapped[float] = mapped_column(Float, default=0.8)
    daily_loss_limit_pct: Mapped[float] = mapped_column(Float, default=2)
    max_drawdown_pct: Mapped[float] = mapped_column(Float, default=10)
    mode: Mapped[str] = mapped_column(String(10), default="paper", server_default="paper")  # analysis | paper
    kill_switch: Mapped[bool] = mapped_column(Boolean, default=False)
    breaker_reason: Mapped[str | None] = mapped_column(String(255))
    breaker_until: Mapped[datetime | None] = mapped_column(UTCDateTime)  # nulo + motivo = rearme manual


class PaperAccount(Base):
    __tablename__ = "paper_accounts"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    initial_capital: Mapped[Decimal] = mapped_column(Money)
    cash: Mapped[Decimal] = mapped_column(Money)
    peak_equity: Mapped[Decimal] = mapped_column(Money)
    day: Mapped[str] = mapped_column(String(10))  # día UTC al que pertenece day_start_equity
    day_start_equity: Mapped[Decimal] = mapped_column(Money)
    fee_pct: Mapped[float] = mapped_column(Float, default=0.8)
    slippage_bps: Mapped[float] = mapped_column(Float, default=5)
    generation: Mapped[int] = mapped_column(Integer, default=1)  # aumenta al reiniciar la cuenta
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class PaperPosition(Base):
    __tablename__ = "paper_positions"
    __table_args__ = (
        UniqueConstraint("user_id", "client_order_id"),
        Index("ix_paper_positions_user_id_generation_status", "user_id", "generation", "status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    generation: Mapped[int] = mapped_column(Integer)
    client_order_id: Mapped[str] = mapped_column(String(64))
    symbol: Mapped[str] = mapped_column(String(30))
    provider: Mapped[str] = mapped_column(String(20))
    market: Mapped[str] = mapped_column(String(30))
    simulated_data: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(8), default="open")
    qty: Mapped[Decimal] = mapped_column(Money)
    entry_price: Mapped[Decimal] = mapped_column(Money)
    entry_reference: Mapped[Decimal] = mapped_column(Money)  # precio medio del libro al decidir
    entry_fee: Mapped[Decimal] = mapped_column(Money)
    stop_loss: Mapped[Decimal] = mapped_column(Money)
    take_profit: Mapped[Decimal | None] = mapped_column(Money)
    trailing_pct: Mapped[float | None] = mapped_column(Float)
    high_water: Mapped[Decimal] = mapped_column(Money)
    initial_risk: Mapped[Decimal] = mapped_column(Money)
    signal_id: Mapped[int | None] = mapped_column(ForeignKey("signals.id", ondelete="SET NULL"))
    strategy: Mapped[str | None] = mapped_column(String(30))  # nulo = orden manual
    opened_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    exit_price: Mapped[Decimal | None] = mapped_column(Money)
    exit_reference: Mapped[Decimal | None] = mapped_column(Money)
    exit_fee: Mapped[Decimal | None] = mapped_column(Money)
    exit_reason: Mapped[str | None] = mapped_column(String(20))
    realized_pnl: Mapped[Decimal | None] = mapped_column(Money)
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class StrategyConfig(Base):
    """Parámetros guardados de una estrategia y dónde se ejecuta en simulación."""

    __tablename__ = "strategy_configs"
    __table_args__ = (UniqueConstraint("user_id", "strategy"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    strategy: Mapped[str] = mapped_column(String(30))
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    timeframe: Mapped[str] = mapped_column(String(4))
    symbols: Mapped[list] = mapped_column(JSON, default=list)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    state: Mapped[dict] = mapped_column(JSON, default=dict)  # última vela atendida de cada activo
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class BotConfig(Base):
    """Configuración del primer bot antes de tener cuentas propias. Se conserva como historial: ahora usa `plain_bots`."""

    __tablename__ = "bot_configs"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    budget: Mapped[Decimal] = mapped_column(Money, default=Decimal(200))
    daily_loss_pct: Mapped[float] = mapped_column(Float, default=2)
    minute: Mapped[bool] = mapped_column(Boolean, default=False)  # compra en cualquier minuto y no solo al cierre
    state: Mapped[dict] = mapped_column(JSON, default=dict)  # lecturas, diario y capital al empezar el día
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class SimBot:
    """Bot con cuentas propias. Su dinero es ficticio y no sale de la cuenta de práctica."""

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    budget: Mapped[Decimal] = mapped_column(Money, default=Decimal(500))
    daily_loss_pct: Mapped[float] = mapped_column(Float, default=2)
    leverage: Mapped[int] = mapped_column(Integer, default=2)
    minute: Mapped[bool] = mapped_column(Boolean, default=True)
    both: Mapped[bool] = mapped_column(Boolean, default=True)  # también apuesta a la baja
    run: Mapped[int] = mapped_column(Integer, default=1)  # cada vez que empieza de nuevo; los intentos viejos se guardan
    state: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class SimTrade:
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    run: Mapped[int] = mapped_column(Integer)
    key: Mapped[str] = mapped_column(String(64))  # activo y día: no compra dos veces lo mismo en un día
    symbol: Mapped[str] = mapped_column(String(30))
    provider: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(8), default="open")
    leverage: Mapped[int] = mapped_column(Integer)
    side: Mapped[int] = mapped_column(Integer, default=1)  # 1: gana si sube; -1: gana si baja
    qty: Mapped[Decimal] = mapped_column(Money)
    entry_price: Mapped[Decimal] = mapped_column(Money)
    stop_loss: Mapped[Decimal] = mapped_column(Money)
    fees: Mapped[Decimal] = mapped_column(Money)
    funding: Mapped[Decimal] = mapped_column(Money, default=Decimal(0))
    funded_at: Mapped[int] = mapped_column(BigInteger)  # hasta cuándo está cobrada la financiación
    why: Mapped[str] = mapped_column(String(600))
    opened_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    exit_price: Mapped[Decimal | None] = mapped_column(Money)
    exit_reason: Mapped[str | None] = mapped_column(String(20))
    pnl: Mapped[Decimal | None] = mapped_column(Money)
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    seen: Mapped[dict] = mapped_column(JSON, default=dict)  # lo que vio al abrir: condiciones, previsión, impulso y tamaño


class PlainBot(SimBot, Base):
    __tablename__ = "plain_bots"


class PlainTrade(SimTrade, Base):
    __tablename__ = "plain_trades"
    __table_args__ = (
        UniqueConstraint("user_id", "key"),
        Index("ix_plain_trades_user_id_run_status", "user_id", "run", "status"),
    )


class LeverageBot(SimBot, Base):
    __tablename__ = "leverage_bots"


class LeverageTrade(SimTrade, Base):
    __tablename__ = "leverage_trades"
    __table_args__ = (
        UniqueConstraint("user_id", "key"),
        Index("ix_leverage_trades_user_id_run_status", "user_id", "run", "status"),
    )


class PracticeBot(SimBot, Base):
    __tablename__ = "practice_bots"


class PracticeTrade(SimTrade, Base):
    __tablename__ = "practice_trades"
    __table_args__ = (
        UniqueConstraint("user_id", "key"),
        Index("ix_practice_trades_user_id_run_status", "user_id", "run", "status"),
    )


class GoalBot(SimBot, Base):
    __tablename__ = "goal_bots"


class GoalTrade(SimTrade, Base):
    __tablename__ = "goal_trades"
    __table_args__ = (
        UniqueConstraint("user_id", "key"),
        Index("ix_goal_trades_user_id_run_status", "user_id", "run", "status"),
    )


class Forecast(Base):
    """Lo que la IA esperaba de cada ocasión y cómo acabó. Nadie opera con esto."""

    __tablename__ = "forecasts"
    __table_args__ = (UniqueConstraint("bar", "symbol", "side"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    bar: Mapped[int] = mapped_column(BigInteger)  # apertura de la vela en la que habría entrado
    symbol: Mapped[str] = mapped_column(String(30))
    side: Mapped[int] = mapped_column(Integer)
    checks: Mapped[int] = mapped_column(Integer)
    seen: Mapped[list] = mapped_column(JSON)
    stop: Mapped[float] = mapped_column(Float)
    expected: Mapped[float] = mapped_column(Float)  # en tanto por uno, sin apalancar y con costes
    way: Mapped[bool] = mapped_column(Boolean)  # si la forma de entrar de entonces también habría entrado
    late: Mapped[bool] = mapped_column(Boolean)  # calculada después, porque el PC estaba apagado
    status: Mapped[str] = mapped_column(String(8), default="open")
    entry: Mapped[float | None] = mapped_column(Float)
    exit: Mapped[float | None] = mapped_column(Float)
    reason: Mapped[str | None] = mapped_column(String(20))
    result: Mapped[float | None] = mapped_column(Float)
    closed_bar: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class FastBot(SimBot, Base):
    __tablename__ = "fast_bots"


class FastTrade(SimTrade, Base):
    __tablename__ = "fast_trades"
    __table_args__ = (
        UniqueConstraint("user_id", "key"),
        Index("ix_fast_trades_user_id_run_status", "user_id", "run", "status"),
    )


class TurboBot(SimBot, Base):
    __tablename__ = "turbo_bots"


class TurboTrade(SimTrade, Base):
    __tablename__ = "turbo_trades"
    __table_args__ = (
        UniqueConstraint("user_id", "key"),
        Index("ix_turbo_trades_user_id_run_status", "user_id", "run", "status"),
    )


class InvestPlan(Base):
    """Dinero ficticio repartido entre varios activos y guardado a largo plazo, aparte de la cuenta de práctica."""

    __tablename__ = "invest_plans"
    __table_args__ = (UniqueConstraint("user_id", "key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(64))  # la misma petición repetida no compra dos veces
    name: Mapped[str] = mapped_column(String(60))
    amount: Mapped[Decimal] = mapped_column(Money)
    items: Mapped[list] = mapped_column(JSON)  # por activo: proveedor, peso, cantidad, precio y comisión de compra y de venta
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    proceeds: Mapped[Decimal | None] = mapped_column(Money)  # lo que quedó al venderlo todo


class Backtest(Base):
    __tablename__ = "backtests"
    __table_args__ = (Index("ix_backtests_user_id_symbol_timeframe", "user_id", "symbol", "timeframe"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    symbol: Mapped[str] = mapped_column(String(30))
    timeframe: Mapped[str] = mapped_column(String(4))
    method: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(12), default="running")
    error: Mapped[str | None] = mapped_column(String(500))
    request: Mapped[dict] = mapped_column(JSON)
    summary: Mapped[dict | None] = mapped_column(JSON)  # lo que muestra la lista, sin cargar el resultado entero
    result: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class Analysis(Base):
    """Informe de AI Intelligence sobre un activo y una temporalidad."""

    __tablename__ = "analyses"
    __table_args__ = (Index("ix_analyses_user_id_symbol_timeframe", "user_id", "symbol", "timeframe"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    symbol: Mapped[str] = mapped_column(String(30))
    timeframe: Mapped[str] = mapped_column(String(4))
    status: Mapped[str] = mapped_column(String(12), default="running")
    error: Mapped[str | None] = mapped_column(String(500))
    result: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class NewsItem(Base):
    __tablename__ = "news"
    __table_args__ = (Index("ix_news_published_at", "published_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(String(700), unique=True)
    summary: Mapped[str] = mapped_column(String(300), default="")
    published_at: Mapped[datetime] = mapped_column(UTCDateTime)  # la que declara la fuente
    fetched_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    topic: Mapped[str] = mapped_column(String(20))
    assets: Mapped[list] = mapped_column(JSON, default=list)
    event: Mapped[str | None] = mapped_column(String(20))
    sentiment: Mapped[str | None] = mapped_column(String(10))  # nulo = comunicado oficial, no se valora
    score: Mapped[float | None] = mapped_column(Float)
    words: Mapped[list] = mapped_column(JSON, default=list)
    story_id: Mapped[int | None] = mapped_column(ForeignKey("news.id", ondelete="SET NULL"))  # primera versión


class SocialPost(Base):
    """Comentario público de una red. Se borra a los 14 días y no guarda el nombre de quien lo escribió."""

    __tablename__ = "social_posts"
    __table_args__ = (UniqueConstraint("source", "ext_id"), Index("ix_social_posts_published_at", "published_at"))
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(20))
    ext_id: Mapped[str] = mapped_column(String(200))
    author: Mapped[str] = mapped_column(String(24))  # huella de la cuenta
    text: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(String(700))
    published_at: Mapped[datetime] = mapped_column(UTCDateTime)
    assets: Mapped[list] = mapped_column(JSON, default=list)
    mark: Mapped[str] = mapped_column(String(200))  # para reconocer copias del mismo mensaje
    skipped: Mapped[str | None] = mapped_column(String(12))  # motivo por el que no cuenta; nulo = cuenta
    tone: Mapped[str] = mapped_column(String(10))
    score: Mapped[float] = mapped_column(Float)


class DailyDigest(Base):
    """Recuento de un día UTC, del que salen sus conclusiones. No contiene comentarios."""

    __tablename__ = "daily_digests"
    day: Mapped[str] = mapped_column(String(10), primary_key=True)
    facts: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class SocialReview(Base):
    """Recuento de cuatro horas: qué se decía, qué crecía y qué venía. No contiene la cuenta de nadie."""

    __tablename__ = "social_reviews"
    at: Mapped[datetime] = mapped_column(UTCDateTime, primary_key=True)  # final de las cuatro horas
    facts: Mapped[dict] = mapped_column(JSON)


class Training(Base):
    """Repaso de la IA con todo el histórico: qué se probó y si algo mejoró al modelo en uso."""

    __tablename__ = "trainings"
    id: Mapped[int] = mapped_column(primary_key=True)
    result: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class EquityPoint(Base):
    __tablename__ = "equity_points"
    __table_args__ = (Index("ix_equity_points_user_id_generation_at", "user_id", "generation", "at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    generation: Mapped[int] = mapped_column(Integer)
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    equity: Mapped[Decimal] = mapped_column(Money)
    cash: Mapped[Decimal] = mapped_column(Money)


class TelegramLink(Base):
    """Bot y chat de Telegram conectados desde Ajustes. Mandan sobre los del archivo .env."""

    __tablename__ = "telegram_links"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    token: Mapped[str] = mapped_column(String(400))  # cifrado
    bot_username: Mapped[str] = mapped_column(String(64))
    chat_id: Mapped[str | None] = mapped_column(String(40))  # nulo hasta que la persona escribe al bot
    chat_name: Mapped[str | None] = mapped_column(String(120))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class AlertRule(Base):
    __tablename__ = "alert_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    symbol: Mapped[str | None] = mapped_column(String(30))
    timeframe: Mapped[str | None] = mapped_column(String(4))
    threshold: Mapped[float | None] = mapped_column(Float)
    telegram: Mapped[bool] = mapped_column(Boolean, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    cooldown_minutes: Mapped[int] = mapped_column(Integer, default=60)
    last_fired_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    triggered: Mapped[bool] = mapped_column(Boolean, default=False)  # se rearma al dejar de cumplirse
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class AlertEvent(Base):
    __tablename__ = "alert_events"
    __table_args__ = (
        Index("ix_alert_events_user_id_created_at", "user_id", "created_at"),
        UniqueConstraint("rule_id", "dedupe_key"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    rule_id: Mapped[int | None] = mapped_column(ForeignKey("alert_rules.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(30))
    severity: Mapped[str] = mapped_column(String(10), default="info")
    symbol: Mapped[str | None] = mapped_column(String(30))
    message: Mapped[str] = mapped_column(String(500))
    dedupe_key: Mapped[str | None] = mapped_column(String(120))
    telegram_status: Mapped[str | None] = mapped_column(String(20))
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class AuditLog(Base):
    """Registro de solo inserción: la aplicación no ofrece ninguna vía para editarlo o borrarlo."""

    __tablename__ = "audit_log"
    __table_args__ = (Index("ix_audit_log_user_id_created_at", "user_id", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(50))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
