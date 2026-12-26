import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from models.author import Author
from models.paper import Paper, PaperCreate
from routers.graph import router as graph_router
from services import graph_service
from services.discovery_service import _existing_paper
from services.ingestion_service import (
    _find_graph_similarity_candidates,
    _upsert_to_neo4j,
)


PAPER_ID = "507f1f77bcf86cd799439011"
AUTHOR_ID = "507f1f77bcf86cd799439012"


def make_paper(**overrides):
    values = {
        "id": PAPER_ID,
        "title": "Graph representation learning",
        "abstract": "A study of graph representation learning.",
        "authors": [AUTHOR_ID],
        "topics": ["Graph Learning"],
        "openalex_id": "W123",
        "references": ["W456"],
    }
    values.update(overrides)
    return Paper(**values)


class TestGraphSimilarity(unittest.TestCase):
    @patch("database.qdrant.get_qdrant_client")
    @patch("services.embedding_service.generate_embedding", return_value=[0.1, 0.2])
    def test_only_candidates_meeting_cosine_threshold_are_selected(
        self, _embedding, mock_get_client
    ):
        mock_get_client.return_value.query_points.return_value = SimpleNamespace(
            points=[
                SimpleNamespace(payload={"paper_id": PAPER_ID}, score=1.0),
                SimpleNamespace(payload={"paper_id": "higher-score"}, score=0.95),
                SimpleNamespace(payload={"paper_id": "at-threshold"}, score=0.82),
                SimpleNamespace(payload={"paper_id": "below-threshold"}, score=0.819),
            ]
        )
        paper = make_paper()
        with patch("services.ingestion_service.settings.graph_similarity_threshold", 0.82), patch(
            "services.ingestion_service.settings.graph_similarity_max_neighbors", 10
        ):
            matches = _find_graph_similarity_candidates(paper)

        self.assertEqual(
            matches,
            [
                {"paper_id": "higher-score", "score": 0.95},
                {"paper_id": "at-threshold", "score": 0.82},
            ],
        )

    @patch("database.qdrant.get_qdrant_client", side_effect=RuntimeError("offline"))
    @patch("services.embedding_service.generate_embedding", return_value=[0.1])
    def test_similarity_failure_is_distinguished_from_no_matches(
        self, _embedding, _get_client
    ):
        self.assertIsNone(_find_graph_similarity_candidates(make_paper()))


class TestNeo4jIngestion(unittest.TestCase):
    def setUp(self):
        self.session = MagicMock()
        context = MagicMock()
        context.__enter__.return_value = self.session
        # execute_write(fn, *args) -> fn(tx, *args); use the session as the tx
        self.session.execute_write.side_effect = lambda fn, *a, **k: fn(self.session, *a, **k)
        self.neo4j_context = context

    @patch("database.repositories.author_repository.get_authors_by_ids")
    @patch("database.neo4j.get_neo4j_session")
    @patch(
        "services.ingestion_service._find_graph_similarity_candidates",
        return_value=[{"paper_id": "507f1f77bcf86cd799439013", "score": 0.91}],
    )
    def test_upsert_merges_nodes_and_only_evidenced_relationships(
        self, _similarity, mock_session, mock_author
    ):
        mock_session.return_value = self.neo4j_context
        mock_author.return_value = [Author(
            id=AUTHOR_ID,
            name="Research Author",
            affiliations=["Example University"],
            openalex_id="A42",
        )]

        self.assertTrue(_upsert_to_neo4j(make_paper()))

        queries = [call.args[0] for call in self.session.run.call_args_list]
        self.assertTrue(any("MERGE (p:Paper {paper_id:" in query for query in queries))
        self.assertTrue(any("MERGE (a:Author {author_id:" in query for query in queries))
        self.assertTrue(any("MERGE (p)-[:HAS_TOPIC]->(t)" in query for query in queries))
        self.assertTrue(any("MERGE (a)-[r:AUTHORED]->(p)" in query for query in queries))
        self.assertTrue(any("MERGE (p)-[r:CITES]->(cited)" in query for query in queries))
        self.assertTrue(any("MERGE (p)-[r:RELATED_TO]->(related)" in query for query in queries))
        self.assertFalse(any("MERGE (ref:Paper" in query for query in queries))

        citation_call = next(
            call for call in self.session.run.call_args_list if "CITES]->(cited)" in call.args[0]
        )
        self.assertEqual(citation_call.kwargs["references"], ["W456"])
        similarity_call = next(
            call for call in self.session.run.call_args_list if "RELATED_TO]->(related)" in call.args[0]
        )
        self.assertEqual(similarity_call.kwargs["candidates"][0]["score"], 0.91)
        topic_calls = [
            call for call in self.session.run.call_args_list if "MERGE (t:Topic" in call.args[0]
        ]
        self.assertEqual(topic_calls[0].kwargs["topics"][0]["topic_key"], "graph learning")
        author_call = next(
            call for call in self.session.run.call_args_list if "MERGE (a:Author" in call.args[0]
        )
        self.assertEqual(author_call.kwargs["authors"][0]["affiliations"], ["Example University"])
        self.session.execute_write.assert_called_once()

    @patch("database.repositories.author_repository.get_authors_by_ids", return_value=[])
    @patch("database.neo4j.get_neo4j_session")
    @patch("services.ingestion_service._find_graph_similarity_candidates", return_value=[])
    def test_upsert_is_idempotent_and_missing_references_do_not_create_citations(
        self, _similarity, mock_session, _author
    ):
        mock_session.return_value = self.neo4j_context
        paper = make_paper(openalex_id=None, references=[])

        self.assertTrue(_upsert_to_neo4j(paper))
        first_run = list(self.session.run.call_args_list)
        self.session.reset_mock()
        self.assertTrue(_upsert_to_neo4j(paper))

        all_calls = first_run + self.session.run.call_args_list
        query_texts = [call.args[0] for call in all_calls]
        self.assertFalse(any("CITES" in query for query in query_texts))
        self.assertTrue(all("CREATE (" not in query for query in query_texts))
        self.assertTrue(any("MERGE (p:Paper" in query for query in query_texts))
        self.assertTrue(any("MERGE (t:Topic" in query for query in query_texts))


class TestStablePaperIdentity(unittest.TestCase):
    @patch("services.discovery_service.get_paper_by_openalex_id")
    @patch("services.discovery_service.get_paper_by_arxiv_id", return_value=None)
    @patch("services.discovery_service.get_paper_by_doi", return_value=None)
    def test_existing_openalex_id_prevents_duplicate_import(
        self, _doi_lookup, _arxiv_lookup, mock_openalex_lookup
    ):
        existing = MagicMock()
        existing.id = PAPER_ID
        mock_openalex_lookup.return_value = existing

        result = _existing_paper(
            PaperCreate(
                title="Existing",
                openalex_id="W123",
            )
        )

        self.assertIs(result, existing)
        mock_openalex_lookup.assert_called_once_with("W123")

    def test_missing_optional_metadata_is_normalized_to_empty_graph_inputs(self):
        from services.discovery_service import _paper_create

        with patch("services.discovery_service._author_ids", return_value=[]):
            paper = _paper_create({"title": "Metadata-light paper"}, None)

        self.assertEqual(paper.title, "Metadata-light paper")
        self.assertEqual(paper.authors, [])
        self.assertEqual(paper.topics, [])
        self.assertEqual(paper.references, [])
        self.assertIsNone(paper.openalex_id)


class TestGraphRetrieval(unittest.TestCase):
    @patch("services.graph_service.get_neo4j_session")
    def test_neighborhood_returns_actual_labels_relationships_and_metadata(self, mock_session):
        session = MagicMock()
        context = MagicMock()
        context.__enter__.return_value = session
        mock_session.return_value = context
        session.run.side_effect = [
            [{
                "labels": ["Paper"],
                "props": {"paper_id": PAPER_ID, "title": "Graph paper", "year": 2024},
                "node_key": PAPER_ID,
            }],
            [{
                "path_nodes": [
                    {"labels": ["Paper"], "props": {"paper_id": PAPER_ID, "title": "Graph paper"}, "node_key": PAPER_ID},
                    {"labels": ["Author"], "props": {"author_key": "openalex:A42", "name": "Research Author"}, "node_key": "openalex:A42"},
                    {"labels": ["Topic"], "props": {"topic_key": "graph learning", "name": "Graph Learning"}, "node_key": "graph learning"},
                ],
                "path_edges": [
                    {"source": PAPER_ID, "target": "openalex:A42", "type": "AUTHORED", "props": {"evidence": "paper author metadata"}},
                    {"source": PAPER_ID, "target": "graph learning", "type": "HAS_TOPIC", "props": {}},
                ],
            }],
        ]

        result = graph_service.get_node_neighborhood("Paper", PAPER_ID, max_hops=1)

        self.assertEqual({node["label"] for node in result["nodes"]}, {"Paper", "Author", "Topic"})
        self.assertEqual({edge["type"] for edge in result["edges"]}, {"AUTHORED", "HAS_TOPIC"})
        paper_node = next(node for node in result["nodes"] if node["label"] == "Paper")
        author_node = next(node for node in result["nodes"] if node["label"] == "Author")
        self.assertEqual(paper_node["title"], "Graph paper")
        self.assertEqual(author_node["name"], "Research Author")

    def test_neighborhood_api_returns_named_nodes_and_typed_edges(self):
        app = FastAPI()
        app.include_router(graph_router)
        expected = {
            "nodes": [{"id": PAPER_ID, "label": "Paper", "name": "Graph paper", "properties": {}}],
            "edges": [{"source": PAPER_ID, "target": "openalex:A42", "type": "AUTHORED", "properties": {}}],
        }
        with patch("routers.graph.get_node_neighborhood", return_value=expected) as neighborhood:
            response = TestClient(app).get(
                "/graph/neighborhood",
                params={"node_type": "Paper", "node_key": PAPER_ID, "node_types": ["Paper", "Author"]},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), expected)
        neighborhood.assert_called_once_with(
            "Paper",
            PAPER_ID,
            max_hops=1,
            limit=100,
            node_types=["Paper", "Author"],
        )


if __name__ == "__main__":
    unittest.main()
