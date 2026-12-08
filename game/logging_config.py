"""Configure recoverable diagnostic logs without coupling game rules to a UI."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

APP_LOGGER = "gladiator"
COMBAT_LOGGER = "gladiator.combat"
_configured_directory: Path | None = None


def configure_logging(enabled: bool = True, log_directory: str | Path = "logs") -> None:
    """Configure rotating debug and combat files, or silence both channels."""
    global _configured_directory
    directory = Path(log_directory)
    loggers = (logging.getLogger(APP_LOGGER), logging.getLogger(COMBAT_LOGGER))
    for logger in loggers:
        for handler in list(logger.handlers):
            handler.close()
            logger.removeHandler(handler)
        logger.propagate = False
        logger.setLevel(logging.DEBUG if enabled else logging.CRITICAL + 1)

    if not enabled:
        _configured_directory = None
        return

    directory.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        "%Y-%m-%d %H:%M:%S"
    )
    files = {
        logging.getLogger(APP_LOGGER): directory / "gladiator.log",
        logging.getLogger(COMBAT_LOGGER): directory / "combat.log"
    }
    for logger, path in files.items():
        handler = RotatingFileHandler(
            path,
            maxBytes=1_500_000,
            backupCount=3,
            encoding="utf-8"
        )
        handler.setFormatter(formatter)
        handler.setLevel(logging.DEBUG)
        logger.addHandler(handler)
    _configured_directory = directory.resolve()
    logging.getLogger(APP_LOGGER).info("Logging initialized in %s", _configured_directory)


def app_logger() -> logging.Logger:
    return logging.getLogger(APP_LOGGER)


def combat_logger() -> logging.Logger:
    return logging.getLogger(COMBAT_LOGGER)
