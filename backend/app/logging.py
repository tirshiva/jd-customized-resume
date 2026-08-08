"""Centralized logging configuration for backend services."""

from __future__ import annotations

import logging
import sys
from typing import Any

import structlog

_is_configured = False


def configure_logging(log_level: str = "INFO", app_env: str = "development") -> None:
    """Configure structured logging for stdlib and structlog loggers."""
    global _is_configured
    if _is_configured:
        return

    shared_processors = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.processors.add_log_level,
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
    ]
    renderer = (
        structlog.processors.JSONRenderer()
        if app_env.lower() in {"staging", "production"}
        else structlog.dev.ConsoleRenderer()
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        processor=renderer,
        foreign_pre_chain=shared_processors,
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers = [handler]
    root_logger.setLevel(log_level.upper())

    structlog.configure(
        processors=shared_processors + [structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
    _is_configured = True


def bind_log_context(**kwargs: Any) -> None:
    """Attach request/job fields so all logs on this execution path include them."""
    structlog.contextvars.bind_contextvars(**kwargs)


def clear_log_context() -> None:
    """Clear request/job-bound context from the current execution path."""
    structlog.contextvars.clear_contextvars()


logger = structlog.get_logger("resume_ai")
