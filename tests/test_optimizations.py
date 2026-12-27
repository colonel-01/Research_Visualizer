"""Regression tests for the free-tier optimization / bug-fix pass."""

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from bson import ObjectId


class TestQdrantPointIds(unittest.TestCase):
    def test_same_second_object_ids_get_distinct_point_ids(self):
        from database.qdrant import qdrant_chunk_id, qdrant_point_id

        # Same process + same second: the old [:16]-hex scheme mapped these
        # to ONE point id, so papers silently overwrote each other.
        ids = [str(ObjectId()) for _ in range(50)]
        self.assertEqual(len({qdrant_point_id(i) for i in ids}), 50)
        self.assertEqual(qdrant_point_id(ids[0]), qdrant_point_id(ids[0]))
        chunk_ids = {qdrant_chunk_id(ids[0], n) for n in range(20)}
        self.assertEqual(len(chunk_ids), 20)


class TestAuthorDedup(unittest.TestCase):
    @patch("services.discovery_service.create_author")
    @patch("services.discovery_service.find_by_exact_name")
    @patch("services.discovery_service.find_by_orcid", return_value=None)
    @patch("services.discovery_service.find_by_openalex_id", return_value=None)
    def test_multi_word_name_matches_existing_author(self, _oa, _orcid, mock_exact, mock_create):
        from services.discovery_service import _author_ids

        existing = SimpleNamespace(id="a1", name="John Smith", openalex_id=None, orcid=None)
        mock_exact.return_value = [existing]
        self.assertEqual(_author_ids([{"name": "John Smith"}]), ["a1"])
        mock_exact.assert_called_once_with("John Smith", limit=20)  # not re.escape'd
        mock_create.assert_not_called()

    @patch("database.repositories.author_repository.get_db")
    def test_exact_name_lookup_uses_name_key(self, mock_db):
        from database.repositories.author_repository import find_by_exact_name

        mock_db.return_value.authors.find.return_value.limit.return_value = []
        find_by_exact_name("  John   SMITH ")
        first_query = mock_db.return_value.authors.find.call_args_list[0].args[0]
        self.assertEqual(first_query, {"name_key": "john smith"})


class TestPasswords(unittest.TestCase):
    def test_password_over_72_bytes_is_rejected_by_model(self):
        from pydantic import ValidationError

        from models.user import UserCreate

        with self.assertRaises(ValidationError):
            UserCreate(username="abc", email="a@example.com", password="é" * 40)

    def test_verify_password_never_raises(self):
        from database.repositories.user_repository import verify_password

        self.assertFalse(verify_password("x" * 100, "not-a-bcrypt-hash"))


class TestGroqFallback(unittest.TestCase):
    def _response(self, text):
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])

    def test_falls_back_to_next_model_when_primary_is_retired(self):
        import groq
        import httpx

        from services import rag_service

        request = httpx.Request("POST", "https://api.groq.com")
        not_found = groq.NotFoundError(
            "model_not_found", response=httpx.Response(404, request=request), body=None
        )
        client = MagicMock()
        client.chat.completions.create.side_effect = [not_found, self._response("<think>x</think>Answer")]
        with patch.object(rag_service, "_get_groq_client", return_value=client), patch.object(
            rag_service.settings, "groq_model", "dead-model"
        ), patch.object(rag_service.settings, "groq_fallback_models", "live-model"):
            self.assertEqual(rag_service._groq_chat([{"role": "user", "content": "q"}]), "Answer")
        models = [c.kwargs["model"] for c in client.chat.completions.create.call_args_list]
        self.assertEqual(models, ["dead-model", "live-model"])

    def test_error_message_includes_upstream_reason(self):
        from services import rag_service

        client = MagicMock()
        client.chat.completions.create.side_effect = ValueError("boom detail")
        with patch.object(rag_service, "_get_groq_client", return_value=client), patch.object(
            rag_service.settings, "groq_model", "m1"
        ), patch.object(rag_service.settings, "groq_fallback_models", ""):
            with self.assertRaises(rag_service.LLMServiceError) as raised:
                rag_service._groq_chat([{"role": "user", "content": "q"}])
        self.assertIn("boom detail", str(raised.exception))


class TestRecommendationFallback(unittest.TestCase):
    @patch("services.recommendation_service._persist_recommendations")
    @patch("services.recommendation_service.get_db")
    @patch("services.recommendation_service._get_user_profile_embedding", return_value=None)
    @patch("services.recommendation_service.get_reading_history")
    @patch("services.recommendation_service.get_trending_papers")
    def test_new_user_gets_trending_papers_excluding_read(
        self, mock_trending, mock_history, _profile, _db, _persist
    ):
        from services.recommendation_service import get_recommendations_for_user

        mock_history.return_value = [{"paper_id": "read1"}]
        mock_trending.return_value = [
            {"id": "read1", "title": "Already read"},
            {"id": "t1", "title": "Trending 1"},
            {"id": "t2", "title": "Trending 2"},
        ]
        results = get_recommendations_for_user(str(ObjectId()), limit=2)
        self.assertEqual([r["id"] for r in results], ["t1", "t2"])
        self.assertTrue(all(r["reason"] == "trending" for r in results))
        mock_history.assert_called_once()  # history is read once, not three times


class TestNeo4jCircuitBreaker(unittest.TestCase):
    def setUp(self):
        import database.neo4j as neo

        neo._mark_up()  # other tests may have tripped the breaker

    def test_unreachable_neo4j_fails_fast_after_first_failure(self):
        from neo4j.exceptions import ServiceUnavailable

        import database.neo4j as neo

        driver = MagicMock()
        driver.session.side_effect = ServiceUnavailable("Failed to DNS resolve address x")
        try:
            with patch.object(neo, "get_neo4j_driver", return_value=driver):
                with self.assertRaises(ServiceUnavailable):
                    with neo.get_neo4j_session():
                        pass
                with self.assertRaises(neo.Neo4jUnavailable):
                    with neo.get_neo4j_session():
                        pass
            self.assertEqual(driver.session.call_count, 1)  # second call never hit the network
            self.assertIn("could not be resolved", neo.describe_neo4j_error(ServiceUnavailable(
                "Failed to DNS resolve address x")))
        finally:
            neo._mark_up()


class TestSyncStatusWrite(unittest.TestCase):
    @patch("database.repositories.paper_repository.get_db")
    def test_both_flags_and_error_in_one_update(self, mock_db):
        from database.repositories.paper_repository import set_sync_status

        pid = str(ObjectId())
        set_sync_status(pid, qdrant=True, neo4j=False, failed=True, error="Neo4j down")
        mock_db.return_value.papers.update_one.assert_called_once()
        update = mock_db.return_value.papers.update_one.call_args.args[1]
        self.assertTrue(update["$set"]["sync_status.qdrant_synced"])
        self.assertFalse(update["$set"]["sync_status.neo4j_synced"])
        self.assertEqual(update["$set"]["sync_status.last_sync_error"], "Neo4j down")
        self.assertEqual(update["$inc"], {"sync_attempts": 1})


class TestEmbeddingText(unittest.TestCase):
    def test_paper_text_ignores_full_text_and_chunks_fit_model_window(self):
        from services.embedding_service import build_paper_text, chunk_text

        text = build_paper_text("T", "A", "FULL TEXT " * 1000)
        self.assertNotIn("FULL TEXT", text)
        chunks = chunk_text("word " * 1000)
        self.assertTrue(all(len(c.split()) <= 150 for c in chunks))


if __name__ == "__main__":
    unittest.main()
