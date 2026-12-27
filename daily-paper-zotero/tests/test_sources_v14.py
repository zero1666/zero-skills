"""Offline checks for the 1.4 source request and retrieval policy."""
import json
import sys
import unittest
import urllib.error
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import sources


NOW = datetime(2026, 10, 10, 2, 0, tzinfo=timezone.utc)


def config(**changes):
    return {"sources": ["crossref"], "search_queries": ["audio recognition classification"],
            "candidate_limit": 60, "timezone": "Asia/Shanghai", "date_mode": "recent",
            "lookback_days": 3, **changes}


def arxiv_query(_config, _now):
    return "https://export.arxiv.org/api/query", "synthetic"


def query_params(request):
    return urllib.parse.parse_qs(urllib.parse.urlsplit(request["url"]).query)


class RequestPlanTests(unittest.TestCase):
    def test_legacy_audio_phrase_expands_to_three_title_queries_with_shared_budget(self):
        plan = sources.request_plan(config(), NOW, arxiv_query)
        self.assertEqual(sum(request["budget"] for request in plan), 60)
        self.assertEqual({request["query"] for request in plan}, {
            "audio classification", "sound event detection", "acoustic scene classification"})
        self.assertEqual({request["record_type"] for request in plan},
                         {"journal-article", "proceedings-article"})
        for request in plan:
            params = query_params(request)
            self.assertEqual(params["query.title"], [request["query"]])
            self.assertNotIn("query", params)
            self.assertIn("from-pub-date:2026-10-08", params["filter"][0])
            self.assertIn("until-pub-date:2026-10-10", params["filter"][0])

    def test_today_mode_uses_only_local_today(self):
        plan = sources.request_plan(config(date_mode="today", search_queries=["sound event detection"]), NOW, arxiv_query)
        params = query_params(plan[0])
        self.assertIn("from-pub-date:2026-10-10", params["filter"][0])
        self.assertIn("until-pub-date:2026-10-10", params["filter"][0])


class RelevanceTests(unittest.TestCase):
    def test_collect_keeps_weak_match_and_records_lexical_signal(self):
        raw = json.dumps({"status": "ok", "message": {"items": [{
            "type": "journal-article", "DOI": "10.5555/unrelated", "title": ["Visual navigation"],
            "abstract": "Map alignment", "published-online": {"date-parts": [[2026, 10, 9]]}}],
            "total-results": 1}}).encode()
        records, logs = sources.collect(
            config(search_queries=["sound event detection"], candidate_limit=1), NOW,
            arxiv_query, lambda raw: ([], 0), lambda url: b"", fixtures={"crossref": [raw]})
        self.assertEqual(len(records), 1)
        signal = records[0]["lexical_relevance"]
        self.assertEqual(signal["query"], "sound event detection")
        self.assertEqual(signal["title_matches"], [])
        self.assertEqual(signal["abstract_matches"], [])
        self.assertEqual(logs[0]["status"], "ok")

    def test_title_terms_are_distinguished_from_abstract_terms(self):
        signal = sources.lexical_relevance(
            "Sound event detection using transformers", "Audio classification benchmark",
            "sound event detection")
        self.assertEqual(signal["title_matches"], ["sound", "event", "detection"])
        self.assertEqual(signal["abstract_matches"], [])

    def test_merge_preserves_signals_from_distinct_queries(self):
        first = {"paper_id": "doi:10.5555/one", "base_id": "doi:10.5555/one",
                 "doi": "10.5555/one", "title": "Sound event detection", "sources": ["crossref"],
                 "lexical_relevance": sources.lexical_relevance("Sound event detection", "", "audio classification")}
        second = {**first, "lexical_relevance": sources.lexical_relevance(
            "Sound event detection", "", "sound event detection")}
        merged = sources.merge_records([first, second])
        self.assertEqual(len(merged), 1)
        self.assertEqual({signal["query"] for signal in merged[0]["lexical_relevance_signals"]},
                         {"audio classification", "sound event detection"})


class RetryTests(unittest.TestCase):
    def test_ssl_urlerror_is_retried_once_without_replacing_tls_context(self):
        opener = Mock()
        opener.open.side_effect = urllib.error.URLError("SSL handshake failed")
        with patch.object(sources.urllib.request, "build_opener", return_value=opener), \
                patch.object(sources.time, "sleep") as pause:
            with self.assertRaises(urllib.error.URLError):
                sources.download_json(sources.CROSSREF_API)
        self.assertEqual(opener.open.call_count, 2)
        self.assertEqual(pause.call_count, 1)

    def test_collect_reports_successful_retry_attempt_count(self):
        raw = json.dumps({"status": "ok", "message": {"items": [], "total-results": 0}}).encode()
        response = Mock()
        response.read.return_value = raw
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        opener = Mock()
        opener.open.side_effect = [urllib.error.URLError("connection reset"), response]
        with patch.object(sources.urllib.request, "build_opener", return_value=opener), \
                patch.object(sources.time, "sleep"):
            records, logs = sources.collect(
                config(search_queries=["audio classification"], candidate_limit=1), NOW,
                arxiv_query, lambda raw: ([], 0), lambda url: b"")
        self.assertEqual(records, [])
        self.assertEqual(logs[0]["status"], "ok")
        self.assertEqual(logs[0]["attempts"], 2)


if __name__ == "__main__":
    unittest.main()
