"""Configuración leída del entorno. Ningún secreto tiene valor por defecto utilizable."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), env_prefix="DARTAN_", extra="ignore")

    environment: Literal["development", "production", "test"] = "development"
    log_level: str = "INFO"
    log_json: bool = False

    # PostgreSQL en despliegue; SQLite permite arrancar en local sin Docker.
    database_url: str = "sqlite+aiosqlite:///./dartan.db"
    # Vacío = caché y límites de peticiones en memoria (un solo proceso).
    redis_url: str = ""

    # Orden = prioridad. "simulated" genera datos sintéticos y la interfaz los etiqueta como tales.
    data_providers: str = "kraken,binance,kraken_tokens"
    quote_currency: str = "USD"
    default_assets: str = "BTC,ETH,SOL,XRP,BNB,ADA,DOGE,LINK"
    scan_timeframes: str = "15m,1h,4h"
    enable_background_tasks: bool = True
    ticker_poll_seconds: float = 4.0
    quote_max_age_seconds: float = 30.0
    coingecko_enabled: bool = True
    news_enabled: bool = True
    social_enabled: bool = True
    # Logotipos descargados. Se puede borrar: se vuelve a llenar solo.
    cache_dir: str = ".cache"
    # Copias diarias de la base de datos SQLite.
    backup_dir: str = "backups"

    # Clave que cifra el token de Telegram y el segundo paso. Vacía = se crea en secret_key_file.
    secret_key: SecretStr = SecretStr("")
    secret_key_file: str = "dartan.key"  # noqa: S105
    # Código para poner otra contraseña. Lo crea contrasena.cmd y se borra al usarlo.
    reset_file: str = "dartan.reset"

    allowed_origins: str = "http://localhost:55055,http://127.0.0.1:55055"
    # Dirección para abrir la aplicación desde el móvil. La rellena movil.cmd y se muestra en Ajustes.
    mobile_url: str = ""
    # Dirección en la red privada de Tailscale. La rellena remoto.cmd y se muestra en Ajustes.
    remote_url: str = ""
    cookie_secure: bool = False
    session_hours: int = 12
    setup_token: SecretStr = SecretStr("")

    telegram_bot_token: SecretStr = SecretStr("")
    telegram_chat_id: str = ""

    paper_initial_capital: float = Field(default=10_000, gt=0)

    @field_validator("log_level")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()

    @staticmethod
    def _split(raw: str) -> list[str]:
        return [x.strip() for x in raw.split(",") if x.strip()]

    @property
    def provider_names(self) -> list[str]:
        return [p.lower() for p in self._split(self.data_providers)]

    @property
    def origins(self) -> list[str]:
        return [o.rstrip("/") for o in self._split(self.allowed_origins)]

    @property
    def default_symbols(self) -> list[str]:
        return [f"{a.upper()}/{self.quote_currency.upper()}" for a in self._split(self.default_assets)]

    @property
    def scan_tfs(self) -> list[str]:
        return self._split(self.scan_timeframes)

    @property
    def telegram_configured(self) -> bool:
        return bool(self.telegram_bot_token.get_secret_value() and self.telegram_chat_id)

    def startup_errors(self) -> list[str]:
        """Combinaciones inseguras o incoherentes que impiden arrancar en producción."""
        errors = []
        if not self.provider_names:
            errors.append("DARTAN_DATA_PROVIDERS está vacío")
        if "simulated" in self.provider_names and len(self.provider_names) > 1:
            errors.append("El proveedor 'simulated' no se puede mezclar con proveedores reales")
        if self.environment == "production":
            if not self.cookie_secure:
                errors.append("DARTAN_COOKIE_SECURE debe ser true en producción (requiere HTTPS)")
            if len(self.setup_token.get_secret_value()) < 16:
                errors.append("DARTAN_SETUP_TOKEN debe tener al menos 16 caracteres en producción")
            if "simulated" in self.provider_names:
                errors.append("El proveedor 'simulated' no está permitido en producción")
        return errors


@lru_cache
def get_settings() -> Settings:
    return Settings()
