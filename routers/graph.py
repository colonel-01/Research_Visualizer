"""
routers/graph.py — FastAPI router for Neo4j graph analytics.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from utils.logger import logger

from services.graph_service import (
    get_author_collaborations,
    get_author_network,
    get_citation_network,
    get_influential_authors,
    get_influential_papers,
    get_multihop_traversal,
    get_node_neighborhood,
    get_related_papers,
    get_research_clusters,
    get_shortest_path,
)

router = APIRouter(prefix="/graph", tags=["Graph"])


@router.get("/citations/{paper_id}")
def citation_network_endpoint(
    paper_id: str,
    depth: int = Query(2, ge=1, le=4, description="Traversal depth"),
):
    """Return the citation network around a paper (nodes + edges for visualisation)."""
    return get_citation_network(paper_id, depth=depth)


@router.get("/collaborations/{author_id}")
def author_collaborations_endpoint(author_id: str):
    """Return the collaboration graph for an author."""
    return get_author_collaborations(author_id)


@router.get("/related/{paper_id}")
def related_papers_endpoint(
    paper_id: str,
    limit: int = Query(10, ge=1, le=50),
):
    """Return papers linked by explicit Qdrant-scored cosine similarities."""
    return {"paper_id": paper_id, "related": get_related_papers(paper_id, limit=limit)}


@router.get("/path")
def shortest_path_endpoint(
    paper_id_1: str = Query(...),
    paper_id_2: str = Query(...),
):
    """Return the shortest citation path between two papers."""
    path = get_shortest_path(paper_id_1, paper_id_2)
    return {"from": paper_id_1, "to": paper_id_2, "path": path, "length": len(path)}


@router.get("/influential")
def influential_papers_endpoint(
    topic: str = Query(..., description="Topic name"),
    limit: int = Query(10, ge=1, le=50),
):
    """Return the most-cited papers in a research topic."""
    return get_influential_papers(topic, limit=limit)


@router.get("/clusters")
def research_clusters_endpoint(
    topic: str = Query(..., description="Topic name"),
):
    """Return research clusters within a topic, grouped by methodology."""
    return get_research_clusters(topic)


@router.get("/author-network")
def author_network_endpoint(
    topic: str = Query(..., description="Topic name"),
):
    """Return the author collaboration network for a research topic."""
    return get_author_network(topic)


@router.get("/influential-authors")
def influential_authors_endpoint(
    topic: Optional[str] = Query(None, description="Optional topic name filter"),
    limit: int = Query(10, ge=1, le=50),
):
    """Identify influential authors by paper volume and total citation impact."""
    return get_influential_authors(topic=topic, limit=limit)


@router.get("/traversal/{paper_id}")
def multihop_traversal_endpoint(
    paper_id: str,
    max_hops: int = Query(2, ge=1, le=4, description="Maximum traversal depth"),
    limit: int = Query(50, ge=1, le=200, description="Max elements to return"),
    node_types: Optional[List[str]] = Query(
        None, description="Optional labels to include (Paper, Author, Topic)"
    ),
):
    """Explore multi-hop relationships radiating from a paper across the graph."""
    if node_types and any(item not in {"Paper", "Author", "Topic"} for item in node_types):
        raise HTTPException(status_code=422, detail="node_types must be Paper, Author, or Topic")
    return get_multihop_traversal(
        paper_id,
        max_hops=max_hops,
        limit=limit,
        node_types=node_types,
    )


@router.get("/neighborhood")
def node_neighborhood_endpoint(
    node_type: str = Query(..., pattern="^(Paper|Author|Topic)$"),
    node_key: str = Query(..., min_length=1, max_length=300),
    max_hops: int = Query(1, ge=1, le=4),
    limit: int = Query(100, ge=1, le=200),
    node_types: Optional[List[str]] = Query(
        None, description="Optional labels to include (Paper, Author, Topic)"
    ),
):
    """Return a bounded neighborhood around a stable Paper, Author, or Topic key."""
    if node_types and any(item not in {"Paper", "Author", "Topic"} for item in node_types):
        raise HTTPException(status_code=422, detail="node_types must be Paper, Author, or Topic")
    return get_node_neighborhood(
        node_type,
        node_key,
        max_hops=max_hops,
        limit=limit,
        node_types=node_types,
    )
