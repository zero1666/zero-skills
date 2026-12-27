"""v1.9.0 真实默认策略离线契约测试；所有资料为合成数据。"""
import copy
import io
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import daily
import shortlist
from test_daily import config, feed, NOW


class CheckpointIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = config(self.tmp.name)
        self.config['sources'] = ['arxiv']
        self.prepared = daily.prepare(self.config, now=NOW, raw_feed=feed())
        self.run = Path(self.prepared['run_dir'])
        self.profile = self.run.parent.parent
        self.candidates = daily.read_json(self.run / 'candidates.json')['candidates']

    def test_previous_non_routed_checkpoint_still_validates(self):
        old = daily.read_json(self.run / 'run.json')
        old['workflow_version'] = '1.7.1'
        old['screening_workflow_version'] = '1.7.1'
        self.assertTrue(shortlist.validate_policy(old))

    def test_v172_non_routed_checkpoint_still_validates(self):
        old = daily.read_json(self.run / 'run.json')
        old['workflow_version'] = '1.7.2'
        old['screening_workflow_version'] = '1.7.2'
        self.assertTrue(shortlist.validate_policy(old))

    def reservation(self, index=0):
        p = self.candidates[index]
        aliases = shortlist.workflow.identity_aliases(p)
        return dict(paper_id=p['paper_id'], library_id=1, selection_reason='合成资料：方法相关',
                    selection_check=dict(basis='abstract', identity_verified=True, relevance='high',
                        publication_status='preprint', publication_date='2026-10-09',
                        update_check='checked_no_notice_found', evidence_urls=[p['url']], evidence_note='离线模拟证据'),
                    dedup_check=dict(library_id=1, identifier_queries=[a.split(':', 1)[1] for a in aliases],
                        title_query=p['title'], checked_at=NOW.isoformat(), pagination_complete=True,
                        match_status='new', matched_item_keys=[]), stage='pending', note='等待审阅')

    def command(self, command, index=0, **fields):
        return shortlist.acquisition(self.run, dict(paper_id=self.candidates[index]['paper_id'], **fields), command)

    def read_success(self, index=0):
        a = self.command('attempt', index, source='publisher.example', request='只读合成正文')
        self.command('complete', index, attempt_id=a['attempt_id'], outcome='success', evidence_note='读到模拟正文')

    def selected(self, index=0):
        row = shortlist.record(self.run, self.reservation(index))
        self.read_success(index)
        row.pop('acquisition_attempts')
        row.update(identity_status='matched', text_source='合成正文', source_locations=['Methods', 'Results'],
                   reading_status='brief_ready', decision='selected', comparison_reason='方法更适合需求')
        row['selection_check']['basis'] = 'key_sections'
        return shortlist.record(self.run, row)

    def target(self):
        return dict(library_id=1, collection_key='FINAL001', verification=dict(
            method='get_collection_details', library_id=1, collection_key='FINAL001',
            collection_name=self.config['collection_name'], checked_at=NOW.isoformat(), evidence_note='离线分类详情'))

    def final_row(self, row):
        result = copy.deepcopy(row)
        result.update(collection_key='FINAL001', stage='selected', metadata_status='not_attempted',
                      collection_status='pending', pdf_status='not_checked')
        return result

    def reserve_final(self):
        row = self.selected()
        shortlist.bind_target(self.run, self.target())
        return daily.record(self.run, self.final_row(row))

    def imported(self, reserved):
        return dict(reserved, stage='done', item_key='ITEM0001', attachment_key='ATTACH01', metadata_status='saved',
                    collection_status='confirmed', pdf_status='file_confirmed',
                    file_evidence=dict(file_readable=True, pdf_header_valid=True),
                    collection_evidence=dict(method='get_item_details', library_id=1, item_key='ITEM0001',
                        collection_keys=['FINAL001'], checked_at=datetime.now(timezone.utc).isoformat(),
                        evidence_note='离线模拟独立回读'))

    def report(self):
        (self.run / 'report.md').write_text('离线合成报告，无真实导入。', encoding='utf-8')

    def test_default_policy_exists_on_first_manifest_write(self):
        with tempfile.TemporaryDirectory() as out:
            captured = []
            original = daily.atomic_json
            def save(path, value):
                if path.name == 'run.json':
                    captured.append(copy.deepcopy(value))
                original(path, value)
            with patch.object(daily, 'atomic_json', side_effect=save):
                result = daily.prepare(config(out), now=NOW, raw_feed=feed())
            self.assertEqual(len(captured), 1)
            self.assertEqual(captured[0]['screening_policy'], shortlist.POLICY)
            self.assertEqual(captured[0]['screening_workflow_version'], '1.9.0')
            self.assertEqual(captured[0]['workflow_version'], '1.9.0')
            self.assertEqual(result['screening_policy'], shortlist.POLICY)

    def test_candidate_is_local_and_does_not_consume_final_slot(self):
        with patch.object(daily, 'validate_result', side_effect=AssertionError('候选不得强制入库')):
            row = self.selected()
        self.assertFalse(row.get('item_key'))
        self.assertEqual(row['metadata_status'], 'not_attempted')
        self.assertEqual(daily.load_history(self.profile)['papers'], {})
        self.assertEqual(daily.read_json(self.run / 'run.json')['remaining_new_selections'], 2)
        self.assertEqual(shortlist.summary(daily.read_json(self.run / 'run.json'))['candidate_new_item_count'], 0)

    def test_candidates_reject_saved_and_write_keys(self):
        for change in ({'metadata_status': 'saved', 'item_key': 'ITEM0001'}, {'metadata_status': 'reused'},
                       {'candidate_collection_key': 'CAND0001'}, {'attachment_key': 'ATTACH01'},
                       {'collection_status': 'confirmed'}, {'item_key': 'ITEM0001'}, {'job_id': 'job'},
                       {'metadata_status': []}, {'reading_status': True}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                shortlist.record(self.run, dict(self.reservation(), **change))

    def test_existing_item_is_read_only_provenance(self):
        row = self.reservation()
        row['existing_item_key'] = 'EXIST001'
        row['dedup_check'].update(match_status='existing', matched_item_keys=['EXIST001'])
        saved = shortlist.record(self.run, row)
        self.assertEqual(saved['metadata_status'], 'not_attempted')
        self.assertNotIn('item_key', saved)
        self.command('attempt', source='zotero:1', request='get_content EXIST001 的已有附件，只读')
        self.assertEqual(daily.load_history(self.profile)['papers'], {})

    def test_requires_actual_title_and_abstract_not_just_note(self):
        payload = daily.read_json(self.run / 'candidates.json')
        payload['candidates'][0]['abstract'] = ''
        daily.atomic_json(self.run / 'candidates.json', payload)
        row = dict(self.reservation(), screening_source_url='https://publisher.example/paper', screening_note='仅有说明')
        with self.assertRaises(ValueError):
            shortlist.record(self.run, row)
        row['screening_abstract'] = '合成资料的实际摘要文本'
        shortlist.record(self.run, row)
        payload['candidates'][0]['title'] = ' '
        daily.atomic_json(self.run / 'candidates.json', payload)
        with self.assertRaises(ValueError):
            shortlist.record(self.run, row)

    def test_candidate_budget_three_failures_still_count(self):
        for i in range(3):
            row = shortlist.record(self.run, self.reservation(i))
            shortlist.record(self.run, dict(row, decision='rejected', comparison_reason='无全文'))
        journal = daily.read_json(self.profile / 'review-history.json')
        with self.assertRaises(ValueError):
            shortlist.check_budget(journal, {'paper_id': 'four'}, '2026-10-09', 3)
        self.assertEqual(len(journal), 3)

    def test_test_once_review_cap_one(self):
        manifest = daily.read_json(self.run / 'run.json')
        manifest.update(run_mode='test_once', selection_capacity=1)
        daily.atomic_json(self.run / 'run.json', manifest)
        shortlist.record(self.run, self.reservation())
        with self.assertRaises(ValueError):
            shortlist.record(self.run, self.reservation(1))

    def test_three_attempts_fourth_rejected_and_persisted(self):
        shortlist.record(self.run, self.reservation())
        for i in range(3):
            a = self.command('attempt', source='publisher.example', request=f'只读请求 {i}')
            self.assertEqual(a['attempt_id'], i + 1)
            persisted = daily.read_json(self.profile / 'review-history.json')[self.candidates[0]['paper_id']]
            self.assertEqual(persisted['acquisition_attempts'][-1]['outcome'], 'pending')
            self.command('complete', attempt_id=i + 1, outcome='failed', evidence_note='模拟失败')
        with self.assertRaises(ValueError):
            self.command('attempt', source='another.example', request='第四次')
        self.assertEqual(self.command('attempt-status')['acquisition_attempt_count'], 3)

    def test_pending_blocks_direct_retry_even_after_status(self):
        shortlist.record(self.run, self.reservation())
        self.command('attempt', source='publisher.example', request='只读请求')
        for inspect in (False, True):
            if inspect:
                self.command('attempt-status')
            with self.assertRaises(ValueError):
                self.command('attempt', source='another.example', request='不能猜测上次失败')

    def test_unknown_requires_inspection_then_reconciliation(self):
        shortlist.record(self.run, self.reservation())
        self.command('attempt', source='publisher.example', request='只读请求')
        self.command('complete', attempt_id=1, outcome='unknown', evidence_note='宿主中断，结果不明')
        with self.assertRaises(ValueError):
            self.command('complete', attempt_id=1, outcome='failed', evidence_note='未经查证')
        self.command('attempt-status')
        self.command('complete', attempt_id=1, outcome='failed', evidence_note='已查原调用，确认失败')
        self.command('attempt', source='another.example', request='第二次请求')
        self.assertEqual(self.command('attempt-status')['acquisition_attempt_count'], 2)

    def test_rate_limited_and_access_denied_stop_source_across_candidates(self):
        for i, (status, outcome) in enumerate(((429, 'rate_limited'), (403, 'access_denied'))):
            shortlist.record(self.run, self.reservation(i))
            self.command('attempt', i, source=f'source{i}.example', request='只读请求')
            self.command('complete', i, attempt_id=1, outcome=outcome, http_status=status, evidence_note='模拟拒绝')
            with self.assertRaises(ValueError):
                self.command('attempt', i, source=f'source{i}.example', request='不能重试')
        with self.assertRaises(ValueError):
            self.command('attempt', 1, source='source0.example', request='不能换候选绕过停止')

    def test_429_cannot_be_reported_as_generic_failure(self):
        shortlist.record(self.run, self.reservation())
        self.command('attempt', source='publisher.example', request='只读请求')
        with self.assertRaises(ValueError):
            self.command('complete', attempt_id=1, outcome='failed', http_status=429, evidence_note='不能藏起限流')

    def test_attempts_cannot_be_reduced_reset_or_overwritten(self):
        original = shortlist.record(self.run, self.reservation())
        self.read_success()
        for values in ({'acquisition_attempts': []}, {'acquisition_attempt_count': 0}):
            with self.assertRaises(ValueError):
                shortlist.record(self.run, dict(self.reservation(), **values))
        with self.assertRaises(ValueError):
            shortlist.record(self.run, original)
        with self.assertRaises(ValueError):
            self.command('complete', attempt_id=1, outcome='failed', evidence_note='不能覆盖已完成记录')
        self.assertEqual(self.command('attempt-status')['acquisition_attempt_count'], 1)

    def test_failed_derived_shortlist_write_does_not_refund_attempt(self):
        shortlist.record(self.run, self.reservation())
        atomic = daily.atomic_json
        def fail(path, value):
            if path.name == 'shortlist.json':
                raise OSError('模拟派生文件写入中断')
            atomic(path, value)
        with patch.object(daily, 'atomic_json', side_effect=fail), self.assertRaises(OSError):
            self.command('attempt', source='publisher.example', request='只读请求')
        self.assertEqual(self.command('attempt-status')['acquisition_attempt_count'], 1)
        with self.assertRaises(ValueError):
            self.command('attempt', source='publisher.example', request='不能补做第二次')

    def test_unknown_missing_policy_or_version_fail_closed(self):
        original = daily.read_json(self.run / 'run.json')
        for field, value in (('screening_policy', 'future'), ('screening_policy', None),
                             ('screening_workflow_version', None), ('screening_workflow_version', 'future')):
            manifest = copy.deepcopy(original)
            if value is None:
                manifest.pop(field)
            else:
                manifest[field] = value
            daily.atomic_json(self.run / 'run.json', manifest)
            with self.subTest(field=field, value=value):
                with self.assertRaises(ValueError):
                    shortlist.record(self.run, self.reservation())
                with self.assertRaises(ValueError):
                    daily.record(self.run, self.reservation())
                with self.assertRaises(ValueError):
                    daily.finish(self.run)
        daily.atomic_json(self.run / 'run.json', original)

    def test_both_missing_markers_cannot_downgrade_new_run(self):
        manifest = daily.read_json(self.run / 'run.json')
        manifest.pop('screening_policy')
        manifest.pop('screening_workflow_version')
        daily.atomic_json(self.run / 'run.json', manifest)
        for action in (lambda: daily.active_run(self.run), lambda: daily.finish(self.run),
                       lambda: shortlist.workflow.status_fields(manifest, {}, {})):
            with self.assertRaises(ValueError):
                action()

    def test_missing_unknown_workflow_version_with_new_markers_rejected(self):
        manifest = daily.read_json(self.run / 'run.json')
        for version in (None, 'future', '1.4.0'):
            changed = dict(manifest, workflow_version=version)
            with self.assertRaises(ValueError):
                shortlist.validate_policy(changed)

    def test_candidate_empty_write_fields_and_storage_claims_rejected(self):
        for change in ({'candidate_collection_key': ''}, {'item_key': None},
                       {'pdf_status': 'file_confirmed'}, {'pdf_status': 'attachment_listed'}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                shortlist.record(self.run, dict(self.reservation(), **change))

    def test_rate_limit_stops_paper_even_on_different_host(self):
        shortlist.record(self.run, self.reservation())
        self.command('attempt', source='publisher.example', request='只读请求')
        self.command('complete', attempt_id=1, outcome='rate_limited', http_status=429, evidence_note='限流')
        with self.assertRaises(ValueError):
            self.command('attempt', source='mirror.example', request='不得换源规避')

    def test_rejected_with_unresolved_attempt_finishes_partial(self):
        row = shortlist.record(self.run, self.reservation())
        self.command('attempt', source='publisher.example', request='只读请求')
        row.pop('acquisition_attempts')
        shortlist.record(self.run, dict(row, decision='rejected', comparison_reason='等待核对'))
        self.report()
        self.assertEqual(daily.finish(self.run)['outcome_status'], 'partial')

    def test_finish_rechecks_collection_library_and_membership(self):
        reserved = self.reserve_final()
        daily.record(self.run, self.imported(reserved))
        original = daily.load_history(self.profile)
        self.report()
        for change in ({'library_id': 2}, {'item_key': 'OTHER001'}, {'collection_keys': ['OTHER001']}):
            history = copy.deepcopy(original)
            history['papers'][reserved['base_id']]['collection_evidence'].update(change)
            daily.atomic_json(self.profile / 'history.json', history)
            with self.subTest(change=change), self.assertRaises(ValueError):
                daily.finish(self.run)

    def test_old_v17_policy_blocked_not_silently_migrated(self):
        manifest = daily.read_json(self.run / 'run.json')
        manifest.pop('screening_workflow_version')
        manifest['screening_policy'] = 'abstract-fulltext-compare-v1'
        daily.atomic_json(self.run / 'run.json', manifest)
        with self.assertRaisesRegex(ValueError, 'original implementation'):
            daily.record(self.run, self.reservation())
        self.assertEqual(daily.read_json(self.run / 'run.json'), manifest)

    def test_prepare_has_no_legacy_switch(self):
        with self.assertRaises(TypeError):
            daily.prepare(self.config, now=NOW, raw_feed=feed(), legacy=True)
        with self.assertRaises(ValueError):
            daily.validate_config(dict(self.config, screening_policy='legacy'))

    def test_selected_requires_budgeted_success_and_key_sections(self):
        row = self.reservation()
        row.update(decision='selected', comparison_reason='合成比较', reading_status='brief_ready',
                   identity_status='matched', text_source='正文', source_locations=['方法', '结果'])
        with self.assertRaises(ValueError):
            shortlist.record(self.run, row)
        row['selection_check']['basis'] = 'key_sections'
        with self.assertRaises(ValueError):
            shortlist.record(self.run, row)

    def test_duplicate_blank_and_wrong_location_types_rejected(self):
        row = self.selected()
        for locations in (['Methods', ' methods '], ['Methods', ''], 'Methods Results', [1, 2], ['Methods']):
            with self.subTest(locations=locations), self.assertRaises(ValueError):
                shortlist.record(self.run, dict(row, source_locations=locations))

    def test_pending_shortlist_blocks_final(self):
        row = self.selected()
        shortlist.record(self.run, self.reservation(1))
        shortlist.bind_target(self.run, self.target())
        with self.assertRaises(ValueError):
            daily.record(self.run, self.final_row(row))
        self.assertEqual(daily.load_history(self.profile)['papers'], {})

    def test_reserve_three_select_two_no_candidate_import(self):
        rows = [self.selected(i) for i in range(2)]
        third = shortlist.record(self.run, self.reservation(2))
        self.read_success(2)
        third.pop('acquisition_attempts')
        third.update(decision='selected', comparison_reason='第三篇', reading_status='brief_ready',
                     identity_status='matched', text_source='正文', source_locations=['方法', '结果'])
        third['selection_check']['basis'] = 'key_sections'
        with self.assertRaises(ValueError):
            shortlist.record(self.run, third)
        third.update(decision='rejected', comparison_reason='比较后不入选')
        shortlist.record(self.run, third)
        shortlist.bind_target(self.run, self.target())
        for row in rows:
            daily.record(self.run, self.final_row(row))
        self.assertEqual(len(daily.load_history(self.profile)['papers']), 2)
        self.assertEqual(daily.read_json(self.run / 'run.json')['remaining_new_selections'], 0)

    def test_final_requires_separate_target_binding(self):
        row = self.selected()
        with self.assertRaises(ValueError):
            daily.record(self.run, self.final_row(row))
        target = self.target()
        target['verification']['collection_name'] = '错误分类'
        with self.assertRaises(ValueError):
            shortlist.bind_target(self.run, target)
        shortlist.bind_target(self.run, self.target())
        other = self.target()
        other['collection_key'] = other['verification']['collection_key'] = 'OTHER001'
        with self.assertRaises(ValueError):
            shortlist.bind_target(self.run, other)

    def test_first_final_must_reserve_before_import(self):
        row = self.selected()
        shortlist.bind_target(self.run, self.target())
        for changes in ({'metadata_status': 'saved', 'item_key': 'ITEM0001'}, {'stage': 'pending'},
                        {'attachment_key': 'ATTACH01'}, {'collection_key': 'OTHER001'}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                daily.record(self.run, dict(self.final_row(row), **changes))
        self.assertEqual(daily.load_history(self.profile)['papers'], {})

    def test_final_rejects_abstract_downgrade_mismatch_and_duplicate_locations(self):
        reserved = self.reserve_final()
        for changes in ({'reading_status': 'abstract_only'}, {'text_source': 'abstract_only'},
                        {'text_source': '另一个正文'}, {'identity_status': 'uncertain'},
                        {'source_locations': ['Methods', 'Methods']}, {'source_locations': ['Methods', 'Table 9']},
                        {'selection_check': dict(reserved['selection_check'], basis='abstract')},
                        {'paper_id': self.candidates[1]['paper_id']}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                daily.record(self.run, dict(reserved, **changes))

    def test_candidate_collection_confirmation_cannot_be_reused(self):
        reserved = self.reserve_final()
        for proof in (None, {'method': 'get_collection_details'},
                      {'method': 'get_item_details', 'library_id': 1, 'item_key': 'OTHER001',
                       'collection_keys': ['FINAL001'], 'evidence_note': '不匹配', 'checked_at': NOW.isoformat()}):
            row = self.imported(reserved)
            row['collection_evidence'] = proof
            with self.subTest(proof=proof), self.assertRaises(ValueError):
                daily.record(self.run, row)
        row = self.imported(reserved)
        row['collection_evidence']['collection_keys'] = ['CAND0001']
        with self.assertRaises(ValueError):
            daily.record(self.run, row)
        row = self.imported(reserved)
        row['collection_evidence']['checked_at'] = NOW.isoformat()
        with self.assertRaises(ValueError):
            daily.record(self.run, row)

    def test_legal_reserve_import_record_finish_and_idempotence(self):
        reserved = self.reserve_final()
        self.assertFalse(reserved.get('item_key'))
        saved = daily.record(self.run, self.imported(reserved))
        self.assertEqual(saved['item_key'], 'ITEM0001')
        self.assertEqual(saved['outcome'], 'complete')
        self.report()
        end = daily.finish(self.run)
        self.assertEqual(end['complete_count'], 1)
        self.assertEqual(end['candidate_new_item_count'], 0)
        self.assertEqual(end, daily.finish(self.run))

    def test_finish_revalidates_downgraded_final_evidence(self):
        reserved = self.reserve_final()
        daily.record(self.run, self.imported(reserved))
        history = daily.load_history(self.profile)
        history['papers'][reserved['base_id']]['text_source'] = 'abstract_only'
        daily.atomic_json(self.profile / 'history.json', history)
        self.report()
        with self.assertRaises(ValueError):
            daily.finish(self.run)
        self.assertTrue((self.profile / '.active-run.json').exists())

    def test_finished_run_still_rejects_corrupted_storage_evidence(self):
        reserved = self.reserve_final()
        daily.record(self.run, self.imported(reserved))
        self.report()
        daily.finish(self.run)
        history = daily.load_history(self.profile)
        history['papers'][reserved['base_id']]['item_key'] = ''
        history['papers'][reserved['base_id']]['collection_evidence']['item_key'] = ''
        daily.atomic_json(self.profile / 'history.json', history)
        with self.assertRaises(ValueError):
            daily.finish(self.run)

    def test_first_final_rejects_even_empty_import_keys(self):
        row = self.selected()
        shortlist.bind_target(self.run, self.target())
        for field in ('item_key', 'attachment_key', 'job_id', 'collection_evidence'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                daily.record(self.run, dict(self.final_row(row), **{field: None}))

    def test_final_reservation_freezes_review_evidence(self):
        self.reserve_final()
        row = daily.read_json(self.profile / 'review-history.json')[self.candidates[0]['paper_id']]
        with self.assertRaises(ValueError):
            shortlist.record(self.run, dict(row, text_source='改写证据'))
        with self.assertRaises(ValueError):
            shortlist.record(self.run, dict(row, decision='rejected', comparison_reason='不能释放名额'))

    def test_pending_final_can_finish_without_fabricating_storage(self):
        reserved = self.reserve_final()
        daily.record(self.run, dict(reserved, stage='pending', note='宿主导入未执行'))
        self.report()
        self.assertEqual(daily.finish(self.run)['outcome_status'], 'partial')

    def test_unresolved_review_can_finish_partial_without_final_results(self):
        shortlist.record(self.run, self.reservation())
        self.report()
        self.assertEqual(daily.finish(self.run)['outcome_status'], 'partial')

    def test_rejected_history_is_not_cleared_on_next_prepare(self):
        row = shortlist.record(self.run, self.reservation())
        self.command('attempt', source='publisher.example', request='只读请求')
        self.command('complete', attempt_id=1, outcome='failed', evidence_note='失败')
        row.pop('acquisition_attempts')
        shortlist.record(self.run, dict(row, decision='rejected', comparison_reason='无全文'))
        before = daily.read_json(self.profile / 'review-history.json')
        self.report()
        daily.finish(self.run)
        result = daily.prepare(self.config, now=NOW, raw_feed=feed())
        self.assertEqual(result['new_candidate_count'], 2)
        self.assertEqual(daily.read_json(self.profile / 'review-history.json'), before)

    def test_reserved_candidate_can_promote_after_midnight(self):
        row = self.selected()
        payload = daily.read_json(self.run / 'candidates.json')
        payload['source_mode'] = 'live_multi_api'
        daily.atomic_json(self.run / 'candidates.json', payload)
        shortlist.bind_target(self.run, self.target())
        self.assertEqual(daily.record(self.run, self.final_row(row))['stage'], 'selected')

    def test_cli_commands_are_local_and_do_not_start_zotero(self):
        def cli(name, row):
            path = self.run / 'request.json'
            daily.atomic_json(path, row)
            with patch.object(sys, 'argv', ['daily.py', name, '--run-dir', str(self.run), '--result', str(path)]), \
                    patch('sys.stdout', new_callable=io.StringIO):
                self.assertEqual(daily.main(), 0)
        with patch.object(daily.zotero_runtime, 'ensure_zotero', side_effect=AssertionError('不得启动 Zotero')):
            cli('review', self.reservation())
            cli('attempt', dict(paper_id=self.candidates[0]['paper_id'], source='publisher.example', request='只读'))
            cli('attempt-status', dict(paper_id=self.candidates[0]['paper_id']))
            cli('complete', dict(paper_id=self.candidates[0]['paper_id'], attempt_id=1, outcome='success', evidence_note='已读正文'))
            row = self.reservation()
            row.update(identity_status='matched', text_source='合成正文', source_locations=['方法', '结果'],
                       reading_status='brief_ready', decision='selected', comparison_reason='比较后入选')
            row['selection_check']['basis'] = 'key_sections'
            cli('review', row)
            cli('bind-target', self.target())
            cli('record', self.final_row(row))


if __name__ == '__main__':
    unittest.main()
