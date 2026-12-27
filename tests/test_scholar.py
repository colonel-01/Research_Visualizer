"""Google Scholar profiles, citation metrics and cited-by verification."""

import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from services import citation_verification as cv
from services import scholar_client, scholar_service
from services.citation_metrics import compute_metrics, h_index, i10_index, validate_metrics
from services.provider_http import ProviderAPIError

UID = "AbCdEfGhIjKL"


def _row(article, title, authors, venue, cites, year):
    link = f'<a href="https://scholar.google.com/scholar?cites=1&amp;hl=en" class="gsc_a_ac gs_ibl">{cites}</a>'
    return (
        f'<tr class="gsc_a_tr"><td class="gsc_a_t"><a href="/citations?citation_for_view={UID}:{article}" '
        f'class="gsc_a_at">{title}</a><div class="gs_gray">{authors}</div>'
        f'<div class="gs_gray">{venue}<span class="gs_oph">, {year}</span></div></td>'
        f'<td class="gsc_a_c">{link}</td><td class="gsc_a_y"><span class="gsc_a_h">{year}</span></td></tr>'
    )


def _page(more="disabled"):
    stats = "".join(f'<td class="gsc_rsb_std">{n}</td>' for n in (15, 9, 2, 1, 1, 0))
    return (
        '<div id="gsc_prf_in">Dr. Asha Rao N</div>'
        '<div class="gsc_prf_il"><a href="#">Example College</a></div>'
        '<div class="gsc_prf_il" id="gsc_prf_ivh">Verified email at example.edu - <a>Homepage</a></div>'
        '<a class="gsc_prf_inta gs_ibl">Data &amp; Privacy</a>'
        f'<th class="gsc_rsb_sth">Since 2021</th>{stats}'
        '<span class="gsc_g_t" style="right:9px">2024</span><span class="gsc_g_t" style="right:8px">2025</span>'
        '<span class="gsc_g_t" style="right:7px">2026</span>'
        '<a class="gsc_g_a" style="right:1px;z-index:3"><span class="gsc_g_al">4</span></a>'
        '<a class="gsc_g_a" style="right:1px;z-index:1"><span class="gsc_g_al">5</span></a>'
        + _row("a1", "Friend&#39;s network study", "B Kumar, NA Rao", "Journal 2 (2), 1-9", 12, 2021)
        + _row("a2", "Second careful paper here", "A Rao, ...", "Conf", 3, 2022)
        + _row("a3", "Uncited unrelated work", "S Manju", "", "", "")
        + f'<button type="button" id="gsc_bpf_more" {more} class="x">'
    )


class TestMetrics(unittest.TestCase):
    def test_known_values(self):
        counts = [24, 16, 11, 10, 9, 9, 7, 6, 4, 3, 3]
        self.assertEqual(h_index(counts), 7)
        self.assertEqual(i10_index(counts), 4)
        self.assertEqual(h_index([]), 0)
        self.assertEqual(h_index([0, 0]), 0)
        self.assertEqual(h_index([5] * 5), 5)
        self.assertEqual(compute_metrics([1, None, 10]),
                         {"citations": 11, "h_index": 1, "i10_index": 1, "papers": 3})

    def test_validation_status(self):
        reported = {"citations": 15, "h_index": 9, "i10_index": 1}
        by_metric = lambda **k: {c["metric"]: c["status"] for c in validate_metrics(reported, [12, 3], **k)}
        self.assertEqual(by_metric(complete=True),
                         {"citations": "match", "h_index": "mismatch", "i10_index": "match"})
        self.assertEqual(by_metric(complete=False)["h_index"], "partial")


class TestScholarClient(unittest.TestCase):
    def test_extract_user_id(self):
        for value in (UID, f"https://scholar.google.co.in/citations?hl=en&user={UID}",
                      f"scholar.google.com/citations?user={UID}"):
            self.assertEqual(scholar_client.extract_user_id(value), UID)
        for value in ("", "Asha Rao", f"https://evil.example/citations?user={UID}",
                      f"https://scholar.google.com.evil.example/citations?user={UID}"):
            with self.assertRaises(ValueError):
                scholar_client.extract_user_id(value)

    def test_parse_profile(self):
        p = scholar_client.parse_profile(_page(), UID)
        self.assertEqual((p["name"], p["affiliation"], p["verified_email_domain"]),
                         ("Dr. Asha Rao N", "Example College", "example.edu"))
        self.assertEqual(p["interests"], ["Data & Privacy"])
        self.assertEqual(p["metrics"]["all"], {"citations": 15, "h_index": 2, "i10_index": 1})
        self.assertEqual(p["metrics"]["recent"], {"citations": 9, "h_index": 1, "i10_index": 0})
        self.assertEqual(p["citations_per_year"], [
            {"year": 2024, "citations": 4}, {"year": 2025, "citations": 0}, {"year": 2026, "citations": 5}])
        first, second, third = p["papers"]
        self.assertEqual((first["title"], first["cited_by"], first["year"], first["venue"], first["article_id"]),
                         ("Friend's network study", 12, 2021, "Journal 2 (2), 1-9", "a1"))
        self.assertTrue(second["authors_truncated"])
        self.assertEqual((third["cited_by"], third["year"]), (0, None))
        self.assertTrue(p["complete"])
        self.assertFalse(scholar_client.parse_profile(_page(more=""), UID)["complete"])

    def test_unreadable_page_is_an_error(self):
        with self.assertRaises(ProviderAPIError):
            scholar_client.parse_profile("<html>new layout</html>", UID)

    @patch("services.scholar_client.time.sleep")
    @patch("services.scholar_client.get_provider_response")
    def test_bot_check_and_redirect_stop_without_retry(self, get, _sleep):
        for response in (SimpleNamespace(status_code=302, text=""),
                         SimpleNamespace(status_code=200, text='<div id="gs_captcha_ccl">')):
            get.reset_mock()
            get.return_value = response
            with self.assertRaises(ProviderAPIError) as ctx:
                scholar_client.fetch_profile(UID)
            self.assertEqual(ctx.exception.status_code, 429)
            get.assert_called_once()
            self.assertEqual(get.call_args.kwargs["attempts"], 1)


class TestVerification(unittest.TestCase):
    def test_names(self):
        owner = "Dr. Sandeep Varma N"
        for same in ("NS Varma", "S Varma", "SV Nadimpalli", "Sandeep Varma Nadimpalli", "N. Sandeep Varma"):
            self.assertTrue(cv.names_compatible(owner, same), same)
        for other in ("VV Kumari", "SM Koushik", "R KVSVN", "S Manjunath", "KS Shailashree", "Varma"):
            self.assertFalse(cv.names_compatible(owner, other), other)

    def test_compare_counts(self):
        self.assertEqual(cv.compare_counts(24, (22, 14)), "consistent")
        self.assertEqual(cv.compare_counts(0, (0, None)), "consistent")
        self.assertEqual(cv.compare_counts(11, (1, None)), "higher")
        self.assertEqual(cv.compare_counts(0, (3, 1)), "lower")
        self.assertEqual(cv.compare_counts(5, ()), "not_found")

    def test_title_match_rejects_other_authors_and_years(self):
        def work(i, author, year, count):
            return {"id": f"https://openalex.org/W{i}", "doi": None, "title": "Friends network study",
                    "cited_by_count": count, "publication_year": year,
                    "authorships": [{"author": {"id": "https://openalex.org/A1", "display_name": author}}]}
        payload = {"results": [work(1, "Asha Rao", 2021, 5), work(2, "Asha Rao", 2020, 9),
                               work(3, "Someone Else", 2021, 99), work(4, "Asha Rao", 2001, 99)]}
        with patch.object(cv, "_openalex_works", return_value=payload) as call:
            found = cv.find_works_by_title(
                [{"title": "Friend's network study", "year": 2021, "authors": ["A Rao"]}])
        self.assertEqual(found[0]["openalex_id"], "W2")
        self.assertIn("Friend's", call.call_args.args[0])

    def test_independent_metrics_count_each_work_once(self):
        record = {"openalex_id": "W1", "openalex_count": 11, "crossref_count": 4}
        self.assertEqual(cv.independent_metrics([record, record, None])["citations"], 11)

    def test_self_citations_are_marked(self):
        def work(i, author_id, name):
            return {"id": f"https://openalex.org/W{i}", "title": "t", "cited_by_count": 0,
                    "authorships": [{"author": {"id": author_id, "display_name": name}}]}
        payload = {"meta": {"count": 7}, "results": [
            work(2, "https://openalex.org/A1", "A. Rao"), work(3, "https://openalex.org/A9", "Asha Rao"),
            work(4, "https://openalex.org/A5", "Other")]}
        with patch.object(cv, "_openalex_works", return_value=payload):
            out = cv.citing_papers({"openalex_id": "W1", "author_ids": ["A1"], "authors": ["Asha Rao"]})
        self.assertEqual([r["is_self_citation"] for r in out["results"]], [True, True, False])
        self.assertEqual((out["total"], out["shown"], out["self_citations"]), (7, 3, 2))


class TestService(unittest.TestCase):
    def _profile(self):
        return {**scholar_client.parse_profile(_page(), UID), "fetched_at": datetime.now(timezone.utc)}

    def test_present_validates_and_flags(self):
        out = scholar_service._present(self._profile())
        self.assertEqual({c["status"] for c in out["checks"]}, {"match"})
        self.assertEqual([p["owner_listed"] for p in out["papers"]], [True, True, False])
        self.assertIsNone(out["papers"][0]["status"])  # nothing claimed before verification

    @patch("services.scholar_service.scholar_client.fetch_profile")
    @patch("services.scholar_service.repo.get_profile")
    def test_recent_profile_is_not_refetched(self, get, fetch):
        get.side_effect = lambda _id: self._profile()
        scholar_service.import_profile(UID)
        fetch.assert_not_called()

    def test_metadata_replaces_owner_and_expands_coauthors(self):
        paper = {"title": "T", "authors": ["VV Kumari", "NS Varma"], "year": 2010, "venue": None,
                 "cited_by": 11, "cited_by_url": None}
        meta = scholar_service._metadata_for(paper, None, "Dr. Sandeep Varma N", ["V. Valli Kumari"])
        self.assertEqual(meta["authors"], [{"name": "V. Valli Kumari"}])
        self.assertEqual((meta["owner_position"], meta["citation_count"]), (1, 11))

    @patch("services.scholar_service.sync_papers_downstream")
    @patch("services.scholar_service.ingest_papers_batch")
    @patch("services.scholar_service._find_by_title")
    @patch("services.scholar_service._existing_paper", return_value=None)
    @patch("services.scholar_service._paper_create")
    @patch("services.scholar_service._owner_author_id", return_value="owner")
    @patch("services.scholar_service._drop_missing_links")
    @patch("services.scholar_service.repo")
    def test_add_papers_links_existing_and_dedupes(self, repo, _drop, _owner, create, _existing, by_title, ingest, _sync):
        profile = {**self._profile(), "verified_at": datetime.now(timezone.utc)}
        profile["papers"].append({**profile["papers"][0], "article_id": "dup", "cited_by": 0})
        repo.get_profile.return_value = profile
        create.side_effect = lambda m, _t: SimpleNamespace(title=m["title"], year=m["year"], authors=["x"])
        by_title.side_effect = lambda title, _y: "old1" if title.startswith("Second") else None
        ingest.side_effect = lambda cs: [SimpleNamespace(id=f"new{i}", title=c.title) for i, c in enumerate(cs)]
        out = scholar_service.add_papers(UID)
        self.assertEqual((out["added"], out["already_in_project"], out["remaining"], out["failed"]), (2, 1, 0, []))
        rows = {p["article_id"]: p for p in out["profile"]["papers"]}
        self.assertEqual(rows["a1"]["paper_id"], rows["dup"]["paper_id"])
        self.assertEqual(rows["a2"]["paper_id"], "old1")
        self.assertNotIn("added_by_import", rows["a2"])  # never rewrite counts of papers we didn't add
        self.assertEqual(ingest.call_args.args[0][0].authors, ["x", "owner"])


class TestRoutes(unittest.TestCase):
    def setUp(self):
        from routers.scholar import router
        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app)

    def test_bad_link_is_422(self):
        self.assertEqual(self.client.post("/scholar/profiles", json={"profile": "Asha Rao"}).status_code, 422)
        self.assertEqual(self.client.get("/scholar/profiles/short").status_code, 422)

    @patch("services.scholar_service.repo.get_profile", return_value=None)
    def test_unknown_profile_is_404(self, _get):
        self.assertEqual(self.client.get(f"/scholar/profiles/{UID}").status_code, 404)

    @patch("routers.scholar.scholar_service.import_profile", side_effect=scholar_client._refused())
    def test_scholar_refusal_is_429(self, _import):
        response = self.client.post("/scholar/profiles", json={"profile": UID})
        self.assertEqual(response.status_code, 429)
        self.assertIn("limiting", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()
