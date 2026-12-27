"""
tests/test_integration.py — Integration tests verifying real database connectivity.

These tests attempt actual network communication with:
1. MongoDB Atlas (primary application DB)
2. Qdrant Cloud / Hosted Qdrant (vector DB)
3. Neo4j Aura / Hosted Neo4j (graph DB)

If any database is not reachable (e.g. invalid credentials, network isolation, or offline),
the respective test is marked as skipped with a clear diagnostic explanation rather
than giving a false positive or silently failing.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import settings
from database.mongodb import ping_mongodb, get_db
from database.qdrant import ping_qdrant, get_qdrant_client
from database.neo4j import ping_neo4j, get_neo4j_driver


import pytest  # noqa: E402

pytestmark = pytest.mark.integration


class TestDatabaseIntegration(unittest.TestCase):
    """
    Integration tests against actual hosted database endpoints.
    Distinguishes verified integration from mocked unit functionality.
    """

    def test_mongodb_atlas_connectivity(self):
        """Verify real connection to MongoDB Atlas and ping command."""
        reachable = ping_mongodb()
        if not reachable:
            self.skipTest(
                f"MongoDB Atlas unreachable at '{settings.mongodb_uri}'. "
                "Provide a valid MONGODB_URI in .env to run integration test."
            )
        db = get_db()
        self.assertIsNotNone(db)
        # Verify collection access
        collections = db.list_collection_names()
        self.assertIsInstance(collections, list)

    def test_qdrant_cloud_connectivity(self):
        """Verify real connection to Qdrant and collection retrieval."""
        reachable = ping_qdrant()
        if not reachable:
            self.skipTest(
                f"Qdrant unreachable at {settings.qdrant_host}:{settings.qdrant_port}. "
                "Configure QDRANT_HOST / QDRANT_API_KEY in .env to run integration test."
            )
        client = get_qdrant_client()
        collections = client.get_collections().collections
        self.assertIsInstance(collections, list)

    def test_neo4j_aura_connectivity(self):
        """Verify real connection to Neo4j Aura using driver connectivity check."""
        reachable = ping_neo4j()
        if not reachable:
            self.skipTest(
                f"Neo4j Aura unreachable at '{settings.neo4j_uri}'. "
                "Configure NEO4J_URI / NEO4J_USER / NEO4J_PASSWORD in .env to run integration test."
            )
        driver = get_neo4j_driver()
        with driver.session() as session:
            result = session.run("RETURN 1 AS ping")
            record = result.single()
            self.assertEqual(record["ping"], 1)


if __name__ == "__main__":
    unittest.main()

