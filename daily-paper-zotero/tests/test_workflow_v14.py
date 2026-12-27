"""Offline contract tests: never import these fixtures into Zotero."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from test_daily import config, feed, NOW
from rating_fixtures import add_rating_fixture
import daily
from legacy_fixtures import legacy_prepare


class WorkflowTests(unittest.TestCase):
    def test_new_runs_never_accept_more_than_sixty_candidates(self):
        c = config('unused'); c['candidate_limit'] = 61
        with self.assertRaisesRegex(ValueError, 'candidate_limit'): daily.validate_config(c)

    def test_new_defaults_and_recent_feed(self):
        with tempfile.TemporaryDirectory() as out:
            c = config(out)
            c.pop('date_mode', None); c.pop('timezone', None)
            actual = daily.validate_config(c)
            self.assertEqual((actual['date_mode'], actual['timezone'], actual['lookback_days']),
                             ('recent', 'Asia/Shanghai', 3))
            result = legacy_prepare(c, now=NOW, raw_feed=feed(published='2026-10-07T10:00:00Z'))
            self.assertGreater(result['new_candidate_count'], 0)

    def test_zotero_runtime_defaults_are_loopback_and_enabled(self):
        actual = daily.validate_config(config('unused'))
        self.assertTrue(actual['auto_start_zotero'])
        self.assertEqual(actual['mcp_endpoint'], 'http://127.0.0.1:23120/mcp')

    def test_test_once_bypasses_quota_without_mutating_config_or_history(self):
        with tempfile.TemporaryDirectory() as out:
            c = config(out); c['daily_limit'] = 1
            profile = daily.profile_dir(daily.validate_config(c))
            history = {'schema_version': 1, 'papers': {'2610.99999': {
                'first_selected_date': '2026-10-09', 'title': 'Already selected'}}}
            daily.atomic_json(profile / 'history.json', history)
            result = legacy_prepare(c, now=NOW, raw_feed=feed(), run_mode='test_once')
            self.assertEqual(result['remaining_new_selections'], 1)
            self.assertEqual(result['run_mode'], 'test_once')
            self.assertEqual(c['daily_limit'], 1)
            self.assertEqual(daily.load_history(profile), history)
            run = Path(result['run_dir'])
            row = add_rating_fixture({'arxiv_id': '2610.00001v1', 'selection_reason': 'Fixture'})
            daily.record(run, row)
            daily.record(run, row)  # checkpoint resume is not a new selection
            row['arxiv_id'] = '2610.00002v1'
            with self.assertRaisesRegex(ValueError, 'Test|test'):
                daily.record(run, row)

    def test_title_and_related_history_are_excluded(self):
        with tempfile.TemporaryDirectory() as out:
            c = config(out)
            profile = daily.profile_dir(daily.validate_config(c))
            daily.atomic_json(profile / 'history.json', {'schema_version': 1, 'papers': {
                'doi:10.1234/old': {'first_selected_date': '2026-10-08',
                                  'title': 'SYNTHETIC fixture 2610.00001v1!'}}})
            result = legacy_prepare(c, now=NOW, raw_feed=feed(('2610.00001v1',)))
            self.assertEqual(result['new_candidate_count'], 0)

    def test_mixed_requests_show_partial_source(self):
        import workflow
        state = workflow.retrieval_summary(['crossref'], [
            {'source': 'crossref', 'status': 'ok'},
            {'source': 'crossref', 'status': 'failed', 'error': 'TLS EOF'}], 'live_multi_api')
        self.assertEqual(state['retrieval_state'], 'partial')
        self.assertEqual(state['source_states']['crossref'], 'partial')
        self.assertEqual(state['failed_request_count'], 1)

    def test_zero_candidates_not_confused_with_fetch_failure(self):
        import workflow
        m = {'status': 'finished', 'run_mode': 'daily'}
        p = {'candidates': [], 'retrieval_state': 'failed', 'source_mode': 'live_multi_api'}
        self.assertEqual(workflow.outcome(m, p, {}), 'retrieval_failed')
        p['retrieval_state'] = 'complete'
        self.assertEqual(workflow.outcome(m, p, {}), 'no_candidates')
        p['source_mode'] = 'daily_limit_reached_no_fetch'
        self.assertEqual(workflow.outcome(m, p, {}), 'quota_exhausted')

    def test_dedup_requires_actual_search_fields_and_rejects_uncertainty(self):
        import workflow
        paper = {'paper_id': 'arxiv:2610.00001', 'arxiv_id': '2610.00001v2', 'title': 'Audio Test'}
        with self.assertRaises(ValueError): workflow.validate_dedup({}, paper, 'test_once')
        row = {'library_id': 1, 'metadata_status': 'not_attempted', 'dedup_check': {
            'library_id': 1, 'identifier_queries': ['2610.00001'], 'title_query': 'Audio Test',
            'checked_at': NOW.isoformat(), 'pagination_complete': True,
            'match_status': 'new', 'matched_item_keys': []}}
        workflow.validate_dedup(row, paper, 'test_once')
        row['dedup_check']['match_status'] = 'uncertain'
        with self.assertRaises(ValueError): workflow.validate_dedup(row, paper, 'test_once')
        row['dedup_check'].update(match_status='existing', matched_item_keys=['ABCDEFGH'])
        row.update(metadata_status='reused', item_key='ABCDEFGH')
        with self.assertRaises(ValueError): workflow.validate_dedup(row, paper, 'test_once')
        workflow.validate_dedup(row, paper, 'daily')

    def test_test_pass_requires_live_new_item_and_full_verification(self):
        import workflow
        m = {'status': 'finished', 'run_mode': 'test_once'}
        p = {'candidates': [{}], 'retrieval_state': 'complete', 'source_mode': 'live_multi_api'}
        rows = {'p': {'outcome': 'complete', 'metadata_status': 'reused'}}
        self.assertEqual(workflow.outcome(m, p, rows), 'partial')
        rows['p']['metadata_status'] = 'saved'
        self.assertEqual(workflow.outcome(m, p, rows), 'complete')
        p['source_mode'] = 'offline_fixture'
        self.assertEqual(workflow.outcome(m, p, rows), 'offline_test_only')

    def test_live_reservation_blocks_missing_queries_before_history_write(self):
        with tempfile.TemporaryDirectory() as out:
            c = config(out); c['sources'] = ['arxiv']
            result = legacy_prepare(c, now=NOW, raw_feed=feed(('2610.00001v1',)), run_mode='test_once')
            run = Path(result['run_dir'])
            payload = daily.read_json(run / 'candidates.json')
            payload['source_mode'] = 'live_multi_api'  # mocked live boundary; no MCP call
            daily.atomic_json(run / 'candidates.json', payload)
            row = add_rating_fixture({'arxiv_id': '2610.00001v1', 'selection_reason': 'Fixture', 'library_id': 1})
            with patch('daily.datetime') as clock:
                clock.now.return_value = NOW
                clock.fromisoformat.side_effect = __import__('datetime').datetime.fromisoformat
                with self.assertRaisesRegex(ValueError, 'dedup_check'): daily.record(run, row)
                self.assertEqual(daily.load_history(Path(daily.read_json(run / 'run.json')['profile_dir']))['papers'], {})
                row['dedup_check'] = {'library_id': 1, 'identifier_queries': ['2610.00001', '10.0000/test-only'],
                    'title_query': payload['candidates'][0]['title'], 'checked_at': NOW.isoformat(),
                    'pagination_complete': True, 'match_status': 'new', 'matched_item_keys': []}
                daily.record(run, row)
                self.assertEqual(daily.read_json(run / 'run.json')['remaining_new_selections'], 0)
                # A race discovered by skipExisting after reservation is recorded as reused,
                # never hidden and never counted as a successful new-import test.
                row.update(metadata_status='reused', item_key='ABCDEFGH', stage='pending', note='Race: existing item')
                row['dedup_check'].update(match_status='existing', matched_item_keys=['ABCDEFGH'])
                daily.record(run, row)
                (run / 'report.md').write_text('Offline test fixture: no real import.', encoding='utf-8')
                end = daily.finish(run)
                self.assertEqual(end['outcome_status'], 'partial')
                self.assertEqual(end['new_item_count'], 0)

    def test_empty_finished_test_and_partial_source_cannot_pass(self):
        import workflow
        m = {'status': 'finished', 'run_mode': 'test_once'}
        p = {'source_mode': 'live_multi_api', 'retrieval_state': 'complete', 'candidates': [{}]}
        self.assertEqual(workflow.outcome(m, p, {}), 'no_eligible_candidates')
        p['retrieval_state'] = 'partial'
        self.assertEqual(workflow.outcome(m, p, {'x': {'metadata_status': 'saved', 'outcome': 'complete'}}), 'partial')

    def test_legacy_payload_without_sources_is_unverified_not_failed(self):
        import workflow
        state = workflow.status_fields({'config': {}, 'status': 'prepared'},
            {'source_mode': 'live_arxiv_api', 'candidates': [{}]}, {})
        self.assertEqual(state['retrieval_state'], 'legacy_unverified')
        self.assertEqual(state['outcome_status'], 'ready')
        self.assertEqual(state['source_states'], {'arxiv': 'unverified'})

    def test_legacy_record_and_finish_preserve_missing_sources_shape(self):
        with tempfile.TemporaryDirectory() as out:
            result = legacy_prepare(config(out), now=NOW, raw_feed=feed(('2610.00001v1',)))
            run = Path(result['run_dir'])
            manifest = daily.read_json(run / 'run.json')
            manifest['config'].pop('sources')
            manifest.pop('workflow_version'); manifest.pop('selection_policy_version')
            daily.atomic_json(run / 'run.json', manifest)
            payload = daily.read_json(run / 'candidates.json')
            payload.pop('source_reports'); payload['source_mode'] = 'live_arxiv_api'
            daily.atomic_json(run / 'candidates.json', payload)
            daily.record(run, {'arxiv_id': '2610.00001v1', 'selection_reason': 'Legacy fixture',
                              'stage': 'pending', 'note': 'Offline fixture recovery'})
            (run / 'report.md').write_text('Legacy recovery fixture.', encoding='utf-8')
            end = daily.finish(run)
            self.assertEqual(end['status'], 'finished')
            self.assertEqual(end['retrieval_state'], 'legacy_unverified')
            self.assertEqual(end['outcome_status'], 'partial')
            self.assertFalse((Path(manifest['profile_dir']) / '.active-run.json').exists())


if __name__ == '__main__': unittest.main()
