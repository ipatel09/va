"""
HIK — Rotating file + colored console logger.
All modules use get_logger(__name__) for consistent, non-duplicate logging.
"""

import os
import sys
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional


# ─── Color Codes for Console Output ───

_COLORS = {
    "DEBUG": "\033[36m",     # Cyan
    "INFO": "\033[32m",      # Green
    "WARNING": "\033[33m",   # Yellow
    "ERROR": "\033[31m",     # Red
    "CRITICAL": "\033[41m",  # Red background
    "RESET": "\033[0m",
}


class _ColoredFormatter(logging.Formatter):
    """Adds ANSI colors to log level names for terminal output."""

    def format(self, record: logging.LogRecord) -> str:
        color = _COLORS.get(record.levelname, _COLORS["RESET"])
        reset = _COLORS["RESET"]
        record.levelname = f"{color}{record.levelname:<8}{reset}"
        return super().format(record)


# ─── Logger State ───

_LOG_DIR: Optional[Path] = None
_ROOT_CONFIGURED = False


def _configure_root_logger():
    """Configure the root logger once — called on first get_logger() call."""
    global _ROOT_CONFIGURED, _LOG_DIR

    if _ROOT_CONFIGURED:
        return

    # Import here to avoid circular dependency
    try:
        from utils.helpers import get_config, get_project_root
        log_level = get_config("app.log_level", "INFO")
        log_dir_name = get_config("app.log_dir", "logs")
        max_bytes = get_config("app.log_max_bytes", 5_242_880)
        backup_count = get_config("app.log_backup_count", 3)
        project_root = get_project_root()
    except Exception:
        # Fallback if config isn't available yet
        log_level = "INFO"
        log_dir_name = "logs"
        max_bytes = 5_242_880
        backup_count = 3
        project_root = Path(__file__).resolve().parent.parent

    _LOG_DIR = project_root / log_dir_name
    _LOG_DIR.mkdir(parents=True, exist_ok=True)

    level = getattr(logging, log_level.upper(), logging.INFO)

    # ─── Console Handler ───
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_fmt = _ColoredFormatter(
        fmt="%(asctime)s │ %(levelname)s │ %(name)s │ %(message)s",
        datefmt="%H:%M:%S",
    )
    console_handler.setFormatter(console_fmt)

    # ─── File Handler ───
    log_file = _LOG_DIR / "hik.log"
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)  # File captures everything
    file_fmt = logging.Formatter(
        fmt="%(asctime)s │ %(levelname)-8s │ %(name)s │ %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler.setFormatter(file_fmt)

    # ─── Root Logger ───
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    root.addHandler(console_handler)
    root.addHandler(file_handler)

    _ROOT_CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger for the given module name.

    Usage:
        from utils.logger import get_logger
        logger = get_logger(__name__)
        logger.info("Hello from HIK!")

    Args:
        name: Module name (usually __name__).

    Returns:
        Configured logging.Logger instance.
    """
    _configure_root_logger()

    logger = logging.getLogger(name)
    # Prevent duplicate handlers if get_logger is called multiple times
    logger.propagate = True
    return logger


def cleanup_logs():
    """Flush and close all log handlers. Call during shutdown."""
    root = logging.getLogger()
    for handler in root.handlers[:]:
        try:
            handler.flush()
            handler.close()
        except Exception:
            pass
    root.handlers.clear()
