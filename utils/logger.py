"""
utils/logger.py — Resilient centralized logger.
Uses loguru if available, falling back gracefully to standard logging.
"""

import sys

try:
    from loguru import logger
except ImportError:
    import logging

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stderr,
    )
    logger = logging.getLogger("researchgraph")

