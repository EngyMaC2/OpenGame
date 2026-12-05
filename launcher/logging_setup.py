"""Console + rotating file logging configuration."""

from __future__ import annotations

import logging
import logging.handlers
import os
import sys
from pathlib import Path

from .utils import is_windows_drive_path

LOGGER_NAME = "launcher"
LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
MAX_LOG_BYTES = 5 * 1024 * 1024
LOG_BACKUPS = 5


def _clear_handlers(logger: logging.Logger) -> None:
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        try:
            handler.close()
        except Exception:  # noqa: BLE001 - closing a broken handler must not abort startup
            pass


def setup_logging(
    log_dir: str | Path,
    verbose: bool = False,
    log_filename: str = "app.log",
) -> logging.Logger:
    """Configure the ``launcher`` logger and return it."""

    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    _clear_handlers(logger)

    formatter = logging.Formatter(LOG_FORMAT, DATE_FORMAT)
    console_stream = sys.stdout or sys.stderr
    if console_stream is not None:
        console = logging.StreamHandler(stream=console_stream)
        console.setLevel(logging.DEBUG if verbose else logging.INFO)
        console.setFormatter(formatter)
        logger.addHandler(console)

    log_dir = Path(log_dir)
    if os.name != "nt" and is_windows_drive_path(log_dir):
        logger.warning(
            "Путь логов выглядит как Windows-путь (%s), но система не Windows. "
            "Файл лога отключён.",
            log_dir,
        )
        return logger
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            log_dir / log_filename,
            maxBytes=MAX_LOG_BYTES,
            backupCount=LOG_BACKUPS,
            encoding="utf-8",
        )
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except OSError as exc:
        logger.warning(
            "Не удалось открыть файл лога в %s: %s. Логи будут только в консоли.",
            log_dir,
            exc,
        )

    return logger
