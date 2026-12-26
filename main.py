"""
main.py — FastAPI application entry-point for ResearchGraph.
"""

from __future__ import annotations

import os
import sys
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from utils.logger import configure_logging, logger

from config import settings

# ── Logging setup ─────────────────────────────────────────────────────────────
configure_logging(log_level=settings.log_level)


# ── Lifespan (startup / shutdown) ─────────────────────────────────────────────
def _check(name: str, ping) -> None:
    try:
        if ping():
            logger.info(f"✓ {name} — connected")
        else:
            logger.warning(f"✗ {name} — not reachable (check connection settings)")
    except Exception as exc:  # noqa: BLE001
        logger.error(f"{name} startup check failed: {exc}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Ping all databases on startup and close connections on shutdown."""
    import asyncio

    from database.mongodb import ping_mongodb
    from database.neo4j import ping_neo4j
    from database.qdrant import ping_qdrant
    from services.embedding_service import warm_up

    logger.info("=== ResearchGraph starting up ===")
    # The three cloud pings are independent: run them concurrently, off the
    # event loop, instead of one after another.
    await asyncio.gather(
        asyncio.to_thread(_check, "MongoDB", ping_mongodb),
        asyncio.to_thread(_check, "Qdrant", ping_qdrant),
        asyncio.to_thread(_check, "Neo4j", ping_neo4j),
    )
    # Load the embedding model in the background so the first search/RAG
    # request doesn't pay the multi-second model load (and hit UI timeouts).
    warmup_task = asyncio.create_task(asyncio.to_thread(warm_up))
    logger.info("=== ResearchGraph ready ===")
    yield

    # ── Shutdown ──────────────────────────────────────────────────────────────
    logger.info("=== ResearchGraph shutting down ===")
    warmup_task.cancel()
    for module, fn in (
        ("database.mongodb", "close_mongodb"),
        ("database.qdrant", "close_qdrant"),
        ("database.neo4j", "close_neo4j"),
        ("services.provider_http", "close_http_client"),
    ):
        try:
            getattr(__import__(module, fromlist=[fn]), fn)()
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"Error during shutdown ({module}.{fn}): {exc}")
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
from routers.scholar import router as scholar_router

API_PREFIX = "/api"

api = APIRouter(prefix=API_PREFIX)
for _router in (
    papers_router,
    users_router,
    authors_router,
    topics_router,
    bookmarks_router,
    search_router,
    graph_router,
    recommendations_router,
    rag_router,
    discovery_router,
    scholar_router,
):
    api.include_router(_router)


# ── Database outage -> 503 (instead of a generic 500) ──────────────────────────
def _unavailable_types() -> tuple:
    types: list = []
    try:
        from pymongo.errors import ConnectionFailure

        types.append(ConnectionFailure)
    except ImportError:
        pass
    try:
        from neo4j.exceptions import AuthError, ServiceUnavailable

        types.extend([ServiceUnavailable, AuthError])
    except ImportError:
        pass
    return tuple(types)


for _exc_type in _unavailable_types():
    @app.exception_handler(_exc_type)
    async def _db_unavailable_handler(request: Request, exc: Exception):
        logger.error(f"Database unavailable during {request.url.path}: {exc}")
        detail = "A database is temporarily unavailable. Please retry shortly."
        if type(exc).__module__.startswith("neo4j") or "Neo4j" in type(exc).__name__:
            from database.neo4j import describe_neo4j_error

            detail = describe_neo4j_error(exc)
        return JSONResponse(status_code=503, content={"detail": detail})


# ── Health check ──────────────────────────────────────────────────────────────
@api.get("/health", tags=["Health"])
@app.get("/health", tags=["Health"], include_in_schema=False)
def health_check():
    """Return the status of all three databases."""
    from database.mongodb import ping_mongodb
    from database.qdrant import ping_qdrant
    from database.neo4j import describe_neo4j_error, ping_neo4j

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
    issues = {}
    if not neo4j_ok:
        from database.neo4j import neo4j_last_error

        last = neo4j_last_error()
        issues["neo4j"] = describe_neo4j_error(Exception(last)) if last else "Neo4j is not reachable."
    return {
        "issues": issues,
        "status": overall,
        "databases": {
            "mongodb": "up" if mongo_ok else "down",
            "qdrant": "up" if qdrant_ok else "down",
            "neo4j": "up" if neo4j_ok else "down",
        },
        "version": "1.0.0",
        "environment": settings.environment,
    }


app.include_router(api)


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


def _root_response():
    dist_index = os.path.join(frontend_dist_dir, "index.html")
    if os.path.exists(dist_index):
        return FileResponse(dist_index)
    index_file = os.path.join(static_dir, "index.html")
    if os.path.exists(index_file):
        return FileResponse(index_file)
    return {
        "message": "Welcome to ResearchGraph API",
        "api": API_PREFIX,
        "docs": "/docs",
        "visualizer": "/visualizer",
        "health": f"{API_PREFIX}/health",
        "version": "1.0.0",
    }


@app.get("/", tags=["Root"])
def root():
    return _root_response()


# SPA fallback: client-side routes like /papers/<id> or /recommendations must
# serve the React app on refresh. Registered last, so real routes win.
@app.get("/{full_path:path}", include_in_schema=False)
def spa_fallback(full_path: str):
    first = full_path.split("/", 1)[0]
    if first in {"api", "docs", "redoc", "openapi.json", "static", "assets"}:
        return JSONResponse(status_code=404, content={"detail": "Not Found"})
    dist_index = os.path.join(frontend_dist_dir, "index.html")
    if os.path.exists(dist_index):
        return FileResponse(dist_index)
    return JSONResponse(status_code=404, content={"detail": "Not Found"})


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
