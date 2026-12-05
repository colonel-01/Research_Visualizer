"""
tests/test_bugfixes.py — Regression tests for fixed backend bugs and routing.
"""

import unittest
from unittest.mock import MagicMock, patch

from models.common import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

from models.user import ReadingHistoryEntry, UserCreate, UserUpdate
from routers.rag import router as rag_router
from routers.recommendations import router as recommendations_router
from routers.users import router as users_router
from utils.logger import configure_logging


class TestUserRepositoryFixes(unittest.TestCase):
    @patch("database.repositories.user_repository.get_db")
    def test_create_user_stores_password_hash_and_validates(self, mock_get_db):
        from database.repositories.user_repository import create_user, verify_password

        db = MagicMock()
        db.users.insert_one.return_value.inserted_id = ObjectId("507f1f77bcf86cd799439011")
        mock_get_db.return_value = db

        user = create_user(
            UserCreate(
                username="alice",
                email="alice@example.com",
                password="StrongPassword123!",
                interests=["NLP"],
            )
        )
        inserted = db.users.insert_one.call_args.args[0]
        self.assertIn("password_hash", inserted)
        self.assertNotIn("hashed_password", inserted)
        self.assertTrue(verify_password("StrongPassword123!", user.password_hash))

    @patch("database.repositories.user_repository.get_db")
    def test_update_user_hashes_password_instead_of_storing_plaintext(self, mock_get_db):
        from database.repositories.user_repository import update_user, verify_password

        oid = ObjectId("507f1f77bcf86cd799439011")
        db = MagicMock()
        db.users.find_one_and_update.return_value = {
            "_id": oid,
            "username": "alice",
            "email": "alice@example.com",
            "password_hash": "$2b$12$placeholder",
            "interests": [],
        }
        mock_get_db.return_value = db

        update_user(str(oid), UserUpdate(password="NewSecretPass99!"))
        set_payload = db.users.find_one_and_update.call_args.args[1]["$set"]
        self.assertNotIn("password", set_payload)
        self.assertIn("password_hash", set_payload)
        self.assertTrue(verify_password("NewSecretPass99!", set_payload["password_hash"]))

    @patch("database.repositories.user_repository.get_db")
    def test_record_reading_history_accepts_user_id_and_entry(self, mock_get_db):
        from database.repositories.user_repository import record_reading_history

        db = MagicMock()
        mock_get_db.return_value = db

        doc = record_reading_history(
            "507f1f77bcf86cd799439011",
            ReadingHistoryEntry(paper_id="507f1f77bcf86cd799439012"),
        )
        self.assertEqual(doc["user_id"], "507f1f77bcf86cd799439011")
        self.assertEqual(doc["paper_id"], "507f1f77bcf86cd799439012")
        db.reading_history.update_one.assert_called_once()


class TestRouterFixes(unittest.TestCase):
    def test_trending_route_not_shadowed_by_user_id(self):
        app = FastAPI()
        app.include_router(recommendations_router)
        with patch(
            "routers.recommendations.get_trending_papers",
            return_value=[{"id": "p1", "title": "Trending Paper"}],
        ) as mock_trending:
            resp = TestClient(app).get("/recommendations/trending?limit=5")

        self.assertEqual(resp.status_code, 200)
        mock_trending.assert_called_once_with(topic=None, limit=5)
        self.assertEqual(resp.json()[0]["title"], "Trending Paper")

    def test_rag_returns_503_when_groq_key_missing(self):
        app = FastAPI()
        app.include_router(rag_router)
        with patch("services.rag_service.settings.groq_api_key", ""), patch(
            "services.rag_service._retrieve_context_from_qdrant", return_value=[]
        ):
            resp = TestClient(app).post("/rag/ask", json={"question": "What is attention?"})
        self.assertEqual(resp.status_code, 503)

    def test_reading_history_post_route_exists(self):
        app = FastAPI()
        app.include_router(users_router)
        uid = "507f1f77bcf86cd799439011"
        pid = "507f1f77bcf86cd799439012"
        with patch("routers.users.get_user_by_id", return_value=MagicMock(id=uid)), patch(
            "routers.users.record_reading_history",
            return_value={"user_id": uid, "paper_id": pid},
        ):
            resp = TestClient(app).post(
                f"/users/{uid}/reading-history",
                json={"paper_id": pid},
            )
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["paper_id"], pid)


class TestLoggerAndRegexFixes(unittest.TestCase):
    def test_configure_logging_does_not_crash(self):
        configure_logging("INFO")

    @patch("database.repositories.topic_repository.get_db")
    def test_topic_find_by_name_escapes_regex_characters(self, mock_get_db):
        from database.repositories.topic_repository import find_by_name

        db = MagicMock()
        db.topics.find_one.return_value = None
        mock_get_db.return_value = db

        find_by_name("C++ (Vision)")
        regex_used = db.topics.find_one.call_args.args[0]["name"]["$regex"]
        self.assertIn(r"\+\+", regex_used)
        self.assertIn(r"\(Vision\)", regex_used)


if __name__ == "__main__":
    unittest.main()
