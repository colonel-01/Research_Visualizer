"""
database/neo4j.py — Neo4j driver singleton and session context manager.
"""

from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Generator, Optional

from utils.logger import logger

try:
    from neo4j import GraphDatabase, Session, TrustCustomCAs
    from neo4j.exceptions import AuthError, ServiceUnavailable
except ImportError:
    GraphDatabase = None
    Session = None
    TrustCustomCAs = None
    AuthError = Exception
    ServiceUnavailable = Exception

from config import settings

# ── Singleton ─────────────────────────────────────────────────────────────────
_driver = None

# ── Circuit breaker ───────────────────────────────────────────────────────────
# When Aura is unreachable (DNS failure, paused/deleted instance, network
# down) every request used to wait through connection timeouts + retries.
# After a connectivity failure we fail fast for a short cooldown instead.
_COOLDOWN_SECONDS = 30.0
_down_until: float = 0.0
_last_error: str = ""


class Neo4jUnavailable(ServiceUnavailable if isinstance(ServiceUnavailable, type) else Exception):  # type: ignore[misc]
    """Raised immediately while the circuit breaker is open."""


def _mark_down(exc: Exception) -> None:
    global _down_until, _last_error
    _down_until = time.monotonic() + _COOLDOWN_SECONDS
    _last_error = str(exc)


def _mark_up() -> None:
    global _down_until, _last_error
    _down_until = 0.0
    _last_error = ""


def neo4j_last_error() -> str:
    """Human-readable reason for the most recent connectivity failure."""
    return _last_error


def describe_neo4j_error(exc: Exception) -> str:
    text = str(exc)
    if "DNS resolve" in text or "getaddrinfo" in text:
        return (
            "Neo4j host could not be resolved. The Aura instance in NEO4J_URI may be "
            "paused or deleted — check console.neo4j.io."
        )
    if isinstance(exc, AuthError):
        return "Neo4j rejected the credentials (check NEO4J_USER / NEO4J_PASSWORD)."
    return f"Neo4j unavailable: {text[:200]}"


def get_neo4j_driver():
    """Return (and create if needed) the Neo4j driver singleton."""
    global _driver
    if _driver is None:
        try:
            uri = settings.neo4j_uri
            kwargs: dict = {
                "auth": (settings.neo4j_user, settings.neo4j_password),
                # Aura Free allows few connections; a small pool is plenty
                "max_connection_pool_size": 10,
                "connection_timeout": 5.0,
                "connection_acquisition_timeout": 10.0,
                # Managed transactions retry transient errors; the driver
                # default (30 s) made an unreachable Aura stall every ingest.
                "max_transaction_retry_time": 4.0,
                "keep_alive": True,
            }
            if uri.startswith(("neo4j+s://", "bolt+s://")) and TrustCustomCAs is not None:
                try:
                    import certifi

                    uri = uri.replace("neo4j+s://", "neo4j://", 1).replace("bolt+s://", "bolt://", 1)
                    kwargs["encrypted"] = True
                    kwargs["trusted_certificates"] = TrustCustomCAs(certifi.where())
                except ImportError:
                    pass

            _driver = GraphDatabase.driver(uri, **kwargs)
            logger.info(f"Neo4j driver created — {settings.neo4j_uri}")
        except Exception as exc:
            logger.error(f"Failed to create Neo4j driver: {exc}")
            raise
    return _driver


@contextmanager
def get_neo4j_session() -> Generator[Session, None, None]:
    """Context manager that yields an open Neo4j session."""
    if time.monotonic() < _down_until:
        raise Neo4jUnavailable(f"Neo4j temporarily skipped after failure: {_last_error}")
    driver = get_neo4j_driver()
    session: Optional[Session] = None
    try:
        # Naming the database skips a home-database resolution round trip
        session = driver.session(database=settings.neo4j_database or None)
        yield session
    except ServiceUnavailable as exc:
        logger.warning(f"Neo4j service unavailable: {exc}")
        _mark_down(exc)
        raise
    except AuthError as exc:
        logger.error(f"Neo4j authentication error: {exc}")
        _mark_down(exc)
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
        _mark_up()
        return True
    except Exception as exc:
        logger.warning(f"Neo4j ping failed: {exc}")
        _mark_down(exc)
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
