"""
database/neo4j.py — Neo4j driver singleton and session context manager.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Generator, Optional

from utils.logger import logger

try:
    from neo4j import GraphDatabase, Session
    from neo4j.exceptions import AuthError, ServiceUnavailable
except ImportError:
    GraphDatabase = None
    Session = None
    AuthError = Exception
    ServiceUnavailable = Exception

from config import settings

# ── Singleton ─────────────────────────────────────────────────────────────────
_driver = None


def get_neo4j_driver():
    """Return (and create if needed) the Neo4j driver singleton."""
    global _driver
    if _driver is None:
        try:
            _driver = GraphDatabase.driver(
                settings.neo4j_uri,
                auth=(settings.neo4j_user, settings.neo4j_password),
                max_connection_pool_size=50,
                connection_timeout=5.0,
            )
            logger.info(f"Neo4j driver created — {settings.neo4j_uri}")
        except Exception as exc:
            logger.error(f"Failed to create Neo4j driver: {exc}")
            raise
    return _driver


@contextmanager
def get_neo4j_session() -> Generator[Session, None, None]:
    """Context manager that yields an open Neo4j session."""
    driver = get_neo4j_driver()
    session: Optional[Session] = None
    try:
        session = driver.session()
        yield session
    except ServiceUnavailable as exc:
        logger.warning(f"Neo4j service unavailable: {exc}")
        raise
    except AuthError as exc:
        logger.error(f"Neo4j authentication error: {exc}")
        raise
    except Exception as exc:
        logger.error(f"Neo4j session error: {exc}")
        raise
    finally:
        if session is not None:
            try:
                session.close()
            except Exception:
                pass


def ping_neo4j() -> bool:
    """Return True if Neo4j is reachable."""
    try:
        driver = get_neo4j_driver()
        driver.verify_connectivity()
        return True
    except Exception as exc:
        logger.warning(f"Neo4j ping failed: {exc}")
        return False


def close_neo4j() -> None:
    """Close the Neo4j driver gracefully."""
    global _driver
    if _driver is not None:
        try:
            _driver.close()
            logger.info("Neo4j driver closed.")
        except Exception as exc:
            logger.warning(f"Error closing Neo4j driver: {exc}")
        finally:
            _driver = None
