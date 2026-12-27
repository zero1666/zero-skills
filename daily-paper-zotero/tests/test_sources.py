"""Synthetic offline metadata only: none of these identifiers should be imported."""
import copy
import json
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import daily
from legacy_fixtures import legacy_prepare
from rating_fixtures import add_rating_fixture
import sources
from test_daily import feed, config, NOW


def crossref_item(doi="10.5555/offline-one", title="Synthetic offline paper", **kwargs):
    return {"DOI": doi, "title": [title], "type": "journal-article",
            "author": [{"given": "Synthetic", "family": str(i)} for i in range(9)],
            "published-online": {"date-parts": [[2026, 10, 9]]},
            "container-title": ["Synthetic journal"],
            "abstract": "<jats:p>Offline abstract. <jats:italic>No real experiment.</jats:italic></jats:p>", **kwargs}


def crossref(*items):
    return json.dumps({"status": "ok", "message": {"items": list(items), "total-results": 999}}).encode()


def epmc_item(doi="10.5555/offline-one", pmid="99999001", title="Synthetic offline paper", **kwargs):
    return {"source": "MED", "id": pmid, "pmid": pmid, "doi": doi, "title": title,
            "firstPublicationDate": "2026-10-09", "pubTypeList": {"pubType": ["Journal Article"]},
            "authorList": {"author": [{"fullName": f"Synthetic {i}"} for i in range(9)]},
            "abstractText": "<p>Offline abstract: never import these fixtures.</p>", **kwargs}


def epmc(*items):
    return json.dumps({"hitCount": 999, "resultList": {"result": list(items)}}).encode()


class ParserTests(unittest.TestCase):
    def test_normalize_doi_case_and_url(self):
        self.assertEqual(sources.normalize_doi("https://doi.org/10.5555/ABC%28x%29"), "10.5555/abc(x)")
        self.assertEqual(sources.normalize_doi(" DOI: 10.5555/ABC "), "10.5555/abc")

    def test_doi_rejects_bad_host_and_missing_prefix(self):
        for x in ("https://evil.test/10.5555/abc", "https://user@doi.org/10.5555/x", "hello", None, "10.5555/a b"):
            self.assertEqual(sources.normalize_doi(x), "")

    def test_crossref_keeps_full_authors_and_clean_abstract(self):
        p, total, _ = sources.parse_crossref(crossref(crossref_item()))
        self.assertEqual(len(p[0]["authors"]), 9)
        self.assertEqual(p[0]["abstract"], "Offline abstract. No real experiment.")
        self.assertEqual(total, 999)
        self.assertEqual(p[0]["identifier"], "10.5555/offline-one")
        self.assertEqual(p[0]["record_type"], "journal-article")
        self.assertFalse(p[0]["publication_status_verified"])

    def test_markup_does_not_run_scripts(self):
        self.assertEqual(sources.text('<p>Good</p><script>bad()</script><style>hidden</style><p>Also good</p>'), "Good Also good")

    def test_crossref_conference_kept(self):
        p, _, _ = sources.parse_crossref(crossref(crossref_item(type="proceedings-article")))
        self.assertEqual(p[0]["record_type"], "proceedings-article")

    def test_crossref_excludes_books_and_missing_doi(self):
        p, _, n = sources.parse_crossref(crossref(crossref_item(type="book"), crossref_item(doi="")))
        self.assertEqual(p, []); self.assertEqual(n, 2)

    def test_crossref_missing_abstract_stays_missing(self):
        p, _, _ = sources.parse_crossref(crossref(crossref_item(abstract=None)))
        self.assertEqual(p[0]["abstract_status"], "missing")
        self.assertEqual(p[0]["abstract"], "")

    def test_crossref_rejects_error_and_html(self):
        for raw in (b'{"status":"failed","message":"error"}', b'<html>Error</html>', b'[]'):
            with self.assertRaises(ValueError): sources.parse_crossref(raw)

    def test_online_date_not_index_date(self):
        p, _, _ = sources.parse_crossref(crossref(crossref_item(**{
            "published-online": {"date-parts": [[2024, 1, 1]]},
            "published-print": {"date-parts": [[2026, 10, 8]]},
            "indexed": {"date-time": "2026-10-08T00:00:00Z"}})))
        self.assertFalse(sources.in_window(p[0], NOW, 4))

    def test_month_year_never_fabricates_day(self):
        for parts in ([2026], [2026, 10]):
            p, _, _ = sources.parse_crossref(crossref(crossref_item(**{"published-online": {"date-parts": [parts]}})))
            self.assertFalse(sources.in_window(p[0], NOW, 4))
            self.assertNotEqual(p[0]["date_precision"], "day")

    def test_future_and_missing_dates_are_filtered(self):
        for parts in ([[2026, 10, 10]], [], [[2026, 13, 32]]):
            p, _, _ = sources.parse_crossref(crossref(crossref_item(**{"published-online": {"date-parts": parts}})))
            self.assertFalse(sources.in_window(p[0], NOW, 4))

    def test_day_window_is_inclusive(self):
        p = {"published": "2026-10-05", "date_precision": "day"}
        self.assertTrue(sources.in_window(p, NOW, 4))
        p["published"] = "2026-10-04"
        self.assertFalse(sources.in_window(p, NOW, 4))

    def test_epmc_full_authors_doi_and_pmid(self):
        p, n, _ = sources.parse_europepmc(epmc(epmc_item()))
        self.assertEqual(n, 999)
        self.assertEqual(len(p[0]["authors"]), 9)
        self.assertEqual(p[0]["paper_id"], "doi:10.5555/offline-one")
        self.assertIn("pmid:99999001", p[0]["dedup_aliases"])

    def test_epmc_pmid_without_doi(self):
        p, _, _ = sources.parse_europepmc(epmc(epmc_item(doi="")))
        self.assertEqual(p[0]["paper_id"], "pmid:99999001")
        self.assertEqual(p[0]["identifier"], "PMID: 99999001")

    def test_epmc_pmc_alone_is_not_fake_pmid(self):
        p, _, n = sources.parse_europepmc(epmc(epmc_item(doi="", pmid="", source="PMC", id="PMC123")))
        self.assertEqual(p, []); self.assertEqual(n, 1)

    def test_epmc_excludes_patents(self):
        p, _, n = sources.parse_europepmc(epmc(epmc_item(source="PAT")))
        self.assertEqual(p, []); self.assertEqual(n, 1)

    def test_preprint_in_pubmed_is_still_preprint(self):
        p, _, _ = sources.parse_europepmc(epmc(epmc_item(pubTypeList={"pubType": ["Preprint"]})))
        self.assertEqual(p[0]["record_type"], "preprint")
        p, _, _ = sources.parse_europepmc(epmc(epmc_item(source="PPR")))
        self.assertEqual(p[0]["record_type"], "preprint")

    def test_epmc_error_is_not_empty_success(self):
        with self.assertRaises(ValueError): sources.parse_europepmc(b'{"error":"invalid query"}')

    def test_metadata_url_rejects_credentials_local_and_scripts(self):
        for u in ("javascript:alert(1)", "https://localhost/foo", "https://127.0.0.1/a", "https://u:p@site.test/a", "https://site.test:42/a"):
            self.assertEqual(sources.safe_link(u), "")
        self.assertEqual(sources.safe_link("https://publisher.test/paper.pdf"), "https://publisher.test/paper.pdf")


class DedupeTests(unittest.TestCase):
    def test_same_doi_merges_source_provenance_and_abstract(self):
        a = sources.parse_crossref(crossref(crossref_item(abstract="")))[0][0]
        b = sources.parse_europepmc(epmc(epmc_item()))[0][0]
        result = sources.merge_records([a, b])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["sources"], ["crossref", "europepmc"])
        self.assertEqual(result[0]["abstract_source"], "europepmc")
        self.assertTrue(result[0]["abstract"])
        self.assertIn("pmid:99999001", result[0]["dedup_aliases"])

    def test_identical_titles_different_dois_not_merged(self):
        a = sources.parse_crossref(crossref(crossref_item(), crossref_item(doi="10.5555/offline-two")))[0]
        result = sources.merge_records(a)
        self.assertEqual(len(result), 2)
        self.assertTrue(result[0]["possible_duplicate_paper_ids"])

    def test_doi_conflicting_titles_are_not_silently_combined(self):
        a = sources.parse_crossref(crossref(crossref_item(), crossref_item(title="Different work")))[0]
        r = sources.merge_records(a)
        self.assertTrue(r[0]["identity_conflict"])
        self.assertEqual(len(r[0]["provenance"]), 2)

    def test_related_arxiv_doi_does_not_change_preprint_identity(self):
        a = sources.arxiv_record(daily.parse_feed(feed(("2610.00001v1",)))[0][0])
        a["related_published_doi"] = "10.5555/offline-one"
        b = sources.parse_crossref(crossref(crossref_item()))[0][0]
        r = sources.merge_records([a, b])
        self.assertEqual(len(r), 2)
        preprint = next(p for p in r if p.get("arxiv_id"))
        self.assertEqual(preprint["identifier"], "arXiv:2610.00001")
        self.assertNotIn("doi:10.5555/offline-one", sources.aliases(preprint))
        self.assertIn("doi:10.5555/offline-one", preprint["related_paper_ids"])


class ConfigPlanTests(unittest.TestCase):
    def setUp(self):
        self.c = daily.validate_config(config("/tmp/not-used"))

    def test_default_sources(self):
        self.assertEqual(self.c["sources"], ["arxiv", "crossref", "europepmc", "openalex"])

    def test_openalex_initial_search_is_date_bounded(self):
        self.c.update(sources=["openalex"], search_queries=["pancreatic cancer"], categories=[])
        plan = sources.request_plan(self.c, NOW, daily.query_url)
        self.assertEqual(len(plan), 1)
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(plan[0]["url"]).query)
        self.assertEqual(query["search"], ["pancreatic cancer"])
        self.assertIn("from_publication_date:2026-10-09", query["filter"][0])
        self.assertIn("to_publication_date:2026-10-09", query["filter"][0])
        self.assertEqual(query["per_page"], ["60"])

    def test_optional_no_arxiv(self):
        c = daily.validate_config({**self.c, "sources": ["crossref", "europepmc"], "categories": []})
        self.assertEqual(c["categories"], [])

    def test_missing_arxiv_categories_blocks(self):
        with self.assertRaises(ValueError): daily.validate_config({**self.c, "categories": []})

    def test_invalid_and_duplicate_sources(self):
        for src in ([], ["invented"], ["arxiv", "arxiv"], "arxiv", [12]):
            with self.assertRaises(ValueError): daily.validate_config({**self.c, "sources": src})

    def test_query_count_is_bounded(self):
        for queries in ([], ["a"] * 4, [""], ["a" * 201], "query"):
            with self.assertRaises(ValueError): daily.validate_config({**self.c, "search_queries": queries})

    def test_source_change_preserves_profile_history_path(self):
        original = daily.profile_dir(self.c)
        self.c.update(sources=["crossref", "arxiv", "europepmc"], search_queries=["audio classification"])
        self.assertEqual(daily.profile_dir(self.c), original)

    def test_global_budget_not_per_source(self):
        self.c.update(sources=list(sources.SOURCES), search_queries=["hearing", "audio classification", "sound recognition"])
        plan = sources.request_plan(self.c, NOW, daily.query_url)
        self.assertEqual(sum(p["budget"] for p in plan), 60)
        for source in sources.SOURCES:
            self.assertEqual(sum(p["budget"] for p in plan if p["source"] == source), 15)

    def test_openalex_is_collected_and_merged_with_crossref(self):
        item = {"type": "article", "doi": "https://doi.org/10.5555/offline-one",
                "title": "Synthetic offline paper", "publication_date": "2026-10-09",
                "abstract_inverted_index": {"Offline": [0], "abstract": [1]},
                "primary_location": {"source": {"display_name": "Synthetic journal", "type": "journal"}},
                "best_oa_location": {"is_oa": True, "pdf_url": "https://publisher.test/paper.pdf"}}
        c = {**self.c, "sources": ["crossref", "openalex"], "search_queries": ["synthetic"]}
        fixtures = {"crossref": [crossref(crossref_item()), crossref()],
                    "openalex": [json.dumps({"meta": {"count": 1}, "results": [item]}).encode()]}
        papers, reports = sources.collect(c, NOW, daily.query_url, daily.parse_feed, daily.download_feed, fixtures=fixtures)
        merged = sources.merge_records(papers)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["sources"], ["crossref", "openalex"])
        self.assertEqual(reports[-1]["status"], "ok")

    def test_small_budget_not_exceeded(self):
        self.c.update(sources=list(sources.SOURCES), candidate_limit=1)
        plan = sources.request_plan(self.c, NOW, daily.query_url)
        self.assertEqual(len(plan), 1)
        self.assertEqual(plan[0]["budget"], 1)

    def test_crossref_requests_both_publication_types(self):
        self.c.update(sources=["crossref"], search_queries=["audio classification"])
        plan = sources.request_plan(self.c, NOW, daily.query_url)
        self.assertEqual({p["record_type"] for p in plan}, {"journal-article", "proceedings-article"})
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(plan[0]["url"]).query)
        self.assertEqual(q["query.title"], ["audio classification"])
        self.assertIn("from-pub-date:2026-10-09", q["filter"][0])
        self.assertNotIn("from-index-date", q["filter"][0])

    def test_epmc_date_scope_and_abstract_request(self):
        self.c.update(sources=["europepmc"], search_queries=['audio" OR *'])
        plan = sources.request_plan(self.c, NOW, daily.query_url)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(plan[0]["url"]).query)
        self.assertEqual(q["resultType"], ["core"])
        self.assertIn("FIRST_PDATE:[2026-10-09 TO 2026-10-09]", q["query"][0])
        self.assertEqual(q["query"][0].count('"'), 2)


class FetchTests(unittest.TestCase):
    def test_forbidden_url_rejected_before_network(self):
        with patch.object(sources.urllib.request, "build_opener") as o:
            with self.assertRaises(ValueError): sources.download_json("https://evil.test/works")
            o.assert_not_called()

    def test_no_official_host_redirect_to_third_party(self):
        with self.assertRaises(ValueError):
            sources.ApiRedirect("api.crossref.org").redirect_request(None, None, 302, "", {}, "https://evil.test/works")

    def test_two_attempt_retry_cap(self):
        opener = Mock()
        opener.open.side_effect = urllib.error.HTTPError("url", 429, "limited", {}, None)
        with patch.object(sources.urllib.request, "build_opener", return_value=opener), patch.object(sources.time, "sleep") as pause:
            with self.assertRaises(urllib.error.HTTPError): sources.download_json(sources.CROSSREF_API)
        self.assertEqual(opener.open.call_count, 2)
        self.assertEqual(pause.call_count, 1)

    def test_404_not_retried(self):
        opener = Mock(); opener.open.side_effect = urllib.error.HTTPError("url", 404, "missing", {}, None)
        with patch.object(sources.urllib.request, "build_opener", return_value=opener), patch.object(sources.time, "sleep") as pause:
            with self.assertRaises(urllib.error.HTTPError): sources.download_json(sources.CROSSREF_API)
        pause.assert_not_called()


class MultiWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.c = {**config(self.tmp.name), "sources": ["crossref", "europepmc"], "search_queries": ["synthetic"], "categories": []}

    def prep(self, fixtures):
        return Path(legacy_prepare(self.c, now=NOW, raw_sources=fixtures)["run_dir"])

    def finish_pending(self, run):
        for row in daily.read_json(run / "results.json").values():
            daily.record(run, add_rating_fixture({"paper_id": row["paper_id"], "selection_reason": "synthetic", "stage": "pending", "note": "Offline fixture, no real operation"}))
        (run / "report.md").write_text("Offline fixture only.", encoding="utf-8")
        return daily.finish(run)

    def test_fixture_never_mixes_with_network(self):
        with patch.object(sources, "download_json") as net, patch.object(daily, "download_feed") as arxiv:
            run = self.prep({"crossref": [crossref(crossref_item())]})
        net.assert_not_called(); arxiv.assert_not_called()
        d = daily.read_json(run / "candidates.json")
        self.assertEqual(d["source_mode"], "offline_fixture")
        self.assertIn("europepmc", d["unavailable_or_unqueried_sources"])

    def test_failed_source_keeps_successful_candidates(self):
        run = self.prep({"crossref": [OSError("network unavailable"), OSError("network unavailable")], "europepmc": [epmc(epmc_item())]})
        d = daily.read_json(run / "candidates.json")
        self.assertEqual(len(d["candidates"]), 1)
        self.assertEqual(d["successful_sources"], ["europepmc"])
        self.assertFalse(d["retrieval_complete"])
        self.assertEqual(d["source_reports"][0]["status"], "failed")

    def test_all_failures_not_empty_success(self):
        run = self.prep({"crossref": [OSError("offline"), OSError("offline")], "europepmc": [OSError("offline")]})
        d = daily.read_json(run / "candidates.json")
        self.assertFalse(d["retrieval_complete"]); self.assertEqual(d["successful_sources"], [])
        self.assertEqual(d["candidates"], [])

    def test_multi_source_dedupe_and_no_sum_of_totals(self):
        run = self.prep({"crossref": [crossref(crossref_item()), crossref()], "europepmc": [epmc(epmc_item())]})
        d = daily.read_json(run / "candidates.json")
        self.assertEqual(len(d["candidates"]), 1)
        self.assertTrue(d["retrieval_complete"])
        self.assertIsNone(d["api_total_results"])
        self.assertEqual(d["candidates"][0]["sources"], ["crossref", "europepmc"])

    def test_record_doi_and_history_without_arxiv(self):
        run = self.prep({"crossref": [crossref(crossref_item()), crossref()], "europepmc": [epmc()]})
        r = daily.record(run, add_rating_fixture({"paper_id": "doi:10.5555/offline-one", "selection_reason": "synthetic"}))
        self.assertEqual(r["identifier"], "10.5555/offline-one")
        self.assertNotIn("arxiv_id", r)
        self.finish_pending(run)
        next_run = self.prep({"crossref": [crossref(crossref_item()), crossref()], "europepmc": [epmc()]})
        self.assertEqual(daily.read_json(next_run / "candidates.json")["candidates"], [])

    def test_record_pmid_and_later_doi_alias(self):
        run = self.prep({"crossref": [crossref(), crossref()], "europepmc": [epmc(epmc_item(doi=""))]})
        daily.record(run, add_rating_fixture({"paper_id": "pmid:99999001", "selection_reason": "synthetic"}))
        self.finish_pending(run)
        next_run = self.prep({"crossref": [crossref(crossref_item()), crossref()], "europepmc": [epmc(epmc_item())]})
        self.assertEqual(daily.read_json(next_run / "candidates.json")["candidates"], [])

    def test_unknown_doi_not_recordable(self):
        run = self.prep({"crossref": [crossref(crossref_item())]})
        with self.assertRaises(ValueError): daily.record(run, add_rating_fixture({"paper_id": "doi:10.5555/not-in-candidates", "selection_reason": "fixture"}))

    def test_identity_conflict_blocks_selection(self):
        run = self.prep({"crossref": [crossref(crossref_item()), crossref()], "europepmc": [epmc(epmc_item(title="Different work"))]})
        with self.assertRaises(ValueError): daily.record(run, add_rating_fixture({"paper_id": "doi:10.5555/offline-one", "selection_reason": "fixture"}))

    def test_limit_is_two_across_sources(self):
        run = self.prep({"crossref": [crossref(crossref_item(), crossref_item(doi="10.5555/offline-two", title="Second paper")), crossref()],
                         "europepmc": [epmc(epmc_item(doi="", title="Third paper"))]})
        daily.record(run, add_rating_fixture({"paper_id": "doi:10.5555/offline-one", "selection_reason": "fixture"}))
        daily.record(run, add_rating_fixture({"paper_id": "pmid:99999001", "selection_reason": "fixture"}))
        with self.assertRaises(ValueError): daily.record(run, add_rating_fixture({"paper_id": "doi:10.5555/offline-two", "selection_reason": "fixture"}))

    def test_missing_abstract_blocks_title_only_selection(self):
        run = self.prep({"crossref": [crossref(crossref_item(abstract=""))]})
        with self.assertRaises(ValueError):
            daily.record(run, add_rating_fixture({"paper_id": "doi:10.5555/offline-one", "selection_reason": "Title only"}))
        r = daily.record(run, add_rating_fixture({"paper_id": "doi:10.5555/offline-one", "selection_reason": "Offline fixture",
                               "screening_source_url": "https://publisher.test/offline", "screening_note": "Synthetic evidence, no real action"}))
        self.assertEqual(r["stage"], "selected")

    def test_old_history_migrated_and_backed_up_without_changing_path(self):
        c = daily.validate_config(self.c); profile = daily.profile_dir(c); profile.mkdir(parents=True)
        old = {"schema_version": 1, "papers": {"2610.00001": {"arxiv_id": "2610.00001v1", "base_id": "2610.00001", "first_selected_date": "2026-10-08", "title": "Old fixture", "run_dir": "old"}}}
        daily.atomic_json(profile / "history.json", old)
        run = self.prep({"crossref": [crossref(crossref_item())]})
        daily.record(run, add_rating_fixture({"paper_id": "doi:10.5555/offline-one", "selection_reason": "fixture"}))
        self.assertEqual(daily.read_json(profile / "history.v1.backup.json"), old)
        history = daily.load_history(profile)
        self.assertEqual(history["schema_version"], 2)
        self.assertIn("2610.00001", history["papers"])

    def test_old_arxiv_version_relation_marked_not_overwritten(self):
        c = daily.validate_config(self.c); profile = daily.profile_dir(c); profile.mkdir(parents=True)
        daily.atomic_json(profile / "history.json", {"schema_version": 1, "papers": {"2610.00001": {
            "arxiv_id": "2610.00001v1", "base_id": "2610.00001", "first_selected_date": "2026-10-08", "title": "Old fixture",
            "related_published_doi": "10.5555/offline-one", "run_dir": "old"}}})
        run = self.prep({"crossref": [crossref(crossref_item())]})
        payload = daily.read_json(run / "candidates.json")
        self.assertEqual(payload["candidates"], [])
        self.assertEqual(payload["history_skipped"][0]["history_keys"], ["2610.00001"])


if __name__ == "__main__":
    unittest.main()
