"""
services/graph_service.py — Cypher-based graph analytics over Neo4j.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from utils.logger import logger

from database.neo4j import get_neo4j_session


def get_citation_network(paper_id: str, depth: int = 2) -> Dict[str, Any]:
    """
    Return a nodes/edges structure for visualising citation relationships
    up to `depth` hops away from `paper_id`.
    """
    nodes: Dict[str, dict] = {}
    edges: List[dict] = []

    try:
        with get_neo4j_session() as session:
            result = session.run(
                """
                MATCH path = (p:Paper {paper_id: $paper_id})-[:CITES*1..$depth]-(related:Paper)
                UNWIND nodes(path) AS n
                UNWIND relationships(path) AS r
                RETURN DISTINCT
                    n.paper_id AS node_id,
                    n.title AS title,
                    n.year AS year,
                    n.citation_count AS citation_count,
                    startNode(r).paper_id AS src,
                    endNode(r).paper_id AS tgt
                """,
                paper_id=paper_id,
                depth=depth,
            )
            for record in result:
                nid = record["node_id"]
                if nid and nid not in nodes:
                    nodes[nid] = {
                        "id": nid,
                        "title": record["title"] or "",
                        "year": record["year"],
                        "citation_count": record["citation_count"] or 0,
                    }
                if record["src"] and record["tgt"]:
                    edges.append(
                        {"source": record["src"], "target": record["tgt"], "type": "CITES"}
                    )
    except Exception as exc:
        logger.warning(f"get_citation_network failed for {paper_id}: {exc}")

    # Ensure the root node is always present
    if paper_id not in nodes:
        nodes[paper_id] = {"id": paper_id, "title": "", "year": None, "citation_count": 0}

    return {"nodes": list(nodes.values()), "edges": edges}


def get_author_collaborations(author_id: str) -> Dict[str, Any]:
    """Return a graph of authors who have co-authored papers with `author_id`."""
    nodes: Dict[str, dict] = {}
    edges: List[dict] = []

    try:
        with get_neo4j_session() as session:
            result = session.run(
                """
                MATCH (a:Author {author_id: $author_id})-[:WROTE]->(p:Paper)<-[:WROTE]-(co:Author)
                WHERE co.author_id <> $author_id
                RETURN DISTINCT
                    co.author_id AS co_id,
                    p.paper_id AS paper_id,
                    p.title AS paper_title
                """,
                author_id=author_id,
            )
            for record in result:
                co_id = record["co_id"]
                if co_id and co_id not in nodes:
                    nodes[co_id] = {"id": co_id}
                if co_id:
                    edges.append(
                        {
                            "source": author_id,
                            "target": co_id,
                            "paper_id": record["paper_id"],
                            "paper_title": record["paper_title"],
                        }
                    )
    except Exception as exc:
        logger.warning(f"get_author_collaborations failed for {author_id}: {exc}")

    nodes[author_id] = {"id": author_id, "is_root": True}
    return {"nodes": list(nodes.values()), "edges": edges}


def get_related_papers(paper_id: str, limit: int = 10) -> List[str]:
    """
    Return paper IDs related to `paper_id` via direct RELATED_TO links,
    shared topics, shared methodology, or co-citation in Neo4j.
    """
    related: List[str] = []
    try:
        with get_neo4j_session() as session:
            result = session.run(
                """
                MATCH (p:Paper {paper_id: $paper_id})
                OPTIONAL MATCH (p)-[:RELATED_TO]->(rel:Paper)
                OPTIONAL MATCH (p)-[:BELONGS_TO]->(t:Topic)<-[:BELONGS_TO]-(t_rel:Paper)
                WHERE t_rel.paper_id <> $paper_id
                OPTIONAL MATCH (p)-[:USES_METHOD]->(m:Methodology)<-[:USES_METHOD]-(m_rel:Paper)
                WHERE m_rel.paper_id <> $paper_id
                WITH coalesce(rel.paper_id, t_rel.paper_id, m_rel.paper_id) AS candidate_id,
                     count(t_rel) + count(m_rel) + (case when rel is not null then 3 else 0 end) AS relevance
                WHERE candidate_id IS NOT NULL AND candidate_id <> $paper_id
                RETURN candidate_id
                ORDER BY relevance DESC
                LIMIT $limit
                """,
                paper_id=paper_id,
                limit=limit,
            )
            related = [r["candidate_id"] for r in result if r["candidate_id"]]
    except Exception as exc:
        logger.warning(f"get_related_papers failed for {paper_id}: {exc}")
    return related


def get_shortest_path(paper_id_1: str, paper_id_2: str) -> List[str]:
    """Return the paper_ids along the shortest citation path between two papers."""
    path_ids: List[str] = []
    try:
        with get_neo4j_session() as session:
            result = session.run(
                """
                MATCH path = shortestPath(
                    (p1:Paper {paper_id: $paper_id_1})-[:CITES*]-(p2:Paper {paper_id: $paper_id_2})
                )
                UNWIND nodes(path) AS n
                RETURN n.paper_id AS pid
                """,
                paper_id_1=paper_id_1,
                paper_id_2=paper_id_2,
            )
            path_ids = [r["pid"] for r in result if r["pid"]]
    except Exception as exc:
        logger.warning(
            f"get_shortest_path failed between {paper_id_1} and {paper_id_2}: {exc}"
        )
    return path_ids


def get_influential_papers(topic: str, limit: int = 10) -> List[Dict[str, Any]]:
    """Return the most-cited papers in a given topic (by in-degree in Neo4j)."""
    papers: List[dict] = []
    try:
        with get_neo4j_session() as session:
            result = session.run(
                """
                MATCH (t:Topic {name: $topic})<-[:BELONGS_TO]-(p:Paper)
                WITH p, p.citation_count AS citations
                ORDER BY citations DESC
                LIMIT $limit
                RETURN p.paper_id AS paper_id, p.title AS title,
                       p.year AS year, citations
                """,
                topic=topic,
                limit=limit,
            )
            for r in result:
                papers.append(
                    {
                        "paper_id": r["paper_id"],
                        "title": r["title"],
                        "year": r["year"],
                        "citation_count": r["citations"],
                    }
                )
    except Exception as exc:
        logger.warning(f"get_influential_papers failed for topic '{topic}': {exc}")
    return papers


def get_research_clusters(topic: str) -> Dict[str, Any]:
    """
    Return clusters of papers related to a topic.
    Groups papers by shared methodology or dataset.
    """
    clusters: Dict[str, list] = {}
    try:
        with get_neo4j_session() as session:
            # Group by methodology
            result = session.run(
                """
                MATCH (t:Topic {name: $topic})<-[:BELONGS_TO]-(p:Paper)-[:USES_METHOD]->(m:Methodology)
                RETURN m.name AS cluster_name, collect(p.paper_id) AS paper_ids
                LIMIT 20
                """,
                topic=topic,
            )
            for r in result:
                clusters[r["cluster_name"]] = r["paper_ids"]
    except Exception as exc:
        logger.warning(f"get_research_clusters failed for topic '{topic}': {exc}")
    return {"topic": topic, "clusters": clusters}


def get_author_network(topic: str) -> Dict[str, Any]:
    """Return the author collaboration network within a research topic."""
    nodes: Dict[str, dict] = {}
    edges: List[dict] = []
    try:
        with get_neo4j_session() as session:
            result = session.run(
                """
                MATCH (t:Topic {name: $topic})<-[:BELONGS_TO]-(p:Paper)<-[:WROTE]-(a:Author)
                WITH a, collect(p.paper_id) AS papers
                MATCH (a)-[:WROTE]->(p2:Paper)<-[:WROTE]-(co:Author)
                WHERE co.author_id <> a.author_id
                RETURN DISTINCT a.author_id AS a_id, co.author_id AS co_id,
                       size(papers) AS paper_count
                LIMIT 200
                """,
                topic=topic,
            )
            for r in result:
                a_id = r["a_id"]
                co_id = r["co_id"]
                if a_id and a_id not in nodes:
                    nodes[a_id] = {"id": a_id, "paper_count": r["paper_count"]}
                if co_id and co_id not in nodes:
                    nodes[co_id] = {"id": co_id, "paper_count": 0}
                if a_id and co_id:
                    edges.append({"source": a_id, "target": co_id})
    except Exception as exc:
        logger.warning(f"get_author_network failed for topic '{topic}': {exc}")
    return {"topic": topic, "nodes": list(nodes.values()), "edges": edges}


def get_influential_authors(topic: Optional[str] = None, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Identify influential authors by total citations and paper volume,
    optionally restricted to a specific research topic.
    """
    authors: List[Dict[str, Any]] = []
    try:
        with get_neo4j_session() as session:
            if topic:
                query = """
                MATCH (t:Topic {name: $topic})<-[:BELONGS_TO]-(p:Paper)<-[:WROTE]-(a:Author)
                WITH a, count(DISTINCT p) AS papers_authored, coalesce(sum(p.citation_count), 0) AS total_citations
                ORDER BY total_citations DESC, papers_authored DESC
                LIMIT $limit
                RETURN a.author_id AS author_id, papers_authored, total_citations
                """
                result = session.run(query, topic=topic, limit=limit)
            else:
                query = """
                MATCH (a:Author)-[:WROTE]->(p:Paper)
                WITH a, count(DISTINCT p) AS papers_authored, coalesce(sum(p.citation_count), 0) AS total_citations
                ORDER BY total_citations DESC, papers_authored DESC
                LIMIT $limit
                RETURN a.author_id AS author_id, papers_authored, total_citations
                """
                result = session.run(query, limit=limit)

            for r in result:
                authors.append(
                    {
                        "author_id": r["author_id"],
                        "papers_authored": r["papers_authored"],
                        "total_citations": r["total_citations"],
                    }
                )
    except Exception as exc:
        logger.warning(f"get_influential_authors failed: {exc}")
    return authors


def get_multihop_traversal(
    start_paper_id: str,
    max_hops: int = 2,
    limit: int = 50,
) -> Dict[str, Any]:
    """
    Explore multi-hop relationships radiating from a paper across citations,
    topics, authors, methodologies, and datasets.
    """
    nodes: Dict[str, dict] = {}
    edges: List[dict] = []
    try:
        with get_neo4j_session() as session:
            result = session.run(
                """
                MATCH path = (p:Paper {paper_id: $paper_id})-[*1..$max_hops]-(target)
                UNWIND nodes(path) AS n
                UNWIND relationships(path) AS r
                WITH DISTINCT n, r
                LIMIT $limit
                RETURN
                    labels(n) AS labels,
                    properties(n) AS props,
                    id(n) AS node_id,
                    type(r) AS rel_type,
                    id(startNode(r)) AS src_id,
                    id(endNode(r)) AS tgt_id
                """,
                paper_id=start_paper_id,
                max_hops=max_hops,
                limit=limit,
            )
            for r in result:
                nid = str(r["node_id"])
                if nid not in nodes:
                    labels = r["labels"]
                    props = r["props"]
                    label = labels[0] if labels else "Node"
                    display_name = props.get("title") or props.get("name") or props.get("paper_id") or props.get("author_id") or nid
                    nodes[nid] = {
                        "id": nid,
                        "label": label,
                        "name": display_name,
                        "properties": props,
                    }
                edges.append(
                    {
                        "source": str(r["src_id"]),
                        "target": str(r["tgt_id"]),
                        "type": r["rel_type"],
                    }
                )
    except Exception as exc:
        logger.warning(f"get_multihop_traversal failed for {start_paper_id}: {exc}")

    return {"nodes": list(nodes.values()), "edges": edges}

