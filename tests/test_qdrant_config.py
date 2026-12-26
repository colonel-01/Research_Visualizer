import unittest
from unittest.mock import patch

import database.qdrant as qdrant


class TestQdrantConfiguration(unittest.TestCase):
    def setUp(self):
        self.previous_client = qdrant._qdrant_client
        qdrant._qdrant_client = None

    def tearDown(self):
        qdrant._qdrant_client = self.previous_client

    @patch("database.qdrant._ensure_collection")
    @patch("database.qdrant.QdrantClient")
    def test_cloud_url_takes_precedence_over_host_and_port(
        self, mock_client, _mock_ensure_collection
    ):
        with patch.object(qdrant.settings, "qdrant_url", "https://cluster.example:6333"), patch.object(
            qdrant.settings, "qdrant_host", "localhost"
        ), patch.object(qdrant.settings, "qdrant_port", 6333), patch.object(
            qdrant.settings, "qdrant_api_key", "test-api-key"
        ):
            qdrant.get_qdrant_client()

        mock_client.assert_called_once_with(
            url="https://cluster.example:6333",
            api_key="test-api-key",
            timeout=30,
        )

    @patch("database.qdrant._ensure_collection")
    @patch("database.qdrant.QdrantClient")
    def test_host_and_port_remain_supported_without_url(
        self, mock_client, _mock_ensure_collection
    ):
        with patch.object(qdrant.settings, "qdrant_url", ""), patch.object(
            qdrant.settings, "qdrant_host", "localhost"
        ), patch.object(qdrant.settings, "qdrant_port", 6333), patch.object(
            qdrant.settings, "qdrant_api_key", ""
        ):
            qdrant.get_qdrant_client()

        mock_client.assert_called_once_with(host="localhost", port=6333, timeout=30)


if __name__ == "__main__":
    unittest.main()
