import logging
import sys

import structlog

_SENSITIVE = ("password", "token", "secret", "api_key", "authorization", "cookie")


def _redact(_logger, _name, event: dict) -> dict:
    for key in event:
        if any(s in key.lower() for s in _SENSITIVE):
            event[key] = "[oculto]"
    return event


def configure_logging(level: str, json_output: bool) -> None:
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level)
    # httpx registra la URL completa, y la de Telegram contiene el token del bot.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    renderer = structlog.processors.JSONRenderer() if json_output else structlog.dev.ConsoleRenderer(colors=False)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _redact,
            structlog.processors.format_exc_info,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level)),
        cache_logger_on_first_use=False,
    )


def get_logger(name: str):
    return structlog.get_logger(module=name)
