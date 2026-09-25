"""Centralized logging configuration.

Call `configure_logging()` once, early, from each entry-point script.
Every module then uses `logging.getLogger(__name__)` as usual.
"""

from __future__ import annotations

import logging
import sys

from app import config


def configure_logging(level: str | None = None) -> None:
    """Configure the root logger for console (and optionally file) output.

    Args:
        level: Optional override for the log level (e.g. "DEBUG"). Falls
            back to `app.config.LOG_LEVEL` when not provided.
    """
    config.ensure_directories()
    resolved_level = getattr(logging, (level or config.LOG_LEVEL).upper(), logging.INFO)

    root_logger = logging.getLogger()
    root_logger.setLevel(resolved_level)

    # Avoid duplicate handlers if configure_logging() is called more than once.
    if root_logger.handlers:
        return

    formatter = logging.Formatter(config.LOG_FORMAT)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    if config.LOG_TO_FILE:
        file_handler = logging.FileHandler(config.LOG_FILE_PATH, encoding="utf-8")
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)
