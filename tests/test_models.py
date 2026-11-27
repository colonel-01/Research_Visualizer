"""
tests/test_models.py — Unit tests for domain models and validation.
"""

import unittest
from models.author import AuthorCreate
from models.bookmark import BookmarkCreate
from models.paper import PaperCreate, SyncStatus
from models.topic import TopicCreate
from models.user import UserCreate
from models.user_interest import UserInterestCreate


class TestDomainModels(unittest.TestCase):
    def test_paper_create_and_sync_status(self):
        paper = PaperCreate(
            title="Attention Is All You Need",
            abstract="Transformer architecture based solely on attention.",
            year=2017,
            venue="NeurIPS",
            doi="10.5555/3295222.3295349",
            topics=["Deep Learning", "NLP"],
            methodology="Self-Attention",
            datasets=["WMT 2014"],
        )
        self.assertEqual(paper.title, "Attention Is All You Need")
        self.assertEqual(paper.year, 2017)
        self.assertIn("Deep Learning", paper.topics)

        sync = SyncStatus()
        self.assertFalse(sync.qdrant_synced)
        self.assertFalse(sync.neo4j_synced)
        self.assertIsNone(sync.qdrant_synced_at)

    def test_author_create(self):
        author = AuthorCreate(
            name="Ashish Vaswani",
            email="vaswani@example.com",
            affiliations=["Google Brain"],
            h_index=45,
        )
        self.assertEqual(author.name, "Ashish Vaswani")
        self.assertEqual(author.affiliations, ["Google Brain"])

    def test_topic_create(self):
        topic = TopicCreate(
            name="Natural Language Processing",
            description="Processing human language with neural models.",
        )
        self.assertEqual(topic.name, "Natural Language Processing")

    def test_bookmark_create(self):
        bm = BookmarkCreate(
            user_id="user_123",
            paper_id="paper_456",
            notes="Important for dissertation.",
            tags=["transformer", "nlp"],
        )
        self.assertEqual(bm.user_id, "user_123")
        self.assertEqual(bm.tags, ["transformer", "nlp"])

    def test_user_interest_create(self):
        interest = UserInterestCreate(
            user_id="user_123",
            topic="Computer Vision",
            score=3.5,
            source="reading_history",
        )
        self.assertEqual(interest.topic, "Computer Vision")
        self.assertEqual(interest.score, 3.5)

    def test_user_create(self):
        user = UserCreate(
            username="researcher1",
            email="researcher1@example.com",
            password="securePassword123!",
            interests=["Deep Learning"],
        )
        self.assertEqual(user.username, "researcher1")
        self.assertEqual(user.interests, ["Deep Learning"])


if __name__ == "__main__":
    unittest.main()

