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

def _model_chain(primary: str, fallbacks: str) -> list[str]:
    chain: list[str] = []
    for name in [primary, *fallbacks.split(",")]:
        name = name.strip()
        if name and name not in chain:
            chain.append(name)
    return chain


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
        # Empty = the server's home database (Aura names it after the instance id)
        neo4j_database: str = Field(default="")

        # ── Groq LLM ─────────────────────────────────────────────────────────────
        groq_api_key: str = Field(default="")
        groq_model: str = Field(default="openai/gpt-oss-20b")
        groq_fallback_models: str = Field(
            default="qwen/qwen3.8-27b,openai/gpt-oss-120b",
            description="Comma-separated models tried when the primary is rate-limited/unavailable",
        )
        groq_timeout: float = Field(default=60.0)
        llm_max_tokens_answer: int = Field(default=1024)
        llm_max_tokens_summary: int = Field(default=800)
        llm_max_tokens_compare: int = Field(default=1400)

        # ── OpenAlex discovery ───────────────────────────────────────────────────
        openalex_api_key: str = Field(default="")
        # Optional contact email: puts OpenAlex requests in the faster "polite pool"
        contact_email: str = Field(default="")

        # ── Application ──────────────────────────────────────────────────────────
        secret_key: str = Field(default="change-me-in-production")
        environment: str = Field(default="development")
        log_level: str = Field(default="INFO")
        cors_origins: str = Field(
            default="http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000",
            description="Comma-separated list of allowed CORS origins",
        )

        # ── Sentence Transformers ─────────────────────────────────────────────────
        embedding_model: str = Field(default="sentence-transformers/all-MiniLM-L6-v2")
        vector_size: int = Field(default=384)
        # all-MiniLM-L6-v2 cosine: clearly related papers score ~0.5-0.65, so
        # 0.82 produced no RELATED_TO edges at all
        graph_similarity_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
        graph_similarity_max_neighbors: int = Field(default=10, ge=1, le=100)
        embedding_batch_size: int = Field(default=64, ge=1, le=512)
        embedding_threads: int = Field(default=4, ge=1, le=64)

        def groq_model_chain(self) -> list[str]:
            return _model_chain(self.groq_model, self.groq_fallback_models)

        def cors_origin_list(self) -> list[str]:
            return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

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
            self.neo4j_database = os.getenv("NEO4J_DATABASE", "")
            self.groq_api_key = os.getenv("GROQ_API_KEY", "")
            self.groq_model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
            self.groq_fallback_models = os.getenv(
                "GROQ_FALLBACK_MODELS", "qwen/qwen3.8-27b,openai/gpt-oss-120b"
            )
            self.groq_timeout = float(os.getenv("GROQ_TIMEOUT", "60"))
            self.llm_max_tokens_answer = int(os.getenv("LLM_MAX_TOKENS_ANSWER", "1024"))
            self.llm_max_tokens_summary = int(os.getenv("LLM_MAX_TOKENS_SUMMARY", "800"))
            self.llm_max_tokens_compare = int(os.getenv("LLM_MAX_TOKENS_COMPARE", "1400"))
            self.openalex_api_key = os.getenv("OPENALEX_API_KEY", "")
            self.contact_email = os.getenv("CONTACT_EMAIL", "")
            self.secret_key = os.getenv("SECRET_KEY", "change-me-in-production")
            self.environment = os.getenv("ENVIRONMENT", "development")
            self.log_level = os.getenv("LOG_LEVEL", "INFO")
            self.cors_origins = os.getenv(
                "CORS_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000",
            )
            self.embedding_model = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
            self.vector_size = int(os.getenv("VECTOR_SIZE", "384"))
            self.graph_similarity_threshold = float(os.getenv("GRAPH_SIMILARITY_THRESHOLD", "0.5"))
            self.graph_similarity_max_neighbors = int(os.getenv("GRAPH_SIMILARITY_MAX_NEIGHBORS", "10"))
            self.embedding_batch_size = int(os.getenv("EMBEDDING_BATCH_SIZE", "64"))
            self.embedding_threads = int(os.getenv("EMBEDDING_THREADS", "4"))

        def groq_model_chain(self) -> list[str]:
            return _model_chain(self.groq_model, self.groq_fallback_models)

        def cors_origin_list(self) -> list[str]:
            return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


# Convenience singleton exported for the whole app
settings: Settings = get_settings()
