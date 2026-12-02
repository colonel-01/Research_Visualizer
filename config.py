"""
config.py — centralised settings for ResearchGraph.
All values are read from environment variables (or a .env file).
"""

from __future__ import annotations

import os
from functools import lru_cache

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

try:
    from pydantic import Field
    from pydantic_settings import BaseSettings, SettingsConfigDict

    class Settings(BaseSettings):
        model_config = SettingsConfigDict(
            env_file=".env",
            env_file_encoding="utf-8",
            case_sensitive=False,
            extra="ignore",
        )

        # ── MongoDB ──────────────────────────────────────────────────────────────
        mongodb_uri: str = Field(
            default="mongodb://localhost:27017/",
            description="MongoDB connection URI (Atlas SRV or local)",
        )
        mongodb_db_name: str = Field(default="researchgraph")

        # ── Qdrant ───────────────────────────────────────────────────────────────
        qdrant_host: str = Field(default="localhost")
        qdrant_port: int = Field(default=6333)
        qdrant_api_key: str = Field(default="")
        qdrant_url: str = Field(default="")

        # ── Neo4j ────────────────────────────────────────────────────────────────
        neo4j_uri: str = Field(default="bolt://localhost:7687")
        neo4j_user: str = Field(default="neo4j")
        neo4j_password: str = Field(default="password")

        # ── Groq LLM ─────────────────────────────────────────────────────────────
        groq_api_key: str = Field(default="")

        # ── OpenAlex discovery ───────────────────────────────────────────────────
        openalex_api_key: str = Field(default="")

        # ── Application ──────────────────────────────────────────────────────────
        secret_key: str = Field(default="change-me-in-production")
        environment: str = Field(default="development")
        log_level: str = Field(default="INFO")

        # ── Sentence Transformers ─────────────────────────────────────────────────
        embedding_model: str = Field(default="sentence-transformers/all-MiniLM-L6-v2")
        vector_size: int = Field(default=384)
        graph_similarity_threshold: float = Field(default=0.82, ge=0.0, le=1.0)
        graph_similarity_max_neighbors: int = Field(default=10, ge=1, le=100)

except ImportError:
    # Graceful fallback when pydantic-settings is not yet installed in host environment
    class Settings:  # type: ignore
        def __init__(self):
            self.mongodb_uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017/")
            self.mongodb_db_name = os.getenv("MONGODB_DB_NAME", "researchgraph")
            self.qdrant_host = os.getenv("QDRANT_HOST", "localhost")
            self.qdrant_port = int(os.getenv("QDRANT_PORT", "6333"))
            self.qdrant_api_key = os.getenv("QDRANT_API_KEY", "")
            self.qdrant_url = os.getenv("QDRANT_URL", "")
            self.neo4j_uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
            self.neo4j_user = os.getenv("NEO4J_USER", "neo4j")
            self.neo4j_password = os.getenv("NEO4J_PASSWORD", "password")
            self.groq_api_key = os.getenv("GROQ_API_KEY", "")
            self.openalex_api_key = os.getenv("OPENALEX_API_KEY", "")
            self.secret_key = os.getenv("SECRET_KEY", "change-me-in-production")
            self.environment = os.getenv("ENVIRONMENT", "development")
            self.log_level = os.getenv("LOG_LEVEL", "INFO")
            self.embedding_model = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
            self.vector_size = int(os.getenv("VECTOR_SIZE", "384"))
            self.graph_similarity_threshold = float(os.getenv("GRAPH_SIMILARITY_THRESHOLD", "0.82"))
            self.graph_similarity_max_neighbors = int(os.getenv("GRAPH_SIMILARITY_MAX_NEIGHBORS", "10"))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


# Convenience singleton exported for the whole app
settings: Settings = get_settings()
