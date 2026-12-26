import unittest
from unittest.mock import MagicMock, patch

import httpx
import pymupdf
from fastapi import FastAPI
from fastapi.testclient import TestClient

from services import arxiv_client, openalex_client
from services.discovery_service import fetch_open_access_text, ingest_discovered_paper
from services.provider_http import ProviderAPIError, get_provider_response
from services.pdf_service import extract_open_access_pdf_text
from routers.discovery import router as discovery_router
from bson import ObjectId


class TestOpenAlexClient(unittest.TestCase):
    @patch("services.openalex_client.get_provider_response")
    def test_search_normalizes_works_and_preserves_pagination(self, mock_get):
        response = MagicMock()
        response.json.return_value = {
            "meta": {"count": 51},
            "results": [{
                "id": "https://openalex.org/W123",
                "title": "A paper title",
                "doi": "https://doi.org/10.1234/EXAMPLE",
                "publication_year": 2024,
                "abstract_inverted_index": {"systems": [2], "Research": [0], "for": [1]},
                "authorships": [{
                    "author": {
                        "display_name": "A. Researcher",
                        "id": "https://openalex.org/A42",
                        "orcid": "https://orcid.org/0000-0001-2345-6789",
                    },
                    "institutions": [{"display_name": "Example University"}],
                }],
                "referenced_works": ["https://openalex.org/W456"],
                "topics": [{"display_name": "Machine Learning"}],
                "primary_location": {
                    "source": {"display_name": "Example Journal"},
                    "landing_page_url": "https://example.org/paper",
                    "pdf_url": "https://example.org/paper.pdf",
                },
                "open_access": {"is_oa": True},
                "cited_by_count": 8,
            }],
        }
        mock_get.return_value = response

        result = openalex_client.search_works("machine learning", page=2, per_page=10)

        mock_get.assert_called_once()
        self.assertEqual(mock_get.call_args.kwargs["params"]["page"], 2)
        self.assertEqual(mock_get.call_args.kwargs["params"]["per-page"], 10)
        self.assertEqual(result["count"], 51)
        paper = result["results"][0]
        self.assertEqual(paper["abstract"], "Research for systems")
        self.assertEqual(paper["doi"], "10.1234/example")
        self.assertEqual(paper["authors"][0]["affiliations"], ["Example University"])
        self.assertEqual(paper["authors"][0]["openalex_id"], "A42")
        self.assertEqual(paper["openalex_id"], "W123")
        self.assertEqual(paper["references"], ["W456"])
        self.assertEqual(paper["pdf_url"], "https://example.org/paper.pdf")

    def test_non_open_access_pdf_is_not_exposed(self):
        paper = openalex_client.normalize_work({
            "title": "Closed paper",
            "primary_location": {"pdf_url": "https://example.org/paywall.pdf"},
            "open_access": {"is_oa": False},
        })
        self.assertIsNone(paper["pdf_url"])

    def test_extracts_arxiv_identifier_from_openalex_location(self):
        paper = openalex_client.normalize_work({
            "title": "ArXiv paper",
            "primary_location": {
                "landing_page_url": "https://arxiv.org/abs/2401.12345v2",
            },
        })
        self.assertEqual(paper["arxiv_id"], "2401.12345")


class TestArxivClient(unittest.TestCase):
    @patch("services.arxiv_client.get_provider_response")
    @patch("services.arxiv_client.time.sleep")
    def test_search_normalizes_atom_feed_and_pagination(self, _sleep, mock_get):
        response = MagicMock()
        response.content = b"""<?xml version="1.0"?>
        <feed xmlns="http://www.w3.org/2005/Atom"
              xmlns:arxiv="http://arxiv.org/schemas/atom"
              xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/">
          <opensearch:totalResults>9</opensearch:totalResults>
          <entry>
            <id>https://arxiv.org/abs/2401.12345v2</id>
            <title>  A Useful   Paper </title>
            <summary> A research abstract. </summary>
            <published>2024-01-15T00:00:00Z</published>
            <author><name>Research Author</name></author>
            <category term="cs.AI"/>
            <arxiv:primary_category term="cs.LG"/>
            <arxiv:doi>10.1234/PAPER</arxiv:doi>
            <arxiv:journal_ref>Example Conference</arxiv:journal_ref>
          </entry>
        </feed>"""
        mock_get.return_value = response

        result = arxiv_client.search_works("large language models", start=20, max_results=10)

        self.assertEqual(result["count"], 9)
        self.assertEqual(result["start"], 20)
        self.assertEqual(mock_get.call_args.kwargs["params"]["start"], 20)
        query = mock_get.call_args.kwargs["params"]["search_query"]
        self.assertIn("cat:cs.AI", query)
        self.assertIn("cat:stat.ML", query)
        paper = result["results"][0]
        self.assertEqual(paper["arxiv_id"], "2401.12345")
        self.assertEqual(paper["title"], "A Useful Paper")
        self.assertEqual(paper["year"], 2024)
        self.assertEqual(paper["doi"], "10.1234/paper")
        self.assertIn("cs.AI", paper["topics"])
        self.assertEqual(paper["pdf_url"], "https://arxiv.org/pdf/2401.12345")

    def test_invalid_identifier_is_rejected_without_request(self):
        with patch("services.arxiv_client.get_provider_response") as mock_get:
            with self.assertRaises(ValueError):
                arxiv_client.get_work("not-an-arxiv-id")
            mock_get.assert_not_called()


class TestProviderHttp(unittest.TestCase):
    @patch("services.provider_http.time.sleep")
    @patch("services.provider_http._http_get")
    def test_retries_rate_limited_provider_response(self, mock_get, _sleep):
        mock_get.side_effect = [
            httpx.Response(429, headers={"Retry-After": "0"}),
            httpx.Response(200, json={"results": []}),
        ]
        response = get_provider_response("Test", "https://example.org")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(mock_get.call_count, 2)

    @patch("services.provider_http._http_get")
    def test_network_failure_has_provider_context(self, mock_get):
        mock_get.side_effect = httpx.ConnectError("unavailable")
        with patch("services.provider_http.time.sleep"):
            with self.assertRaises(ProviderAPIError) as raised:
                get_provider_response("Test", "https://example.org")
        self.assertEqual(raised.exception.provider, "Test")
        self.assertNotIn("api_key", str(raised.exception))


class TestOpenAccessPdf(unittest.TestCase):
    @patch("services.arxiv_client.throttle")
    @patch("services.pdf_service._download")
    def test_extracts_text_only_from_pdf_response(self, mock_get, _throttle):
        document = pymupdf.open()
        page = document.new_page()
        page.insert_text((72, 72), "Open access research text")
        pdf_bytes = document.tobytes()
        document.close()
        mock_get.return_value = (httpx.Response(200), pdf_bytes)

        text = extract_open_access_pdf_text(
            "https://arxiv.org/pdf/2401.12345",
            is_open_access=True,
        )

        self.assertIn("Open access research text", text)
        mock_get.assert_called_once()

    @patch("services.pdf_service._download")
    def test_rejects_non_public_pdf_url(self, mock_get):
        with self.assertRaises(ProviderAPIError):
            extract_open_access_pdf_text(
                "https://localhost/paper.pdf",
                is_open_access=True,
            )
        mock_get.assert_not_called()


class TestProviderIngestion(unittest.TestCase):
    @patch("services.discovery_service.ingest_paper")
    @patch("services.discovery_service._enrich_existing")
    @patch("services.discovery_service._existing_paper")
    @patch("services.discovery_service._author_ids", return_value=["author-id"])
    def test_duplicate_provider_record_reuses_existing_ingestion_pipeline(
        self, _author_ids, mock_existing, mock_enrich, mock_ingest
    ):
        existing = MagicMock()
        existing.id = "507f1f77bcf86cd799439011"
        mock_existing.return_value = existing
        mock_enrich.return_value = existing  # nothing new to merge
        mock_ingest.return_value = existing

        result = ingest_discovered_paper({
            "title": "Provider title",
            "abstract": "Abstract",
            "authors": [{"name": "Research Author", "affiliations": []}],
            "doi": "10.1234/provider",
            "arxiv_id": "2401.12345",
            "topics": ["cs.AI"],
            "year": 2024,
        })

        self.assertIs(result, existing)
        mock_enrich.assert_called_once_with(existing, mock_enrich.call_args.args[1])
        mock_ingest.assert_called_once()

    @patch("services.discovery_service.sync_paper_downstream")
    @patch("services.discovery_service.ingest_paper")
    @patch("services.discovery_service._enrich_existing")
    @patch("services.discovery_service._existing_paper")
    @patch("services.discovery_service._author_ids", return_value=["author-id"])
    def test_enriched_existing_paper_is_resynced_downstream(
        self, _author_ids, mock_existing, mock_enrich, mock_ingest, mock_sync
    ):
        existing, enriched = MagicMock(), MagicMock()
        mock_existing.return_value = existing
        mock_enrich.return_value = enriched  # new authors/topics were merged
        mock_sync.return_value = enriched

        result = ingest_discovered_paper({"title": "Provider title", "doi": "10.1234/x"})

        self.assertIs(result, enriched)
        mock_sync.assert_called_once_with(enriched)
        mock_ingest.assert_not_called()

    @patch("services.pdf_service.extract_open_access_pdf_text")
    def test_pdf_fetch_is_skipped_when_not_requested(self, mock_extract):
        self.assertIsNone(fetch_open_access_text(
            {"pdf_url": "https://arxiv.org/pdf/2401.12345", "is_open_access": True},
            requested=False,
        ))
        mock_extract.assert_not_called()

    @patch("database.repositories.paper_repository.get_db")
    def test_create_paper_omits_missing_unique_provider_identifiers(self, mock_get_db):
        from database.repositories.paper_repository import create_paper
        from models.paper import PaperCreate

        database = MagicMock()
        database.papers.insert_one.return_value.inserted_id = ObjectId(
            "507f1f77bcf86cd799439011"
        )
        mock_get_db.return_value = database

        create_paper(PaperCreate(title="Paper without provider identifiers"))

        inserted = database.papers.insert_one.call_args.args[0]
        self.assertNotIn("doi", inserted)
        self.assertNotIn("arxiv_id", inserted)

    @patch("database.repositories.author_repository.get_db")
    def test_create_author_omits_missing_sparse_unique_openalex_id(self, mock_get_db):
        from database.repositories.author_repository import create_author
        from models.author import AuthorCreate

        database = MagicMock()
        database.authors.insert_one.return_value.inserted_id = ObjectId(
            "507f1f77bcf86cd799439014"
        )
        mock_get_db.return_value = database

        create_author(AuthorCreate(name="Author without provider ID"))

        inserted = database.authors.insert_one.call_args.args[0]
        self.assertNotIn("openalex_id", inserted)


class TestDiscoveryRoutes(unittest.TestCase):
    def test_openalex_search_route_passes_topic_and_pagination(self):
        app = FastAPI()
        app.include_router(discovery_router)
        with patch(
            "routers.discovery.openalex_client.search_works",
            return_value={"count": 1, "page": 3, "per_page": 7, "results": []},
        ) as search:
            response = TestClient(app).get(
                "/discovery/openalex/search",
                params={"topic": "graph learning", "page": 3, "per_page": 7},
            )
        self.assertEqual(response.status_code, 200)
        search.assert_called_once_with("graph learning", page=3, per_page=7)
        self.assertEqual(response.json()["page"], 3)


if __name__ == "__main__":
    unittest.main()
