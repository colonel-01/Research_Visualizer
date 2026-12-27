"""
database/mongodb.py — MongoDB Atlas client singleton using PyMongo.
"""

from __future__ import annotations

from typing import Optional

from utils.logger import logger
try:
    from pymongo import MongoClient
    from pymongo.database import Database
    from pymongo.errors import ConnectionFailure, OperationFailure, ServerSelectionTimeoutError
except ImportError:
    MongoClient = None
    Database = None
    ConnectionFailure = Exception
    OperationFailure = Exception
    ServerSelectionTimeoutError = Exception

from config import settings

# ── Module-level singletons ───────────────────────────────────────────────────
_client: Optional[MongoClient] = None
_database: Optional[Database] = None
_indexes_ensured: bool = False
_last_index_attempt: float = 0.0
_INDEX_RETRY_SECONDS = 60.0


def get_client() -> MongoClient:
    """Return (and create if needed) the PyMongo client singleton."""
    global _client
    if _client is None:
        try:
            client_kwargs: dict = {
                "serverSelectionTimeoutMS": 5000,
                "connectTimeoutMS": 5000,
                "socketTimeoutMS": 10000,
                "maxPoolSize": 50,
                "minPoolSize": 5,
                "retryWrites": True,
                "retryReads": True,
            }
            if "mongodb+srv://" in settings.mongodb_uri or "tls=true" in settings.mongodb_uri.lower():
                try:
                    import certifi
                    client_kwargs["tlsCAFile"] = certifi.where()
                except ImportError:
                    pass
            _client = MongoClient(settings.mongodb_uri, **client_kwargs)
            logger.info("MongoDB client created.")
        except Exception as exc:
            logger.error(f"Failed to create MongoDB client: {exc}")
            raise
    return _client


def get_db() -> Database:
    """Return the application database."""
    global _database, _indexes_ensured, _last_index_attempt
    if _database is None:
        client = get_client()
        _database = client[settings.mongodb_db_name]
    if not _indexes_ensured:
        import time

        now = time.monotonic()
        # Don't add a multi-second index attempt to every request while
        # Atlas is unreachable: retry at most once a minute.
        if _last_index_attempt == 0.0 or now - _last_index_attempt >= _INDEX_RETRY_SECONDS:
            _last_index_attempt = now
            _indexes_ensured = _ensure_indexes(_database)
    return _database


def _ensure_indexes(db: Database) -> bool:
    """Create basic indexes needed by the application."""
    try:
        # Papers
        db.papers.create_index([("doi", 1)], unique=True, sparse=True)
        db.papers.create_index([("arxiv_id", 1)], unique=True, sparse=True)
        db.papers.create_index([("openalex_id", 1)], unique=True, sparse=True)
        db.papers.create_index([("title", "text"), ("abstract", "text")])
        db.papers.create_index([("year", -1)])
        db.papers.create_index([("topics", 1)])
        db.papers.create_index([("citation_count", -1), ("year", -1)])
        db.papers.create_index([("sync_attempts", 1)])
        db.paper_summaries.create_index([("paper_id", 1)], unique=True)

        # Users
        db.users.create_index([("email", 1)], unique=True)
        db.users.create_index([("username", 1)], unique=True)

        # Authors
        db.authors.create_index([("name", 1)])
        db.authors.create_index([("name_key", 1)])
        db.authors.create_index([("orcid", 1)], sparse=True)
        db.authors.create_index([("openalex_id", 1)], unique=True, sparse=True)

        db.authors.create_index([("scholar_id", 1)], sparse=True)

        # Topics
        db.topics.create_index([("name", 1)], unique=True)

        # Reading history / recommendations / user interests / bookmarks
        db.reading_history.create_index([("user_id", 1), ("paper_id", 1)])
        db.reading_history.create_index([("user_id", 1), ("read_at", -1)])
        db.recommendations.create_index([("user_id", 1)])
        db.recommendation_feedback.create_index([("user_id", 1), ("paper_id", 1)])
        db.bookmarks.create_index([("user_id", 1), ("paper_id", 1)], unique=True)
        db.bookmarks.create_index([("user_id", 1), ("created_at", -1)])
        db.user_interests.create_index([("user_id", 1), ("topic", 1)], unique=True)
        db.user_interests.create_index([("user_id", 1), ("score", -1)])

        logger.info("MongoDB indexes ensured.")
        return True
    except Exception as exc:
        logger.warning(f"Could not ensure MongoDB indexes: {exc}")
        return False


def ping_mongodb() -> bool:
    """Return True if MongoDB is reachable."""
    try:
        client = get_client()
        client.admin.command("ping")
        return True
    except (ConnectionFailure, OperationFailure, ServerSelectionTimeoutError) as exc:
        logger.warning(f"MongoDB ping failed: {exc}")
        return False
    except Exception as exc:
        logger.warning(f"MongoDB ping unexpected error: {exc}")
        return False


def close_mongodb() -> None:
    """Close the MongoDB connection gracefully."""
    global _client, _database, _indexes_ensured
    if _client is not None:
        try:
            _client.close()
            logger.info("MongoDB connection closed.")
        except Exception as exc:
            logger.warning(f"Error closing MongoDB connection: {exc}")
        finally:
            _client = None
            _database = None
            _indexes_ensured = False
