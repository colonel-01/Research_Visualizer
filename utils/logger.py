"""
utils/logger.py — Resilient centralized logger.
Uses loguru if available, falling back gracefully to standard logging.
"""

from __future__ import annotations

import logging
import sys

try:
    from loguru import logger as _loguru_logger

    USING_LOGURU = True
    logger = _loguru_logger
except ImportError:
    USING_LOGURU = False
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stderr,
    )
    logger = logging.getLogger("researchgraph")


def configure_logging(log_level: str = "INFO", log_file: str = "logs/researchgraph.log") -> None:
    """Configure log handlers safely whether loguru or stdlib logging is active."""
    level_name = (log_level or "INFO").upper()
    if USING_LOGURU:
        logger.remove()
        logger.add(
            sys.stderr,
            level=level_name,
            format=(
                "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
                "<level>{level: <8}</level> | "
                "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
                "<level>{message}</level>"
            ),
            colorize=True,
        )
        logger.add(
            log_file,
            rotation="10 MB",
            retention="7 days",
            level="DEBUG",
            enqueue=True,
        )
    else:
        numeric_level = getattr(logging, level_name, logging.INFO)
        logging.getLogger().setLevel(numeric_level)
        logger.setLevel(numeric_level)


