"""
main.py — FastAPI application entry-point for ResearchGraph.
"""

from __future__ import annotations

import os
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from utils.logger import configure_logging, logger

from config import settings

# ── Logging setup ─────────────────────────────────────────────────────────────
configure_logging(log_level=settings.log_level)


# ── Lifespan (startup / shutdown) ─────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Ping all databases on startup and close connections on shutdown."""
    logger.info("=== ResearchGraph starting up ===")

    # MongoDB
    try:
        from database.mongodb import get_db, ping_mongodb

        if ping_mongodb():
            logger.info("✓ MongoDB — connected")
        else:
            logger.warning("✗ MongoDB — not reachable (check MONGODB_URI)")
    except Exception as exc:
        logger.error(f"MongoDB startup check failed: {exc}")

    # Qdrant
    try:
        from database.qdrant import ping_qdrant

        if ping_qdrant():
            logger.info("✓ Qdrant — connected")
        else:
            logger.warning("✗ Qdrant — not reachable (check connection settings)")
    except Exception as exc:
        logger.error(f"Qdrant startup check failed: {exc}")

    # Neo4j
    try:
        from database.neo4j import ping_neo4j

        if ping_neo4j():
            logger.info("✓ Neo4j — connected")
        else:
            logger.warning("✗ Neo4j — not reachable (check connection settings)")
    except Exception as exc:
        logger.error(f"Neo4j startup check failed: {exc}")

    logger.info("=== ResearchGraph ready ===")
    yield

    # ── Shutdown ──────────────────────────────────────────────────────────────
    logger.info("=== ResearchGraph shutting down ===")
    try:
        from database.mongodb import close_mongodb

        close_mongodb()
    except Exception as exc:
        logger.warning(f"Error closing MongoDB: {exc}")

    try:
        from database.qdrant import close_qdrant

        close_qdrant()
    except Exception as exc:
        logger.warning(f"Error closing Qdrant: {exc}")

    try:
        from database.neo4j import close_neo4j

        close_neo4j()
    except Exception as exc:
        logger.warning(f"Error closing Neo4j: {exc}")

    logger.info("=== ResearchGraph stopped ===")


# ── Application ───────────────────────────────────────────────────────────────
app = FastAPI(
    title="ResearchGraph",
    description=(
        "Research paper visualization and discovery platform.\n\n"
        "Combines MongoDB Atlas (metadata), Qdrant (semantic search), "
        "and Neo4j (citation/collaboration graphs) with RAG-powered Q&A via Groq."
    ),
    version="1.0.0",
    contact={"name": "ResearchGraph Team"},
    license_info={"name": "MIT"},
    lifespan=lifespan,
)

# ── CORS ──────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────────────────
from routers.papers import router as papers_router
from routers.users import router as users_router
from routers.authors import router as authors_router
from routers.topics import router as topics_router
from routers.bookmarks import router as bookmarks_router
from routers.search import router as search_router
from routers.graph import router as graph_router
from routers.recommendations import router as recommendations_router
from routers.rag import router as rag_router
from routers.discovery import router as discovery_router

app.include_router(papers_router)
app.include_router(users_router)
app.include_router(authors_router)
app.include_router(topics_router)
app.include_router(bookmarks_router)
app.include_router(search_router)
app.include_router(graph_router)
app.include_router(recommendations_router)
app.include_router(rag_router)
app.include_router(discovery_router)


# ── Health check ──────────────────────────────────────────────────────────────
@app.get("/health", tags=["Health"])
def health_check():
    """Return the status of all three databases."""
    from database.mongodb import ping_mongodb
    from database.qdrant import ping_qdrant
    from database.neo4j import ping_neo4j

    mongo_ok = False
    qdrant_ok = False
    neo4j_ok = False

    try:
        mongo_ok = ping_mongodb()
    except Exception:
        pass
    try:
        qdrant_ok = ping_qdrant()
    except Exception:
        pass
    try:
        neo4j_ok = ping_neo4j()
    except Exception:
        pass

    overall = "healthy" if (mongo_ok and qdrant_ok and neo4j_ok) else "degraded"
    return {
        "status": overall,
        "databases": {
            "mongodb": "up" if mongo_ok else "down",
            "qdrant": "up" if qdrant_ok else "down",
            "neo4j": "up" if neo4j_ok else "down",
        },
        "version": "1.0.0",
        "environment": settings.environment,
    }


# ── Visualizer UI & Static Assets ───────────────────────────────────────────
base_dir = os.path.dirname(os.path.abspath(__file__))
static_dir = os.path.join(base_dir, "static")
frontend_dist_dir = os.path.join(base_dir, "frontend", "dist")
frontend_assets_dir = os.path.join(frontend_dist_dir, "assets")

if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")
if os.path.exists(frontend_assets_dir):
    app.mount("/assets", StaticFiles(directory=frontend_assets_dir), name="frontend-assets")


@app.get("/visualizer", tags=["UI"])
def visualizer():
    """Serve the standalone ResearchGraph visualizer web dashboard."""
    index_file = os.path.join(static_dir, "index.html")
    if os.path.exists(index_file):
        return FileResponse(index_file)
    return {"message": "Visualizer index.html not found."}


@app.get("/", tags=["Root"])
def root():
    dist_index = os.path.join(frontend_dist_dir, "index.html")
    if os.path.exists(dist_index):
        return FileResponse(dist_index)
    index_file = os.path.join(static_dir, "index.html")
    if os.path.exists(index_file):
        return FileResponse(index_file)
    return {
        "message": "Welcome to ResearchGraph API",
        "docs": "/docs",
        "visualizer": "/visualizer",
        "health": "/health",
        "version": "1.0.0",
    }


# ── CLI entry-point ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.environment == "development",
        log_level=settings.log_level.lower(),
    )
