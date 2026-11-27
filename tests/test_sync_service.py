"""
tests/test_sync_service.py — Unit tests for background synchronization logic.
"""

import unittest
from unittest.mock import patch, MagicMock

from services.sync_service import get_sync_statistics, sync_pending_papers


class TestSyncService(unittest.TestCase):
    @patch("services.sync_service.get_db")
    def test_get_sync_statistics_calculation(self, mock_get_db):
        mock_db = MagicMock()
        mock_get_db.return_value = mock_db

        # Total 100 papers
        mock_db.papers.count_documents.side_effect = [
            100,  # total
            90,   # qdrant_synced
            85,   # neo4j_synced
            80,   # fully_synced
        ]

        stats = get_sync_statistics()
        self.assertEqual(stats["total_papers"], 100)
        self.assertEqual(stats["fully_synced"], 80)
        self.assertEqual(stats["qdrant_synced"], 90)
        self.assertEqual(stats["qdrant_pending"], 10)
        self.assertEqual(stats["neo4j_synced"], 85)
        self.assertEqual(stats["neo4j_pending"], 15)
        self.assertEqual(stats["overall_pending"], 20)

    @patch("services.sync_service.get_db")
    def test_sync_pending_papers_empty(self, mock_get_db):
        mock_db = MagicMock()
        mock_get_db.return_value = mock_db
        mock_cursor = MagicMock()
        mock_cursor.__iter__.return_value = []
        mock_db.papers.find.return_value.limit.return_value = mock_cursor

        result = sync_pending_papers(batch_size=10)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["processed"], 0)
        self.assertEqual(result["qdrant_fixed"], 0)
        self.assertEqual(result["neo4j_fixed"], 0)


if __name__ == "__main__":
    unittest.main()
