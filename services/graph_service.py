"""
services/graph_service.py — Cypher-based graph analytics over Neo4j.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from utils.logger import logger

from database.neo4j import get_neo4j_session

try:
    from neo4j.exceptions import AuthError as _Neo4jAuthError, ServiceUnavailable as _Neo4jDown
except ImportError:  # pragma: no cover
    _Neo4jAuthError = _Neo4jDown = ()  # type: ignore


def _raise_if_unreachable(exc: Exception) -> None:
    """Query errors degrade to empty results, but "Neo4j is unreachable" must
    surface (as a 503 with a reason) instead of a misleading empty graph."""
    if _Neo4jDown and isinstance(exc, (_Neo4jDown, _Neo4jAuthError)):
        raise exc


def _stable_node_id(label: str, props: Dict[str, Any]) -> Optional[str]:
    candidates = {
        "Paper": props.get("paper_id"),
        "Author": props.get("author_key") or props.get("author_id"),
        "Topic": props.get("topic_key") or props.get("name"),
    }
    value = candidates.get(label) or props.get("name")
    return str(value) if value is not None else None


def _graph_node(labels: List[str], props: Dict[str, Any], node_id: Optional[str]) -> Optional[dict]:
    label = next((name for name in ("Paper", "Author", "Topic") if name in labels), labels[0] if labels else "Node")
    stable_id = node_id or _stable_node_id(label, props)
    if not stable_id:
        return None
    return {
        "id": stable_id,
        "label": label,
        "name": props.get("title") or props.get("name") or stable_id,
        "title": props.get("title"),
        "properties": props,
    }


def get_node_neighborhood(
    node_type: str,
    node_key: str,
    *,
    max_hops: int = 2,
    limit: int = 100,
    node_types: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Return persisted graph nodes and edges around a stable node key."""
    allowed_types = set(node_types or ["Paper", "Author", "Topic"])
    nodes: Dict[str, dict] = {}
    edges: Dict[tuple, dict] = {}
    # Label-specific root match: uses the per-label indexes and can't pick a
    # Methodology/Dataset node that merely shares a name with a Topic.
    root_match = {
        "Paper": "MATCH (root:Paper {paper_id: $node_key})",
        "Author": "MATCH (root:Author) WHERE root.author_key = $node_key OR root.author_id = $node_key",
        "Topic": "MATCH (root:Topic) WHERE root.topic_key = $node_key OR root.name = $node_key",
    }.get(node_type)
    if root_match is None:
        return {"nodes": [], "edges": []}
    hops = max(1, min(int(max_hops), 4))  # validated int, safe to inline
    try:
        with get_neo4j_session() as session:
            root_records = session.run(
                f"""
                {root_match}
                RETURN labels(root) AS labels,
                       properties(root) AS props,
                       coalesce(root.paper_id, root.author_key, root.topic_key, root.name) AS node_key
                LIMIT 1
                """,
                node_key=node_key,
            )
            root_record = next(iter(root_records), None)
            if root_record is None:
                return {"nodes": [], "edges": []}

            root_node = _graph_node(
                root_record["labels"], root_record["props"], root_record["node_key"]
            )
            if root_node:
                nodes[root_node["id"]] = root_node

            records = session.run(
                f"""
                {root_match}
                WITH root LIMIT 1
                MATCH path = (root)-[*1..{hops}]-(target)
                WHERE all(r IN relationships(path) WHERE type(r) IN $relationship_types)
                RETURN
                    [n IN nodes(path) | {{
                        labels: labels(n),
                        props: properties(n),
                        node_key: coalesce(n.paper_id, n.author_key, n.topic_key, n.name)
                    }}] AS path_nodes,
                    [r IN relationships(path) | {{
                        type: type(r),
                        source: coalesce(startNode(r).paper_id, startNode(r).author_key, startNode(r).topic_key, startNode(r).name),
                        target: coalesce(endNode(r).paper_id, endNode(r).author_key, endNode(r).topic_key, endNode(r).name),
                        props: properties(r)
                    }}] AS path_edges
                LIMIT $limit
                """,
                node_key=node_key,
                limit=limit,
                relationship_types=["AUTHORED", "HAS_TOPIC", "CITES", "RELATED_TO"],
            )
            for record in records:
                for item in record["path_nodes"]:
                    node = _graph_node(item["labels"], item["props"], item["node_key"])
                    if node and (node["label"] in allowed_types or node["id"] == (root_node or {}).get("id")):
                        nodes[node["id"]] = node
                for item in record["path_edges"]:
                    source = str(item["source"]) if item["source"] is not None else None
                    target = str(item["target"]) if item["target"] is not None else None
                    if source and target and source in nodes and target in nodes:
                        edge = {
                            "source": source,
                            "target": target,
                            "type": item["type"],
                            "properties": item["props"],
                        }
                        edges[(source, target, item["type"])] = edge
    except Exception as exc:
        _raise_if_unreachable(exc)
        logger.warning(f"get_node_neighborhood failed for {node_type} {node_key}: {exc}")

    return {"nodes": list(nodes.values()), "edges": list(edges.values())}


def get_citation_network(paper_id: str, depth: int = 2) -> Dict[str, Any]:
    """
    Return a nodes/edges structure for visualising citation relationships
    up to `depth` hops away from `paper_id`.
    """
    nodes: Dict[str, dict] = {}
    edges: Dict[tuple, dict] = {}
    try:
        with get_neo4j_session() as session:
            root_result = session.run(
                """
                MATCH (p:Paper {paper_id: $paper_id})
                RETURN properties(p) AS props
                """,
                paper_id=paper_id,
            )
            root_record = next(iter(root_result), None)
            if root_record is None:
                return {"nodes": [], "edges": []}
            root = _graph_node(["Paper"], root_record["props"], paper_id)
            if root:
                nodes[paper_id] = root

            hops = max(1, min(int(depth), 4))
            result = session.run(
                f"""
                MATCH path = (p:Paper {{paper_id: $paper_id}})-[:CITES*1..{hops}]-(related:Paper)
                RETURN
                    [n IN nodes(path) | {{props: properties(n), node_key: n.paper_id}}] AS path_nodes,
                    [r IN relationships(path) | {{
                        source: startNode(r).paper_id,
                        target: endNode(r).paper_id,
                        type: type(r),
                        props: properties(r)
                    }}] AS path_edges
                LIMIT 200
                """,
                paper_id=paper_id,
            )
            for record in result:
                for item in record["path_nodes"]:
                    node = _graph_node(["Paper"], item["props"], item["node_key"])
                    if node:
                        nodes[node["id"]] = node
                for item in record["path_edges"]:
                    edge = {
                        "source": item["source"],
                        "target": item["target"],
                        "type": item["type"],
                        "properties": item["props"],
                    }
                    edges[(edge["source"], edge["target"], edge["type"])] = edge
    except Exception as exc:
        _raise_if_unreachable(exc)
        logger.warning(f"get_citation_network failed for {paper_id}: {exc}")
    return {"nodes": list(nodes.values()), "edges": list(edges.values())}


def get_author_collaborations(author_id: str) -> Dict[str, Any]:
    """Return a graph of authors who have co-authored papers with `author_id`."""
    nodes: Dict[str, dict] = {}
    edges: List[dict] = []

    try:
        with get_neo4j_session() as session:
            result = session.run(
                """
                MATCH (a:Author)-[:AUTHORED]->(p:Paper)<-[:AUTHORED]-(co:Author)
                WHERE (a.author_id = $author_id OR a.author_key = $author_id)
                  AND co.author_id <> a.author_id
                RETURN DISTINCT
                    a.author_key AS root_id,
                    a.name AS root_name,
                    co.author_key AS co_id,
                    co.name AS co_name,
                    p.paper_id AS paper_id,
                    p.title AS paper_title
                """,
                author_id=author_id,
            )
            for record in result:
                root_id = record["root_id"] or author_id
                if root_id not in nodes:
                    nodes[root_id] = {
                        "id": root_id,
                        "label": "Author",
                        "name": record.get("root_name") or author_id,
                        "is_root": True,
                    }
                co_id = record["co_id"]
                if co_id and co_id not in nodes:
                    nodes[co_id] = {"id": co_id, "label": "Author", "name": record["co_name"]}
                if co_id:
                    edges.append(
                        {
                            "source": root_id,
                            "target": co_id,
                            "type": "COAUTHORED_ON",
                            "paper_id": record["paper_id"],
                            "paper_title": record["paper_title"],
                        }
                    )
    except Exception as exc:
        _raise_if_unreachable(exc)
        logger.warning(f"get_author_collaborations failed for {author_id}: {exc}")

    if not nodes:
        nodes[author_id] = {"id": author_id, "label": "Author", "name": author_id, "is_root": True}
    return {"nodes": list(nodes.values()), "edges": edges}


def get_related_papers(paper_id: str, limit: int = 10) -> List[str]:
    """
    Return paper IDs connected by an explicit Qdrant-scored RELATED_TO edge.
    """
    related: List[str] = []
    try:
        with get_neo4j_session() as session:
            result = session.run(
                """
                MATCH (p:Paper {paper_id: $paper_id})-[r:RELATED_TO]-(related:Paper)
                RETURN related.paper_id AS candidate_id, max(r.score) AS score
                ORDER BY score DESC
                LIMIT $limit
                """,
                paper_id=paper_id,
                limit=limit,
            )
            related = [r["candidate_id"] for r in result if r["candidate_id"]]
    except Exception as exc:
        _raise_if_unreachable(exc)
        logger.warning(f"get_related_papers failed for {paper_id}: {exc}")
    return related


def get_shortest_path(paper_id_1: str, paper_id_2: str) -> List[str]:
    """Return the paper_ids along the shortest citation path between two papers."""
    path_ids: List[str] = []
    if paper_id_1 == paper_id_2:
        return [paper_id_1]
    try:
        with get_neo4j_session() as session:
            result = session.run(
                """
                MATCH path = shortestPath(
                    (p1:Paper {paper_id: $paper_id_1})-[:CITES*..6]-(p2:Paper {paper_id: $paper_id_2})
                )
                UNWIND nodes(path) AS n
                RETURN n.paper_id AS pid
                """,
                paper_id_1=paper_id_1,
                paper_id_2=paper_id_2,
            )
            path_ids = [r["pid"] for r in result if r["pid"]]
    except Exception as exc:
        _raise_if_unreachable(exc)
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
                MATCH (t:Topic)<-[:HAS_TOPIC]-(p:Paper)
                WHERE t.topic_key = $topic_key OR t.name = $topic
                WITH p, p.citation_count AS citations
                ORDER BY citations DESC
                LIMIT $limit
                RETURN p.paper_id AS paper_id, p.title AS title,
                       p.year AS year, citations
                """,
                topic=topic,
                topic_key=" ".join(topic.split()).casefold(),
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
        _raise_if_unreachable(exc)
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
                MATCH (t:Topic)<-[:HAS_TOPIC]-(p:Paper)-[:USES_METHOD]->(m:Methodology)
                WHERE t.topic_key = $topic_key OR t.name = $topic
                RETURN m.name AS cluster_name, collect(p.paper_id) AS paper_ids
                LIMIT 20
                """,
                topic=topic,
                topic_key=" ".join(topic.split()).casefold(),
            )
            for r in result:
                clusters[r["cluster_name"]] = r["paper_ids"]
    except Exception as exc:
        _raise_if_unreachable(exc)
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
                MATCH (t:Topic)<-[:HAS_TOPIC]-(p:Paper)<-[:AUTHORED]-(a:Author)
                WHERE t.topic_key = $topic_key OR t.name = $topic
                WITH t, a, count(DISTINCT p) AS paper_count
                MATCH (a)-[:AUTHORED]->(p2:Paper)-[:HAS_TOPIC]->(t)
                MATCH (p2)<-[:AUTHORED]-(co:Author)
                WHERE co.author_id <> a.author_id
                RETURN DISTINCT a.author_key AS a_id, co.author_key AS co_id,
                       a.name AS a_name, co.name AS co_name,
                       paper_count
                LIMIT 200
                """,
                topic=topic,
                topic_key=" ".join(topic.split()).casefold(),
            )
            for r in result:
                a_id = r["a_id"]
                co_id = r["co_id"]
                if a_id and a_id not in nodes:
                    nodes[a_id] = {"id": a_id, "label": "Author", "name": r["a_name"], "paper_count": r["paper_count"]}
                if co_id and co_id not in nodes:
                    nodes[co_id] = {"id": co_id, "label": "Author", "name": r["co_name"], "paper_count": 0}
                if a_id and co_id:
                    edges.append({"source": a_id, "target": co_id, "type": "COAUTHORED_ON"})
    except Exception as exc:
        _raise_if_unreachable(exc)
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
                MATCH (t:Topic)<-[:HAS_TOPIC]-(p:Paper)<-[:AUTHORED]-(a:Author)
                WHERE t.topic_key = $topic_key OR t.name = $topic
                WITH a, count(DISTINCT p) AS papers_authored, coalesce(sum(p.citation_count), 0) AS total_citations
                ORDER BY total_citations DESC, papers_authored DESC
                LIMIT $limit
                RETURN a.author_key AS author_id, a.name AS name, papers_authored, total_citations
                """
                result = session.run(query, topic=topic, topic_key=" ".join(topic.split()).casefold(), limit=limit)
            else:
                query = """
                MATCH (a:Author)-[:AUTHORED]->(p:Paper)
                WITH a, count(DISTINCT p) AS papers_authored, coalesce(sum(p.citation_count), 0) AS total_citations
                ORDER BY total_citations DESC, papers_authored DESC
                LIMIT $limit
                RETURN a.author_key AS author_id, a.name AS name, papers_authored, total_citations
                """
                result = session.run(query, limit=limit)

            for r in result:
                authors.append(
                    {
                        "author_id": r["author_id"],
                        "name": r["name"],
                        "papers_authored": r["papers_authored"],
                        "total_citations": r["total_citations"],
                    }
                )
    except Exception as exc:
        _raise_if_unreachable(exc)
        logger.warning(f"get_influential_authors failed: {exc}")
    return authors


def get_multihop_traversal(
    start_paper_id: str,
    max_hops: int = 2,
    limit: int = 50,
    node_types: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Explore multi-hop relationships radiating from a paper across citations,
    topics, authors, methodologies, and datasets.
    """
    return get_node_neighborhood(
        "Paper",
        start_paper_id,
        max_hops=max_hops,
        limit=limit,
        node_types=node_types,
    )

