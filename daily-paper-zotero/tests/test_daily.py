"""Offline fixtures only; no Zotero, PDF download, LLM, or arXiv network access."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch, Mock
import urllib.error
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import daily
from legacy_fixtures import legacy_prepare
from rating_fixtures import add_rating_fixture

NOW = datetime(2026, 10, 9, 12, tzinfo=timezone.utc)


def feed(ids=("2610.00001v1", "2610.00002v1", "2610.00003v1"), published="2026-10-09T10:00:00Z", updated=None):
    entries = []
    for aid in ids:
        authors = ''.join(f'<author><name>Synthetic Author {i}</name></author>' for i in range(8))
        entries.append(f'''<entry><id>http://arxiv.org/abs/{aid}</id><title>Synthetic fixture {aid}</title>
        <summary>Offline fixture only. Never import these test records.</summary>
        {authors}<published>{published}</published><updated>{updated or published}</updated>
        <category term="cs.LG"/><arxiv:doi>10.0000/test-only{"" if aid.startswith("2610.00001") else "-" + aid.split("v")[0]}</arxiv:doi>
        <arxiv:journal_ref>Synthetic venue</arxiv:journal_ref></entry>''')
    return ('''<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom"
    xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/"><opensearch:totalResults>3</opensearch:totalResults>'''
            + ''.join(entries) + '</feed>').encode()


def config(out):
    return {"topic": "synthetic offline task", "categories": ["cs.LG"], "collection_name": "Test only",
            "output_dir": str(out), "date_mode": "today", "timezone": "Asia/Tokyo", "daily_limit": 2, "preprint_policy": "allow"}


class ParsingTests(unittest.TestCase):
    def test_modern_identifier(self):
        self.assertEqual(daily.arxiv_id("arXiv:2610.00001v2"), ("2610.00001", 2))

    def test_legacy_identifier(self):
        self.assertEqual(daily.arxiv_id("https://arxiv.org/pdf/hep-th/9901001v3.pdf"), ("hep-th/9901001", 3))

    def test_reject_foreign_identifier_host(self):
        with self.assertRaises(ValueError): daily.arxiv_id("https://example.com/abs/2610.00001")

    def test_reject_identifier_credentials(self):
        with self.assertRaises(ValueError): daily.arxiv_id("https://user:pass@arxiv.org/abs/2610.00001")

    def test_reject_malformed_identifier(self):
        with self.assertRaises(ValueError): daily.arxiv_id("not-an-id")

    def test_full_authors_and_version(self):
        papers, total = daily.parse_feed(feed())
        self.assertEqual(len(papers[0]["authors"]), 8)
        self.assertEqual(papers[0]["version"], 1)
        self.assertEqual(total, 3)

    def test_related_doi_is_not_primary_identifier(self):
        papers, _ = daily.parse_feed(feed())
        self.assertEqual(papers[0]["related_published_doi"], "10.0000/test-only")
        self.assertNotIn("doi", papers[0])
        self.assertFalse(papers[0]["publication_status_verified"])

    def test_version_deduplication(self):
        papers, _ = daily.parse_feed(feed(("2610.00001v1", "2610.00001v3", "2610.00001v2")))
        self.assertEqual(len(papers), 1)
        self.assertEqual(papers[0]["version"], 3)

    def test_reject_dtd(self):
        with self.assertRaises(ValueError): daily.parse_feed(b'<!DOCTYPE feed><feed/>')

    def test_reject_nonfeed(self):
        with self.assertRaises(ValueError): daily.parse_feed(b'<html>error</html>')

    def test_reject_api_error_entry(self):
        raw = feed().replace(b'http://arxiv.org/abs/2610.00001v1', b'http://arxiv.org/api/errors')
        with self.assertRaises(ValueError): daily.parse_feed(raw)

    def test_require_timezone(self):
        with self.assertRaises(ValueError): daily.parse_time("2026-10-09T12:00:00")

    def test_query_is_bounded_and_multi_category(self):
        c = daily.validate_config(config('/tmp/not-used'))
        c['categories'] = ['cs.SD', 'eess.AS']
        url, query = daily.query_url(c, NOW)
        self.assertIn('cat:cs.SD OR cat:eess.AS', query)
        self.assertIn('submittedDate:[202610081500 TO 202610091200]', query)
        self.assertIn('max_results=60', url)

    def test_http_retry_is_bounded(self):
        opener = Mock()
        opener.open.side_effect = urllib.error.HTTPError('url', 429, 'limit', {}, None)
        with patch.object(daily.urllib.request, 'build_opener', return_value=opener), patch.object(daily.time, 'sleep') as wait:
            with self.assertRaises(urllib.error.HTTPError): daily.download_feed(daily.API)
        self.assertEqual(opener.open.call_count, 3)
        self.assertEqual(wait.call_count, 2)

    def test_redirect_refuses_other_host(self):
        handler = daily.OfficialRedirect()
        with self.assertRaises(ValueError): handler.redirect_request(None, None, 302, '', {}, 'https://evil.example/feed')


class ConfigTests(unittest.TestCase):
    def test_blank_topic_blocks(self):
        c = config('/tmp/not-used'); c['topic'] = ''
        with self.assertRaises(ValueError): daily.validate_config(c)

    def test_more_than_two_is_rejected(self):
        c = config('/tmp/not-used'); c['daily_limit'] = 3
        with self.assertRaises(ValueError): daily.validate_config(c)

    def test_boolean_is_not_count(self):
        c = config('/tmp/not-used'); c['daily_limit'] = True
        with self.assertRaises(ValueError): daily.validate_config(c)

    def test_unknown_field_is_rejected(self):
        c = config('/tmp/not-used'); c['api_key'] = 'not-a-real-key'
        with self.assertRaises(ValueError): daily.validate_config(c)

    def test_category_query_injection_rejected(self):
        c = config('/tmp/not-used'); c['categories'] = ['cs.LG OR all:*']
        with self.assertRaises(ValueError): daily.validate_config(c)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.c = config(Path(self.tmp.name))

    def prep(self, **kwargs):
        return Path(legacy_prepare(self.c, now=NOW, raw_feed=kwargs.get('raw', feed()))['run_dir'])

    def select(self, run, aid='2610.00001v1', **values):
        return daily.record(run, add_rating_fixture({'arxiv_id': aid, 'selection_reason': 'synthetic test selection', **values}))

    def end_pending(self, run):
        results = daily.read_json(run / 'results.json')
        for row in results.values():
            self.select(run, row['arxiv_id'], stage='pending', note='Offline fixture: no real operation performed')
        (run / 'report.md').write_text('Offline fixture report, not real reading.', encoding='utf-8')
        return daily.finish(run)

    def test_prepare_no_history_and_fixture_mark(self):
        run = self.prep()
        data = daily.read_json(run/'candidates.json')
        self.assertEqual(data['source_mode'], 'offline_fixture')
        self.assertEqual(len(data['candidates']), 3)

    def test_future_papers_excluded(self):
        run = self.prep(raw=feed(published='2026-10-10T12:00:00Z'))
        self.assertFalse(daily.read_json(run/'candidates.json')['candidates'])

    def test_old_updated_paper_not_treated_as_new(self):
        run = self.prep(raw=feed(published='2025-01-01T12:00:00Z', updated='2026-10-09T10:00:00Z'))
        self.assertFalse(daily.read_json(run/'candidates.json')['candidates'])

    def test_active_lock_blocks_duplicate_run(self):
        self.prep()
        with self.assertRaises(ValueError): self.prep()

    def test_failed_prepare_releases_lock(self):
        with self.assertRaises((ValueError, ET.ParseError)): self.prep(raw=b'<bad')
        self.assertFalse((daily.profile_dir(daily.validate_config(self.c))/'.active-run.json').exists())
        self.prep()

    def test_reservation_limits_two(self):
        run = self.prep()
        self.select(run); self.select(run, '2610.00002v1')
        with self.assertRaises(ValueError): self.select(run, '2610.00003v1')

    def test_unknown_candidate_is_rejected(self):
        run = self.prep()
        with self.assertRaises(ValueError): self.select(run, '2610.99999')

    def test_done_without_evidence_rejected(self):
        run = self.prep()
        with self.assertRaises(ValueError): self.select(run, stage='done')

    def test_pdf_confirmation_requires_file_evidence(self):
        run = self.prep()
        with self.assertRaises(ValueError): self.select(run, pdf_status='file_confirmed', attachment_key='ABCDEFGH')

    def test_abstract_cannot_be_fulltext_brief(self):
        run = self.prep()
        with self.assertRaises(ValueError):
            self.select(run, reading_status='brief_ready', text_source='abstract_only', source_locations=['Abstract'], identity_status='matched')

    def test_source_locations_must_be_list(self):
        run = self.prep()
        with self.assertRaises(ValueError):
            self.select(run, reading_status='brief_ready', text_source='fixture', source_locations='not a list', identity_status='matched')

    def test_ready_brief_can_coexist_with_file_pending(self):
        run = self.prep()
        r = self.select(run, reading_status='brief_ready', text_source='attachment fixture',
                        source_locations=['Methods', 'Results'], identity_status='matched', stage='pending', note='File still unconfirmed')
        self.assertEqual(r['outcome'], 'partial')

    def test_complete_state_requires_all_checks(self):
        run = self.prep()
        r = self.select(run, metadata_status='saved', collection_status='confirmed', pdf_status='file_confirmed',
                        reading_status='brief_ready', identity_status='matched', stage='done',
                        item_key='ABCDEFGH', collection_key='BCDEFGHI', attachment_key='CDEFGHIJ',
                        file_evidence={'file_readable': True, 'pdf_header_valid': True},
                        text_source='synthetic attachment fixture', source_locations=['Methods', 'Results'])
        self.assertEqual(r['outcome'], 'complete')
        (run/'report.md').write_text('Synthetic fixture, not an actual paper report.', encoding='utf-8')
        self.assertEqual(daily.finish(run)['complete_count'], 1)

    def test_preserve_keys_on_resume(self):
        run = self.prep()
        self.select(run, item_key='ABCDEFGH', metadata_status='saved')
        with self.assertRaises(ValueError): self.select(run, item_key='ZZZZZZZZ')
        self.assertEqual(self.select(run, stage='pending', note='Test only')['item_key'], 'ABCDEFGH')

    def test_history_is_authoritative_after_interrupted_result_save(self):
        run = self.prep(); self.select(run)
        stale = daily.read_json(run/'results.json')
        self.select(run, item_key='ABCDEFGH', metadata_status='saved')
        daily.atomic_json(run/'results.json', stale)
        self.assertEqual(self.select(run, stage='pending', note='Test only')['item_key'], 'ABCDEFGH')

    def test_finish_needs_real_report_file(self):
        run = self.prep()
        with self.assertRaises(ValueError): daily.finish(run)

    def test_finish_rejects_unfinished_selected(self):
        run = self.prep(); self.select(run)
        (run/'report.md').write_text('Fixture', encoding='utf-8')
        with self.assertRaises(ValueError): daily.finish(run)

    def test_no_match_can_finish_zero(self):
        run = self.prep()
        (run/'report.md').write_text('No suitable papers in this synthetic fixture.', encoding='utf-8')
        self.assertEqual(daily.finish(run)['selected_count'], 0)

    def test_finish_is_idempotent(self):
        run = self.prep(); self.select(run)
        a = self.end_pending(run)
        self.assertEqual(a, daily.finish(run))

    def test_finish_recovers_lock_after_manifest_commit(self):
        run = self.prep(); self.select(run)
        profile = Path(daily.read_json(run/'run.json')['profile_dir'])
        lock = daily.read_json(profile/'.active-run.json')
        self.end_pending(run)
        daily.atomic_json(profile/'.active-run.json', lock)
        daily.finish(run)
        self.assertFalse((profile/'.active-run.json').exists())

    def test_old_finish_cannot_unlock_a_new_run(self):
        run = self.prep(); self.select(run); self.end_pending(run)
        second = self.prep()
        profile = Path(daily.read_json(second/'run.json')['profile_dir'])
        daily.finish(run)
        self.assertEqual(daily.read_json(profile/'.active-run.json')['run_dir'], str(second))

    def test_history_prevents_repeat_recommendation(self):
        run = self.prep(); self.select(run); self.end_pending(run)
        next_run = self.prep()
        candidates = daily.read_json(next_run/'candidates.json')['candidates']
        self.assertNotIn('2610.00001', [p['base_id'] for p in candidates])

    def test_same_day_quota_skips_fetch(self):
        run = self.prep(); self.select(run); self.select(run, '2610.00002v1'); self.end_pending(run)
        with patch.object(daily, 'download_feed') as fetch:
            next_run = daily.prepare(self.c, now=NOW)
            fetch.assert_not_called()
        self.assertEqual(next_run['remaining_new_selections'], 0)

    def test_corrupt_history_not_overwritten(self):
        profile = daily.profile_dir(daily.validate_config(self.c)); profile.mkdir(parents=True)
        (profile/'history.json').write_text('{broken', encoding='utf-8')
        with self.assertRaises(ValueError): self.prep()
        self.assertEqual((profile/'history.json').read_text(), '{broken')

    def test_profile_separates_research_topics(self):
        c1 = daily.validate_config(self.c)
        c2 = {**c1, 'topic': 'Another topic'}
        self.assertNotEqual(daily.profile_dir(c1), daily.profile_dir(c2))


if __name__ == '__main__': unittest.main()
