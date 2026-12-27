"""
tests/test_graceful_degradation.py — Tests verifying graceful degradation when
specialized databases (Qdrant, Neo4j) are temporarily unavailable.
"""

import unittest
from unittest.mock import patch, MagicMock

from services.graph_service import (
    get_author_collaborations,
    get_citation_network,
    get_influential_authors,
    get_influential_papers,
    get_multihop_traversal,
    get_related_papers,
    get_research_clusters,
    get_shortest_path,
)
from services.search_service import find_similar_papers, semantic_search


class TestGracefulDegradation(unittest.TestCase):
    """Ensure service functions never crash if specialized DBs fail."""

    @patch("services.graph_service.get_neo4j_session")
    def test_citation_network_degrades_gracefully_on_neo4j_down(self, mock_session):
        mock_session.side_effect = Exception("Neo4j connection refused: bolt://localhost:7687")
        # Should not raise exception
        result = get_citation_network("paper_123", depth=2)
        self.assertIsInstance(result, dict)
        self.assertIn("nodes", result)
        self.assertIn("edges", result)
        self.assertEqual(len(result["edges"]), 0)
        self.assertEqual(len(result["nodes"]), 0)

    @patch("services.graph_service.get_neo4j_session")
    def test_author_collaborations_degrades_gracefully(self, mock_session):
        mock_session.side_effect = Exception("Neo4j connection timeout")
        result = get_author_collaborations("author_456")
        self.assertIsInstance(result, dict)
        self.assertEqual(result["nodes"][0]["id"], "author_456")
        self.assertEqual(len(result["edges"]), 0)

    @patch("services.graph_service.get_neo4j_session")
    def test_related_papers_degrades_gracefully(self, mock_session):
        mock_session.side_effect = Exception("Neo4j cluster partition")
        result = get_related_papers("paper_123")
        self.assertEqual(result, [])

    @patch("services.graph_service.get_neo4j_session")
    def test_shortest_path_degrades_gracefully(self, mock_session):
        mock_session.side_effect = Exception("Neo4j unavailable")
        result = get_shortest_path("paper_1", "paper_2")
        self.assertEqual(result, [])

    @patch("services.graph_service.get_neo4j_session")
    def test_influential_nodes_degrades_gracefully(self, mock_session):
        mock_session.side_effect = Exception("Neo4j down")
        papers = get_influential_papers("Deep Learning")
        self.assertEqual(papers, [])
        authors = get_influential_authors("Deep Learning")
        self.assertEqual(authors, [])

    @patch("services.graph_service.get_neo4j_session")
    def test_multihop_traversal_degrades_gracefully(self, mock_session):
        mock_session.side_effect = Exception("Neo4j offline")
        result = get_multihop_traversal("paper_1")
        self.assertIsInstance(result, dict)
        self.assertEqual(result["nodes"], [])
        self.assertEqual(result["edges"], [])

    @patch("database.qdrant.get_qdrant_client")
    @patch("services.search_service.generate_embedding", return_value=[0.0] * 384)
    def test_semantic_search_degrades_gracefully_on_qdrant_down(self, _embed, mock_client):
        mock_client.side_effect = Exception("Qdrant service unreachable: http://localhost:6333")
        result = semantic_search("transformer models for natural language")
        self.assertEqual(result, [])

    @patch("database.qdrant.get_qdrant_client")
    def test_find_similar_papers_degrades_gracefully(self, mock_client):
        mock_client.side_effect = Exception("Qdrant connection reset by peer")
        result = find_similar_papers("507f1f77bcf86cd799439011")
        self.assertEqual(result, [])


if __name__ == "__main__":
    unittest.main()

