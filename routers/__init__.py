"""
Routers package for ResearchGraph FastAPI backend.
"""

from routers.authors import router as authors_router
from routers.bookmarks import router as bookmarks_router
from routers.discovery import router as discovery_router
from routers.graph import router as graph_router
from routers.papers import router as papers_router
from routers.rag import router as rag_router
from routers.recommendations import router as recommendations_router
from routers.search import router as search_router
from routers.topics import router as topics_router
from routers.users import router as users_router

__all__ = [
    "authors_router",
    "bookmarks_router",
    "discovery_router",
    "graph_router",
    "papers_router",
    "rag_router",
    "recommendations_router",
    "search_router",
    "topics_router",
    "users_router",
]
